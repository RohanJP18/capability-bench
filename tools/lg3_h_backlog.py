"""Probe every untested exact split from a completed local H6 survey."""

import argparse
import json
import sqlite3
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    key,
    require,
)
from tools import lg3_h_functions as functions
from tools.lg3_h_report import _pool


def pending(rows, db):
    candidates = functions.candidates(rows)
    require(
        db.execute("SELECT count(*) FROM probes").fetchone()[0] == len(candidates),
        "incomplete survey",
    )
    seen = set()
    queued = {}
    for row in candidates:
        tid = row["task_id"]
        pair = db.execute("SELECT body, checksum FROM probes WHERE id=?", (tid,)).fetchone()
        require(pair and digest(pair[0]) == pair[1], "missing or damaged probe")
        item = decode(pair[0])
        require(all(item[k] == row[k] for k in ("origin", "candidate_index", "task_id")))
        exact = item["split"] == "exact"
        require(("state" in item) == (exact and row["origin"] not in seen), "wrong first probe")
        if exact:
            if row["origin"] in seen:
                require("runs" not in item and tid not in queued, "repeated probe")
                queued[tid] = (row, item)
            seen.add(row["origin"])
    return queued


def check(item, expected):
    require(
        "state" in item and all(item.get(k) == v for k, v in expected.items()),
        "changed split or absent result",
    )
    return item


def probe(row):
    return functions.inspect(row, set())


def run(pool, local, output, workers):
    start = time.monotonic_ns()
    rows, manifest = _pool(pool)
    uri = (local / "jobs.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as source:
        queue = pending(rows, source)
    # With completeness verified, the original runner only replays the local survey.
    # This also checks the image, source code and available project set.
    prior = functions.run(pool, local)
    require(prior["nominated"] == prior["resumed"] and prior["profile"] == manifest["stream"])
    policy = key(
        "h6-local-followup",
        [digest(Path(__file__).read_bytes()), prior["policy"], prior["decisions"], list(queue)],
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    done = {}
    with closing(sqlite3.connect(output / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS probes(id TEXT PRIMARY KEY,body BLOB,checksum TEXT)")
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(db.execute("SELECT * FROM config").fetchall() == [(1, policy)], "changed backlog")
        for tid, body, checksum in db.execute("SELECT * FROM probes"):
            require(tid in queue and digest(body) == checksum, "foreign or damaged result")
            done[tid] = check(decode(body), queue[tid][1])
        resumed = len(done)
        todo = [tid for tid in queue if tid not in done]
        with ProcessPoolExecutor(max_workers=workers) as executor:
            results = executor.map(probe, (queue[tid][0] for tid in todo))
            for tid, item in zip(todo, results, strict=True):
                done[tid] = check(item, queue[tid][1])
                body = encode(item)
                with db:
                    db.execute("INSERT INTO probes VALUES(?,?,?)", (tid, body, digest(body)))
                print(item["origin"], item["state"], flush=True)
    evidence = [{k: v for k, v in done[tid].items() if k != "runs"} for tid in queue]
    return dict(
        scope="discovery",
        admitted=0,
        policy=policy,
        profile=manifest["stream"],
        prior=prior["decisions"],
        nominated=len(queue),
        resumed=resumed,
        decisions=key("h6-local-followup-results", evidence),
        projects=len({r["origin"] for r in evidence}),
        outcomes=dict(Counter(r["state"] for r in evidence)),
        receipts=sum(len(r.get("runs", {})) for r in done.values()),
        elapsed_ns=time.monotonic_ns() - start,
        sqlite_bytes=(output / "jobs.sqlite").stat().st_size,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "local", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
