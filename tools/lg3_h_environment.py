"""Repeat unscored H discovery with pinned project test dependencies in V12 only."""

import argparse
import io
import json
import sqlite3
import time
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox, sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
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
from tools.lg3_h_report import _pool
from tools.lg3_h_screen import diagnose

WHEELS = {
    "pretend/1.0.9": "e389b12b7073604be67845dbe32bf8297360ad9a609b24846fe15d86e0b7dc01",
    "hpack/4.1.0": "157ac792668d995c657d93111f46b4535ed114f0c9c8d672271bbec7eae1b496",
    "execnet/2.1.1": "26dee51f1b80cebd6d0ca8e74dd8745419761d3bef34163928cbebbdc4749fdc",
    "six/1.17.0": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
    "pyproject_hooks/1.2.0": "9e5c6bfa8dcc30091c74b0cf803c81fdd29d94f01992a7707bc97babb1141913",
    "hyperframe/6.1.0": "b03380493a519fce58ea5af42e4a42317bf9bd425596f7a0835ffce80f1a42e5",
    "html5lib/1.1": "0d78f8fde1c230e99fe37986a60526d7049ed4bf8a9fadbad5f00e22e58e041d",
    "webencodings/0.5.1": "a0af1213f3c2226497a97e2b3aa01a7e4bee4f403f95be16fc9acd2947514a78",
}
PROJECTS = {
    "python-attrs/attrs": tuple(sources.PROPERTY_WHEELS),
    "pypa/build": ("pyproject_hooks/1.2.0",),
    "pytest-dev/pytest-xdist": ("execnet/2.1.1",),
    "pypa/packaging": ("pretend/1.0.9",),
    "python-hyper/hyper-h2": ("hpack/4.1.0", "hyperframe/6.1.0"),
    "encode/httpcore": ("hpack/4.1.0", "hyperframe/6.1.0"),
    "dateutil/dateutil": ("six/1.17.0",),
    "ubernostrum/webcolors": ("html5lib/1.1", "webencodings/0.5.1", "six/1.17.0"),
}


def prepare(cache, fetch):
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, expected in WHEELS.items():
        path = cache / (expected + ".whl")
        if not path.exists() and fetch:
            rows = json.loads(sources.download(f"https://pypi.org/pypi/{name}/json"))["urls"]
            urls = [
                r["url"]
                for r in rows
                if r["digests"]["sha256"] == expected
                and r["url"].startswith("https://files.pythonhosted.org/")
                and r["filename"].endswith("none-any.whl")
            ]
            require(len(urls) == 1, "wheel unavailable")
            data = sources.download(urls[0])
            require(digest(data) == expected, "wheel digest")
            with path.open("xb") as sink:
                sink.write(data)
        require(digest(path.read_bytes()) == expected, "wheel digest")


def support(task, cache):
    extra = {}
    for name in PROJECTS[task["source"]["origin"]]:
        path = (
            cache / (WHEELS[name] + ".whl")
            if name in WHEELS
            else sources.ROOT / "upstream" / (sources.PROPERTY_WHEELS[name] + ".whl")
        )
        data = path.read_bytes()
        require(digest(data) == (WHEELS | sources.PROPERTY_WHEELS)[name], "wheel digest")
        with zipfile.ZipFile(io.BytesIO(data)) as wheel:
            for entry in wheel.infolist():
                if entry.is_dir():
                    continue
                dest = "_property/" + entry.filename
                require(sources.valid(entry.filename) and dest not in extra, "unsafe wheel path")
                extra[dest] = wheel.read(entry)
    for field in ("starter_files", "reference_files", "test_support_files"):
        require(not extra.keys() & task[field].keys(), "wheel collision")
    return dict(task, test_support_files={**task["test_support_files"], **extra})


