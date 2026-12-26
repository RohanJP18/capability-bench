"""Complete the uncapped multi-file H screen, preserving all prior discovery attempts."""

import argparse
import json
import sqlite3
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    decode,
    digest,
    encode,
    h5_discovery,
    h5_validation,
    key,
    require,
    valid_id,
)
from tools import lg3_h_environment as environment
from tools import lg3_h_interactions as interactions
from tools import lg3_h_layers as layers
from tools import lg3_h_native as native
from tools.lg3_h_profile import project_history
from tools.lg3_h_report import _pool


def read_prior(path, expected, grouped=False):
    found = {}
    uri = (path / "jobs.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for label, body, checksum in db.execute("SELECT * FROM probes"):
            require(digest(body) == checksum, "damaged prior survey")
            items = decode(body)
            for item in items if grouped else [items]:
                tid = item["task_id"]
                require(
                    tid not in found and label == (item["origin"] if grouped else tid),
                    "duplicated or misplaced survey row",
                )
                found[tid] = (item["origin"], item.get("candidate_index", item.get("index")))
        policies = db.execute("SELECT * FROM config").fetchall()
        require(len(policies) == 1 and policies[0][0] == 1 and valid_id(policies[0][1]))
    require(
        found == {r["task_id"]: (r["origin"], r["candidate_index"]) for r in expected}
        and len(found) == len(expected),
        "incomplete prior survey",
    )
    return policies[0][1]


def remaining(population, prior):
    known = {r["task_id"] for group in prior for r in group}
    ordered = sorted(population, key=lambda r: r["candidate_index"])
    require(
        len({r["task_id"] for r in ordered})
        == len(ordered)
        == len({r["candidate_index"] for r in ordered}),
        "duplicate nomination",
    )
    return [r for r in ordered if r["task_id"] not in known]


def select(rows, root):
    def capped(limit):
        return [r for batch in interactions.nominate(rows, limit)[0].values() for r in batch]

    earlier = [capped(2), native.select(rows), list(layers.nominations(rows))]
    paths = [root / "search", root / "work/continuation/primary", root / "work/continuation/layers"]
    policies = [
        read_prior(p, jobs, i == 0) for i, (p, jobs) in enumerate(zip(paths, earlier, strict=True))
    ]
    all_rows = capped(len(rows))
    return remaining(all_rows, earlier), len(all_rows), policies


def probe(row, cache):
    if row["origin"] not in environment.PROJECTS:
        return interactions.probe(row)
    try:
        return dict(environment.probe((row, cache)), candidate_index=row["candidate_index"])
    except (Hold, Reject, OSError, ValueError, StopIteration) as exc:
        return dict(
            task_id=row["task_id"],
            candidate_index=row["candidate_index"],
            origin=row["origin"],
            state="reconstruction_or_support_failed",
            detail=type(exc).__name__,
            runs={},
        )


def verify(row, raw, checksum, seen):
    require(digest(raw) == checksum, "damaged result")
    result = decode(raw)
    require(
        all(row[k] == result[k] for k in ("task_id", "origin", "candidate_index")),
        "changed nomination",
    )
    full = (1 << row["production_file_count"]) - 1
    runs = result["runs"]
    require(set(runs) <= {str(i) for i in range(full + 1)}, "unknown mask")
    for r in runs.values():
        require(
            r["task_id"] == row["task_id"] and valid_id(r["run_id"]) and r["run_id"] not in seen,
            "reused or foreign receipt",
        )
        seen.add(r["run_id"])
    if result["state"] == "joint_and_isolated":
        require(len(runs) == full + 1, "missing control")
        task = {"source": row}
        require(
            interactions.classify(task, {int(m): r for m, r in runs.items()})["state"]
            == result["state"],
            "unverified candidate",
        )
    return result


def run(pool, root, output, workers):
    started = time.monotonic_ns()
    rows, meta = _pool(pool)
    jobs, total, prior = select(rows, root)
    cache = root / "work/wheels"
    environment.prepare(cache, False)
    specs = {s["origin"]: s for s in sources.H_SOURCE_POOL}
    ids = {r["task_id"]: r for r in jobs}
    policy = key(
        "h6-whole-file-tail",
        [
            prior,
            meta["stream"],
            list(ids),
            sources.H_SOURCE_POOL,
            sandbox.image_id(),
            environment.sources.PROPERTY_WHEELS,
            [
                digest(Path(f).read_bytes())
                for f in (
                    __file__,
                    environment.__file__,
                    interactions.__file__,
                    h5_discovery.__file__,
                    h5_validation.__file__,
                    interactions.diagnose.__code__.co_filename,
                    project_history.__code__.co_filename,
                    sources.__file__,
                    sandbox.__file__,
                )
            ],
        ],
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = output / "jobs.sqlite"
    seen = set()
    done = {}
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS probes(id TEXT PRIMARY KEY,body BLOB,checksum TEXT)")
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(db.execute("SELECT * FROM config").fetchall() == [(1, policy)], "changed policy")
        for tid, body, checksum in db.execute("SELECT * FROM probes"):
            require(tid in ids, "foreign survey item")
            done[tid] = verify(ids[tid], body, checksum, seen)
        resumed = len(done)
        groups = defaultdict(list)
        for tid, r in ids.items():
            if tid not in done:
                groups[r["origin"]].append(r)
        # project_history temporarily changes the source root. Join all readers before
        # releasing that mirror. No other project's reader is active at the same time.
        for origin, batch in groups.items():
            with project_history(specs[origin], True), ThreadPoolExecutor(workers) as executor:
                todo = {executor.submit(probe, r, cache): r for r in batch}
                for future in as_completed(todo):
                    r = todo[future]
                    raw = encode(future.result())
                    checksum = digest(raw)
                    item = verify(r, raw, checksum, seen)
                    tid = r["task_id"]
                    with db:
                        db.execute("INSERT INTO probes VALUES(?,?,?)", (tid, raw, checksum))
                    done[tid] = item
                    print(len(done), origin, r["candidate_index"], item["state"], flush=True)
    require(done.keys() == ids.keys(), "incomplete tail")
    results = [done[tid] for tid in ids]
    return dict(
        scope="discovery",
        policy=policy,
        profile=meta["stream"],
        uncapped=total,
        previous=total - len(ids),
        remaining=len(ids),
        projects=len({r["origin"] for r in jobs}),
        resumed=resumed,
        receipts=len(seen),
        decisions=native.decisions(results),
        outcomes=dict(Counter(r["state"] for r in results)),
        review=[r["candidate_index"] for r in results if r["state"] == "joint_and_isolated"],
        admitted=0,
        sqlite_bytes=path.stat().st_size,
        elapsed_ns=time.monotonic_ns() - started,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "root", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
