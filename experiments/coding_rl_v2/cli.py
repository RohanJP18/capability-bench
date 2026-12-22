"""Offline control plane. No subcommand launches an agent or a paid provider."""

import argparse
import json
import tracemalloc
from pathlib import Path

from . import engine as e
from . import pipeline as p
from . import protocol, quality, release
from .package import tree_hash

BASE = Path(__file__).resolve().parents[2]


def allocations(root):
    """Trace Python allocations separately so instrumentation cannot bias scaling rates."""
    build = p.read(root / "build.json")
    tracemalloc.start()
    try:
        for job in e.proposals(48, build["cohort"]):
            e.evaluate(job)
        _, worker = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    tracemalloc.start()
    try:
        p.selection(root)
        _, archive = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    report = dict(
        worker_48_peak_python_bytes=worker,
        selection_peak_python_bytes=archive,
        entries=build["evaluated"],
        python_allocator_only=True,
    )
    p.write(root / "memory.json", report)
    return report


def receipts(root, folders, name):
    """Inspect three separately authorized Modal jobs from the pinned Harbor environment."""
    from importlib.metadata import version

    from harbor.models.task.task import Task

    if version("harbor") != "0.28.0":
        raise ValueError("requires pinned Harbor")
    task = root / "release/tasks" / name
    rows = p.read(root / "frozen.json")
    quality.validate(root, rows)
    checksum = Task(task).checksum
    results = [r for folder in folders for r in protocol.read_job(folder)]
    evidence = dict(task=name, task_tree=tree_hash(task), checksum=checksum, rows=results)
    # Preserve every supplied group, including out-of-band and invalid complete groups.
    dest = root / "intake" / name
    dest.mkdir(exist_ok=True, parents=True)
    key = protocol.digest(evidence)
    with (dest / f"{key}.json").open("x", encoding="utf8") as f:
        json.dump(evidence, f, indent=2)
    return protocol.admit(results, checksum)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="action", required=True)
    for action in (
        "generate",
        "freeze",
        "bench",
        "review",
        "validate",
        "memory",
        "challenge",
        "sample",
        "receipts",
        "bundle",
    ):
        sub = command.add_parser(action)
        sub.add_argument("--root", type=Path, required=True)
        if action == "generate":
            sub.add_argument("--count", type=int, default=10000)
            sub.add_argument("--workers", type=int, default=8)
            sub.add_argument("--cohort", type=int, default=p.COHORT)
        if action == "sample":
            sub.add_argument("--count", type=int, required=True)
        if action in ("sample", "bundle"):
            sub.add_argument("--out", type=Path, required=True)
        if action == "bundle":
            sub.add_argument("--runs", type=Path, nargs=2, required=True)
        if action == "receipts":
            sub.add_argument("--jobs", type=Path, nargs=3, required=True)
            sub.add_argument("--task", choices=release.TASKS, required=True)
    a = parser.parse_args(argv)
    root = a.root
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    match a.action:
        case "generate":
            result = p.generate(root, a.count, a.count, a.cohort, a.workers)
        case "freeze":
            result = {r["name"]: r["tree"] for r in p.freeze(root)}
        case "bench":
            result = p.bench(root)
        case "review":
            result = quality.review(root)
        case "validate":
            rows = p.read(root / "frozen.json")
            quality.validate(root, rows)
            result = {r["name"]: r["tree"] for r in rows}
        case "memory":
            result = allocations(root)
        case "challenge":
            from .independent import challenge

            result = challenge()
            if result["versions"] != [r["result"]["version"] for r in p.selection(root)]:
                raise ValueError("only the default release pair is covered")
            p.write(root / "challenge.json", result)
        case "sample":
            result = release.sample(root, a.out, a.count)
        case "bundle":
            result = release.assemble(root, a.runs, BASE, a.out)
        case "receipts":
            result = receipts(root, a.jobs, a.task)
        case _:
            raise ValueError("unknown command")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
