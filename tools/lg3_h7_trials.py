"""Run a frozen H7 development trial, or reproduce an existing observation."""

import argparse
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    digest,
    h5_study,
    h5_validation,
    h6_study,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_trials as trial
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import _tree_root

ROOT = Path("results/full-application-rl/v13/local-generation-v3")


def read_workspace(folder, expected):
    require(folder.is_dir() and not folder.is_symlink(), "missing workspace")
    result = {}
    for p in folder.rglob("*"):
        require(not p.is_symlink(), "linked file")
        if p.is_dir():
            continue
        name = p.relative_to(folder).as_posix()
        require(
            name in expected
            and p.is_file()
            and p.stat().st_nlink == 1
            and p.stat().st_size <= 2 << 20,
            "unexpected file",
        )
        result[name] = p.read_bytes()
    require(result.keys() == expected.keys(), "removed file")
    trial.tree(result)
    return result


def permissions():
    fs = {
        ":minimal": "read",
        ":workspace_roots": "write",
        str(Path.home()): "deny",
        "/private/tmp": "deny",
        "/private/var/folders": "deny",
    }
    table = ",".join(json.dumps(k) + "=" + json.dumps(v) for k, v in fs.items())
    return [
        "-c",
        "permissions.h7.filesystem={" + table + "}",
        "-c",
        "permissions.h7.network.enabled=false",
        "-c",
        'default_permissions="h7"',
    ]


def isolate(command, workspace):
    """Probe the same profile on a sibling canary before exposing any candidate."""
    canary = workspace.parent / "outside"
    canary.write_bytes(os.urandom(16))
    check = subprocess.run(
        [
            command,
            "sandbox",
            *permissions(),
            "-P",
            "h7",
            "--",
            "/bin/sh",
            "-c",
            "echo probe > .write && /bin/cat .write >/dev/null && ! /bin/cat ../outside >/dev/null",
        ],
        cwd=workspace,
        capture_output=True,
        timeout=20,
        check=False,
    )
    need(
        check.returncode == 0 and (workspace / ".write").read_bytes() == b"probe\n",
        "solver read boundary",
    )
    (workspace / ".write").unlink()


def solve(files, prompt, ns, folder):
    trial.tree(files)
    command = shutil.which("codex")
    need(
        command and ns > 0 and shutil.disk_usage(folder.parent).free >= 128 << 20,
        "Codex, disk or time unavailable",
    )
    folder.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="h7-agent-") as temp:
        workspace = Path(temp).resolve() / "source"
        need(
            not any((p / "AGENTS.md").exists() for p in workspace.parents),
            "solver would inherit contributor instructions",
        )
        return _process(command, files, prompt, ns, folder, workspace)


