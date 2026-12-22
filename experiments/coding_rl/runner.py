"""Durable offline quality gate and CPU scaling experiments."""

import argparse
import json
import os
import platform
import sqlite3
import time
import tracemalloc
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path
from statistics import median

from .contracts import VERSION, digest, encode, fingerprint, jobs, write
from .validation import inspect_job, mutations


def measure(job, sweep=False):
    start = time.perf_counter()
    result = inspect_job(job, sweep)
    result["latency_ms"] = (time.perf_counter() - start) * 1000
    return result


def bounded(items, fn, workers):
    if not 1 <= workers <= 16:
        raise ValueError("invalid concurrency")
    if workers == 1:
        for job in items:
            yield fn(job)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        active = deque()
        for job in items:
            active.append(pool.submit(fn, job))
            if len(active) >= workers * 2:
                yield active.popleft().result()
        while active:
            yield active.popleft().result()


def manifest(rows):
    return digest([{k: v for k, v in r.items() if k != "latency_ms"} for r in rows])


def report(rows):
    latency = sorted(r["latency_ms"] for r in rows)
    return dict(
        accepted=sum(r["ok"] for r in rows),
        attempted=len(rows),
        p50_ms=median(latency),
        p95_ms=latency[(len(rows) * 95 - 1) // 100],
        manifest=manifest(rows),
        compared=sum(r.get("audit", {}).get("compared", 0) for r in rows),
        alternatives=sum(r.get("audit", {}).get("alternative", 0) for r in rows),
        alternatives_by_family={
            f: sum(
                r.get("audit", {}).get("alternative", 0) for r in rows if r["job"]["family"] == f
            )
            for f in ("rack", "billing")
        },
        cases=sum(r.get("cases", 0) for r in rows),
        swept=sum("passing" in r for r in rows),
    )


def validate(out, n, workers):
    if n < 1:
        raise ValueError("positive count required")
    out.mkdir(parents=True, exist_ok=True)
    protocol = encode([VERSION, fingerprint(), "development", n])
    start = time.perf_counter()
    mutants = mutations()
    with closing(sqlite3.connect(out / "tasks.sqlite3", timeout=2)) as db:
        db.execute("pragma journal_mode=WAL")
        db.execute("pragma synchronous=FULL")
        db.execute(
            "create table if not exists spec(id integer primary key check (id=1), protocol text)"
        )
        db.execute(
            "create table if not exists tasks(idx integer primary key, status integer,"
            " evidence text, checksum text)"
        )
        db.execute("insert or ignore into spec values(1,?)", (protocol,))
        if db.execute("select protocol from spec").fetchone() != (protocol,):
            raise ValueError("protocol drift, use a new directory")
        db.commit()
        saved = {}
        for idx, status, raw, signature in db.execute(
            "select idx,status,evidence,checksum from tasks order by idx"
        ):
            if digest([idx, status, raw]) != signature or not 0 <= idx < n:
                raise ValueError("damaged evidence")
            saved[idx] = json.loads(raw)
        seen = {r["public"] for r in saved.values() if r["ok"]}
        families = {r["lineage"] for r in saved.values() if r["ok"]}
        pending = (job for i, job in enumerate(jobs("development", n)) if i not in saved)
        for r in bounded(pending, sweep, workers):
            i = r["job"]
            idx = i["index"] * 6 + (i["level"] - 1) * 2 + (i["family"] == "billing")
            if r["ok"]:
                if r["public"] in seen or r["lineage"] in families:
                    r.update(ok=False, failure="duplicate")
                else:
                    seen.add(r["public"])
                    families.add(r["lineage"])
            raw = encode(r)
            status = int(r["ok"])
            db.execute(
                "insert into tasks values (?,?,?,?)", (idx, status, raw, digest([idx, status, raw]))
            )
            if idx % 32 == 31:
                db.commit()
        db.commit()
        if db.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("ledger damaged")
        rows = [json.loads(r[0]) for r in db.execute("select evidence from tasks order by idx")]
    if protocol != encode([VERSION, fingerprint(), "development", n]):
        raise RuntimeError("source changed during execution")
    if len(rows) != n:
        raise RuntimeError("incomplete")
    result = report(rows)
    result.update(
        mutants=mutants,
        replayed=len(saved),
        seconds=time.perf_counter() - start,
        workers=workers,
        source=fingerprint(),
        protocol=protocol,
        accepted_by_cell=dict(
            Counter(r["job"]["family"] + str(r["job"]["level"]) for r in rows if r["ok"])
        ),
    )
    write(out / "validation.json", result)
    with (out / "audit.jsonl").open("w", encoding="utf8") as f:
        for row in rows:
            f.write(encode(row) + "\n")
    return result


def sweep(job):
    return measure(job, True)


def benchmark(out, n, counts=(1, 2, 4, 8), repeats=3):
    out.mkdir(parents=True, exist_ok=True)
    spec = {
        "python": platform.python_version(),
        "os": platform.system(),
        "logical_cpus": os.cpu_count(),
        "source": fingerprint(),
        "n": n,
        "iterations": [],
    }
    reference = None
    for rep in range(repeats):
        for workers in counts if rep % 2 == 0 else reversed(counts):
            start = time.perf_counter()
            rows = list(bounded(jobs("profile", n), sweep, workers))
            elapsed = time.perf_counter() - start
            data = report(rows)
            if data["accepted"] != n or reference not in (None, data["manifest"]):
                write(out / "quarantine.json", [r for r in rows if not r["ok"]][:10])
                raise RuntimeError("gate failure or cross-worker drift")
            reference = data["manifest"]
            data.update(seconds=elapsed, workers=workers, rate=n / elapsed, repeat=rep)
            spec["iterations"].append(data)
            write(out / "benchmark.json", spec)
    tracemalloc.start()
    for _ in bounded(jobs("profile", min(50, n)), sweep, 1):
        pass
    spec["single_process_traced_peak_bytes"] = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    spec["median_per_s"] = {
        str(w): median(d["rate"] for d in spec["iterations"] if d["workers"] == w) for w in counts
    }
    write(out / "benchmark.json", spec)
    return spec["median_per_s"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["validate", "benchmark"])
    p.add_argument("--out", type=Path, default=Path("results/coding-rl-r1"))
    p.add_argument("--count", type=int)
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    if args.mode == "validate":
        r = validate(args.out, args.count or 1000, args.workers)
        print(encode(r))
        if r["accepted"] != r["attempted"]:
            raise SystemExit(1)
    else:
        print(benchmark(args.out, args.count or 240))


if __name__ == "__main__":
    main()
