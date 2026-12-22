"""Disposable worker. Inputs and files travel over stdin. No verifier answers enter."""

import json
import os
import subprocess
import time
from pathlib import Path

from experiments.coding_rl_v2.harness import finite, strict
from experiments.coding_rl_v2.package import IMAGE, raw

from .core import ROOT, validate

BOOT = r"""import sys,pathlib,json,subprocess,resource,tempfile,signal
p=json.load(sys.stdin)
d=pathlib.Path('/tmp/app')
d.mkdir(mode=0o755)
for k,v in p['files'].items():
    (d/k).write_text(v,encoding='utf8')
def limit():
    for k,n in [(resource.RLIMIT_NOFILE,64),(resource.RLIMIT_FSIZE,262144),
                (resource.RLIMIT_CORE,0),(resource.RLIMIT_NPROC,12)]:
        resource.setrlimit(k,(n,n))
    resource.setrlimit(resource.RLIMIT_CPU,(4,5))
with tempfile.TemporaryFile() as fp:
    try:
        args=([sys.executable,'-B','worker.py'] if p['cmd']=='test'
              else ['/bin/sh','-c',p['cmd'][4:]])
        q=subprocess.run(args,input=p['data'].encode(),user=65534,group=65534,extra_groups=[],
            env={'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','HOME':'/tmp'},cwd=d,
            preexec_fn=limit,stdout=fp,stderr=subprocess.STDOUT if p['debug']
            else subprocess.DEVNULL,timeout=7)
    except subprocess.TimeoutExpired:
        sys.exit(21)
    fp.seek(0)
    sys.stdout.buffer.write(fp.read(262144))
    if q.returncode==-signal.SIGKILL:sys.exit(22)
    if q.returncode==-signal.SIGXCPU:sys.exit(21)
    if q.returncode:sys.exit(20)
"""


def flags():
    return [
        "--rm",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--cap-add=SETUID",
        "--cap-add=SETGID",
        "--security-opt=no-new-privileges",
        "--memory=256m",
        "--memory-swap=256m",
        "--pids-limit=24",
        "--cpus=1",
        "--tmpfs",
        "/tmp:rw,size=12m,nosuid,nodev,noexec",
        "-i",
    ]


def launch(code, payload, timeout=60):
    docker = Path(os.environ["LOCALAPPDATA"]) / "Programs/DockerDesktop/resources/bin/docker.exe"
    cfg = (ROOT / "docker-profile").resolve()
    cfg.mkdir(parents=True, exist_ok=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMDRIVE", "WINDIR", "SYSTEMROOT", "TEMP", "TMP", "PATH"}
    }
    env.update(
        DOCKER_CONFIG=str(cfg),
        DOCKER_HOST="npipe:////./pipe/docker_engine_linux",
        DOCKER_CLI_HINTS="false",
        DOCKER_CLI_DISABLE_ANALYTICS="1",
    )
    return subprocess.run(
        [docker, "run", *flags(), IMAGE, "python", "-I", "-B", "-c", code],
        input=raw(payload).encode(),
        capture_output=True,
        env=env,
        timeout=timeout,
    )


def execute(files, cmd, requests, *, debug=True):
    validate(files)
    if cmd != "test" and not cmd.startswith("run "):
        raise ValueError("invalid execution")
    payload = dict(files=files, cmd=cmd, data="".join(raw(q) + "\n" for q in requests), debug=debug)
    start = time.monotonic()
    try:
        r = launch(BOOT, payload)
    except (OSError, subprocess.SubprocessError) as exc:
        return dict(status="infrastructure", output=type(exc).__name__)
    status = {0: "executed", 20: "candidate_exit", 21: "deadline"}.get(
        r.returncode, "infrastructure"
    )
    return dict(
        status=status,
        exit=r.returncode,
        output=r.stdout.decode("utf8", errors="replace" if debug else "backslashreplace")
        if status != "infrastructure"
        else "worker unavailable",
        elapsed=time.monotonic() - start,
        valid_utf8=valid(r.stdout),
    )


def valid(data):
    try:
        data.decode()
        return True
    except UnicodeDecodeError:
        return False


def score(expected, text):
    try:
        lines = text.removesuffix("\n").split("\n")
        return int(
            len(expected) == len(lines) > 0
            and all(
                raw(a)
                == raw(
                    json.loads(
                        x, object_pairs_hook=strict, parse_constant=finite, parse_float=finite
                    )
                )
                for a, x in zip(expected, lines, strict=True)
            )
        )
    except (RecursionError, ValueError):
        return 0


def grade(files, requests, expected):
    if not requests or len(requests) != len(expected):
        raise ValueError("broken fixtures")
    r = execute(files, "test", requests, debug=False)
    output = r.pop("output")
    status = r.pop("status")
    if status != "executed":
        return dict(r, reason=status, reward=None if status == "infrastructure" else 0)
    ok = score(expected, output) if r["valid_utf8"] else 0
    return dict(r, reason="pass" if ok else "mismatch", reward=ok)
