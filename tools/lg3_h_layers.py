"""Offline interaction probes for corresponding modules in two interfaces."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from itertools import chain
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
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
from tools import lg3_h_interactions as interactions
from tools import lg3_h_native as native
from tools import lg3_h_runtime as runtime
from tools.lg3_h_report import _pool

REVIEW = (1390, 2570, 272, 247, 5348, 276, 2910)


def paired(paths):
    if len(paths) not in (4, 6) or len(set(paths)) != len(paths):
        return ()
    groups = {}
    for path in paths:
        parts = path.split("/")
        positions = [i for i, part in enumerate(parts) if part in ("_async", "_sync")]
        if len(positions) != 1:
            return ()
        name = parts[positions[0]]
        parts[positions[0]] = None
        groups.setdefault(tuple(parts), {})[name] = path
    if any(len(pair) != 2 for pair in groups.values()):
        return ()
    return tuple((p["_sync"], p["_async"]) for p in groups.values())


def nominations(rows):
    for row in rows:
        if "rejection" in row:
            continue
        if row["candidate_index"] in REVIEW:
            yield row
        elif (
            row["origin"] == "encode/httpcore"
            and row["changed_test_case_count"] >= 2
            and paired(row["production_paths"])
        ):
            yield row


def variants(row, task):
    paths = task["source"]["production_paths"]
    if len(paths) == 1:
        units, blobs = h6_units.history(row)
        edits = [{paths[0]: raw} for raw in blobs]
    else:
        units = paired(paths) if len(paths) > 3 else tuple((path,) for path in paths)
        require(2 <= len(units) <= 3 and sorted(chain.from_iterable(units)) == sorted(paths))
        edits = [
            {
                p: task["reference_files"][p]
                for bit, group in enumerate(units)
                if mask & (1 << bit)
                for p in group
            }
            for mask in range(1 << len(units))
        ]
    trees = [h5_validation.overlay(task, edit) for edit in edits]
    require(
        trees[0] == task["starter_files"] and trees[-1] == task["reference_files"],
        "history changed during projection",
    )
    return units, trees


def observe(row, cache):
    result = dict(task_id=row["task_id"], index=row["candidate_index"], origin=row["origin"])
    runs = {}
    phase = "reconstruction"
    try:
        task = h5_discovery.hydrate(row)
        units, trees = variants(row, task)
        result["units"] = len(units)
        if row["origin"] in runtime.PLUGINS:
            task, context = runtime.prepare_task(row, task, cache)
            result["environment"] = context
        full = len(trees) - 1
        for mask in (full, *range(full)):
            phase = "reference" if mask == full else "starter" if mask == 0 else "partial"
            try:
                obs = (
                    native.execute(task, trees[mask], context)
                    if "environment" in result
                    else h5_validation.execute(task, trees[mask], {})
                )
                runs[mask] = obs
                if native.loss(obs):
                    result.setdefault("state", phase + "_" + native.loss(obs))
            except (Hold, sandbox.InfrastructureError) as exc:
                result.setdefault("state", phase + "_unavailable")
                result.setdefault("errors", {})[str(mask)] = str(exc)[-500:]
        if "state" not in result:
            panel = dict(
                source=dict(production_paths=units, test_paths=task["source"]["test_paths"])
            )
            result.update(interactions.classify(panel, runs))
    except (Hold, Reject, OSError, sandbox.InfrastructureError, ValueError, StopIteration) as exc:
        result.update(state=phase + "_unavailable", detail=str(exc)[-500:])
    return dict(result, runs={str(m): v for m, v in runs.items()})


def run(pool, cache, output):
    rows, meta = _pool(pool)
    queue = list(nominations(rows))
    require(set(REVIEW) <= {r["candidate_index"] for r in queue})
    runtime.prepare(cache, False)
    policy = key(
        "paired-interfaces",
        [
            meta["stream"],
            sandbox.image_id(),
            [r["task_id"] for r in queue],
            [
                digest(Path(f).read_bytes())
                for f in (
                    __file__,
                    runtime.LOCK,
                    native.__file__,
                    runtime.__file__,
                    interactions.__file__,
                    h6_units.__file__,
                    h5_validation.__file__,
                    h5_discovery.__file__,
                    interactions.diagnose.__code__.co_filename,
                )
            ],
        ],
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    results = []
    resumed = 0
    seen = set()
    with closing(sqlite3.connect(output / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS probes(id TEXT PRIMARY KEY,body BLOB,checksum TEXT)")
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(db.execute("SELECT * FROM config").fetchall() == [(1, policy)], "changed policy")
        for row in queue:
            tid = row["task_id"]
            prior = db.execute("SELECT body,checksum FROM probes WHERE id=?", (tid,)).fetchone()
            if prior:
                require(digest(prior[0]) == prior[1], "damaged probe")
                item = decode(prior[0])
                resumed += 1
            else:
                item = observe(row, cache)
                raw = encode(item)
                with db:
                    db.execute("INSERT INTO probes VALUES(?,?,?)", (tid, raw, digest(raw)))
            require(item["task_id"] == tid and item["index"] == row["candidate_index"])
            for r in item["runs"].values():
                require(r["run_id"] not in seen, "reused probe")
                seen.add(r["run_id"])
            results.append(item)
            print(item["index"], item["state"], flush=True)
        require(db.execute("SELECT count(*) FROM probes").fetchone()[0] == len(queue))
    return dict(
        scope="discovery",
        admitted=0,
        nominated=len(queue),
        resumed=resumed,
        policy=policy,
        decisions=native.decisions(results),
        receipts=len(seen),
        outcomes=dict(Counter(r["state"] for r in results)),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "cache", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
