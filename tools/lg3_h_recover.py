"""Probe only missing H function histories with temporary, independently verified mirrors."""

import argparse
import json
import sqlite3
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    h5_discovery,
    h5_validation,
    h6_units,
    key,
    require,
)
from tools import lg3_h_functions as functions
from tools.lg3_h_profile import project_history
from tools.lg3_h_report import _pool


def missing(pool, local):
    rows, archive = _pool(pool)
    queue = functions.candidates(rows)
    groups = defaultdict(list)
    path = (local / "jobs.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(path, uri=True)) as db:
        require(db.execute("SELECT count(*) FROM probes").fetchone()[0] == len(queue))
        policy = db.execute("SELECT policy FROM config WHERE id=1").fetchone()[0]
        available = set()
        for r in queue:
            raw, checksum = db.execute(
                "SELECT body,checksum FROM probes WHERE id=?", (r["task_id"],)
            ).fetchone()
            require(digest(raw) == checksum, "function receipt changed")
            item = decode(raw)
            require(all(item[k] == r[k] for k in ("origin", "task_id", "candidate_index")))
            if item["split"] == "missing_mirror":
                groups[r["origin"]].append(r)
            else:
                available.add(r["origin"])
    require(not available.intersection(groups), "mixed mirror status")
    return archive["stream"], policy, dict(groups)


def recover(spec, rows):
    occupied = set()
    records = []
    try:
        with project_history(spec, True):
            for row in rows:
                result = functions.inspect(row, occupied)
                if "state" in result:
                    occupied.add(row["origin"])
                records.append(result)
    except (OSError, subprocess.SubprocessError) as exc:
        return [
            dict(
                origin=row["origin"],
                candidate_index=row["candidate_index"],
                task_id=row["task_id"],
                split="mirror_failure",
                detail=type(exc).__name__,
            )
            for row in rows
        ]
    return records


def run(pool, local, output, workers):
    start = time.monotonic_ns()
    stream, local_policy, groups = missing(pool, local)
    specs = {s["origin"]: s for s in sources.H_SOURCE_POOL}
    policy = key(
        "h6-remaining",
        [
            stream,
            local_policy,
            sandbox.image_id(),
            [
                digest(Path(p).read_bytes())
                for p in (
                    __file__,
                    functions.__file__,
                    h6_units.__file__,
                    h5_discovery.__file__,
                    h5_validation.__file__,
                    functions.classify.__code__.co_filename,
                    project_history.__code__.co_filename,
                )
            ],
        ],
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    complete = {}

    def accept(origin, raw, checksum):
        require(origin in groups and digest(raw) == checksum)
        observed = decode(raw)
        require(len(observed) == len(groups[origin]))
        occupied = False
        for item, r in zip(observed, groups[origin], strict=True):
            require(all(item[k] == r[k] for k in ("origin", "candidate_index", "task_id")))
            require(("state" in item) == (not occupied and item["split"] == "exact"))
            occupied |= "state" in item
        complete[origin] = observed

    with closing(sqlite3.connect(output / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS histories(origin TEXT PRIMARY KEY,body BLOB,checksum TEXT)"
        )
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(
            db.execute("SELECT * FROM config").fetchall() == [(1, policy)],
            "recovery policy changed",
        )
        for prior in db.execute("SELECT * FROM histories"):
            accept(*prior)
        resumed = len(complete)
        with ProcessPoolExecutor(max_workers=workers) as executor:
            jobs = {
                executor.submit(recover, specs[o], group): o
                for o, group in groups.items()
                if o not in complete
            }
            for job in as_completed(jobs):
                origin = jobs[job]
                raw = encode(job.result())
                record = (origin, raw, digest(raw))
                accept(*record)
                with db:
                    db.execute("INSERT INTO histories VALUES(?,?,?)", record)
                print(
                    origin,
                    len(complete[origin]),
                    [r["state"] for r in complete[origin] if "state" in r],
                    flush=True,
                )
    results = sorted(
        [r for group in complete.values() for r in group], key=lambda r: r["candidate_index"]
    )
    return dict(
        scope="discovery",
        profile=stream,
        policy=policy,
        local_policy=local_policy,
        projects=len(groups),
        nominated=len(results),
        resumed=resumed,
        admitted=0,
        decisions=key(
            "h6-remaining-results", [{k: v for k, v in r.items() if k != "runs"} for r in results]
        ),
        splits=dict(Counter(r["split"] for r in results)),
        outcomes=dict(Counter(r["state"] for r in results if "state" in r)),
        receipts=sum(len(r.get("runs", {})) for r in results),
        elapsed_ns=time.monotonic_ns() - start,
        sqlite_bytes=(output / "jobs.sqlite").stat().st_size,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "local", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
