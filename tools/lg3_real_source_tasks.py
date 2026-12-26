"""Build, run, and grade a diverse cohort from pinned upstream repair history."""

import argparse
import hashlib
import json
from pathlib import Path

from experiments.full_application_rl.v13.local_generation import generators, sources
from experiments.full_application_rl.v13.local_generation_v3.agent_runner import (
    run_source_codex_diagnostic,
)
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    SourceCohortHold,
    build_history_task,
    build_source_task_cohort,
    run_source_project_tests,
    source_task_diversity_report,
    write_source_task,
)


def _dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n")


def _read_workspace(task, workspace):
    expected = {**task["starter_files"], **task.get("test_support_files", {})}
    # Local agent test commands sometimes create dependency/build outputs in
    # the project root. Remove only well-known generated paths that were not
    # part of the immutable starter; metadata and source edits still fail closed.
    expected_paths = set(expected)
    for path in list(workspace.rglob("*")):
        relative = path.relative_to(workspace).as_posix()
        if relative in expected_paths or path.is_symlink():
            continue
        generated = (
            path.name in {".pytest_cache", ".mypy_cache", ".ruff_cache", "__pycache__", ".venv"}
            or relative == "uv.lock"
            or path.suffix in {".pyc", ".pyo"}
            or path.name.endswith(".egg-info")
        )
        if not generated:
            continue
        if path.is_dir():
            import shutil

            shutil.rmtree(path)
        elif path.is_file():
            path.unlink()
    actual = {}
    for path in workspace.rglob("*"):
        if path.is_symlink():
            return None, "symlink_in_agent_workspace"
        if path.is_file():
            relative = path.relative_to(workspace).as_posix()
            actual[relative] = path.read_bytes()
    if set(actual) != set(expected):
        return None, "agent_added_or_removed_files"
    changed = {path for path in expected if actual[path] != expected[path]}
    allowed = set(task["source"]["production_paths"])
    if not changed or not changed <= allowed:
        return None, "agent_changed_no_code_or_changed_disallowed_paths"
    return actual, None


def _task_preview(cohort):
    counts = cohort["diversity"]["tier_counts"]
    target = cohort["target_advanced_count"]
    mix = "met" if cohort["tier_mix_met"] else "unmet"
    lines = [
        "# H repository repair tasks",
        "",
        f"**{len(cohort['tasks'])} projects** · {counts['core']} core · "
        f"{counts['advanced']} advanced · Target of {target} advanced tasks **{mix}**",
        "",
        "Each reference passed its project tests. Each starter failed at least one of those "
        "tests in a file changed by the repair. Times show the allowed solve budgets.",
        "",
        "| Project | Tier | Limit | Production files | Edited bytes | Changed tests |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for task in cohort["tasks"]:
        source = task["source"]
        lines.append(
            f"| {source['origin']} | {source['complexity_tier']} | "
            f"{source['limits']['seconds'] // 60} min | {source['production_file_count']} | "
            f"{source['production_edit_bytes']:,} | {source['changed_test_case_count']} |"
        )
    lines.extend(
        [
            "",
            "Edited bytes count added and removed lines. Changed tests count new or modified "
            "test functions. Open the download for starter workspaces and task instructions.",
            "",
        ]
    )
    for index, task in enumerate(cohort["tasks"], 1):
        source = task["source"]
        lines.extend(
            [
                f"## {index}. {source['origin']} - {source['complexity_tier']}",
                "",
                f"- Task ID: `{task['task_id']}`",
                f"- Budget: {source['limits']['seconds']} seconds",
                "",
                *["    " + line for line in task["prompt"].splitlines()],
                "",
            ]
        )
    return "\n".join(lines)


def run(output_root, *, run_agents=True, preview=False):
    if preview and run_agents:
        raise SystemExit("preview requires --skip-agents")
    root = output_root.expanduser().resolve()
    if root.exists():
        raise SystemExit(f"evidence destination already exists: {root}")
    root.mkdir(parents=True)
    try:
        cohort = build_source_task_cohort(preview=preview)
    except SourceCohortHold as exc:
        _dump(root / "candidate_attempts.json", exc.attempts)
        _dump(
            root / "generation_hold.json",
            {"reason": str(exc), "attempt_count": len(exc.attempts)},
        )
        print(json.dumps({"state": "held", "reason": str(exc)}, sort_keys=True))
        raise SystemExit(str(exc)) from exc
    _dump(
        root / "cohort.json",
        {
            "diversity": cohort["diversity"],
            "qualification": "diagnostic_only; agent evaluation is not included",
            "tasks": [
                {
                    key: task[key]
                    for key in (
                        "task_id",
                        "source_family_id",
                        "source",
                        "prompt",
                        "upstream_commit_message",
                    )
                }
                for task in cohort["tasks"]
            ],
        },
    )
    (root / "TASK_PREVIEW.md").write_text(_task_preview(cohort), encoding="utf-8")
    task_root = root / "tasks"
    task_root.mkdir()
    for task in cohort["tasks"]:
        directory = task_root / task["task_id"]
        write_source_task(task, directory / "starter")
        _dump(
            directory / "task.json",
            {
                "task_id": task["task_id"],
                "source_family_id": task["source_family_id"],
                "source": {
                    field: task["source"][field]
                    for field in (
                        "origin",
                        "pinned_revision",
                        "license_path",
                        "license_sha256",
                        "production_paths",
                        "test_paths",
                        "registered_test_paths",
                        "omitted_registered_test_paths",
                        "acceptance_test_paths",
                        "complexity_rule",
                        "complexity_tier",
                        "changed_test_case_count",
                        "production_edit_bytes",
                        "commands",
                        "limits",
                    )
                },
                "prompt": task["prompt"],
                "starter_root": task["source"]["starter_root"],
                "support_files": sorted(task.get("test_support_files", {})),
            },
        )
    _dump(root / "diversity.json", cohort["diversity"])
    _dump(root / "candidate_attempts.json", cohort["attempts"])
    _dump(root / "baseline_validation.json", cohort["validation"])

    agent_runs = []
    if run_agents:
        for task, baseline in zip(cohort["tasks"], cohort["validation"], strict=True):
            run = run_source_codex_diagnostic(
                task,
                str(root / "agent-workspaces" / task["task_id"]),
            )
            record = dict(run)
            if run["exit_code"] == 0 and not run["timed_out"]:
                files, rejection = _read_workspace(task, Path(run["workspace"]))
                record["submission_rejection"] = rejection
                if files is not None:
                    tested = run_source_project_tests(task, files=files, timeout_seconds=180)
                    record["submission_tests"] = tested
                    record["submission_state"] = _submission_state(baseline["reference"], tested)
                else:
                    record["submission_state"] = "rejected"
            else:
                record["submission_state"] = "agent_failed_or_timed_out"
            agent_runs.append(record)
            _dump(root / "agent_runs.json", agent_runs)

    summary = {
        "mode": "preview" if preview else "cohort",
        "target_advanced_count": cohort["target_advanced_count"],
        "tier_mix_met": cohort["tier_mix_met"],
        "task_count": len(cohort["tasks"]),
        "tier_counts": cohort["diversity"]["tier_counts"],
        "source_projects": cohort["diversity"]["source_projects"],
        "agent_run_count": len(agent_runs),
        "agent_pass_count": sum(row.get("submission_state") == "passed" for row in agent_runs),
        "agent_timeout_count": sum(bool(row.get("timed_out")) for row in agent_runs),
        "evidence_root": "runner temporary workspace",
        "qualification": "diagnostic_only",
    }
    _dump(root / "summary.json", summary)
    manifest = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        if path == root / "sha256_manifest.json":
            continue
        manifest.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size": path.stat().st_size,
            }
        )
    _dump(root / "sha256_manifest.json", manifest)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return summary


