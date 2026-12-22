"""Reproducible offline runs, exports and paired CPU measurements."""

import json
import math
import os
import platform
import statistics
import time
from collections import Counter

from . import engine as e
from .package import digest, export, raw, save

COHORT = 271828


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    tmp = path.with_suffix(".pending")
    with tmp.open("w", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False, sort_keys=True)
        stream.write("\n")
    tmp.replace(path)


def latency(times):
    return dict(
        median_ms=statistics.median(times) * 1e3,
        p95_ms=sorted(times)[math.ceil(len(times) * 0.95) - 1] * 1e3,
    )


def key(rows):
    return digest([(r["job"]["id"], digest(r["result"]), r["decision"]) for r in rows])


def generate(root, n, limit, cohort, workers):
    if not __debug__ or not 2 <= limit <= n:
        raise ValueError("enable assertions and request 2..n audits")
    path = root / "jobs.sqlite"
    t0 = time.perf_counter()
    with e.ledger(path, n, cohort) as db:
        t1 = time.perf_counter()
        new = 0
        for j, a, s in e.parallel(e.queue(db, limit), workers):
            e.record(db, j, a, s)
            new += 1
            if new % 1000 == 0:
                print(new, "new local audits", flush=True)
        t2 = time.perf_counter()
        rows, chosen = e.select(e.outcomes(db, limit))
    if len(rows) != limit:
        raise ValueError("incomplete cohort")
    tmp = root / "archive.pending"
    with tmp.open("w", encoding="utf8", newline="\n") as stream:
        for r in rows:
            stream.write(raw(r) + "\n")
    tmp.replace(root / "archive.jsonl")
    info = dict(
        n=n,
        cohort=cohort,
        workers=workers,
        new=new,
        evaluated=len(rows),
        manifest=key(rows),
        selected=[r["job"]["id"] for r in chosen],
        fingerprint=e.fingerprint(),
        unique={
            k: len({r["result"][k] for r in rows})
            for k in ("program", "public", "composition", "semantic", "version")
        },
        decisions=Counter(r["decision"] for r in rows),
        splits=Counter(r["job"]["split"] for r in rows),
        requests_compared=sum(r["result"]["audit"]["compared"] for r in rows),
        audits_not_ok=sum(not r["result"]["audit"]["ok"] for r in rows),
        latency=latency([r["seconds"] for r in rows]),
        setup_s=t1 - t0,
        evaluation_s=t2 - t1,
        new_per_s=new / (t2 - t1),
        bytes_sqlite=path.stat().st_size,
        wall_s=time.perf_counter() - t0,
    )
    write(root / "build.json", info)
    return info


def selection(root):
    info = read(root / "build.json")
    with e.ledger(root / "jobs.sqlite", info["n"], info["cohort"]) as db:
        rows, chosen = e.select(e.outcomes(db, info["evaluated"]))
    if key(rows) != info["manifest"]:
        raise ValueError("selection drift")
    return chosen


def materialize(row):
    job = row["job"]
    task = e.module(job).make(*e.args(job))
    if digest(task) != row["result"]["version"] or row["decision"] != "selected":
        raise ValueError("version drift")
    return task


def freeze(root):
    frozen = []
    pair = selection(root)
    if any(r["job"]["level"] != 3 or r["job"]["variant"] != 0 for r in pair):
        raise ValueError("release requires level 3, variant 0 mutation fixtures")
    for i, r in enumerate(pair, 1):
        task = materialize(r)
        family = r["job"]["family"]
        name = f"task-{i}"
        version = export(root / "release/tasks" / name, family, task)
        alternate = export(root / "controls" / name, family, task, alternate=True)
        frozen.append(dict(**r, name=name, tree=version, alternate=alternate, title=task["title"]))
    save(root / "frozen.json", json.dumps(frozen, indent=2))
    return frozen


def bench(root, n=144, repeats=3):
    """Paired audit workload including Python process startup and IPC, excluding SQLite."""
    info = read(root / "build.json")
    if n > info["evaluated"] or repeats < 1 or n < 1:
        raise ValueError("invalid benchmark size")
    with e.ledger(root / "jobs.sqlite", info["n"], info["cohort"]) as db:
        expected = {r["job"]["id"]: digest(r["result"]) for r in e.outcomes(db, n)}
    runs = []
    order = [1, 2, 4, 8]
    for r in range(repeats):
        for w in order:
            start = time.perf_counter()
            seen = {}
            times = []
            for job, out, dt in e.parallel(e.proposals(n, info["cohort"]), w):
                seen[job["id"]] = digest(out)
                times.append(dt)
            elapsed = time.perf_counter() - start
            if seen != expected or len(times) != len(expected):
                raise ValueError("manifest mismatch")
            runs.append(
                dict(repeat=r, workers=w, wall_s=elapsed, per_s=n / elapsed, **latency(times))
            )
        order = order[1:] + order[:1]
    rate = {
        str(w): statistics.median(row["per_s"] for row in runs if row["workers"] == w)
        for w in order
    }
    out = dict(
        n=n,
        repeats=repeats,
        workers_logical=os.cpu_count(),
        python=platform.python_version(),
        platform=platform.system(),
        arch=platform.machine(),
        manifest=digest(expected),
        runs=runs,
        median_per_s=rate,
        speedup={w: v / rate["1"] for w, v in rate.items()},
    )
    write(root / "bench.json", out)
    return out
