"""Search pinned H histories for independently necessary changes. No seat authority."""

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
    Hold,
    Reject,
    decode,
    digest,
    encode,
    h5_discovery,
    h5_validation,
    key,
    require,
)
from tools.lg3_h_profile import project_history
from tools.lg3_h_report import _pool
from tools.lg3_h_screen import diagnose


def nominate(rows, per_project):
    """Decide probes before outcomes. Deduplicate starts, edits and renamed shapes."""
    require(type(per_project) is int and per_project > 0)
    seen = set()
    groups = defaultdict(list)
    reasons = Counter()
    for row in rows:
        if "rejection" in row:
            reasons["excluded_at_reconstruction"] += 1
            continue
        if row["production_file_count"] not in (2, 3):
            reasons["outside_file_window"] += 1
            continue
        if (
            row["changed_test_case_count"] < 4
            or (row["analysis"]["function_count"] or 0) < 4
            or "iteration" not in row["analysis"]["signals"]
        ):
            reasons["insufficient_static_signals"] += 1
            continue
        family = row["origin"]
        identities = {(field, row[field]) for field in ("starter_root", "exact_edit", "shape")}
        if seen & identities:
            reasons["duplicate"] += 1
            continue
        seen.update(identities)
        if len(groups[family]) == per_project:
            reasons["over_project_cap"] += 1
            continue
        groups[family].append(row)
    require(sum(reasons.values()) + sum(map(len, groups.values())) == len(rows))
    return dict(groups), dict(reasons)


def classify(task, observations):
    """Find per-unit failure signatures and one shared native failure, if any."""
    size = len(task["source"]["production_paths"])
    full = (1 << size) - 1
    require(set(observations) == set(range(full + 1)), "incomplete mask set")
    ref = observations[full]
    state = diagnose(task, ref, observations[0])
    if state != "native_witness":
        return dict(state=state)
    failures = []
    for mask in range(full):
        status = diagnose(task, ref, observations[mask])
        if status == "already_passed":
            return dict(state="unnecessary_change")
        if status != "native_witness":
            return dict(state="partial_" + status)
        failures.append(set(observations[mask]["failed"]))
    if any(failed - failures[0] for failed in failures):
        return dict(state="partial_regression")
    shared = set.intersection(*failures)
    # A witness must fail exactly when its bit is absent across every mask.
    isolated = []
    for bit in range(size):
        isolated.append(
            sorted(
                case
                for case in failures[0]
                if all(
                    (case in failed) == (not mask & (1 << bit))
                    for mask, failed in enumerate(failures)
                )
            )
        )
    state = (
        "joint_and_isolated"
        if shared and all(isolated)
        else "isolated_only"
        if all(isolated)
        else "shared_only"
        if shared
        else "no_isolating_panel"
    )
    return dict(state=state, shared=sorted(shared), isolated=isolated)


def probe(row):
    result = dict(
        candidate_index=row["candidate_index"],
        task_id=row["task_id"],
        origin=row["origin"],
        runs={},
    )
    stage = "reconstruction"
    try:
        task = h5_discovery.hydrate(row)
        paths = task["source"]["production_paths"]
        full = (1 << len(paths)) - 1
        runs = result["runs"]
        for mask in (full, *range(full)):
            stage = "reference" if mask == full else "starter" if not mask else "partial"
            edits = {p: task["reference_files"][p] for i, p in enumerate(paths) if mask & (1 << i)}
            files = h5_validation.overlay(task, edits)
            run = h5_validation.execute(task, files, {})
            runs[mask] = {k: v for k, v in run.items() if k != "output"}
            if mask == full and run["state"] != "passed":
                result["state"] = "reference_failed"
                return result
            if mask == 0:
                state = diagnose(task, runs[full], run)
                if state != "native_witness":
                    result["state"] = state
                    return result
        result.update(classify(task, runs))
    except Hold as exc:
        reason = (
            "collection_or_execution"
            if str(exc) == "test collection or execution failed"
            else "unavailable"
        )
        result.update(state=stage + "_" + reason)
    except (Reject, OSError, ValueError, StopIteration) as exc:
        result.update(state=stage + "_rejected", detail=type(exc).__name__)
    finally:
        result["runs"] = {str(m): r for m, r in result["runs"].items()}
    return result


