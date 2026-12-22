"""Generate and admit authored applications in bounded Docker batches."""

import json
import statistics
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import islice
from pathlib import Path

from experiments.capability_training.training.experiment import sha

from .core import ROOT, digest, raw
from .generation import factory as f
from .store import Ledger


def partition(limit=1008):
    rows = [(family, i) for i in range(f.COUNT) for family in f.SPLITS][:limit]
    return [rows[j : j + 8] for j in range(0, len(rows), 8)]


def timed(func, group):
    t = time.perf_counter()
    return func(group), time.perf_counter() - t


def stream(workers, groups, func=f.inspect_group):
    if workers not in (1, 2, 4):
        raise ValueError("CPU limit")
    pending = iter(enumerate(groups))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {}
        while True:
            for j, g in islice(pending, 2 * workers - len(jobs)):
                jobs[pool.submit(timed, func, g)] = j
            if not jobs:
                break
            for job in wait(jobs, return_when=FIRST_COMPLETED)[0]:
                yield jobs.pop(job), *job.result()


def verify_family(family, records):
    inputs = None
    signatures = []
    for r in records:
        t = f.get(family, r["index"])
        if digest(t) != r["private"] or digest(vars(f.expose(t))) != r["public"]:
            raise ValueError("source changed")
        cases = dict(zip(map(digest, t["cases"]), t["expected"], strict=True))
        inputs = set(cases) if inputs is None else inputs.intersection(cases)
        signatures.append(cases)
    fixed = len({digest([c[k] for k in sorted(inputs)]) for c in signatures})
    return dict(
        variants=len(records),
        shared_cases=len(inputs),
        fixed_outputs=fixed,
        distinct_rules=len({r["rules"] for r in records}),
        starters=len({r["starter"] for r in records}),
        profiles=len({r["edit_profile"] for r in records}),
        cases=sum(r["cases"] for r in records),
        split=f.SPLITS[family],
    )


def validate(rows):
    if len(rows) != 1008 or not all(
        len({r[k] for r in rows}) == 1008 for k in ("id", "public", "private")
    ):
        raise ValueError("roster mismatch")
    if not all(r["ok"] for r in rows):
        raise ValueError("quarantined variants")
    out = {}
    for name in f.SPLITS:
        records = [r for r in rows if r["family"] == name]
        if sorted(r["index"] for r in records) != list(range(f.COUNT)):
            raise ValueError("coverage")
        out[name] = verify_family(name, records)
    return out


def same_record(x, y):
    return raw(x) == raw(y)


def publish(name, artifact):
    root = ROOT / "catalog" / "release"
    root.mkdir(exist_ok=True, parents=True)
    path = root / name
    data = (raw(artifact) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("artifact drift " + name)
    else:
        with path.open("xb") as out:
            out.write(data)


def fingerprint():
    src = Path(__file__).parent
    files = [
        Path(__file__),
        src / "core.py",
        src / "sandbox.py",
        *sorted((src / "generation").glob("*.py")),
    ]
    return digest({path.name: sha(path) for path in files})


def generate():
    lock = fingerprint()
    with Ledger() as db:
        name = "catalog-" + lock
        previous = db.get(name)
        if previous:
            print(previous)
            return
        db.start(name, dict(count=1008, workers=4))
        start = time.perf_counter()
        rows = []
        for n, (j, res, elapsed) in enumerate(stream(4, partition()), 1):
            k = f"admit-{lock}-{j}"
            db.start(k, dict(ordinal=j))
            db.finish(k, dict(rows=res, elapsed=elapsed))
            rows.extend(res)
            if n % 20 == 0:
                print("control batches", n, "of 126", flush=True)
        elapsed = time.perf_counter() - start
        rows.sort(key=lambda t: t["id"])
        bad = [r for r in rows if not r["ok"]]
        if bad:
            publish("quarantine-" + lock + ".json", bad)
            db.finish(name, dict(failed=len(bad)))
            raise ValueError(f"{len(bad)} variants quarantined")
        families = validate(rows)
        summary = dict(
            lock=lock,
            manifest=digest(rows),
            families=families,
            wall=elapsed,
            rate=len(rows) / elapsed,
            cases=sum(r["cases"] for r in rows),
            controls=9 * len(rows),
            accepted=len(rows),
        )
        if fingerprint() != lock:
            raise ValueError("source changed during audit")
        db.finish(name, summary)
        publish("manifest.json", rows)
        publish("summary.json", summary)
        print(summary, flush=True)


def read():
    root = ROOT / "catalog" / "release"
    rows = json.loads((root / "manifest.json").read_bytes())
    meta = json.loads((root / "summary.json").read_bytes())
    if fingerprint() != meta["lock"] or digest(rows) != meta["manifest"]:
        raise ValueError("catalog drift")
    return rows


def bench():
    rows = read()
    lut = {r["id"]: r for r in rows}
    groups = partition(96)
    data = []
    with Ledger() as db:
        for workers in (1, 2, 4):
            name = f"throughput-{fingerprint()}-{workers}"
            if db.get(name):
                data.append(db.get(name))
                continue
            db.start(name, dict(workers=workers, groups=groups))
            t0 = time.perf_counter()
            lat = []
            seen = []
            for _j, batch, elapsed in stream(workers, groups):
                lat.append(elapsed)
                for row in batch:
                    if not same_record(row, lut[row["id"]]):
                        raise ValueError("nondeterministic audit")
                    seen.append(row["id"])
            seconds = time.perf_counter() - t0
            row = dict(
                workers=workers,
                variants=len(seen),
                wall=seconds,
                rate=len(seen) / seconds,
                median_batch=statistics.median(lat),
                max_batch=max(lat),
                selection=digest(sorted(seen)),
            )
            db.finish(name, row)
            print(row, flush=True)
            data.append(row)
    publish("bench.json", data)


if __name__ == "__main__":
    import sys

    if "bench" in sys.argv:
        bench()
    else:
        generate()
