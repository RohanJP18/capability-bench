"""Discover same-file interactions. Store private raw observations and export counts."""

import argparse
import json
import sqlite3
import time
from collections import Counter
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
    h6_units,
    key,
    require,
)
from tools.lg3_h_interactions import classify
from tools.lg3_h_report import _pool
from tools.lg3_h_screen import diagnose


def candidates(rows):
    return [
        r
        for r in rows
        if r.get("production_file_count") == 1
        and r["analysis"]["function_count"] in (2, 3)
        and r["changed_test_case_count"] >= 2
        and r["analysis"]["possible_calls"]
    ]


def run_masks(row, names, variants):
    source = h5_discovery.hydrate(row)
    (path,) = source["source"]["production_paths"]
    require(
        source["starter_files"][path] == variants[0]
        and source["reference_files"][path] == variants[-1],
        "changed endpoints",
    )
    runs = {}
    full = len(variants) - 1

    def result(state, **data):
        return dict(state=state, **data, runs={str(k): v for k, v in runs.items()})

    for mask in (full, *range(full)):
        files = h5_validation.overlay(source, {path: variants[mask]})
        try:
            run = h5_validation.execute(source, files, {})
        except Hold as exc:
            phase = "reference" if mask == full else "starter" if mask == 0 else "partial"
            reason = (
                "collection_or_execution"
                if str(exc) == "test collection or execution failed"
                else "runner_unavailable"
            )
            return result(phase + "_" + reason)
        runs[mask] = {k: v for k, v in run.items() if k != "output"}
        if mask == full and run["state"] != "passed":
            return result("reference_failed")
        if mask == 0:
            outcome = diagnose(source, runs[full], run)
            if outcome != "native_witness":
                return result(outcome)
    # Only the dimension of the signature table changes. Test origins must
    # still match the untouched upstream test paths.
    panel = dict(
        source=dict(
            test_paths=source["source"]["test_paths"], production_paths=[path for _ in names]
        )
    )
    return result(**classify(panel, runs))


def inspect(row, occupied):
    base = dict(
        task_id=row["task_id"], origin=row["origin"], candidate_index=row["candidate_index"]
    )
    if not sources.repo(row["origin"]).exists():
        return dict(base, split="missing_mirror")
    try:
        names, variants = h6_units.history(row)
    except Hold as exc:
        return dict(base, split=str(exc))
    except (SyntaxError, UnicodeError, LookupError, ValueError, RecursionError, OSError):
        return dict(base, split="unreadable")
    item = dict(base, split="exact", units=names, trees=[digest(raw) for raw in variants])
    if row["origin"] not in occupied:
        try:
            item.update(run_masks(row, names, variants))
        except (Reject, Hold, ValueError, StopIteration, OSError):
            item.update(state="reconstruction_failed")
    return item


def run(pool, folder):
    rows, manifest = _pool(pool)
    queue = candidates(rows)
    started = time.monotonic_ns()
    policy = key(
        "h6-functions",
        [
            manifest["stream"],
            sandbox.image_id(),
            sorted({r["origin"] for r in queue if sources.repo(r["origin"]).exists()}),
            [
                digest(Path(p).read_bytes())
                for p in (
                    __file__,
                    h6_units.__file__,
                    h5_validation.__file__,
                    h5_discovery.__file__,
                    classify.__code__.co_filename,
                    diagnose.__code__.co_filename,
                )
            ],
        ],
    )
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    occupied = set()
    evidence = []
    reused = 0
    with closing(sqlite3.connect(folder / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS probes(id TEXT PRIMARY KEY,body BLOB,checksum TEXT)")
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(db.execute("SELECT * FROM config").fetchall() == [(1, policy)], "study changed")
        for r in queue:
            tid = r["task_id"]
            old = db.execute("SELECT body,checksum FROM probes WHERE id=?", (tid,)).fetchone()
            if old:
                require(digest(old[0]) == old[1], "damaged record")
                item = decode(old[0])
                reused += 1
            else:
                item = inspect(r, occupied)
                body = encode(item)
                with db:
                    db.execute("INSERT INTO probes VALUES(?,?,?)", (tid, body, digest(body)))
            require(all(item[k] == r[k] for k in ("task_id", "origin", "candidate_index")))
            require(("state" in item) == (item["split"] == "exact" and r["origin"] not in occupied))
            if "state" in item:
                occupied.add(item["origin"])
                print(item["origin"], item["state"], flush=True)
            evidence.append(item)
        require(db.execute("SELECT count(*) FROM probes").fetchone()[0] == len(queue))
    return dict(
        policy=policy,
        scope="discovery",
        admitted=0,
        profile=manifest["stream"],
        indexed=len(rows),
        nominated=len(queue),
        projects=len({r["origin"] for r in queue}),
        splits=dict(Counter(r["split"] for r in evidence)),
        decisions=key(
            "h6-function-results", [{k: v for k, v in r.items() if k != "runs"} for r in evidence]
        ),
        outcomes=dict(Counter(r["state"] for r in evidence if "state" in r)),
        receipts=sum(len(r.get("runs", {})) for r in evidence),
        resumed=reused,
        elapsed_ns=time.monotonic_ns() - started,
        sqlite_bytes=(folder / "jobs.sqlite").stat().st_size,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("folder", type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