def _project(spec, rows, fetch):
    def missing(state):
        return [
            dict(
                candidate_index=r["candidate_index"],
                task_id=r["task_id"],
                origin=r["origin"],
                state=state,
                runs={},
            )
            for r in rows
        ]

    if not fetch and not sources.repo(spec["origin"]).exists():
        return missing("missing_mirror")
    try:
        with project_history(spec, fetch):
            return [probe(r) for r in rows]
    except (OSError, subprocess.SubprocessError):
        return missing("mirror_failure")


def run(pool, output, workers, per_project, fetch):
    started = time.monotonic_ns()
    rows, meta = _pool(pool)
    groups, excluded = nominate(rows, per_project)
    specs = {s["origin"]: s for s in sources.H_SOURCE_POOL}
    policy = key(
        "h6-probes",
        [
            meta["stream"],
            per_project,
            fetch,
            sandbox.image_id(),
            sources.H_SOURCE_POOL,
            [
                digest(Path(m).read_bytes())
                for m in (
                    __file__,
                    h5_discovery.__file__,
                    h5_validation.__file__,
                    diagnose.__code__.co_filename,
                    project_history.__code__.co_filename,
                )
            ],
        ],
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = output / "jobs.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY,policy TEXT)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS probes(origin TEXT PRIMARY KEY,body BLOB,checksum TEXT)"
        )
        db.execute("INSERT OR IGNORE INTO config VALUES(1,?)", (policy,))
        db.commit()
        require(
            db.execute("SELECT * FROM config").fetchall() == [(1, policy)], "probe policy changed"
        )
        complete = {}

        def accept(origin, body, checksum):
            require(origin in groups and digest(body) == checksum, "changed probe")
            observed = decode(body)
            require(
                [(r["origin"], r["candidate_index"], r["task_id"]) for r in observed]
                == [(origin, r["candidate_index"], r["task_id"]) for r in groups[origin]],
                "changed nomination",
            )
            complete[origin] = observed

        for saved in db.execute("SELECT * FROM probes"):
            accept(*saved)
        resumed = len(complete)
        with ProcessPoolExecutor(max_workers=workers) as executor:
            running = {
                executor.submit(_project, specs[o], group, fetch): o
                for o, group in groups.items()
                if o not in complete
            }
            for future in as_completed(running):
                origin = running[future]
                body = encode(future.result())
                record = (origin, body, digest(body))
                accept(*record)
                with db:
                    db.execute("INSERT INTO probes VALUES(?,?,?)", record)
                print(origin, [r["state"] for r in complete[origin]], flush=True)
    results = sorted(
        [r for group in complete.values() for r in group], key=lambda r: r["candidate_index"]
    )
    summary = [{k: v for k, v in r.items() if k != "runs"} for r in results]
    report = dict(
        scope="discovery",
        policy=policy,
        profile=meta["stream"],
        per_project=per_project,
        indexed=len(rows),
        excluded=excluded,
        projects=len(groups),
        nominated=len(results),
        decisions=key("h6-probe-decisions", summary),
        resumed=resumed,
        outcomes=dict(Counter(r["state"] for r in results)),
        receipts=sum(len(r["runs"]) for r in results),
        admitted=0,
        elapsed_ns=time.monotonic_ns() - started,
        sqlite_bytes=path.stat().st_size,
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--per-project", type=int, default=1)
    parser.add_argument("--fetch-missing", dest="fetch", action="store_true")
    result = run(**vars(parser.parse_args()))
    print(json.dumps(result, sort_keys=True))
