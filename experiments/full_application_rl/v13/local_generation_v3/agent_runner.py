"""Run isolated, nonproduction coding-agent diagnostics against public tasks."""

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from . import Hold, key, need, require
from .assembly import render_public_task


def _workspace_path(value):
    require(type(value) is str and value, "invalid task workspace")
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, "task workspace must be absolute")
    require(path.resolve(strict=False) == path, "task workspace is not canonical")
    return path


def run_codex_diagnostic(package, workspace, *, executable="codex"):
    """Run one real Codex CLI attempt in an isolated temporary project.

    This records an unsigned diagnostic trace. It cannot create production
    supervisor signatures, grading receipts, or a qualified benchmark result.
    Acceptance grading must run separately against the returned workspace.
    """
    task = render_public_task(package)
    require(type(executable) is str and executable, "invalid Codex executable")
    command = shutil.which(executable)
    need(command is not None, "Codex CLI is unavailable")
    limits = task["limits"]
    seconds = limits.get("seconds")
    require(seconds in (600, 1200), "invalid task time limit")
    root = _workspace_path(workspace)
    need(not root.exists(), "task workspace already exists")
    try:
        root.mkdir(parents=True, mode=0o700)
        for relative, raw in task["files"].items():
            target = root.joinpath(*relative.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            need(root in target.resolve(strict=False).parents, "task file escaped workspace")
            target.write_bytes(raw)
    except OSError as exc:
        raise Hold("task workspace setup failed") from exc

    prompt = (
        task["prompt"]
        + "\n\nTime limit: "
        + str(seconds)
        + " seconds. Work only in the provided workspace and leave your completed changes there."
    )
    response_path = root.parent / (root.name + ".codex-response.txt")
    events_path = root.parent / (root.name + ".codex-events.jsonl")
    errors_path = root.parent / (root.name + ".codex-stderr.txt")
    args = [
        command,
        "exec",
        "--ephemeral",
        "--sandbox",
        "workspace-write",
        "--no-subagents",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--cd",
        str(root),
        "--output-last-message",
        str(response_path),
        "--json",
        prompt,
    ]
    started = time.monotonic_ns()
    timed_out = False
    child_env = os.environ.copy()
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    child_env["PYTEST_ADDOPTS"] = "-p no:cacheprovider"
    try:
        with events_path.open("wb") as output, errors_path.open("wb") as errors:
            process = subprocess.Popen(
                args,
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=errors,
                env=child_env,
                start_new_session=True,
            )
            try:
                exit_code = process.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                exit_code = process.returncode
    except OSError as exc:
        raise Hold("Codex process could not start") from exc
    ended = time.monotonic_ns()

    model = None
    usage = None
    try:
        for line in events_path.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            if type(event) is dict and type(event.get("model")) is str:
                model = event["model"]
            payload = event.get("payload") if type(event) is dict else None
            if type(payload) is dict and type(payload.get("model")) is str:
                model = payload["model"]
            if (
                type(event) is dict
                and event.get("type") == "turn.completed"
                and type(event.get("usage")) is dict
            ):
                usage = event["usage"]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        model = None

    return {
        "run_id": key("codex-diagnostic-run", [task["task_id"], started, ended]),
        "task_id": task["task_id"],
        "budget_id": task["budget_id"],
        "tier": task["tier"],
        "time_limit_seconds": seconds,
        "started_monotonic_ns": started,
        "ended_monotonic_ns": ended,
        "elapsed_ns": ended - started,
        "timed_out": timed_out,
        "exit_code": exit_code,
        "model": model,
        "usage": usage,
        "workspace": str(root),
        "response_path": str(response_path) if response_path.exists() else None,
        "events_path": str(events_path),
        "stderr_path": str(errors_path),
        "qualification": "diagnostic_only",
    }


def run_source_codex_diagnostic(task, workspace, *, executable="codex", policy=None):
    """Run a local agent on an actual upstream repair reconstructed as a task."""
    from .source_tasks import write_source_task

    require(type(task) is dict and type(task.get("source")) is dict)
    require(type(executable) is str and executable, "invalid Codex executable")
    command = shutil.which(executable)
    need(command is not None, "Codex CLI is unavailable")
    source = task["source"]
    limits = source["limits"]
    seconds = limits["seconds"]
    require(seconds in (600, 1200), "invalid source task time limit")
    root = _workspace_path(workspace)
    need(not root.exists(), "task workspace already exists")
    write_source_task(task, root)

    prompt = (
        task["prompt"]
        + "\n\nTime limit: "
        + str(seconds)
        + " seconds. Work only in the provided workspace. Do not edit tests, project metadata, "
        "or unrelated files. Leave your completed changes there."
    )
    response_path = root.parent / (root.name + ".codex-response.txt")
    events_path = root.parent / (root.name + ".codex-events.jsonl")
    errors_path = root.parent / (root.name + ".codex-stderr.txt")
    args = [
        command,
        "exec",
        "--ephemeral",
        "--sandbox",
        "workspace-write",
        "--no-subagents",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--cd",
        str(root),
        "--output-last-message",
        str(response_path),
        "--json",
        prompt,
    ]
    if policy is not None:
        from .h5_study import POLICY

        require(policy == POLICY, "unknown development agent configuration")
        args[2:2] = [
            "--ignore-user-config",
            "--model",
            policy["model"],
            "--effort",
            policy["effort"],
        ]
        args[-1] += (
            " The workspace contains source only. Work from these files alone. "
            "Do not access other folders, search upstream history, or install packages. "
            "Leave just the source edits. Verification runs separately."
        )
    started = time.monotonic_ns()
    timed_out = False
    child_env = os.environ.copy()
    if policy is not None:
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"):
            child_env.pop(name, None)
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    child_env["PYTEST_ADDOPTS"] = "-p no:cacheprovider"
    try:
        with events_path.open("wb") as output, errors_path.open("wb") as errors:
            process = subprocess.Popen(
                args,
                cwd=root,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=errors,
                env=child_env,
                start_new_session=True,
            )
            try:
                exit_code = process.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                exit_code = process.returncode
    except OSError as exc:
        raise Hold("Codex process could not start") from exc
    ended = time.monotonic_ns()

    model = None
    usage = None
    try:
        for line in events_path.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            if type(event) is dict and type(event.get("model")) is str:
                model = event["model"]
            payload = event.get("payload") if type(event) is dict else None
            if type(payload) is dict and type(payload.get("model")) is str:
                model = payload["model"]
            if (
                type(event) is dict
                and event.get("type") == "turn.completed"
                and type(event.get("usage")) is dict
            ):
                usage = event["usage"]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        model = None

    return {
        "run_id": key("source-codex-run", [task["task_id"], started, ended]),
        "task_id": task["task_id"],
        "budget_id": key("source-task-budget", [task["task_id"], limits]),
        "tier": source["complexity_tier"],
        "time_limit_seconds": seconds,
        "started_monotonic_ns": started,
        "ended_monotonic_ns": ended,
        "elapsed_ns": ended - started,
        "timed_out": timed_out,
        "exit_code": exit_code,
        "model": model,
        "usage": usage,
        "workspace": str(root),
        "response_path": str(response_path) if response_path.exists() else None,
        "events_path": str(events_path),
        "stderr_path": str(errors_path),
        "qualification": "diagnostic_only",
    }
