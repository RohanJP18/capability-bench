"""Portable one-application Harbor 1.4 task compiler and independent control runner.

Materialize with python -m experiments.full_application_rl.portable export FAMILY INDEX ROOT.
Run controls with ...portable controls DESTINATION [--workers 1|2]. Both refuse overwrite.
"""

import argparse
import hashlib
import inspect
import json
import os
import re
import shutil
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.capability_training.rollouts import harbor
from experiments.coding_rl_v2.package import IMAGE, SOLVE, TEST, digest, manifest, raw, tree_hash

from . import sandbox
from .core import validate
from .generation import factory as f

CONFIG = """schema_version = "1.4"
artifacts = ["/app"]

[task]
name = "local/v8-{name}"

[metadata]
category = "software-engineering"
language = "python"

[agent]
timeout_sec = 300.0

[verifier]
environment_mode = "separate"
timeout_sec = 120.0

[environment]
build_timeout_sec = 300.0
cpus = 1
memory_mb = 512
"""

CONTRACT = """
## Submission

Repair the existing Python modules in /app. Only /app is transferred to a separate
grader. The worker must use the Python 3.12 standard library. Run python -B worker.py
from /app. Each request is independent. Read UTF-8 JSON Lines and emit exactly one
JSON result per line, in order, with matching JSON types. Duplicate keys, nonfinite
numbers, extra output and missing answers fail. A single read-only worker invocation
must pass the complete batch. Run as one process. The worker has 4 CPU seconds,
7 seconds elapsed and at most 262144 stdout bytes. No network access is available.
"""

# The child sees only stdin and the application. The supervisor owns /tests and the log.
PREAMBLE = """import json
import math
import os
import resource
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
"""

SUPERVISOR = r"""
def restrict():
    for limit, n in [(resource.RLIMIT_CORE, 0), (resource.RLIMIT_NOFILE, 64),
                     (resource.RLIMIT_FSIZE, 262145), (resource.RLIMIT_NPROC, 1)]:
        resource.setrlimit(limit, (n, n))
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))


def grade():
    data = json.loads(Path('/tests/fixtures.json').read_bytes())
    cases, expected = data['cases'], data['expected']
    if not cases or len(cases) != len(expected):
        raise RuntimeError('broken fixtures')
    payload = ''.join(raw(q) + '\n' for q in cases).encode()
    with tempfile.TemporaryFile() as stream:
        with subprocess.Popen(
            [sys.executable, '-B', 'worker.py'], cwd='/app', stdin=subprocess.PIPE,
            stdout=stream, stderr=subprocess.DEVNULL, start_new_session=True,
            user=65534, group=65534, extra_groups=[], preexec_fn=restrict,
            env={'LANG':'C.UTF-8','PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},
        ) as proc:
            try:
                proc.communicate(input=payload, timeout=7)
            except subprocess.TimeoutExpired:
                return 0, 'deadline'
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if proc.returncode == -signal.SIGKILL:
                raise RuntimeError('unexplained termination')
            if proc.returncode:
                return 0, 'worker-exit'
        stream.seek(0)
        out = stream.read(262145)
    if len(out) > 262144:
        return 0, 'oversize'
    try:
        passed = score(expected, out.decode('utf8'))
    except UnicodeDecodeError:
        return 0, 'invalid-utf8'
    return passed, 'pass' if passed else 'mismatch'


if __name__ == '__main__':
    reward, reason = grade()
    print('application-verdict', reason, flush=True)
    Path('/logs/verifier/reward.txt').write_text(str(reward) + '\n')
"""


def _verifier():
    functions = (raw, sandbox.strict, sandbox.finite, sandbox.score)
    return "\n".join([PREAMBLE, *(inspect.getsource(func) for func in functions), SUPERVISOR])


def _write(path, content):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as out:
        out.write(content.encode())


