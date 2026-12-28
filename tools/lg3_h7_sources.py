"""Freeze supplemental historical pairs, dispatch V12 once, or verify offline."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    digest,
    encode,
    h5_validation,
    key,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_sources as h7
from tools.lg3_h_scale_probe import _production_edit_fingerprints

ROOT = Path("results/full-application-rl/v13/local-generation-v3/h-v7/expansion")
FLAGS = ["-o", "addopts=", "--"]
TIMEOUT = 60


def _space(directory):
    require(shutil.disk_usage(directory).free >= 256 << 20, "low disk space")


@contextmanager
def fetch(spec, output):
    """Use a fresh, temporary bare repository. No user config, hooks or working tree."""
    _space(output)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="https",
    )
    with tempfile.TemporaryDirectory(dir=output) as name:
        path = Path(name)

        def git(*args):
            cmd = [
                "git",
                "--git-dir",
                str(path),
                "-c",
                "gc.auto=0",
                "-c",
                "fetch.fsckObjects=true",
                "-c",
                "fetch.unpackLimit=1",
                "-c",
                "http.followRedirects=false",
                *args,
            ]
            proc = subprocess.run(cmd, env=env, capture_output=True, timeout=90)
            require(proc.returncode == 0, f"git {args[0]} failed ({proc.returncode})")

        git("init", "--bare", "--template=")
        git("remote", "add", "origin", h7.url(spec))
        git(
            "fetch",
            "--no-tags",
            "--no-write-fetch-head",
            "--no-recurse-submodules",
            f"--depth={h7.DEPTH}",
            "origin",
            spec["revision"],
        )
        require(
            sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) < 32 << 20,
            "history size limit",
        )
        yield path


def _policy():
    return dict(
        schema="h7-sources-v1",
        registry=h7.registry(),
        depth=h7.DEPTH,
        window=h7.WINDOW,
        limit=h7.LIMIT,
        flags=FLAGS,
        timeout=TIMEOUT,
        worker=digest(h5_validation._WORKER.encode()),
        code=[
            digest(Path(p).read_bytes())
            for p in (
                __file__,
                h7.__file__,
                sandbox.__file__,
                h7.sources.__file__,
                h7.history.__file__,
                h7.generators.__file__,
                h7.history.path_role.__code__.co_filename,
                h7.source_tasks.__file__,
                _production_edit_fingerprints.__code__.co_filename,
            )
        ],
    )


def prepare(output):
    """Seal one queue across every source before native execution can start."""
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    _space(output)
    path = output / "jobs.sqlite"
    path.touch(mode=0o600, exist_ok=False)
    policy = _policy()
    plan = dict(policy=policy, image=sandbox.image_id(), projects=[])
    seen = set()
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            PRAGMA max_page_count=8192;
            CREATE TABLE plan(id TEXT PRIMARY KEY,body BLOB);
            CREATE TABLE blobs(id TEXT PRIMARY KEY,body BLOB);
            CREATE TABLE jobs(id TEXT PRIMARY KEY,body BLOB,checksum TEXT);
            CREATE TABLE dispatch(id TEXT PRIMARY KEY);
        """)
        for spec in policy["registry"]:
            blobs = {}
            try:
                with fetch(spec, output) as repo:
                    project = h7.mine(repo, spec, blobs)
                ancestors = {oid for oid, _ in project["commits"]}
                ancestors.update(project["boundary"])
                h7.check_ancestry(ancestors, seen)
                list(h7.restore(spec, project, blobs))
                require(sum(map(len, blobs.values())) <= 3 << 20, "source snapshot budget")
            except (ValueError, OSError, subprocess.SubprocessError, Hold) as exc:
                reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                project = dict(state="registration_failed", reason=reason or type(exc).__name__)
            else:
                seen.update(ancestors)
                db.executemany("INSERT OR IGNORE INTO blobs VALUES (?,?)", blobs.items())
            plan["projects"].append(project)
        plan["inputs"] = key(
            "h7-inputs", [r[0] for r in db.execute("SELECT id FROM blobs ORDER BY id")]
        )
        body = encode(plan)
        db.execute("INSERT INTO plan VALUES (?,?)", (digest(body), body))
    return digest(body)


