"""Prove or replay one assertion feature in the offline V12 sandbox."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import h7_extension as feature
from experiments.full_application_rl.v13.local_generation_v3 import (
    h7_feature,
    h7_series,
    h7_trials,
    need,
    require,
)
from tools import lg3_h7_series as series

ROOT = series.ROOT / "h-v7" / "extension"
DATABASE = ROOT / "proof.sqlite"
SCAN = ROOT.parent / "projection" / "scan.json"


def build(replay, database=DATABASE):
    if replay:
        need(database.is_file() and not database.is_symlink(), "missing extension proof")
    plan = feature.prepare(*series.inputs(), SCAN.read_bytes())
    tid = plan["public"]["task_id"]
    if not replay:
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        database.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(database)) as db:
            series.create_tables(db)
            series._prove(db, plan)
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        require(series._registered(db) == {tid: list(feature.IDS)}, "unexpected extension")
        proofs = h7_feature.read_admission(db, tid)
    feature.validate(plan, proofs)
    return plan, proofs


def cases(database=DATABASE) -> list[h7_trials.Case]:
    return [h7_series.case(*build(True, database))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--database", type=Path, default=DATABASE)
    args = parser.parse_args()
    print(json.dumps(h7_series.verify(*build(args.replay, args.database)), indent=2))