def export(t, destination):
    """Write one complete task, including solution and private tests outside environment/."""
    root = Path(destination)
    public = f.expose(t)
    reference = f.apply(t, 0)
    validate(public.files)
    validate(reference)
    if not (
        re.fullmatch(r"[a-z]+-\d{3}", t["id"])
        and "worker.py" in public.files
        and len(t["cases"]) == len(t["expected"]) > 0
        and len(raw(t["expected"]).encode()) <= 262144
    ):
        raise ValueError("invalid task")
    fixtures = raw(dict(cases=t["cases"], expected=t["expected"]))
    files = {
        "task.toml": CONFIG.format(name=t["id"]),
        "instruction.md": public.ticket + "\n" + CONTRACT,
        "environment/Dockerfile": f"FROM {IMAGE}\nWORKDIR /app\nCOPY app/ /app/\n",
        "environment/docker-compose.yaml": harbor.OVERLAY,
        "solution/solve.sh": SOLVE,
        "tests/check.py": _verifier(),
        "tests/test.sh": TEST,
        "tests/fixtures.json": fixtures + "\n",
    }
    for role, app in (("environment", public.files), ("solution", reference)):
        for name, text in app.items():
            files[f"{role}/app/{name}"] = text
    root.mkdir(exist_ok=False, parents=True)
    for filename, body in files.items():
        _write(root / filename, body)
    return tree_hash(root)


def _app_id(files):
    return digest({n: hashlib.sha256(code.encode()).hexdigest() for n, code in files.items()})


def stage(t, source, root, mask):
    """The CLI loads a solution-free task and uploads only changed public files."""
    staged = root / "task"
    shutil.copytree(source, staged, ignore=shutil.ignore_patterns("solution"))
    public = f.apply(t, 7)
    app = f.apply(t, mask)
    validate(app)
    if tree_hash(staged / "environment/app") != _app_id(public):
        raise ValueError("starter drift")
    submit = root / "submission"
    submit.mkdir()
    for filename, text in app.items():
        if text != public[filename]:
            _write(submit / filename, text)
    plugin = root / "plugin"
    plugin.mkdir()
    shutil.copyfile(Path(harbor.__file__).with_name("harbor_agent.py"), plugin / "harbor_agent.py")
    return dict(
        source=tree_hash(source),
        staged=tree_hash(staged),
        plugin=tree_hash(plugin),
        submission=tree_hash(submit),
        app=_app_id(app),
    )


def _read(path):
    return json.loads(path.read_bytes())


def receipt(root, app, checksum):
    """Accept one completed trial only when Harbor and the artifact agree."""
    job = root / "jobs/replay"
    (result,) = job.glob("*/result.json")
    trial = result.parent
    info = _read(result)
    summary = _read(job / "result.json")
    stats = summary["stats"]
    if not (
        summary["n_total_trials"] == stats["n_completed_trials"] == 1
        and stats["n_errored_trials"] == stats["n_retries"] == 0
        and info["agent_info"]["name"] == "patch-replay"
        and info["agent_info"]["model_info"] is None
        and info["verifier_environment_mode"] == "separate"
        and info["exception_info"] is None
        and info["reward_valid"] is True
        and info["task_checksum"] == checksum
    ):
        raise ValueError("invalid trial")
    artifacts = _read(trial / "artifacts/manifest.json")
    transferred = tree_hash(trial / "artifacts/app")
    if transferred != app or not any(
        item["source"] == "/app"
        and item["destination"] == "artifacts/app"
        and item["status"] == "ok"
        for item in artifacts
    ):
        raise ValueError("artifact mismatch")
    reward = info["verifier_result"]["rewards"]["reward"]
    verdict = trial / "verifier/test-stdout.txt"
    if not (
        type(reward) in (float, int)
        and reward in (0, 1)
        and (trial / "verifier/reward.txt").read_bytes().strip() == str(int(reward)).encode()
    ):
        raise ValueError("reward mismatch")
    reason = "pass" if reward else "mismatch"
    if f"application-verdict {reason}" not in verdict.read_text(encoding="utf8").splitlines():
        raise ValueError("unexpected verifier diagnostic")
    return dict(
        reward=int(reward),
        reason=reason,
        artifact=transferred,
        result=result.relative_to(root).as_posix(),
        result_sha256=hashlib.sha256(result.read_bytes()).hexdigest(),
        verifier_mode="separate",
        retries=0,
    )


