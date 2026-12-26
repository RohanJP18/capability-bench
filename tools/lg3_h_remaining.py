"""Complete the temporary-mirror portion of the H6 exact split survey."""

import argparse
import json
import sqlite3
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    key,
    require,
)
from tools import lg3_h_backlog as backlog
from tools import lg3_h_recover as recovery


def pending(rows, items):
    require(len(items) == len(rows), "short recovery")
    jobs = []
    seen = False
    for row, item in zip(rows, items, strict=True):
        require(
            all(item[k] == row[k] for k in ("task_id", "origin", "candidate_index")),
            "changed recovery order",
        )
        exact = item["split"] == "exact"
        require(("state" in item) == (exact and not seen), "changed first probe")
        if seen and exact:
            require("runs" not in item, "already executed")
            jobs.append((row, item))
        seen |= exact
    return jobs


def project(args):
    spec, jobs = args
    with recovery.project_history(spec, True):
        return [backlog.check(backlog.probe(row), item) for row, item in jobs]


def run(pool, root, workers):
    start = time.monotonic_ns()
    stream, _, groups = recovery.missing(pool, root / "functions")
    uri = (root / "recovered" / "jobs.sqlite").resolve().as_uri() + "?mode=ro"
    queue = {}
    with closing(sqlite3.connect(uri, uri=True)) as source:
        original = source.execute("SELECT policy FROM config WHERE id=1").fetchone()[0]
        for origin, body, checksum in source.execute("SELECT * FROM histories ORDER BY origin"):
            require(origin in groups and digest(body) == checksum, "damaged recovery")
            queue[origin] = pending(groups[origin], decode(body))
        require(queue.keys() == groups.keys(), "incomplete recovery")
    specs = {s["origin"]: s for s in sources.H_SOURCE_POOL}
    queue = {o: jobs for o, jobs in queue.items() if jobs}
    policy = key(
        "h6-remaining-exact",
        [
            stream,
            original,
            sandbox.image_id(),
            [
                digest(Path(p).read_bytes())
                for p in (
                    __file__,
                    backlog.__file__,
                    recovery.__file__,
                    recovery.functions.__file__,
                    recovery.h5_validation.__file__,
                    recovery.h6_units.__file__,
                    recovery.h5_discovery.__file__,
                    recovery.functions.classify.__code__.co_filename,
                    recovery.project_history.__code__.co_filename,
                    recovery.functions.diagnose.__code__.co_filename,
                )
            ],
            [[o, [item for _, item in jobs]] for o, jobs in queue.items()],
        ],
    )
    output = root / "remaining"
    output.mkdir(mode=0o700, exist_ok=True)
    records = []

    def accept(origin, items):
        require(len(items) == len(queue[origin]), "short result")
        records.extend(
            backlog.check(item, expected)
            for item, (_, expected) in zip(items, queue[origin], strict=True)
        )

    with closing(sqlite3.connect(output / "jobs.sqlite")) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS histories(origin TEXT PRIMARY KEY,body BLOB,checksum TEXT)"
        )
        done = set()
        for origin, body, checksum in db.execute("SELECT * FROM histories"):
            require(origin in queue and digest(body) == checksum, "damaged project")
            record = decode(body)
            require(record["policy"] == policy, "different policy")
            accept(origin, record["items"])
            done.add(origin)
        todo = [o for o in queue if o not in done]
        with ProcessPoolExecutor(max_workers=workers) as executor:
            results = executor.map(project, [(specs[o], queue[o]) for o in todo])
            for origin, items in zip(todo, results, strict=True):
                accept(origin, items)
                body = encode(dict(policy=policy, items=items))
                with db:
                    db.execute("INSERT INTO histories VALUES(?,?,?)", (origin, body, digest(body)))
                print(origin, len(items), dict(Counter(i["state"] for i in items)), flush=True)
    records.sort(key=lambda r: r["candidate_index"])
    return dict(
        scope="discovery",
        admitted=0,
        policy=policy,
        profile=stream,
        projects=len(queue),
        nominated=len(records),
        resumed=len(done),
        outcomes=dict(Counter(i["state"] for i in records)),
        decisions=key(
            "h6-completed-results", [{k: v for k, v in i.items() if k != "runs"} for i in records]
        ),
        receipts=sum(len(i.get("runs", {})) for i in records),
        elapsed_ns=time.monotonic_ns() - start,
        sqlite_bytes=(output / "jobs.sqlite").stat().st_size,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("pool", "root"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
