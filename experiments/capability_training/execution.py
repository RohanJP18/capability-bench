"""One clean Docker container for each distinct submitted program. No host execution."""

import hashlib
import inspect
import json
import os
import re
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.coding_rl_v2.harness import finite, strict
from experiments.coding_rl_v2.package import IMAGE, digest, raw

from .pilot import ROOT

# The stdout file and code are entirely inside a fresh disposable container.
# Expected answers and source of the grader remain in a separate host process.
ENTRY = """import sys,json
sys.path.insert(0,'/tmp/app')
import worker
print(json.dumps([worker.solve(r) for r in json.load(sys.stdin)],allow_nan=False))
"""
SUPERVISOR = """import sys,json,tempfile,subprocess,os,resource,pathlib,signal
payload=json.load(sys.stdin)
d=pathlib.Path('/tmp/app')
d.mkdir()
for name,code in payload['files'].items():
    (d/name).write_text(code)
def limit():
    for k,n in ((resource.RLIMIT_FSIZE,131072),(resource.RLIMIT_CPU,2),
                (resource.RLIMIT_NPROC,1),(resource.RLIMIT_NOFILE,32),
                (resource.RLIMIT_CORE,0)):
        resource.setrlimit(k,(n,n+1 if k==resource.RLIMIT_CPU else n))
with tempfile.TemporaryFile() as stream:
    try:
        r=subprocess.run([sys.executable,'-I','-B','-c',sys.argv[1]],
            input=json.dumps(payload['cases']).encode(),stdout=stream,
            stderr=subprocess.DEVNULL,timeout=4,user=65534,group=65534,extra_groups=[],
            env={'LANG':'C.UTF-8'},cwd=d,preexec_fn=limit)
    except subprocess.TimeoutExpired:
        sys.exit(21)
    if r.returncode:
        if r.returncode==-signal.SIGXCPU:
            sys.exit(21)
        sys.exit(22 if r.returncode==-signal.SIGKILL else 20)
    stream.seek(0)
    sys.stdout.buffer.write(stream.read(131072))
"""


def repair(t, line):
    if (
        not isinstance(line, str)
        or not line.strip()
        or any(c in line for c in "\r\n\0")
        or len(line) > 768
    ):
        raise ValueError("one nonempty Python line required")
    files = t["files"].copy()
    if any(not re.fullmatch(r"[a-zA-Z_]\w*\.py", n) for n in files):
        raise RuntimeError("unsafe task")
    src = files[t["target"]].splitlines()
    (i,) = [j for j, x in enumerate(src) if x.strip() == t["old"]]
    src[i] = src[i][: len(src[i]) - len(src[i].lstrip())] + line.strip()
    files[t["target"]] = "\n".join(src) + "\n"
    return files


def request(t, line):
    return {"files": repair(t, line), "cases": t["cases"]}


IMPLEMENTATION = digest(
    [
        Path(__file__).read_text(encoding="utf8"),
        *[inspect.getsource(f) for f in (finite, strict, raw)],
    ]
)


def key(t, line):
    return digest([IMAGE, IMPLEMENTATION, ENTRY, SUPERVISOR, t, line])


def judge(expected, out):
    try:
        obj = json.loads(
            out.decode("utf8"), object_pairs_hook=strict, parse_float=finite, parse_constant=finite
        )
        return int(raw(obj) == raw(expected))
    except (ValueError, RecursionError):
        return 0


def docker(t, line):
    try:
        payload = request(t, line)
    except ValueError:
        return dict(reward=0, reason="format")
    # Syntax is checked inside Docker, including for broken proposals.
    exe = Path(os.environ["LOCALAPPDATA"]) / "Programs/DockerDesktop/resources/bin/docker.exe"
    cfg = (ROOT / "empty-docker").resolve()
    cfg.mkdir(parents=True, exist_ok=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"WINDIR", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "PATH"}
    }
    env.update(
        DOCKER_CONFIG=str(cfg),
        DOCKER_CLI_HINTS="false",
        DOCKER_CLI_DISABLE_ANALYTICS="1",
        DOCKER_HOST="npipe:////./pipe/docker_engine_linux",
    )
    command = [
        exe,
        "run",
        "--rm",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--cap-add=SETUID",
        "--cap-add=SETGID",
        "--security-opt=no-new-privileges",
        "--memory=160m",
        "--memory-swap=160m",
        "--pids-limit=16",
        "--cpus=1",
        "--tmpfs",
        "/tmp:rw,size=8m,nosuid,nodev,noexec",
        "-i",
        IMAGE,
        "python",
        "-I",
        "-B",
        "-c",
        SUPERVISOR,
        ENTRY,
    ]
    t0 = time.monotonic()
    try:
        r = subprocess.run(
            command, input=raw(payload).encode(), capture_output=True, env=env, timeout=55
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return dict(reward=None, reason=type(exc).__name__)
    result = dict(elapsed=time.monotonic() - t0, exit=r.returncode)
    if r.returncode:
        if r.returncode in (20, 21):
            return dict(
                result, reward=0, reason="candidate_exit" if r.returncode == 20 else "deadline"
            )
        return dict(
            result,
            reward=None,
            reason="infrastructure",
            diagnosis=r.stderr[:160].decode(errors="replace"),
        )
    reward = judge(t["expected"], r.stdout)
    return dict(
        result,
        reward=reward,
        reason="pass" if reward else "mismatch",
        stdout_sha256=hashlib.sha256(r.stdout).hexdigest(),
    )


class Grader:
    """Cache deterministic execution only; separately sampled policy actions remain observable."""

    def __init__(self, root=ROOT, workers=5):
        self.db = sqlite3.connect(root / "grades.sqlite", timeout=120)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS checks(
          id INTEGER PRIMARY KEY, cachekey TEXT, task TEXT, line TEXT, reward INTEGER,
          evidence TEXT)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS bykey ON checks(cachekey)")
        self.workers = workers

    def many(self, items, refresh=False):
        cache = {}
        todo = {}
        keys = []
        for t, line in items:
            k = key(t, line)
            keys.append(k)
            if k in cache or k in todo:
                continue
            row = self.db.execute(
                "SELECT evidence FROM checks WHERE cachekey=? "
                "AND reward IS NOT NULL ORDER BY id DESC LIMIT 1",
                (k,),
            ).fetchone()
            if row and not refresh:
                cache[k] = json.loads(row[0])
            else:
                todo[k] = (t, line)
        if todo:
            with ThreadPoolExecutor(self.workers) as pool:
                pending = list(todo.items())
                for offset in range(0, len(pending), 2 * self.workers):
                    block = pending[offset : offset + 2 * self.workers]
                    jobs = [pool.submit(docker, *v) for k, v in block]
                    for (k, (t, line)), f in zip(block, jobs, strict=True):
                        ev = f.result()
                        cache[k] = ev
                        with self.db:
                            self.db.execute(
                                "INSERT INTO checks VALUES(NULL,?,?,?,?,?)",
                                (k, t["id"], line, ev["reward"], raw(ev)),
                            )
        return [dict(cache[k], grade_key=k, from_cache=todo.pop(k, None) is None) for k in keys]
