"""Replay a previously generated patch in Harbor. Each call grades one existing sample."""

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from experiments.coding_rl_v2.package import IMAGE, digest, manifest, tree_hash

TOOLS = Path(__file__).resolve().parents[3] / "results/coding-rl-v2/harbor-tools"
CLI = TOOLS / ".venv/Scripts/harbor.exe"
VERSION = "0.28.0"
FROZEN = {
    "task-1": "42ae7eba9a37fc4c210b4a310ede34a975653fa9029a052accf31a9ba85e6c5b",
    "task-2": "9f1a917894da5357bb0e27897d6177615faae0dbea0ea57e8829f5cb2d60d8c3",
}
# Harbor 0.28.0 checksum of each staged task from the nop1 and ref2 control runs.
# The patch lives outside the task, so this identity stays fixed across submissions.
STAGED_CHECKSUM = {
    "task-1": "1a5dfded975193b44e9652505c2aab8dabfdc731a07d401fe5467390fd9908da",
    "task-2": "45098bd83dca20b680734414ad008b2311da7baf5845b6b808b4e2e3b34809cb",
}
# The frozen tasks have no tests image. Both roles inherit environment/docker-compose.yaml.
OVERLAY = """services:
  main:
    image: ${MAIN_IMAGE_NAME}
    network_mode: none
    build:
      network: none
    pids_limit: 64
    security_opt:
      - no-new-privileges:true
"""
COMMAND = [
    "run",
    "--path",
    "task",
    "--agent",
    "harbor_agent:PatchReplay",
    "--env",
    "docker",
    "--jobs-dir",
    "jobs",
    "--job-name",
    "replay",
    "--n-concurrent",
    "1",
    "--n-attempts",
    "1",
    "--max-retries",
    "0",
    "--cpus",
    "limit",
    "--memory",
    "limit",
    "--override-cpus",
    "1",
    "--quiet",
]


class Rejected(ValueError):
    """Only use fixed, non-sensitive reason codes."""


