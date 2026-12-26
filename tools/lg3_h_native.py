"""Continue discovery on real project environments without changing H6 submissions."""

import argparse
import json
import sqlite3
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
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
    key,
    require,
    source_tasks,
)
from tools import lg3_h_interactions as interactions
from tools import lg3_h_runtime as runtime
from tools.lg3_h_report import _pool
from tools.lg3_h_screen import diagnose


def select(rows):
    groups, _ = interactions.nominate(rows, len(rows))
    jobs = [row for origin in runtime.PLUGINS for row in groups[origin]]
    return sorted(jobs, key=lambda r: r["candidate_index"])


def execute(task, files, environment):
    args = runtime.arguments(task)
    full = {**files, **task["test_support_files"]}
    require(len(full) == len(files) + len(task["test_support_files"]), "test collision")
    started = time.monotonic_ns()
    raw = sandbox.run(full, h5_validation._WORKER, args=args, timeout=180)
    require("H5OUTPUT" in raw, "missing observation")
    result = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
    elapsed = time.monotonic_ns() - started
    tree = h5_validation._tree_root(files, task["starter_modes"])
    result.update(
        tree=tree,
        elapsed_ns=elapsed,
        run_id=key(
            "native-probe",
            [task["task_id"], tree, environment, started, elapsed, digest(raw.encode())],
        ),
    )
    result["state"] = "passed" if result["exit_code"] == 0 else "failed"
    return result


def loss(run):
    if run["exit_code"] not in (0, 1):
        return "collection_or_execution"
    if "async def function and no async plugin" in run["output"]:
        return "missing_async_plugin"
    if not run["collected"] or (not run["passed"] and not run["failed"]):
        return "empty_suite"
    return None


def screen(row, cache):
    result = {k: row[k] for k in ("task_id", "origin", "candidate_index")}
    observations = {}

    def finish(state):
        return dict(result, state=state, runs={str(k): v for k, v in observations.items()})

    phase = "hydrate"
    try:
        original = h5_discovery.hydrate(row)
        phase = "support"
        task, identity = runtime.prepare_task(row, original, cache)
        result["environment"] = identity
        paths = task["source"]["production_paths"]
        require(2 <= len(paths) <= 3)
        full = (1 << len(paths)) - 1
        for mask in (full, *range(full)):
            phase = "reference" if mask == full else "starter" if not mask else "partial"
            edits = {
                p: task["reference_files"][p] for bit, p in enumerate(paths) if mask & (1 << bit)
            }
            files = h5_validation.overlay(task, edits)
            if mask == full:
                require(files == task["reference_files"], "inexact reconstruction")
            obs = execute(task, files, identity)
            observations[mask] = obs
            reason = loss(obs)
            if reason:
                return finish(phase + "_" + reason)
            if mask == full and obs["state"] != "passed":
                return finish("reference_failed")
            if mask == 0:
                state = diagnose(task, observations[full], obs)
                if state != "native_witness":
                    return finish(state)
        result.update(interactions.classify(task, observations))
        return finish(result["state"])
    except (Hold, Reject, sandbox.InfrastructureError, ValueError, StopIteration, OSError) as error:
        result.update(error_class=type(error).__name__, error=str(error)[-1000:])
        return finish(phase + "_unavailable")


def check(row, body, checksum, seen):
    require(digest(body) == checksum, "damaged native record")
    item = decode(body)
    require(
        all(item[k] == row[k] for k in ("task_id", "candidate_index", "origin")), "changed task"
    )
    for run in item["runs"].values():
        require(run["run_id"] not in seen, "duplicate execution")
        seen.add(run["run_id"])
    return item


def decisions(records):
    return key(
        "native-observations",
        [
            [
                r["task_id"],
                r.get("environment"),
                r["state"],
                {
                    m: {k: v for k, v in run.items() if k not in ("run_id", "elapsed_ns", "output")}
                    for m, run in r["runs"].items()
                },
            ]
            for r in records
        ],
    )


def run(pool, cache, output, workers, fetch):
    start = time.monotonic_ns()
    rows, manifest = _pool(pool)
    jobs = select(rows)
    runtime.prepare(cache, fetch)
    policy = key(
        "native-projects",
        [
            manifest["stream"],
            sandbox.image_id(),
            [r["task_id"] for r in jobs],
            [
                digest(Path(p).read_bytes())
                for p in (
                    __file__,
                    runtime.__file__,
                    runtime.LOCK,
                    interactions.__file__,
                    h5_validation.__file__,
                    h5_discovery.__file__,
                    diagnose.__code__.co_filename,
                    source_tasks.__file__,
                    sandbox.__file__,
                )
            ],
        ],
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = output / "jobs.sqlite"
    planned = {r["task_id"]: r for r in jobs}
    require(len(planned) == len(jobs) and bool(planned), "empty or duplicated queue")
    seen = set()
    done = {}
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS probes(id TEXT PRIMARY KEY,body BLOB,checksum TEXT)")
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(db.execute("SELECT * FROM config").fetchall() == [(1, policy)], "changed policy")
        for tid, body, checksum in db.execute("SELECT * FROM probes"):
            require(tid in planned, "unknown native task")
            done[tid] = check(planned[tid], body, checksum, seen)
        resumed = len(done)
        with ProcessPoolExecutor(max_workers=workers) as executor:
            todo = {
                executor.submit(screen, r, cache): tid
                for tid, r in planned.items()
                if tid not in done
            }
            for future in as_completed(todo):
                tid = todo[future]
                raw = encode(future.result())
                checksum = digest(raw)
                item = check(planned[tid], raw, checksum, seen)
                with db:
                    db.execute("INSERT INTO probes VALUES(?,?,?)", (tid, raw, checksum))
                done[tid] = item
                print(item["candidate_index"], item["origin"], item["state"], flush=True)
    ordered = [done[tid] for tid in planned]

    def successful_reference(r):
        mask = (1 << planned[r["task_id"]]["production_file_count"]) - 1
        reference = r["runs"].get(str(mask))
        return bool(reference and not loss(reference) and reference["state"] == "passed")

    return dict(
        scope="discovery",
        admitted=0,
        policy=policy,
        profile=manifest["stream"],
        resumed=resumed,
        nominated=len(jobs),
        decisions=decisions(ordered),
        projects=dict(Counter(r["origin"] for r in ordered)),
        outcomes=dict(Counter(r["state"] for r in ordered)),
        passed_references=sum(map(successful_reference, ordered)),
        native_witnesses=sum(
            any(
                int(m) and int(m) < (1 << planned[r["task_id"]]["production_file_count"]) - 1
                for m in r["runs"]
            )
            for r in ordered
        ),
        receipts=len(seen),
        sqlite_bytes=path.stat().st_size,
        elapsed_ns=time.monotonic_ns() - start,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("pool", "cache", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
