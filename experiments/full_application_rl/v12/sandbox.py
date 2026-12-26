"""Docker boundary. Every submission is reconstructed from an allowlist of regular files."""

import io
import json
import os
import shutil
import subprocess
import tarfile
import time
import uuid
from pathlib import Path

from .sources import REPOS, ROOT, deps, dump, get, snapshot_id, valid

BASE = "python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b"
DOCKER = shutil.which("docker") or str(
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/DockerDesktop/resources/bin/docker.exe"
)
LOAD = (
    "import tarfile,sys;"
    "tarfile.open(fileobj=sys.stdin.buffer,mode='r|*').extractall('/work',filter='data')"
)
READ = """import os,sys,stat
p=sys.argv[1]
s=os.lstat(p)
assert os.path.realpath(p)=='/work/'+p and stat.S_ISREG(s.st_mode) and s.st_nlink==1
assert s.st_size<=600000
sys.stdout.buffer.write(open(p,'rb').read(600001))"""
LIMIT = """import subprocess,sys
p=subprocess.Popen(sys.argv[1:],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
data=p.stdout.read(12289)
if len(data)>12288:p.kill()
sys.stdout.buffer.write(data[:12288])
sys.exit(p.wait())"""
NATIVE = """import importlib
importlib.invalidate_caches()
import pytest,json,sys
class Log:
    def __init__(self):
        self.tests=[]
        self.passed=[]
        self.failed=[]
    def pytest_collection_finish(self,session):
        self.tests=[i.nodeid for i in session.items]
    def pytest_runtest_logreport(self,report):
        if report.failed:self.failed.append(report.nodeid)
        elif report.when=='call' and report.passed:self.passed.append(report.nodeid)
log=Log()
args=['-q','--tb=short','--disable-warnings','-p','no:cacheprovider',sys.argv[1]]
exitcode=pytest.main(args,plugins=[log])
print('V12RESULT'+json.dumps(dict(code=int(exitcode),tests=sorted(log.tests),
    passed=sorted(log.passed),failed=sorted(log.failed))))
"""


class InfrastructureError(RuntimeError):
    pass


