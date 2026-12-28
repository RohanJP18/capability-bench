"""Build or replay the isolated packaging development case. Never launch a solver."""

import argparse
import json
import sqlite3
import time
from contextlib import closing

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    encode,
    h7_feature,
    h7_ranges,
    h7_series,
    h7_trials,
    need,
    require,
)
from tools import lg3_h7_series as series
from tools.lg3_h7_sources import _space

DATABASE = series.DATABASE.parent.parent / "ranges" / "proof.sqlite"


def ledger(clarified):
    return DATABASE.with_name("clarified.sqlite") if clarified else DATABASE


def open_proof(*, clarified=False):
    path = ledger(clarified)
    need(path.is_file() and not path.is_symlink(), "missing range ledger")
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def _prepare(clarified):
    return h7_ranges.prepare(*series.inputs(), clarified=clarified)


def _load(db, plan):
    tid = plan["public"]["task_id"]
    require(db.execute("SELECT task_id FROM admissions").fetchall() == [(tid,)], "changed edition")
    proofs = h7_feature.read_admission(db, tid)
    return h7_ranges.verify(plan, proofs), proofs


def build(*, clarified=False):
    path = ledger(clarified)
    DATABASE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _space(DATABASE.parent)
    require(not path.is_symlink(), "unsafe ledger")
    with closing(sqlite3.connect(path)) as db:
        series.create_tables(db)
        db.execute("CREATE TABLE IF NOT EXISTS holds (indices BLOB, reason TEXT, ts INTEGER)")
        require(not db.execute("SELECT 1 FROM admissions").fetchone(), "already built, use replay")
        try:
            plan = _prepare(clarified)
            series._prove(db, plan)
            return _load(db, plan)[0]
        except (Hold, OSError, ValueError) as exc:
            with db:
                db.execute(
                    "INSERT INTO holds VALUES (?,?,?)",
                    (
                        encode(list(h7_ranges.INDICES)),
                        type(exc).__name__ + ": " + str(exc)[:240],
                        time.time_ns(),
                    ),
                )
            raise


def replay(*, clarified=False):
    with open_proof(clarified=clarified) as db:
        plan = _prepare(clarified)
        summary, proofs = _load(db, plan)
        return summary, [h7_series.case(plan, proofs)]


def cases(*, clarified=False) -> list[h7_trials.Case]:
    return replay(clarified=clarified)[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "replay"))
    parser.add_argument("--clarified", action="store_true")
    args = parser.parse_args()
    result = (
        build(clarified=args.clarified)
        if args.action == "build"
        else replay(clarified=args.clarified)[0]
    )
    print(json.dumps(result, indent=2))
