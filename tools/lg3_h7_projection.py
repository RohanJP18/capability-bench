"""Reproduce the reviewed H7 single-module projections."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing

from experiments.full_application_rl.v13.local_generation_v3 import (
    h7_feature,
    h7_projection,
    h7_series,
    need,
    require,
)
from tools import lg3_h7_series as series

DATABASE = series.ROOT / "h-v7/projection/proof.sqlite"


def build(replay, kind="projection"):
    from experiments.full_application_rl.v13.local_generation_v3 import h7_calendar, h7_dependencies

    methods = {
        "projection": h7_projection.prepare,
        "calendar": h7_calendar.prepare,
        "dependencies": h7_dependencies.prepare,
    }
    plan = methods[kind](*series.inputs())
    database = series.ROOT / "h-v7" / kind / "proof.sqlite"
    tid = plan["public"]["task_id"]
    if replay:
        need(database.is_file(), "missing projection proof")
        db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(database)
    with closing(db):
        if not replay:
            series.create_tables(db)
            require(tid not in series._registered(db), "projection already admitted")
            series._prove(db, plan)
        need(series._registered(db), "no admitted projection")
        require(list(series._registered(db)) == [tid], "different projection edition")
        proofs = h7_feature.read_admission(db, tid)
        return plan, proofs


def cases(kind="projection"):
    return [h7_series.case(*build(True, kind))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--scan", action="store_true")
    parser.add_argument(
        "--kind", choices=["projection", "calendar", "dependencies"], default="projection"
    )
    args = parser.parse_args()
    if args.scan:
        from experiments.full_application_rl.v13.local_generation_v3 import digest, encode

        rows = h7_projection.scan(*series.inputs())
        path = DATABASE.parent / "scan.json"
        raw = encode(rows)
        if path.exists():
            require(path.read_bytes() == raw, "projection scan changed")
        else:
            need(not args.replay, "missing projection scan")
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(raw)
        print(
            json.dumps(
                dict(
                    count=len(rows), statuses=Counter(r["status"] for r in rows), digest=digest(raw)
                ),
                indent=2,
            )
        )
    else:
        print(json.dumps(h7_series.verify(*build(args.replay, args.kind)), indent=2))
