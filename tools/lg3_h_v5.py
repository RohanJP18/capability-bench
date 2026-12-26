"""Validate, freeze and run the H V5 development study. No production promotions."""

import argparse
import json
import shutil
import sqlite3
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    encode,
    h5_workloads,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h5_calibration as calibration
from experiments.full_application_rl.v13.local_generation_v3 import h5_study as study
from experiments.full_application_rl.v13.local_generation_v3 import h5_validation as validation
from experiments.full_application_rl.v13.local_generation_v3.agent_runner import (
    run_source_codex_diagnostic,
)
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _tree_root,
    write_source_task,
)


def _json(path):
    return json.loads(path.read_bytes())


_CLARIFICATIONS = {
    "python-hyper/h11": (
        "Preserve Host-first ordering when write_headers is called directly as well "
        "as when a request is sent. Keep the supplied spelling in both cases."
    ),
    "jmespath/jmespath.py": (
        "The two arguments to ast.ORExpression are individual expression nodes. "
        "A caller may pass a single Field as the second argument. The caller need "
        "not wrap that node in a list."
    ),
    "pypa/packaging": (
        "An explicitly configured prerelease policy overrides the opt-in region. "
        "Keep that region empty under a configured policy and match SpecifierSet. "
        "Membership includes arbitrary non-version strings when admitted by full(). "
        "Account for those strings in subset checks. Complementing full retains its "
        "arbitrary flag while empty for the round trip. Union of two empty ranges "
        "retains that flag, intersection at empty clears it, and widening cannot "
        "reactivate an inert flag. A difference that removes nothing preserves its "
        "left operand exactly. A difference that shrinks the bounds drops arbitrary "
        "admission. Preserve canonical equality at the minimum version 0.dev0 under "
        "union and double complement, subject to the stated prerelease rules."
    ),
}


def export_public(root, catalog_path=None, *, review=False, protocol=study.V5):
    """Replay the published, solver-only projection on a clean checkout."""
    if catalog_path is None:
        catalog_path = Path(study.__file__).with_name(protocol.release)
    release = _json(catalog_path)
    catalog = validation.catalog() if protocol is study.V5 else protocol.catalog()
    require(list(release) == [row["task_id"] for row in catalog], "release roster mismatch")
    candidates = {}
    for spec in catalog:
        tid = spec["task_id"]
        task = study.hydrate(spec)
        entry = release[tid]
        prompt = spec["request"]
        if spec["fix"] == h5_workloads.FIX:
            prompt = protocol.workload.profile(task)["public_prompt"]
        solver = validation.public_task(task, prompt, entry["tier"])
        workspace_root = _tree_root(solver["starter_files"], solver["starter_modes"])
        require(
            entry["public_id"] == key("h5-public", [tid, workspace_root, solver["prompt"]]),
            "public package drift",
        )
        if review:
            clarification = _CLARIFICATIONS.get(spec["origin"])
            if clarification is None:
                continue
            solver = validation.public_task(task, prompt + "\n\n" + clarification, entry["tier"])
            public_id = key("h5-public", [tid, workspace_root, solver["prompt"]])
            require(public_id != entry["public_id"], "unchanged review candidate")
            candidates[tid] = dict(origin=spec["origin"], public_id=public_id)
        folder = root.absolute() / tid
        write_source_task(solver, folder / "source")
        (folder / "TASK.md").write_text(solver["prompt"] + "\n", encoding="utf-8")
        # The historical checkout may predate a license rename or have multiple notices.
        notices = {
            name: raw
            for name, raw in task["starter_files"].items()
            if "/" not in name and name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
        }
        need(notices, "historical notices unavailable")
        for name, raw in notices.items():
            (folder / name).write_bytes(raw)
    if review:
        require({c["origin"] for c in candidates.values()} == set(_CLARIFICATIONS))
        study.save(root / "review.json", dict(state="ungraded", candidates=candidates))


def publish_manifest(plan, packages, output):
    """Write only the ordered public commitments from an already verified plan."""
    manifest = {}
    for job in plan["manifest"]["tasks"]:
        tid = job["task_id"]
        solver = packages[tid][1]
        root = _tree_root(solver["starter_files"], solver["starter_modes"])
        manifest[tid] = dict(
            tier=job["tier"],
            edition_id=job["edition_id"],
            public_id=key("h5-public", [tid, root, solver["prompt"]]),
        )
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")