def _read(db):
    records = db.execute("SELECT * FROM plan").fetchall()
    require(len(records) == 1 and digest(records[0][1]) == records[0][0], "damaged plan")
    plan_id, raw = records[0]
    plan = decode(raw)
    require(plan["policy"] == _policy(), "changed protocol or registry")
    blobs = dict(db.execute("SELECT * FROM blobs"))
    require(key("h7-inputs", sorted(blobs)) == plan["inputs"], "missing or extra input")
    require(all(digest(raw) == sha for sha, raw in blobs.items()), "damaged input")
    seen = set()
    projects = []
    for spec, project in zip(plan["policy"]["registry"], plan["projects"], strict=True):
        summary = dict(
            spec,
            url=h7.url(spec),
            state=project["state"],
            cases=[],
            candidates=0,
            selected=0,
            recipe=dict(
                worker=plan["policy"]["worker"],
                flags=FLAGS,
                timeout_seconds=TIMEOUT,
                selection="changed_pytest_definitions",
            ),
        )
        tasks = []
        if project["state"] == "registration_failed":
            summary.update(reason=project["reason"])
        else:
            ancestors = {oid for oid, _ in project["commits"]}
            ancestors.update(project["boundary"])
            h7.check_ancestry(ancestors, seen)
            seen.update(ancestors)
            tasks = list(h7.restore(spec, project, blobs))
            summary.update(
                visited=len(project["commits"]),
                boundary_count=len(project["boundary"]),
                skipped=project["skipped"],
                candidates=len(project["candidates"]),
                selected=len(tasks),
                graph=key("h7-graph", project["commits"]),
            )
        projects.append((summary, tasks))
    return plan_id, plan["image"], projects


def _open(output, writable=False):
    path = output / "jobs.sqlite"
    require(path.is_file() and not path.is_symlink(), "missing ledger")
    return closing(
        sqlite3.connect(
            path.resolve().as_uri() + ("?mode=rw" if writable else "?mode=ro"), uri=True
        )
    )


def tasks(output=ROOT):
    """Private (case metadata, reference/starter byte maps) in committed order."""
    with _open(output) as db:
        _, _, projects = _read(db)
    for project, cases in projects:
        for row, trees in cases:
            yield dict(row, origin=project["origin"], revision=project["revision"]), trees


def _execute(row, trees, image, output):
    runs = {}
    if trees is None:
        return runs
    for role in ("reference", "starter"):
        start = time.monotonic_ns()
        try:
            _space(output)
            require(sandbox.image_id() == image, "changed image")
            raw = sandbox.run(
                trees[role], h5_validation._WORKER, args=[*FLAGS, *row["targets"]], timeout=TIMEOUT
            )
            obs = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
            require(
                type(obs) is dict
                and type(obs.get("exit_code")) is int
                and type(obs.get("output")) is str
                and all(
                    type(obs.get(k)) is list and all(type(s) is str for s in obs[k])
                    for k in ("collected", "passed", "failed", "call_failures")
                ),
                "malformed native receipt",
            )
        except (ValueError, OSError, IndexError, sandbox.InfrastructureError) as exc:
            obs = dict(error=type(exc).__name__, detail=str(exc)[-1000:])
        obs.update(
            elapsed_ns=time.monotonic_ns() - start, started_ns=start, tree=row[role + "_root"]
        )
        runs[role] = obs
        if role == "reference" and h7.classify(row["targets"], obs, None) != "starter_unavailable":
            break
    return runs


def _receipt(plan_id, task_id, runs):
    return key("h7-native", [plan_id, task_id, runs])