def trial(t, source, root, mode, mask, identity):
    root.mkdir(parents=True)
    ev = dict(
        task=t["id"],
        mode=mode,
        mask=mask,
        expected=int(mask != 7),
        reward=None,
        harbor=harbor.VERSION,
        image=IMAGE,
        agent="patch-replay",
        command=["harbor", *harbor.COMMAND],
    )
    start = time.monotonic()
    try:
        ev.update(stage(t, source, root, mask))
        if ev["source"] != identity:
            raise ValueError("source drift")
        env = harbor._env(root)
        docker = Path(env["PATH"].split(os.pathsep)[0]) / "docker.exe"
        opts = dict(env=env, cwd=root, stdin=subprocess.DEVNULL, capture_output=True)

        def query(*args):
            return subprocess.run(args, timeout=60, check=True, **opts).stdout.decode().strip()

        if query(harbor.CLI, "--version") != harbor.VERSION:
            raise ValueError("wrong Harbor version")
        if query(docker, "image", "inspect", IMAGE, "--format", "{{.Os}}") != "linux":
            raise ValueError("base image unavailable")
        script = "from harbor.models.task.task import Task;print(Task('task').checksum)"
        ev["checksum"] = query(harbor.CLI.with_name("python.exe"), "-I", "-B", "-c", script)
        if not re.fullmatch("[a-f0-9]{64}", ev["checksum"]):
            raise ValueError("invalid task checksum")
        proc = subprocess.run([harbor.CLI, *harbor.COMMAND], timeout=300, **opts)
        ev["exit"] = proc.returncode
        if proc.returncode:
            raise ValueError("Harbor failure")
        if ev["staged"] != tree_hash(root / "task"):
            raise ValueError("staging drift")
        ev.update(receipt(root, ev["app"], ev["checksum"]))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
        ev.update(reason="infrastructure", error=type(exc).__name__)
    ev["seconds"] = round(time.monotonic() - start, 3)
    ev["ok"] = ev["reward"] == ev["expected"]
    _write(root / "receipt.json", json.dumps(ev, indent=2, sort_keys=True) + "\n")
    print(t["id"], mode, ev["reason"], ev["reward"], ev["seconds"], flush=True)
    return ev


def _family(root, name):
    t = f.get(name, 0)
    source = root / "tasks" / t["id"]
    identity = export(t, source)
    rows = []
    for mode, mask in (("nop", 7), ("reference", 0), ("alternate", 8)):
        row = trial(t, source, root / "runs" / name / mode, mode, mask, identity)
        rows.append(row)
        if not row["ok"]:
            break
    return dict(
        id=t["id"],
        source=identity,
        private=digest(t),
        cases=len(t["cases"]),
        files=manifest(source),
        runs=rows,
        ok=len(rows) == 3
        and all(r["ok"] for r in rows)
        and len({r["staged"] for r in rows}) == len({r["checksum"] for r in rows}) == 1
        and len({r["artifact"] for r in rows}) == 3,
    )


def controls(destination, workers=1):
    if workers not in (1, 2):
        raise ValueError("choose one or two workers")
    root = Path(destination).resolve()
    root.mkdir(parents=True)
    start = time.monotonic()
    # Parallelize across distinct task/image names only. Each family's submissions run serially.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        families = list(pool.map(lambda name: _family(root, name), f.SPLITS))
    rows = [r for family in families for r in family["runs"]]
    summary = dict(
        families=families,
        workers=workers,
        count=len(rows),
        passed=sum(r["ok"] for r in rows),
        reasons=Counter(r["reason"] for r in rows),
        ok=all(f["ok"] for f in families),
        seconds=round(time.monotonic() - start, 3),
    )
    _write(root / "summary.json", json.dumps(summary, indent=2, sort_keys=True) + "\n")
    if not summary["ok"]:
        raise ValueError("control gate failed")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    materialize = sub.add_parser("export")
    materialize.add_argument("family", choices=f.SPLITS)
    materialize.add_argument("index", type=int)
    materialize.add_argument("destination", type=Path)
    audit = sub.add_parser("controls")
    audit.add_argument("destination", type=Path)
    audit.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = cli.parse_args()
    if args.action == "export":
        print(export(f.get(args.family, args.index), args.destination))
    else:
        print(controls(args.destination, args.workers)["passed"], "checks passed")


if __name__ == "__main__":
    main()
