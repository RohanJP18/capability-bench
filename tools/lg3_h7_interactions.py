"""Find coupled historical leads in both original stores without reading solver results."""

import argparse
import json
import sqlite3
import subprocess
from collections import Counter
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    digest,
    encode,
    h5_validation,
    h7_interactions,
    h7_series,
    key,
    need,
    require,
)
from tools import lg3_h7_recovery as recovery
from tools.lg3_h7 import ROOT, _pool, census


def reconstruct(pool):
    data = census(pool)
    rows, _ = _pool(pool)
    ordered = sorted(rows, key=lambda r: r["candidate_index"])
    require(key("h7-input", ordered) == data["source_digest"], "changed pool")
    return dict(stream=data["source_digest"], **h7_interactions.screen(ordered, data["links"]))


def retain(group, stages, records, execute):
    """Apply each earlier immutable suite to every later source snapshot."""
    require(
        len(group) == len(records) == len(stages)
        and all(
            step["commit"] == prior["commit"] for step, prior in zip(stages, records, strict=True)
        ),
        "wrong historical checks",
    )
    comparisons = []
    for current, stage in enumerate(stages):
        for i in range(current):
            files = stage["reference_files"]
            suite = stages[i]["native_files"]
            require(files.keys().isdisjoint(suite), "retention collision")
            run = execute(files | suite, group[i]["test_paths"])
            comparisons.append(
                dict(commit=stage["commit"], tested=stages[i]["commit"], reference=run)
            )
            decision = recovery.classify(records[i]["reference"], run)
            if decision != "unchanged":
                state = "regression" if decision == "witness" else decision
                return dict(state=state, stages=comparisons)
    return dict(state="retained", stages=comparisons)


def probe(job, *, support=None):
    group = job["group"]
    tests = sorted(set.union(*(set(r["test_paths"]) for r in group)))
    stages = []
    try:
        if job.get("contiguous"):
            chain = h7_interactions.contiguous(group, tests)
        else:
            chain = h7_series._project(group[0]["origin"], group, tests)
        h7_interactions.verify_endpoints(group, chain)
        before = chain["starter_files"]
        for row, stage in zip(group, chain["stages"], strict=True):
            after = stage["reference_files"]
            suite = stage["native_files"]
            require(suite.keys().isdisjoint(support or {}), "guest module collision")
            suite = suite | (support or {})
            argv = [opt for plugin in job.get("plugins", []) for opt in ("-p", plugin)]
            argv.extend(
                p for p in row["test_paths"] if support is None or not p.endswith("/conftest.py")
            )

            require(before.keys().isdisjoint(suite), "source-test collision")
            current = dict(commit=row["fix"])
            if "span" in stage:
                current["span"] = stage["span"]
            stages.append(current)
            reference = recovery.execute(after | suite, argv)
            current["reference"] = reference
            if reference["exit_code"] or not reference["passed"] or reference["failed"]:
                return dict(state="reference_failed", stages=stages)
            current["starter"] = recovery.execute(before | suite, argv)
            state = recovery.classify(reference, current["starter"])
            if state != "witness":
                return dict(state=state, stages=stages)
            before = after
        if job.get("retention"):
            outcome = retain(group, chain["stages"], stages, recovery.execute)
            return dict(state=outcome["state"], stages=stages + outcome["stages"])
    except (
        Hold,
        ValueError,
        KeyError,
        OSError,
        sandbox.InfrastructureError,
        subprocess.TimeoutExpired,
    ) as exc:
        return dict(
            state="unavailable" if stages else "boundary_changed",
            error=str(exc)[:200],
            stages=stages,
        )
    return dict(state="native_sequence", stages=stages)


def evaluate(root, queue, image, execute):
    edition = key("h7-interaction-probe", [queue, image, digest(h5_validation._WORKER.encode())])
    path = root / "interaction.sqlite"
    need(execute or path.is_file(), "absent replay")
    seen = {}
    uri = path.resolve().as_uri() + ("?mode=ro" if execute is None else "?mode=rwc")
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if execute is not None:
            db.execute(
                "create table if not exists records(id integer primary key,"
                "edition text, body blob,checksum text)"
            )
        for i, prior, body, checksum in db.execute("select * from records order by id"):
            require(
                0 <= i < len(queue) and prior == edition and digest(body) == checksum,
                "changed probe",
            )
            result = decode(body)
            require(result["positions"] == queue[i]["positions"], "changed witness")
            seen[i] = result
        for i, job in enumerate(queue):
            if i in seen:
                continue
            need(execute is not None, "unseen probe")
            seen[i] = dict(positions=job["positions"], **execute(job))
            body = encode(seen[i])
            with db:
                db.execute("insert into records values(?,?,?,?)", (i, edition, body, digest(body)))
    states = Counter(r["state"] for r in seen.values())
    physical = sum(
        k in step for r in seen.values() for step in r["stages"] for k in ("starter", "reference")
    )
    return dict(edition=edition, states=dict(states), physical=physical, admitted=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pool", type=Path, default=ROOT / "h-v5")
    parser.add_argument("--output", type=Path, default=ROOT / "h-v7" / "interactions")
    parser.add_argument("--probe", choices=("run", "replay"))
    parser.add_argument("--contiguous", action="store_true")
    parser.add_argument(
        "--all-windows",
        action="store_true",
        help="separate diagnostic census including overlaps and cumulative rechecks",
    )
    args = parser.parse_args()
    require(not args.all_windows or args.contiguous, "all windows need contiguous endpoints")
    require(not args.contiguous or args.probe, "specify a probe mode")
    result = reconstruct(args.pool / "pool1")
    require(result == reconstruct(args.pool / "pool2"), "interaction replay mismatch")
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = args.output / "private.json"
    raw = encode(result)
    if path.exists():
        require(path.read_bytes() == raw, "interaction evidence changed")
    else:
        with path.open("xb") as f:
            f.write(raw)
    measurements = None
    if args.probe:
        rows, _ = _pool(args.pool / "pool1")
        rows.sort(key=lambda r: r["candidate_index"])
        require(key("h7-input", rows) == result["stream"], "modified stream")
        queue = [
            dict(positions=item["positions"], group=[rows[i - 1] for i in item["positions"]])
            for item in result["selected"]
        ]
        destination = args.output
        if args.contiguous:
            destination = destination / "contiguous"
            if args.probe == "run":
                destination.mkdir(mode=0o700, exist_ok=True)
            queue = [job | dict(contiguous=True) for job in queue]
        if args.all_windows:
            destination = destination / "all-windows"
            if args.probe == "run":
                destination.mkdir(mode=0o700, exist_ok=True)
            alternates = [
                r["positions"]
                for r in result["dispositions"]
                if r["reason"] in ("shared_change", "same_starter", "same_edit_sequence")
            ]
            queue.extend(
                dict(positions=ids, group=[rows[i - 1] for i in ids], contiguous=True)
                for ids in alternates
            )
            queue = [job | dict(retention=True) for job in queue]
        measurements = evaluate(
            destination, queue, sandbox.image_id(), probe if args.probe == "run" else None
        )
    print(
        json.dumps(
            dict(
                digest=key("h7-interaction-search", result),
                proposed=result["proposed"],
                excluded=result["excluded"],
                selected=len(result["selected"]),
                projects=result["projects"],
                truncated=len(result["truncated_endpoints"]),
                admitted=0,
                measurements=measurements,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
