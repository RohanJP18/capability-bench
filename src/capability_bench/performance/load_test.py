"""Single host, scripted empty responses only."""

import asyncio
import cProfile
import hashlib
import json
import os
import platform
import pstats
import shutil
import sqlite3
import sys
import time
import tracemalloc
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

from ..evaluation.adapters import Mock, Model
from ..evaluation.scheduler import Limits, evaluate
from ..generation import build
from ..probes import Plan, Tracking
from ..randomness import digest


class Delayed(Mock):
    async def generate(self, prompt, model):
        await asyncio.sleep(0.002)
        return await super().generate(prompt, model)


def measure(fn, *args):
    tracemalloc.start()
    start = time.perf_counter()
    cpu = time.process_time()
    try:
        result = fn(*args)
        return result, dict(
            wall=time.perf_counter() - start,
            cpu=time.process_time() - cpu,
            peak_python=tracemalloc.get_traced_memory()[1],
        )
    finally:
        tracemalloc.stop()


def save(out, label, data):
    with (out / (label + ".json")).open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    print(label, flush=True)


def catalog(out, n):
    path = out / f"tasks-{n}.sqlite3"
    plan = Plan(
        master=20261213, replicates=n, cells=(Tracking(id="S1", entities=2, steps=5, fraction=0.2),)
    )
    profiler = cProfile.Profile()
    if n == 100:
        profiler.enable()
    manifest, stats = measure(build, plan, path)
    if n == 100:
        profiler.disable()
        with (out / "profile.txt").open("x") as f:
            pstats.Stats(profiler, stream=f).strip_dirs().sort_stats("cumtime").print_stats(25)
    with closing(sqlite3.connect(path)) as db:
        counts = dict(db.execute("SELECT reason,count(*) FROM attempts GROUP BY reason"))
        accepted = db.execute("SELECT count(*) FROM validation WHERE status='accepted'").fetchone()[
            0
        ]
        oracle = db.execute("SELECT sum(elapsed) FROM oracle_cache").fetchone()[0]
    stats.update(
        manifest=manifest,
        counts=counts,
        accepted=accepted,
        oracle_s=oracle,
        db_bytes=path.stat().st_size,
        unique_per_s=counts.get("unique", 0) / stats["wall"],
    )
    save(out, f"generation-{n}", stats)
    if accepted != n or counts.get("unique", 0) + counts.get("variant", 0) != n:
        raise ValueError("Insufficient valid tasks")
    return path, counts["unique"]


def source():
    root = Path(__file__).resolve().parents[1]
    return digest(
        {
            str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*.py")
        }
    )


def exercise(out, cat, n, workers, repeats, replay=False):
    label = f"run-{cat.stem}-{workers}-{repeats}"
    db = out / (label + ".sqlite3")
    limits = Limits(workers=workers, concurrency=workers, queue=32, repeats=repeats)

    async def run():
        return await evaluate(
            cat,
            db,
            (Model(name="mock-empty"),),
            limits,
            client=Delayed(),
            experiment=label,
            source=source(),
        )

    stats, perf = measure(asyncio.run, run())
    expected = n * repeats
    with closing(sqlite3.connect(db)) as conn:
        counts = {
            k: conn.execute(f"SELECT count(*) FROM {k}").fetchone()[0]
            for k in ("jobs", "results", "attempts")
        }
        unique = conn.execute("SELECT count(DISTINCT id) FROM jobs").fetchone()[0]
        ok = conn.execute("""SELECT count(*) FROM results WHERE status='completed'
            AND reward=0 AND reason='format'""").fetchone()[0]
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
        foreign = conn.execute("PRAGMA foreign_key_check").fetchone()
        lat = conn.execute("SELECT avg(latency) FROM attempts").fetchone()[0]
        latency = [
            conn.execute(
                "SELECT elapsed FROM results ORDER BY elapsed LIMIT 1 OFFSET ?",
                (max(0, int(expected * q) - 1),),
            ).fetchone()[0]
            for q in (0.5, 0.95)
        ]
    root = db.with_name(db.name + ".artifacts")
    perf.update(
        stats=stats,
        counts=counts,
        unique=unique,
        ok=ok,
        integrity=check,
        foreign=foreign,
        physical_mean=lat,
        rollout_p50_p95=latency,
        db_bytes=db.stat().st_size,
        artifact_bytes=sum(p.stat().st_size for p in root.iterdir()),
        per_s=stats["finalized"] / perf["wall"],
    )
    save(out, label + ("-replay" if replay else ""), perf)
    if not (
        check == "ok"
        and not foreign
        and expected == ok == unique
        and set(counts.values()) == {expected}
        and stats["state"] == (expected, 0, None)
        and stats["active_peak"] <= workers
        and stats["pending_peak"] <= limits.queue
        and stats["writer_peak"] <= limits.queue
        and stats["finalized"] == (0 if replay else expected)
        and stats["skipped"] == (expected if replay else 0)
    ):
        raise ValueError("Invariant failure")


def main(out):
    out.mkdir(exist_ok=False)
    free = shutil.disk_usage(out).free
    if free < 2_000_000_000:
        raise ValueError("Insufficient disk")
    save(
        out,
        "system",
        dict(
            os=platform.system(),
            release=platform.release(),
            machine=platform.machine(),
            logical_cpus=os.cpu_count(),
            python=sys.version,
            sqlite=sqlite3.sqlite_version,
            pydantic=version("pydantic"),
            free=free,
            source=source(),
            delay_ms=2,
            queue=32,
            master=20261213,
        ),
    )
    catalog(out, 100)
    small, n = catalog(out, 1000)
    large, m = catalog(out, 10000)
    for w in (1, 5, 10):
        exercise(out, small, n, w, 3)
    exercise(out, small, n, 5, 1)
    exercise(out, small, n, 5, 1, True)
    exercise(out, large, m, 5, 1)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