def queue(rows, root):
    by_id = {r["task_id"]: r for r in rows if "task_id" in r}
    selected = {}
    for name in ("search", "functions", "backlog"):
        path = (root / name / "jobs.sqlite").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(path, uri=True)) as db:
            for raw, checksum in db.execute("SELECT body,checksum FROM probes"):
                require(digest(raw) == checksum, "damaged survey")
                group = decode(raw)
                for item in group if name == "search" else [group]:
                    if item.get("state") != "reference_collection_or_execution":
                        continue
                    tid = item["task_id"]
                    row = by_id[tid]
                    require(all(row[k] == item[k] for k in ("origin", "candidate_index")))
                    if row["origin"] in PROJECTS:
                        require(tid not in selected, "repeated reference")
                        selected[tid] = row
    return sorted(selected.values(), key=lambda r: r["candidate_index"])


def probe(args):
    row, cache = args
    task = support(h5_discovery.hydrate(row), cache)
    paths = task["source"]["production_paths"]
    variants = []
    if len(paths) == 1:
        units, variants = h6_units.history(row)
        require(
            variants[0] == task["starter_files"][paths[0]]
            and variants[-1] == task["reference_files"][paths[0]],
            "different endpoints",
        )
    else:
        units = paths
    full = (1 << len(units)) - 1
    require(full in (3, 7))
    runs = {}

    def result(state):
        return dict(
            task_id=row["task_id"],
            origin=row["origin"],
            state=state,
            runs={str(k): v for k, v in runs.items()},
        )

    for mask in (full, *range(full)):
        edits = (
            {paths[0]: variants[mask]}
            if variants
            else {p: task["reference_files"][p] for i, p in enumerate(paths) if mask & (1 << i)}
        )
        try:
            obs = h5_validation.execute(task, h5_validation.overlay(task, edits), {})
        except Hold as exc:
            stage = "reference" if mask == full else "starter" if not mask else "partial"
            reason = (
                "collection_or_execution"
                if str(exc) == "test collection or execution failed"
                else "runner_unavailable"
            )
            return result(stage + "_" + reason)
        runs[mask] = {k: v for k, v in obs.items() if k != "output"}
        if mask == full and obs["state"] != "passed":
            return result("reference_failed")
        if not mask:
            status = diagnose(task, runs[full], obs)
            if status != "native_witness":
                return result(status)
    panel = dict(source=dict(production_paths=units, test_paths=task["source"]["test_paths"]))
    return result(interactions.classify(panel, runs)["state"])


def run(pool, root, output, fetch, workers):
    started = time.monotonic_ns()
    rows, manifest = _pool(pool)
    jobs = queue(rows, root)
    require(jobs and not output.exists(), "need candidates and fresh output")
    cache = root / "work" / "wheels"
    prepare(cache, fetch)
    policy = key(
        "h6-project-dependencies",
        [
            manifest["stream"],
            sandbox.image_id(),
            [
                digest(Path(p).read_bytes())
                for p in (
                    __file__,
                    h5_validation.__file__,
                    h5_discovery.__file__,
                    h6_units.__file__,
                    interactions.__file__,
                    diagnose.__code__.co_filename,
                )
            ],
            sources.PROPERTY_WHEELS,
            [r["task_id"] for r in jobs],
        ],
    )
    output.mkdir(mode=0o700)
    records = []
    with ProcessPoolExecutor(max_workers=workers) as executor:
        for result in executor.map(probe, [(r, cache) for r in jobs]):
            data = encode(result)
            (output / (digest(data) + ".json")).write_bytes(data)
            records.append(result)
            print(result["origin"], result["state"], flush=True)
    return dict(
        scope="diagnostic",
        profile=manifest["stream"],
        policy=policy,
        admitted=0,
        nominated=len(records),
        projects=len({r["origin"] for r in records}),
        decisions=key("h6-environment-results", [[r["task_id"], r["state"]] for r in records]),
        outcomes=dict(Counter(r["state"] for r in records)),
        receipts=sum(len(r["runs"]) for r in records),
        reference_passes=sum(
            any(v["state"] == "passed" for v in r["runs"].values()) for r in records
        ),
        elapsed_ns=time.monotonic_ns() - started,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("pool", "root", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