def package(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as archive:
        for name, data in sorted(files.items()):
            if not valid(name):
                raise ValueError("unsafe path")
            if isinstance(data, str):
                data = data.encode()
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    return buf.getvalue()


def call(*args, data=None, timeout=30, check=True):
    try:
        p = subprocess.run([DOCKER, *args], input=data, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InfrastructureError("docker error or timeout") from exc
    if check and p.returncode:
        raise InfrastructureError((p.stderr + p.stdout).decode(errors="replace")[-1200:])
    return p.returncode, p.stdout.decode(errors="replace")


def build():
    files = deps()
    files["Dockerfile"] = f"""FROM {BASE}
COPY deps /deps
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/work:/work/src:/deps
ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HOME=/tmp
USER 65534:65534
WORKDIR /work
"""
    _, out = call(
        "build", "--network=none", "--pull=false", "-q", "-", data=package(files), timeout=150
    )
    image = out.strip().splitlines()[-1]
    if not image.startswith("sha256:"):
        raise InfrastructureError("image identity")
    (ROOT / "image.txt").write_text(image)
    return image


def options(name):
    return [
        "--name",
        name,
        "--rm",
        "--network=none",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--read-only",
        "--user=65534:65534",
        "--cpus=1",
        "--memory=384m",
        "--memory-swap=384m",
        "--pids-limit=48",
        "--tmpfs=/work:rw,size=64m,uid=65534,gid=65534",
        "--tmpfs=/tmp:rw,size=48m,uid=65534,gid=65534",
        "--log-driver=none",
    ]


def image_id():
    return (ROOT / "image.txt").read_text().strip()


def batch(files, script, args=(), timeout=90, *, property_tests=False):
    """Networkless BuildKit execution for pinned inputs and scripted controls only."""
    context = deps(property_tests=True) if property_tests else deps()
    context["input/snapshot.tar.gz"] = package(files)
    context["input/job.py"] = (
        "import sys,tarfile,os\nos.chdir('/tmp/work')\n"
        "with tarfile.open('/input/snapshot.tar.gz') as archive:archive.extractall(filter='data')"
        "\nsys.argv[1:]=" + repr(list(args)) + "\n" + script
    )
    context["Dockerfile"] = f"""FROM {BASE} AS worker
COPY deps /deps
COPY input /input
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/tmp/work:/tmp/work/src:/deps
ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HOME=/tmp
USER 65534:65534
ARG FRESH
RUN --network=none mkdir /tmp/work && python -B /input/job.py > /tmp/report
FROM scratch
COPY --from=worker /tmp/report /out
"""
    try:
        proc = subprocess.run(
            [
                DOCKER,
                "build",
                "--network=none",
                "--build-arg",
                "FRESH=" + uuid.uuid4().hex,
                "--output=type=tar,dest=-",
                "-",
            ],
            input=package(context),
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode:
            raise InfrastructureError(proc.stderr.decode(errors="replace")[-1600:])
        with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as t:
            entry = t.getmember("out")
            if not entry.isfile() or entry.size > 16_000_000:
                raise InfrastructureError("invalid batch output")
            return t.extractfile(entry).read().decode()
    except (OSError, KeyError, subprocess.TimeoutExpired, tarfile.TarError) as exc:
        raise InfrastructureError("batch execution error") from exc


def run(files, script, args=(), timeout=45):
    name = "cap12-" + uuid.uuid4().hex
    try:
        return call(
            "run",
            "-i",
            *options(name),
            image_id(),
            "python",
            "-B",
            "-c",
            LOAD + "\n" + script,
            *args,
            data=package(files),
            timeout=timeout,
        )[1]
    except InfrastructureError:
        call("rm", "-f", name, check=False)
        raise


def public_tree(tree):
    return {
        p: v
        for p, v in tree.items()
        if valid(p)
        and not p.startswith((".", "docs/", "bench/", "setup.py"))
        and "tests" not in p.split("/")
        and not p.split("/")[-1].startswith(("test_", "conftest."))
    }


def source(repo, fixed=False):
    tree = get(repo, fixed)
    if repo == "humanize":
        tree["src/humanize/_version.py"] = '__version__ = "4.11.0"\n'
    return tree


def native(repo, tree, runner=run):
    out = runner(tree, NATIVE, [REPOS[repo][3]], 90)
    if "V12RESULT" not in out:
        raise InfrastructureError("missing native report")
    record = json.loads(out.rsplit("V12RESULT", 1)[1])
    if record["code"] not in (0, 1) or not record["tests"]:
        raise InfrastructureError(out.split("V12RESULT")[0][-1200:])
    if not record["passed"] and not record["failed"]:
        raise InfrastructureError("empty test run")
    return record


def baseline():
    report = {}
    for repo, (_, _, fix, suite) in REPOS.items():
        for flag in range(1 + bool(fix)):
            tree = source(repo, flag)
            a, b = native(repo, tree, batch), native(repo, tree, batch)
            if a != b or a["code"]:
                raise InfrastructureError(f"{repo} native controls {a['failed'][:5]}")
            label = repo + ("-fixed" if flag else "")
            report[label] = dict(tree=snapshot_id(tree), suite=suite, repeat=2, **a)
            print(label, len(a["passed"]), flush=True)
            (ROOT / "baseline.json").write_text(dump(report))


class Episode:
    """Persistent filesystem. A fresh shell process handles each command."""

    def __init__(self, files, allowed, steps=16, seconds=180):
        if (
            not allowed
            or not set(allowed) <= set(public_tree(files))
            or not all(v.endswith(".py") for v in allowed)
        ):
            raise ValueError("invalid submission scope")
        self.files = public_tree(files)
        self.allowed = tuple(sorted(allowed))
        self.left = steps
        self.seconds = seconds
        self.name = "cap12-" + uuid.uuid4().hex
        self.live = False

    def __enter__(self):
        self.deadline = time.monotonic() + self.seconds
        try:
            call("run", "-d", *options(self.name), image_id(), "sleep", str(self.seconds))
            self.live = True
            self._exec(["python", "-I", "-c", LOAD], package(self.files))
            return self
        except Exception:
            self.close()
            raise

    def _exec(self, args, data=None, check=True):
        left = self.deadline - time.monotonic()
        if not self.live or left <= 0:
            raise InfrastructureError("episode expired")
        return call("exec", "-i", self.name, *args, data=data, timeout=min(25, left), check=check)

    def act(self, command):
        if self.left <= 0 or not isinstance(command, str) or len(command) > 16000:
            raise ValueError("action budget")
        self.left -= 1
        rc, text = self._exec(["python", "-I", "-c", LIMIT, "sh", "-c", command], check=False)
        if rc in (125, 126, 127, 137) and not text:
            raise InfrastructureError("worker stopped")
        return {"exit": rc, "output": text[:12288]}

    def submit(self):
        return {p: self._exec(["python", "-I", "-c", READ, p])[1] for p in self.allowed}

    def close(self):
        call("rm", "-f", self.name, check=False)
        self.live = False

    def __exit__(self, *exc):
        self.close()


if __name__ == "__main__":
    print(build(), flush=True)
    baseline()