def _submission(task, public, workspace):
    expected = public["starter_files"]
    allowed = set(task["source"]["production_paths"])
    edits = {}
    seen = set()
    for path in workspace.rglob("*"):
        require(not path.is_symlink(), "symlink in submission")
        if path.is_dir():
            continue
        name = path.relative_to(workspace).as_posix()
        require(
            path.is_file() and name in expected and path.stat().st_size <= 2 << 20,
            "unexpected file",
        )
        seen.add(name)
        data = path.read_bytes()
        if expected[name] != data:
            require(name in allowed, "changed protected path")
            edits[name] = data
    require(seen == expected.keys(), "removed source file")
    return validation.overlay(task, edits)


def _grade(task, files, checks, reference, timing, protocol=study.V5):
    run = validation.execute(task, files, checks)
    if (
        run["collected"] != reference["collected"]
        or run["tests_root"] != reference["tests_root"]
        or sorted(run["passed"] + run["failed"]) != reference["passed"]
        or run["failed"] != run["call_failures"]
    ):
        return "inconclusive", run
    if run["failed"]:
        return "semantic", run
    if timing is not None:
        cost = protocol.workload.grade(task, files, timing)
        run["cost"] = cost
        if not cost["passed"]:
            return ("inconclusive" if cost["state"] == "held" else cost["reason"]), run
    return "success", run


def _start(db, slot):
    with db:
        db.execute("INSERT INTO jobs(id,slot) VALUES (?,?)", (slot["slot_id"], encode(slot)))


def _launch(slot, prepared, root, protocol=study.V5):
    task, solver, checks, reference, timing = prepared
    folder = root / slot["slot_id"]
    folder.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="h5-agent-") as tmp:
        workspace = Path(tmp).resolve() / "source"
        run = run_source_codex_diagnostic(solver, str(workspace), policy=study.POLICY)
        study.save(folder / "process.json", run)
        for name in ("events_path", "stderr_path", "response_path"):
            if run.get(name) and Path(run[name]).is_file():
                shutil.copyfile(run[name], folder / Path(run[name]).name)
        elapsed = run["elapsed_ns"]
        replay = None
        sid = None
        evidence = key("h5-process", run)
        if run["timed_out"] or elapsed >= slot["limits"]["seconds"] * 10**9:
            reason = "budget"
        elif (
            run["exit_code"]
            or not run.get("usage")
            or run["model"] not in (None, study.POLICY["model"])
        ):
            reason = "infrastructure"
        else:
            try:
                files = _submission(task, solver, workspace)
                sid = _tree_root(files, task["starter_modes"])
                edits = {
                    p: files[p]
                    for p in solver["starter_files"]
                    if files[p] != solver["starter_files"][p]
                }
                for p, raw in edits.items():
                    path = folder / "changes" / p
                    path.parent.mkdir(exist_ok=True, parents=True)
                    path.write_bytes(raw)
                reason, grade = _grade(task, files, checks, reference, timing, protocol)
                study.save(folder / "grade.json", grade)
                evidence = key("h5-grade", [run["run_id"], grade])
                if reason in ("semantic", "performance"):
                    repeated, receipt = _grade(task, files, checks, reference, timing, protocol)
                    study.save(folder / "replay.json", receipt)
                    if repeated == reason and grade["failed"] == receipt["failed"]:
                        replay = dict(
                            slot_id=slot["slot_id"],
                            submission_id=sid,
                            reason=reason,
                            evidence_id=key("h5-grade", [run["run_id"], receipt]),
                        )
                    else:
                        reason = "inconclusive"
            except Reject:
                reason = "inconclusive"
            except Hold:
                reason = "infrastructure"
        return calibration.record(
            slot,
            run_id=run["run_id"],
            environment_id=key(
                "h5-local", [study.POLICY, reference["tests_root"], slot["edition_id"]]
            ),
            evidence_id=evidence,
            elapsed_ns=elapsed,
            reason=reason,
            fresh=True,
            submission_id=sid,
            replay=replay,
        )