def _stage(task: Path, edits: dict[str, str], root: Path) -> dict:
    if task.name not in FROZEN or any(
        p.is_symlink() or p.is_junction() for p in (task, *task.rglob("*"))
    ):
        raise Rejected("task_mismatch")
    source = manifest(task)
    if digest(source) != FROZEN[task.name]:
        raise Rejected("task_mismatch")
    prefix = "environment/app/"
    expected = {k.removeprefix(prefix): v for k, v in source.items() if k.startswith(prefix)}
    if type(edits) is not dict or any(
        key not in expected or type(body) is not str for key, body in edits.items()
    ):
        raise Rejected("invalid_submission")

    # No reference answer, candidate or secret enters the Docker build context.
    staged = root / "task"
    for name, fingerprint in source.items():
        if name.startswith("solution/"):
            continue
        data = (task / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != fingerprint:
            raise Rejected("task_mismatch")
        target = staged / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (staged / "environment/docker-compose.yaml").write_bytes(OVERLAY.encode())
    (root / "submission").mkdir()
    for name, body in edits.items():
        data = body.encode()
        (root / "submission" / name).write_bytes(data)
        expected[name] = hashlib.sha256(data).hexdigest()
    (root / "plugin").mkdir()
    shutil.copyfile(Path(__file__).with_name("harbor_agent.py"), root / "plugin/harbor_agent.py")
    return {
        "task": task.name,
        "source": digest(source),
        "staged": tree_hash(staged),
        "plugin": tree_hash(root / "plugin"),
        "submission": tree_hash(root / "submission"),
        "app": digest(expected),
    }


def _env(root: Path) -> dict[str, str]:
    """Use the V2 launcher allowlist with an isolated, credential-free Docker profile."""
    desktop = Path(os.environ["LOCALAPPDATA"]) / "Programs/DockerDesktop/resources"
    win = Path(os.environ["SystemRoot"])
    profile = root / "profile"
    for sub in ["docker", "tmp", "app", "local"]:
        (profile / sub).mkdir(parents=True)
    config = {"cliPluginsExtraDirs": [str(desktop / "cli-plugins")]}
    (profile / "docker/config.json").write_text(json.dumps(config), encoding="utf8")
    return {
        "PATH": os.pathsep.join(map(str, [desktop / "bin", win / "System32", win, CLI.parent])),
        "SystemRoot": str(win),
        "WINDIR": str(win),
        "ComSpec": str(win / "System32/cmd.exe"),
        "PATHEXT": ".COM;.EXE;.BAT;.CMD",
        "SystemDrive": win.drive,
        "HOME": str(profile),
        "USERPROFILE": str(profile),
        "APPDATA": str(profile / "app"),
        "LOCALAPPDATA": str(profile / "local"),
        "TEMP": str(profile / "tmp"),
        "TMP": str(profile / "tmp"),
        "DOCKER_CONFIG": str(profile / "docker"),
        "DOCKER_HOST": "npipe:////./pipe/docker_engine_linux",
        "DOCKER_CLI_HINTS": "false",
        "DOCKER_CLI_OTEL_EXPORTER_OTLP_ENDPOINT": "",
        "DOCKER_CLI_DISABLE_ANALYTICS": "1",
        "COMPOSE_PARALLEL_LIMIT": "1",
        "COMPOSE_DISABLE_ENV_FILE": "1",
        "PYTHONPATH": str(root / "plugin"),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHON_DOTENV_DISABLED": "1",
        "HARBOR_TELEMETRY": "0",
        "DO_NOT_TRACK": "1",
        "AWS_EC2_METADATA_DISABLED": "true",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        "NO_COLOR": "1",
    }


def _receipt(root: Path, app: str, task: str) -> dict:
    job = root / "jobs/replay"
    (result,) = job.glob("*/result.json")
    trial = result.parent
    summary = json.loads((job / "result.json").read_bytes())
    stats = summary["stats"]
    raw = json.loads(result.read_bytes())
    if not (
        summary["n_total_trials"] == stats["n_completed_trials"] == 1
        and stats["n_errored_trials"] == stats["n_retries"] == 0
        and raw["agent_info"]["name"] == "patch-replay"
        and raw["agent_info"]["model_info"] is None
        and raw["verifier_environment_mode"] == "separate"
        and raw["exception_info"] is None
        and raw["reward_valid"] is True
        and raw["task_checksum"] == STAGED_CHECKSUM[task]
    ):
        raise Rejected("invalid_trial")
    artifacts = json.loads((trial / "artifacts/manifest.json").read_bytes())
    if (
        not any(
            f["source"] == "/app" and f["destination"] == "artifacts/app" and f["status"] == "ok"
            for f in artifacts
        )
        or tree_hash(trial / "artifacts/app") != app
    ):
        raise Rejected("artifact_mismatch")
    reward = raw["verifier_result"]["rewards"]["reward"]
    if (
        type(reward) not in (int, float)
        or reward not in (0, 1)
        or (trial / "verifier/reward.txt").read_bytes().strip() != str(int(reward)).encode()
    ):
        raise Rejected("invalid_reward")
    return {
        "reward": int(reward),
        "reason": "graded",
        "result": result.relative_to(root).as_posix(),
        "checksum": raw["task_checksum"],
        "verifier_mode": "separate",
        "retries": 0,
    }


def run(task: Path, edits: dict[str, str], root: Path) -> dict:
    """One fresh local Harbor job, no retries. Uncertain outcomes always have null reward."""
    start = time.monotonic()
    report = {"reward": None, "agent": "patch-replay", "command": ["harbor", *COMMAND]}
    try:
        root = root.resolve()
        root.mkdir(parents=True)
        report.update(_stage(task, edits, root))
        env = _env(root)
        docker = Path(env["PATH"].split(os.pathsep)[0]) / "docker.exe"
        options = dict(env=env, cwd=root, stdin=subprocess.DEVNULL, capture_output=True)

        def query(*cmd):
            return subprocess.run(cmd, **options, timeout=45, check=True).stdout.decode().strip()

        if query(CLI, "--version") != VERSION:
            raise Rejected("harbor_version")
        if query(docker, "image", "inspect", IMAGE, "--format", "{{.Os}}") != "linux":
            raise Rejected("base_image")
        report.update(harbor=VERSION, image=IMAGE)
        proc = subprocess.run([CLI, *COMMAND], **options, timeout=300)
        report["exit"] = proc.returncode
        if proc.returncode:
            raise Rejected("harbor_exit")
        if tree_hash(root / "task") != report["staged"]:
            raise Rejected("staging_mismatch")
        report.update(_receipt(root, report["app"], task.name))
    except Rejected as exc:
        report["reason"] = str(exc)
    except FileExistsError:
        report["reason"] = "root_exists"
    except subprocess.TimeoutExpired:
        report["reason"] = "launcher_timeout"
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        report["reason"] = f"infrastructure_{type(exc).__name__}"
    return {**report, "seconds": round(time.monotonic() - start, 3)}