def _report(db, plan_id, image, projects):
    require(db.execute("SELECT * FROM dispatch").fetchall() == [(plan_id,)], "not dispatched")
    jobs = {tid: (body, checksum) for tid, body, checksum in db.execute("SELECT * FROM jobs")}
    cases = []
    receipts = set()
    for summary, tasks_for_project in projects:
        for row, trees in tasks_for_project:
            tid = row["task_id"]
            require(tid in jobs, "missing result")
            body, checksum = jobs.pop(tid)
            require(checksum == _receipt(plan_id, tid, digest(body)), "damaged receipt")
            runs = decode(body)
            for role, obs in runs.items():
                require(
                    obs["tree"] == row[role + "_root"] and obs["started_ns"] not in receipts,
                    "wrong tree or duplicated receipt",
                )
                receipts.add(obs["started_ns"])
            case = dict(task_id=tid, fix=row["fix"], parent=row["parent"], receipt=checksum)
            if trees is None:
                require(not runs, "unexpected dispatch")
                case.update(state="snapshot_rejected", reason=row["reason"])
            else:
                ref, starter = runs.get("reference"), runs.get("starter")
                state = h7.classify(row["targets"], ref, starter)
                require(
                    ref and (("starter" in runs) == (not state.startswith("reference_"))),
                    "incomplete dispatch",
                )
                exact, shape = _production_edit_fingerprints(
                    dict(
                        source=row,
                        starter_files=trees["starter"],
                        reference_files=trees["reference"],
                    )
                )
                case.update(
                    state=state,
                    starter_root=row["starter_root"],
                    reference_root=row["reference_root"],
                    exact_edit=exact,
                    normalized_edit=shape,
                    changed_tests=len(row["targets"]),
                    production_files=len(row["production_paths"]),
                    reference_passed=len(ref.get("passed", [])),
                    starter_failed=len((starter or {}).get("call_failures", [])),
                )
            cases.append(case)
            summary["cases"].append(case)
        summary.update(
            native_witnesses=sum(r["state"] == "native_witness" for r in summary["cases"])
        )
    require(not jobs, "extra result")
    rows = [p for p, _ in projects]
    coverage = Counter()
    for project in rows:
        coverage[project["category"]] += project["native_witnesses"]
    return dict(
        schema="h7-sources-v1",
        scope="discovery",
        plan_id=plan_id,
        image=image,
        registered=sum(p["state"] == "registered" for p in rows),
        projects=rows,
        candidates=sum(p["candidates"] for p in rows),
        selected=len(cases),
        attempted=sum("starter_root" in c for c in cases),
        receipts=len(receipts),
        native_witnesses=sum(p["native_witnesses"] for p in rows),
        by_capability=dict(coverage),
        outcomes=dict(Counter(c["state"] for c in cases)),
        distinct_starters=len({c["starter_root"] for c in cases if "starter_root" in c}),
        exact_edits=len({c["exact_edit"] for c in cases if "exact_edit" in c}),
        normalized_edits=len({c["normalized_edit"] for c in cases if "normalized_edit" in c}),
        verified_mechanisms=0,
        verified_features=0,
        admitted=0,
    )


def run(output):
    with _open(output, writable=True) as db:
        plan_id, image, projects = _read(db)
        require(sandbox.image_id() == image, "changed image")
        with db:
            db.execute("BEGIN IMMEDIATE")
            require(not db.execute("SELECT 1 FROM dispatch").fetchone(), "already dispatched")
            db.execute("INSERT INTO dispatch VALUES (?)", (plan_id,))
        for _, rows in projects:
            for row, trees in rows:
                tid = row["task_id"]
                body = encode(_execute(row, trees, image, output))
                with db:
                    db.execute(
                        "INSERT INTO jobs VALUES (?,?,?)",
                        (tid, body, _receipt(plan_id, tid, digest(body))),
                    )
        report = _report(db, plan_id, image, projects)
    with (output / "report.json").open("xb") as f:
        f.write(encode(report))
    return report


def replay(output, expected=None):
    with _open(output) as db:
        report = _report(db, *_read(db))
    body = encode(report)
    require((output / "report.json").read_bytes() == body, "changed export")
    require(expected is None or expected == digest(body), "unexpected report digest")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run", "replay"))
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--expected", help="Expected SHA-256 for replay")
    args = parser.parse_args()
    if args.mode == "prepare":
        print(prepare(args.output))
    else:
        report = run(args.output) if args.mode == "run" else replay(args.output, args.expected)
        print(
            json.dumps(
                {k: v for k, v in report.items() if k != "projects"}
                | {"report_sha256": digest(encode(report))},
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
