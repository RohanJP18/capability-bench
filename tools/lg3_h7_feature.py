"""Prove a historical H7 feature twice offline, or replay its private ledger."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from functools import partial

from experiments.full_application_rl.v13.local_generation_v3 import (
    digest,
    encode,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_feature as feature


def run_controls(plan, record=None):
    stages = []
    for i, stage in enumerate(plan["stages"], 1):
        runs = {}
        for role, files in stage["controls"].items():
            run = feature.execute(plan, i, files)
            if record is not None:
                record(i, role, run)
            runs[role] = run
        stages.append(runs)
    return stages


def create_tables(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS attempts(
            attempt INTEGER PRIMARY KEY, task_id TEXT, manifest BLOB, started_ns INTEGER);
        CREATE TABLE IF NOT EXISTS runs(
            attempt INTEGER, batch INTEGER, stage INTEGER, role TEXT, run_id TEXT UNIQUE,
            body BLOB, PRIMARY KEY(attempt, batch, stage, role));
        CREATE TABLE IF NOT EXISTS admissions(
            task_id TEXT PRIMARY KEY, attempt INTEGER, body BLOB, checksum TEXT);
    """)


def prove(plan):
    """Retain every completed control even if later checks withhold admission."""
    path = feature.DATABASE
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    task_id = plan["public"]["task_id"]
    with closing(sqlite3.connect(path)) as db:
        create_tables(db)
        require(
            db.execute("SELECT 1 FROM admissions WHERE task_id = ?", (task_id,)).fetchone() is None,
            "feature already admitted, use --replay",
        )
        attempt = db.execute(
            "INSERT INTO attempts(task_id,manifest,started_ns) VALUES(?,?,?)",
            (task_id, encode(plan["manifest"]), time.time_ns()),
        ).lastrowid
        db.commit()

        def record(batch, stage, role, run):
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?,?)",
                (attempt, batch, stage, role, run["run_id"], encode(run)),
            )
            db.commit()

        proofs = []
        for batch in (1, 2):
            proofs.append(run_controls(plan, partial(record, batch)))
        feature.verify_pair(plan, proofs)
        body = encode(proofs)
        db.execute("INSERT INTO admissions VALUES(?,?,?,?)", (task_id, attempt, body, digest(body)))
        db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="verify only, no fresh executions")
    args = parser.parse_args()
    plan = feature.prepare()
    if not args.replay:
        prove(plan)
    proofs = feature.load_proof(plan["public"]["task_id"])
    summary = feature.verify_pair(plan, proofs)
    print(json.dumps(dict(summary, replay=args.replay), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