def _packages(private, first, plan, protocol=study.V5):
    packages = {}
    for spec in protocol.catalog():
        tid = spec["task_id"]
        slots = [s for s in plan["slots"] if s["task_id"] == tid]
        if not slots:
            continue
        folder = first / tid
        proof = _json(folder / "validation.json")
        task, design, checks, variants = study.prepare(spec, private, protocol)
        edition = study._edition(
            spec, task, checks, proof["decision"], proof["observations"], protocol
        )
        require(
            edition == proof["edition"]
            and study.dispatch_id(edition, folder, protocol) == slots[0]["edition_id"],
            "task edition changed after freeze",
        )
        request = edition["workload"].get("public_prompt", spec["request"])
        solver = validation.public_task(task, request, edition["tier"])
        require(solver["prompt"] == edition["prompt"], "public ticket mismatch")
        reference = _json(folder / f"mask{(1 << len(design['units'])) - 1}.json")
        require(reference["tests_root"] == edition["tests_root"] and reference["state"] == "passed")
        timing = _json(folder / "timing.json") if "slow" in variants else None
        packages[tid] = task, solver, checks, reference, timing
    return packages


def dispatch(plan, packages, root, workers, *, summarize=calibration.summarize, protocol=study.V5):
    """A committed job is never launched again, even following process interruption."""
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "plan.json"
    if not path.exists():
        study.save(path, plan)
    require(encode(_json(path)) == encode(plan), "different frozen plan")
    with closing(sqlite3.connect(root / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,slot BLOB,result BLOB)")
        prior = {sid for (sid,) in db.execute("SELECT id FROM jobs")}
        slots = sorted(plan["slots"], key=lambda s: s["draw"])
        require(prior <= {s["slot_id"] for s in slots}, "foreign ledger rows")

        def run(slot):
            with closing(sqlite3.connect(root / "jobs.sqlite")) as conn:
                _start(conn, slot)
                row = _launch(slot, packages[slot["task_id"]], root, protocol)
                with conn:
                    conn.execute(
                        "UPDATE jobs SET result=? WHERE id=?", (encode(row), slot["slot_id"])
                    )
            print(slot["task_id"][:8], slot["draw"], row["reason"], flush=True)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(run, [s for s in slots if s["slot_id"] not in prior]))
        rows = [
            json.loads(r) for (r,) in db.execute("SELECT result FROM jobs WHERE result IS NOT NULL")
        ]
        result = summarize(plan, rows)
        (root / "summary.json").write_bytes(encode(result))
        return result


def check_cli():
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    auth = subprocess.run(["codex", "login", "status"], capture_output=True, text=True, check=True)
    need(
        version == "codex-cli 0.180.0" and "using ChatGPT" in auth.stdout + auth.stderr,
        "requires the frozen local signed-in CLI",
    )


def main(protocol=study.V5):
    parser = argparse.ArgumentParser(description="Run historical repair studies in development.")
    parser.add_argument(
        "stage",
        choices=(
            "validate",
            "public-preview",
            "review-preview",
            "publish-manifest",
            "freeze",
            "preview",
            "pilot",
            "confirmation",
        ),
    )
    parser.add_argument("private", nargs="?", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--first", type=Path)
    parser.add_argument("--second", type=Path)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    args = parser.parse_args()
    if args.stage in ("public-preview", "review-preview"):
        if protocol is not study.V5 and args.stage == "review-preview":
            parser.error("Use the V5 CLI for its ungraded reviews")
        export_public(args.output, review=args.stage == "review-preview", protocol=protocol)
        return
    if args.private is None:
        parser.error("private input directory required")
    if args.stage == "validate":
        result = study.evaluate(args.private, args.output, args.workers, protocol)
        print(result["state"])
        return
    if not args.first or not args.second:
        parser.error("two fresh control directories required")
    plan = study.freeze(args.first, args.second, args.private, protocol)
    if args.stage == "confirmation":
        require(args.pilot is not None, "missing pilot summary")
        plan = calibration.freeze(
            plan["manifest"], plan["policy"], "confirmation", pilot=_json(args.pilot)
        )
    packages = _packages(args.private, args.first, plan, protocol)
    if args.stage == "freeze":
        study.save(args.output, plan)
    elif args.stage == "publish-manifest":
        publish_manifest(plan, packages, args.output)
    elif args.stage == "preview":
        for tid, (_, solver, *_) in packages.items():
            folder = (args.output / tid).absolute()
            write_source_task(solver, folder / "source")
            (folder / "TASK.md").write_text(solver["prompt"] + "\n")
    else:
        check_cli()
        report = dispatch(plan, packages, args.output, args.workers, protocol=protocol)
        print(report["reason_counts"])


if __name__ == "__main__":
    main()
