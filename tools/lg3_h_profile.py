"""Profile the frozen 51-project H discovery stream against real Git changes."""

import argparse
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing, contextmanager
from pathlib import Path

from experiments.full_application_rl.v13.local_generation import generators, sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    key,
    require,
    source_tasks,
)
from experiments.full_application_rl.v13.local_generation_v3 import h5_discovery as discovery
from tools import lg3_h_scale_probe as v4


@contextmanager
def project_history(spec, fetch):
    # Workers have independent processes. Restrict the lifetime of any new bare
    # mirror to one project and never check out or execute project code.
    if not fetch or sources.repo(spec["origin"]).exists():
        yield
        return
    root = sources.ROOT
    with tempfile.TemporaryDirectory(prefix="h5-mirror-") as tmp:
        try:
            sources.ROOT = Path(tmp)
            destination = sources.repo(spec["origin"])
            destination.parent.mkdir()
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--mirror",
                    "--quiet",
                    "--",
                    f"https://github.com/{spec['origin']}.git",
                    str(destination),
                ],
                check=True,
                timeout=900,
            )
            yield
        finally:
            sources.ROOT = root


def _worker(spec, rows, fetch):
    with project_history(spec, fetch):
        return discovery.profile(spec, rows, v4._production_edit_fingerprints)


def _policy():
    return key(
        "h5-profile-policy",
        [
            discovery.INDEX_SHA256,
            sources.H_SOURCE_POOL,
            list(sys.version_info[:3]),
            [
                digest(Path(mod.__file__).read_bytes())
                for mod in (discovery, generators, sources, v4, source_tasks)
            ],
        ],
    )


def _checkpoint(db, policy, grouped):
    db.execute(
        "CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY CHECK(id=1),"
        " version TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS profiles (origin TEXT PRIMARY KEY,"
        " body BLOB NOT NULL, checksum TEXT NOT NULL)"
    )
    db.execute("INSERT OR IGNORE INTO policy VALUES (1,?)", (policy,))
    require(
        db.execute("SELECT version FROM policy WHERE id=1").fetchone() == (policy,),
        "resume policy changed",
    )
    by_origin = {}
    for origin, body, checksum in db.execute("SELECT * FROM profiles"):
        require(origin in grouped and digest(body) == checksum, "damaged profile checkpoint")
        rows = decode(body)
        require(len(rows) == len(grouped[origin]), "missing profile")
        for row, expected in zip(rows, grouped[origin], strict=True):
            require(
                {k: v for k, v in row.items() if k in expected}
                == {k: v for k, v in expected.items() if k not in ("prompt", "seconds")},
                "profile cohort changed",
            )
        by_origin[origin] = rows
    db.commit()
    return by_origin


def triage(rows, exposed):
    """A review queue for unseen projects, separate from the frozen pilot."""
    tasks = [r for r in rows if "rejection" not in r]
    # A shared starter may connect two otherwise distinct edit shapes. Close
    # these groups transitively before filtering, independent of input order.
    adjacent = defaultdict(set)
    pending = []
    for row in tasks:
        a, b = ("root", row["starter_root"]), ("shape", row["shape"])
        adjacent[a].add(b)
        adjacent[b].add(a)
        if row["origin"] in exposed:
            pending.append(a)
    protected = set()
    while pending:
        item = pending.pop()
        if item not in protected:
            protected.add(item)
            pending.extend(adjacent[item])
    roots = {value for kind, value in protected if kind == "root"}
    shapes = {value for kind, value in protected if kind == "shape"}
    queues = defaultdict(list)
    deferred = Counter()
    for row in tasks:
        analysis = row["analysis"]
        if row["origin"] in exposed:
            deferred["exposed_project"] += 1
        elif row["starter_root"] in roots:
            deferred["duplicate_starter"] += 1
        elif row["shape"] in shapes:
            deferred["duplicate_shape"] += 1
        elif (
            not analysis.get("possible_calls")
            or row["changed_test_case_count"] < 4
            or not {"iteration", "boundary", "state_write"} <= set(analysis["signals"])
        ):
            deferred["insufficient_signals"] += 1
        else:
            roots.add(row["starter_root"])
            shapes.add(row["shape"])
            queues[row["origin"]].append(
                {k: row[k] for k in ("origin", "candidate_index", "task_id")}
            )
    # Within a project retain the immutable nomination order. Allocate one review
    # per project in each round, with the inherited index as the tie breaker.
    ordered = sorted(
        (
            (i, row["candidate_index"], row)
            for group in queues.values()
            for i, row in enumerate(group)
        )
    )
    return dict(
        review=[r for _, _, r in ordered], deferred=dict(deferred), projects=len(queues), verified=0
    )


def generate(index, directory, workers=1, fetch=False):
    started = time.monotonic_ns()
    grouped = discovery.load_index(index)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "discovery.sqlite"
    policy = _policy()
    with closing(sqlite3.connect(path)) as db:
        by_origin = _checkpoint(db, policy, grouped)
        resumed = len(by_origin)
        missing = [s for s in sources.H_SOURCE_POOL if s["origin"] not in by_origin]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            pending = {
                pool.submit(_worker, s, grouped[s["origin"]], fetch): s["origin"] for s in missing
            }
            failures = []
            for future in as_completed(pending):
                origin = pending[future]
                if future.exception():
                    print(origin, repr(future.exception()), file=sys.stderr, flush=True)
                    failures.append(origin)
                    continue
                result = future.result()
                body = encode(result)
                with db:
                    db.execute("INSERT INTO profiles VALUES(?,?,?)", (origin, body, digest(body)))
                by_origin[origin] = result
                print(origin, len(result), flush=True)
            require(not failures, f"missing profiles for {sorted(failures)}")
    rows = sorted(
        (r for group in by_origin.values() for r in group), key=lambda r: r["candidate_index"]
    )
    require(
        [r["candidate_index"] for r in rows] == list(range(1, 1 + sum(map(len, grouped.values()))))
    )
    from experiments.full_application_rl.v13.local_generation_v3.h5_validation import catalog

    queue = triage(rows, {r["origin"] for r in catalog()})
    (directory / "review.json").write_bytes(encode(queue))
    report = dict(
        review_queue=dict(
            proposals=len(queue["review"]),
            projects=queue["projects"],
            identity=key("h5-triage", queue),
            deferred=queue["deferred"],
        ),
        policy=policy,
        stream=discovery.identity(rows),
        stage="static discovery only",
        registration_exclusions=sources.H_FAILED_SOURCE_REGISTRATIONS,
        prefixes={str(n): discovery.summary(rows[:n]) for n in (100, 500, 1000, 10000, len(rows))},
        sqlite_bytes=path.stat().st_size,
        workers=workers,
        resumed_projects=resumed,
        elapsed_ns=time.monotonic_ns() - started,
    )
    (directory / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--fetch-missing", action="store_true")
    args = parser.parse_args()
    print(generate(args.index, args.directory, args.workers, args.fetch_missing)["stream"])


if __name__ == "__main__":
    main()
