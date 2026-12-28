"""Build or replay the private attrs construction proof. No panel or solver access."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from functools import partial

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    decode,
    digest,
    encode,
    h7_construction,
    h7_extra,
    h7_feature,
    h7_series,
    h7_trials,
    need,
    require,
)
from tools import lg3_h7_series as series

DATABASE = series.ROOT / "h-v7/construction/proof.sqlite"


def _verify(db, attempt, plan, proofs):
    summary = h7_series.verify(plan, proofs)
    case = h7_series.case(plan, proofs)
    starts = set()

    def check(run):
        h7_extra.check_environment(run)
        start = run["started_ns"]
        require(type(start) is int and start > 0 and start not in starts, "reused guest")
        starts.add(start)

    for batch in proofs:
        for n, controls in enumerate(batch, 1):
            for run in controls.values():
                check(run)
            need(
                controls["shortcut"]["failed"] == [f"test_series_{n}.py::test_edge"],
                "shortcut must isolate the interaction",
            )
            if n > 1:
                need(
                    set(batch[n - 2]["reference"]["passed"]) <= set(controls["previous"]["passed"]),
                    "regression on the previous endpoint",
                )

    # Also prove that the two projections excluding bridge edits agree with
    # their unmodified upstream counterparts under the exact same inventories.
    expected = {(b, n) for b in (1, 2) for n in plan["upstream"]}
    rows = db.execute("SELECT batch, stage, body FROM upstream WHERE attempt=?", (attempt,))
    for batch, n, raw in rows:
        require((batch, n) in expected, "unexpected historical control")
        expected.remove((batch, n))
        run = decode(raw)
        check(run)
        files = plan["upstream"][n]
        need(run["state"] == "passed" and not run["failed"], "historical endpoint failed")
        grade = dict(run_id=run["run_id"], native=run, checks=dict.fromkeys(run["passed"], True))
        case.native_binding.verify(n, files, grade)
    require(not expected, "missing historical control")
    return dict(summary, upstream=len(starts) - summary["executions"], total=len(starts)), case


def _prove(db, plan):
    series.create_tables(db)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS upstream(
            attempt INTEGER, batch INTEGER, stage INTEGER, body BLOB,
            PRIMARY KEY(attempt, batch, stage));
        CREATE TABLE IF NOT EXISTS holds(attempt INTEGER PRIMARY KEY, reason TEXT);
    """)
    require(not series._registered(db), "already verified, use replay")
    tid = plan["public"]["task_id"]
    with db:
        attempt = db.execute(
            "INSERT INTO attempts(task_id,manifest,started_ns) VALUES(?,?,?)",
            (tid, encode(plan["manifest"]), time.time_ns()),
        ).lastrowid

    def record(batch, stage, role, run):
        with db:
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?,?)",
                (attempt, batch, stage, role, run["run_id"], encode(run)),
            )

    try:
        proofs = []
        for batch in (1, 2):
            proofs.append(series.run_controls(plan, partial(record, batch)))
            for n, files in plan["upstream"].items():
                run = h7_feature.execute(plan, n, files)
                with db:
                    db.execute(
                        "INSERT INTO upstream VALUES(?,?,?,?)", (attempt, batch, n, encode(run))
                    )
        _verify(db, attempt, plan, proofs)
    except (Hold, Reject, OSError) as exc:
        with db:
            db.execute("INSERT INTO holds VALUES(?,?)", (attempt, str(exc)[:240]))
        raise
    body = encode(proofs)
    with db:
        db.execute("INSERT INTO admissions VALUES(?,?,?,?)", (tid, attempt, body, digest(body)))


def build(*, replay=False):
    if replay:
        need(DATABASE.is_file() and not DATABASE.is_symlink(), "missing construction proof")
    plan = h7_construction.prepare(*series.inputs())
    if not replay:
        DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(not DATABASE.is_symlink(), "unsafe construction proof")
        DATABASE.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(DATABASE)) as db:
            _prove(db, plan)
    tid = plan["public"]["task_id"]
    with closing(sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        proofs = h7_feature.read_admission(db, tid)
        require(list(series._registered(db)) == [tid], "changed construction roster")
        (attempt,) = db.execute("SELECT attempt FROM admissions WHERE task_id=?", (tid,)).fetchone()
        return _verify(db, attempt, plan, proofs)


def cases() -> list[h7_trials.Case]:
    """Rebuild the bound B/C case without executing upstream code."""
    return [build(replay=True)[1]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "replay"])
    args = parser.parse_args()
    print(json.dumps(build(replay=args.action == "replay")[0], indent=2, sort_keys=True))