def _submission_state(reference, tested):
    """Do not credit submissions which disable, skip or remove passing tests."""
    if tested["state"] != "passed":
        return tested["state"]
    if reference["collected"] != tested["collected"] or not set(reference["passed"]) <= set(
        tested["passed"]
    ):
        return "coverage_loss"
    return "passed"


def replay(evidence_root):
    """Rebuild every recorded task from its pinned Git history and compare bytes."""
    root = evidence_root.expanduser().resolve()
    cohort = json.loads((root / "cohort.json").read_text())
    source_specs = {row["origin"]: row for row in sources.OPEN[:10]}
    if sorted(task["source"]["origin"] for task in cohort["tasks"]) != sorted(source_specs):
        raise SystemExit("source roster replay mismatch")
    rebuilt = []
    for record in cohort["tasks"]:
        origin = record["source"]["origin"]
        source = sources._read(source_specs[origin])
        history = generators.history_leads(source, max_production_files=8)
        lead = next(row for row in history["leads"] if row["fix"] == record["source"]["fix_commit"])
        restored = next(
            row for row in generators.restore(source, [lead]) if row["fix"] == lead["fix"]
        )
        task = build_history_task(source, lead, restored)
        for field in ("task_id", "source_family_id", "source", "prompt", "upstream_commit_message"):
            if task[field] != record[field]:
                raise SystemExit(f"task replay mismatch: {origin} field {field}")
        directory = root / "tasks" / task["task_id"]
        for name, mode in task["starter_modes"].items():
            path = directory / "starter" / name
            if (
                path.is_symlink()
                or not path.is_file()
                or bool(path.stat().st_mode & 0o111) != (mode == "100755")
            ):
                raise SystemExit(f"task mode replay mismatch: {origin} starter")
        expected_starter = {**task["starter_files"], **task.get("test_support_files", {})}
        actual = {
            path.relative_to(directory / "starter").as_posix(): path.read_bytes()
            for path in (directory / "starter").rglob("*")
            if path.is_file()
        }
        if actual != expected_starter:
            raise SystemExit(f"task tree replay mismatch: {origin} starter")
        rebuilt.append(task)
    diversity = source_task_diversity_report(rebuilt)
    if diversity != cohort["diversity"]:
        raise SystemExit("source diversity report replay mismatch")
    manifest_path = root / "sha256_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    paths = sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path != manifest_path
    )
    if sorted(item["path"] for item in manifest) != paths:
        raise SystemExit("evidence manifest file list mismatch")
    for item in manifest:
        path = root / item["path"]
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise SystemExit("evidence path escaped workspace")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item["sha256"] or len(raw) != item["size"]:
            raise SystemExit(f"evidence hash mismatch: {item['path']}")
    result = {
        "replayed_task_count": len(rebuilt),
        "source_project_count": diversity["source_project_count"],
        "diversity": diversity["tier_counts"],
        "manifest_file_count": len(manifest),
        "evidence_root": str(root),
        "state": "source_and_hash_replay_passed",
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--replay-root", type=Path)
    parser.add_argument("--skip-agents", action="store_true")
    parser.add_argument(
        "--preview", action="store_true", help="Show ten tested tasks and report tier shortfalls"
    )
    args = parser.parse_args()
    if bool(args.output_root) == bool(args.replay_root):
        parser.error("provide exactly one of --output-root or --replay-root")
    if args.replay_root:
        replay(args.replay_root)
    else:
        run(args.output_root, run_agents=not args.skip_agents, preview=args.preview)


if __name__ == "__main__":
    main()