def _process(command, files, prompt, ns, folder, workspace):
    workspace.mkdir(mode=0o700)
    isolate(command, workspace)
    for path, raw in files.items():
        dest = workspace / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    prompt += (
        "\n\nTime remaining in this attempt: " + str(ns // trial.NS) + " seconds. "
        "Use only these source files. No external folders, history, or network. "
        "Do not install dependencies or execute repository code. "
        "Inspect as text and leave only the required source edits in this workspace."
    )
    cmd = [
        command,
        "exec",
        "--ignore-user-config",
        "--model",
        trial.POLICY["model"],
        "--effort",
        trial.POLICY["effort"],
        "--ephemeral",
        *permissions(),
        "-c",
        'approval_policy="never"',
        "--disable",
        "plugins",
        "--disable",
        "apps",
        "--disable",
        "memories",
        "--no-subagents",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--cd",
        str(workspace.resolve()),
        "--json",
        prompt,
    ]
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in ("PATH", "HOME", "LANG", "LC_ALL", "USER", "LOGNAME", "TMPDIR", "SHELL", "CODEX_HOME")
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    events = folder / "events.jsonl"
    state = "infrastructure"
    with events.open("xb") as out, (folder / "stderr.log").open("xb") as err:
        start = time.monotonic_ns()
        proc = subprocess.Popen(
            cmd,
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            env=env,
            start_new_session=True,
        )
        try:
            code = proc.wait(timeout=max(0, (ns - (time.monotonic_ns() - start)) / trial.NS))
        except subprocess.TimeoutExpired:
            state = "timeout"
            os.killpg(proc.pid, signal.SIGKILL)
            code = proc.wait()
        elapsed = time.monotonic_ns() - start
    thread = None
    usage = None
    if code == 0 and state != "timeout":
        try:
            items = [json.loads(s) for s in events.read_bytes().splitlines()]
            threads = [i["thread_id"] for i in items if i.get("type") == "thread.started"]
            completed = [i["usage"] for i in items if i.get("type") == "turn.completed"]
            if len(threads) == len(completed) == 1 and threads[0] and completed[0]:
                thread, usage = threads[0], completed[0]
                state = "returned"
        except (ValueError, KeyError, AttributeError):
            state = "infrastructure"
    submitted = files
    if state == "returned":
        try:
            submitted = read_workspace(workspace, files)
        except (OSError, Reject):
            state = "invalid"
    raw = digest(events.read_bytes())
    return submitted, dict(
        state=state,
        thread=thread,
        usage=usage,
        elapsed_ns=elapsed,
        exit_code=code,
        events=raw,
        run_id=key("h7-codex", [start, elapsed, raw]),
    )


def native(run):
    need(
        run["failed"] == run["call_failures"]
        and sorted(run["passed"] + run["failed"]) == run["collected"],
        "test inventory lost",
    )
    checks = {k: True for k in run["passed"]} | {k: False for k in run["failed"]}
    return dict(run_id=run["run_id"], checks=checks, cost="na", native=run)


def baseline():
    spec = next(s for s in h6_study.catalog() if s["origin"] == "pytest-dev/pluggy")
    task, _, checks, _ = h5_study.prepare(spec, ROOT / "h-v6" / "private", h6_study.V6)
    public = h5_validation.public_task(task, spec["request"], "advanced")
    reference = json.loads(
        (ROOT / "h-v6" / "check-a" / spec["task_id"] / "mask3.json").read_bytes()
    )
    require(
        not reference["failed"]
        and reference["task_id"] == spec["task_id"]
        and reference["tests_root"] == h5_validation.suite_id(task, checks)
    )

    def grade(stage, files, arm):
        require(stage == 1 and arm == "A")
        allowed = task["source"]["production_paths"]
        need(
            all(
                files[p] == data for p, data in public["starter_files"].items() if p not in allowed
            ),
            "baseline edited protected path",
        )
        run = h5_validation.execute(task, task["starter_files"] | files, checks)
        need(run["collected"] == reference["collected"], "different inventory")
        return native(run)

    return trial.Case(
        spec["origin"],
        spec["task_id"],
        spec["mechanism"]["rule"],
        public["starter_files"],
        [public["prompt"]],
        grade,
        grader_id=reference["tests_root"],
        kind="baseline",
        native_binding=trial.NativeBinding(
            task["task_id"],
            [reference["collected"]],
            [reference["tests_root"]],
            lambda files: _tree_root(task["starter_files"] | files, task["starter_modes"]),
            "h5-run",
        ),
    )


def feature():
    from experiments.full_application_rl.v13.local_generation_v3 import h7_feature

    (task,) = h7_feature.tasks()

    def grade(stage, files, arm):
        return native(h7_feature.grade(task, stage, files))

    proof = h7_feature.load_proof(task["task_id"])[0]
    requests = []
    prior = ""
    for stage in task["stages"]:
        text = stage["request"]
        require(text.startswith(prior), "requirements changed")
        requests.append(text[len(prior) :].strip())
        prior = text
    return trial.Case(
        task["origin"],
        task["task_id"],
        "TOML grammar",
        task["starter_files"],
        requests,
        grade,
        grader_id=task["task_id"],
        native_binding=trial.NativeBinding(
            task["task_id"],
            [p["reference"]["collected"] for p in proof],
            [p["reference"]["tests_root"] for p in proof],
            lambda files: _tree_root(files, task["starter_modes"]),
            "h7-feature-run",
        ),
    )


def performance():
    from tools.lg3_h7_performance import case

    return case()


def joint(*, legacy=False):
    from experiments.full_application_rl.v13.local_generation_v3 import h7_joint
    from tools.lg3_h7_joint import controls

    data = h7_joint.prepare(legacy=legacy)
    inventories = controls(data)
    case = data["case"]
    raw = case.grade

    def checked(stage, files, arm):
        receipt = raw(stage, files, arm)
        need(receipt["native"]["collected"] == inventories[stage], "altered inventory")
        return receipt

    case.grade = checked
    task = data["task"]
    case.native_binding = trial.NativeBinding(
        task["task_id"],
        [inventories[i] for i in range(1, len(data["checks"]) + 1)],
        [h5_validation.suite_id(task, c) for c in data["checks"]],
        lambda files: _tree_root(task["starter_files"] | files, task["starter_modes"]),
        "h5-run",
    )
    return case


METHODS = {
    "baseline": (baseline, "A"),
    "feature": (feature, "BC"),
    "joint": (joint, "CE"),
    "performance": (performance, "D"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=[*METHODS, "all"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--legacy", action="store_true", help="read-only pilot from h7.2")
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    require(not args.legacy or args.replay, "legacy data is replay only")
    output = args.output or ROOT / "h-v7" / ("smoke2" if args.legacy else "smoke3")
    rows = []
    for name in METHODS if args.case == "all" else [args.case]:
        make, arms = METHODS[name]
        case = make(legacy=True) if name == "joint" and args.legacy else make()
        for arm in arms:
            rows.append(
                trial.perform(
                    output, case, arm, 1, None if args.replay else solve, legacy=args.legacy
                )
            )
    print(json.dumps(trial.report(rows), indent=2))


if __name__ == "__main__":
    main()
