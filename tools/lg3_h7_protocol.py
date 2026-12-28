"""Build or replay the private h11 development candidate, one offline guest at a time."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from functools import partial

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    digest,
    encode,
    h7_feature,
    h7_protocol,
    h7_series,
    h7_trials,
    require,
)
from tools import lg3_h7_series as series
from tools.lg3_h7_extra import _open

DATABASE = series.ROOT / "h-v7/protocol/proof.sqlite"


def prepare():
    return h7_protocol.prepare(*series.inputs())


def build():
    plan = prepare()
    task = plan["public"]["task_id"]
    DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not DATABASE.is_symlink(), "invalid ledger")
    DATABASE.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as db:
        series.create_tables(db)
        db.execute("CREATE TABLE IF NOT EXISTS holds (attempt INTEGER PRIMARY KEY, reason TEXT)")
        with db:
            db.execute("BEGIN IMMEDIATE")
            require(not series._registered(db), "already verified, use replay")
            attempt = db.execute(
                "INSERT INTO attempts(task_id,manifest,started_ns) VALUES (?,?,?)",
                (task, encode(plan["manifest"]), time.time_ns()),
            ).lastrowid

        def record(batch, stage, role, run):
            with db:
                db.execute(
                    "INSERT INTO runs VALUES (?,?,?,?,?,?)",
                    (attempt, batch, stage, role, run["run_id"], encode(run)),
                )

        try:
            proofs = [series.run_controls(plan, partial(record, batch)) for batch in (1, 2)]
            report = h7_protocol.verify(plan, proofs)
        except (Hold, Reject, OSError) as exc:
            with db:
                db.execute(
                    "INSERT INTO holds VALUES (?,?)",
                    (attempt, f"{type(exc).__name__}: {str(exc)[:240]}"),
                )
            raise
        body = encode(proofs)
        with db:
            db.execute(
                "INSERT INTO admissions VALUES (?,?,?,?)", (task, attempt, body, digest(body))
            )
        return report


def replay():
    with _open(DATABASE) as db:
        plan = prepare()
        task = plan["public"]["task_id"]
        proofs = h7_feature.read_admission(db, task)
        require(series._registered(db) == {task: list(h7_protocol.IDS)}, "unexpected admission")
    return plan, proofs, h7_protocol.verify(plan, proofs)


def cases() -> list[h7_trials.Case]:
    plan, proofs, _ = replay()
    return [h7_series.case(plan, proofs)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "replay"))
    args = parser.parse_args()
    print(json.dumps(build() if args.action == "build" else replay()[2], indent=2))
