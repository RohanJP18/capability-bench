"""Local content registry and Docker checks. The batch path accepts reviewed inputs only."""

import io
import json
import sqlite3
import subprocess
import tarfile
import time
import uuid

from . import sandbox as sb
from .experts import OUT, immutable
from .sources import REPOS, ROOT, deps, dump, get, sha, snapshot_id, valid
from .verification import read

RECIPE = f"""FROM {sb.BASE}
COPY deps /deps
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/work:/work/src:/deps
ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HOME=/tmp
USER 65534:65534
WORKDIR /work
"""


def identity(files, recipe):
    return snapshot_id([recipe, {p: sha(b) for p, b in files.items()}])


def database(path=OUT):
    path.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(path / "evidence.sqlite3", timeout=20)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS evidence(stage TEXT,id TEXT,body TEXT,PRIMARY KEY(stage,id))"
    )
    return db


def persist(db, stage, key, row):
    value = dump(row)
    with db:
        db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?)", (stage, key, value))
        if db.execute(
            "SELECT body FROM evidence WHERE stage=? AND id=?", (stage, key)
        ).fetchone() != (value,):
            raise ValueError("conflicting evidence")


def inspect(tag):
    rc, out = sb.call("image", "inspect", tag, "--format", "{{json .}}", check=False)
    if rc:
        return None
    info = json.loads(out)
    cfg = info["Config"]
    if (
        cfg["User"] != "65534:65534"
        or cfg.get("Volumes")
        or cfg["WorkingDir"] != "/work"
        or info["Os"] != "linux"
        or info["Architecture"] != "amd64"
    ):
        raise ValueError("unexpected sandbox config")
    return info["Id"]


def provision(db, fetch=False):
    if fetch:
        for repo, (_, _, fix, _) in REPOS.items():
            for i in range(1 + bool(fix)):
                get(repo, i, True)
    files = deps(fetch)
    key = identity(files, RECIPE)
    tag = "cap12-verified:" + key
    old = read(db, "images").get(key)
    hit = bool(old and inspect(tag) == old["id"])
    if not hit:
        sb.call(
            "build",
            "--network=none",
            "--pull=false",
            "--provenance=false",
            "-q",
            "-t",
            tag,
            "-",
            data=sb.package({**files, "Dockerfile": RECIPE}),
            timeout=150,
        )
    image = inspect(tag)
    if not image:
        raise sb.InfrastructureError("missing image")
    record = dict(id=image, recipe=RECIPE, tag=tag, key=key)
    persist(db, "images", key, record)
    for repo, (name, rev, fix, suite) in REPOS.items():
        for commit in filter(None, [rev, fix]):
            source = get(repo, commit == fix)
            lock = json.loads((ROOT / "upstream" / (commit + ".lock.json")).read_text())
            if not lock["licenses"] or suite not in source:
                raise ValueError("missing provenance")
            row = dict(
                image=key,
                snapshot=lock,
                licenses={p: sha(source[p].encode()) for p in lock["licenses"]},
                suite=suite,
                repo=name,
            )
            persist(db, "catalog", snapshot_id([key, commit]), row)
    immutable(OUT / "worker.json", record)
    return dict(id=image, hit=hit, snapshots=len(read(db, "catalog")))


# Non-root, no external network, temporary writable area only, no host mounts.
# Linux x86_64 Landlock denies writes outside the job's /tmp. Failure is fatal.
GUARD = r"""
import os, resource, ctypes,sys,tarfile,subprocess
from pathlib import Path
lib=ctypes.CDLL(None,use_errno=True)
def check(n):
    if n<0:raise OSError(ctypes.get_errno(),"isolation unavailable")
    return n
if os.uname().machine!='x86_64' or os.getuid()!=65534 or check(lib.syscall(444,0,0,1))<3:
    raise RuntimeError("worker platform")
check(lib.prctl(38,1,0,0,0))
access=ctypes.c_ulonglong((1<<1)|sum(1<<i for i in range(4,15)))
fd=check(lib.syscall(444,ctypes.byref(access),8,0))
tmp=os.open("/tmp",os.O_PATH)
rule=(ctypes.c_uint64*2)(access.value,tmp)
check(lib.syscall(445,fd,1,ctypes.byref(rule),0))
check(lib.syscall(446,fd,0))
os.close(fd)
os.close(tmp)
for res,cap in [
    (resource.RLIMIT_AS,512<<20),
    (resource.RLIMIT_STACK,8<<20),
    (resource.RLIMIT_FSIZE,4<<20),
    (resource.RLIMIT_CPU,25),
    (resource.RLIMIT_NOFILE,128),
    (resource.RLIMIT_NPROC,256)]:
    resource.setrlimit(res,(cap,cap))
os.mkdir('/tmp/ws')
os.chdir('/tmp/ws')
with tarfile.open('/job/input.tgz') as ar:ar.extractall(filter='data')
os.environ['PYTHONPATH']='/tmp/ws:/tmp/ws/src:/deps'
with open('/tmp/report','wb') as out:
    subprocess.run([sys.executable,'-B','/job/check.py'],input=b'',stdout=out,timeout=40,check=True)
"""


def seal(files, script):
    if not all(valid(k) for k in files):
        raise ValueError("path")
    return snapshot_id([files, script])


def execute(files, script, *, permit):
    if seal(files, script) != permit:
        raise ValueError("unreviewed input")
    image = json.loads((OUT / "worker.json").read_text())
    tag = image["tag"]
    if tag != "cap12-verified:" + identity(deps(), RECIPE) or inspect(tag) != image["id"]:
        raise ValueError("unregistered image")
    dockerfile = f"""FROM {tag} AS worker
COPY job /job
ARG NONCE
RUN --network=none --mount=type=tmpfs,target=/tmp,size=100663296 \\
    python -I -B /job/guard.py && cp /tmp/report /var/tmp/report
"""
    # Root-owned image layers stay unchanged. A separate unprivileged transfer reads bounded stdout.
    dockerfile += "FROM scratch\nCOPY --from=worker /var/tmp/report /out\n"
    ctx = {
        "Dockerfile": dockerfile,
        "job/input.tgz": sb.package(files),
        "job/check.py": script,
        "job/guard.py": GUARD,
    }
    try:
        run = subprocess.run(
            [
                sb.DOCKER,
                "build",
                "--network=none",
                "--pull=false",
                "--build-arg",
                "NONCE=" + uuid.uuid4().hex,
                "--output=type=tar,dest=-",
                "-",
            ],
            input=sb.package(ctx),
            capture_output=True,
            timeout=95,
        )
        if run.returncode:
            raise sb.InfrastructureError(run.stderr.decode(errors="replace")[-4200:])
        with tarfile.open(fileobj=io.BytesIO(run.stdout)) as ar:
            item = ar.getmember("out")
            if not item.isfile() or item.size > 4 << 20:
                raise sb.InfrastructureError("bad result size")
            return json.loads(ar.extractfile(item).read())
    except (KeyError, tarfile.TarError, ValueError, subprocess.TimeoutExpired, OSError) as e:
        raise sb.InfrastructureError("incomplete Docker report") from e


SMOKE = r"""
from pathlib import Path
import json,os,subprocess
assert not set(os.environ)&{'API_KEY','OPENAI_API_KEY','GITHUB_TOKEN'}
assert not any(Path(p).exists() for p in
    ['tests','/var/run/docker.sock','.git','.env','/tmp/previous'])
assert Path('app.py').read_text()=='old'
assert not Path('/proc/net/route').read_text().splitlines()[1:]
for target in ('/var/tmp/escape','/etc/escape'):
    try:Path(target).touch()
    except PermissionError:pass
    else:raise RuntimeError('unexpected writable path')
subprocess.run(['sh','-c',
    "printf new > app.py; touch /tmp/previous; mkdir tests; touch tests/fake.py"],
    check=True)
assert subprocess.check_output(['sh','-c','cat app.py; test -e /tmp/previous'])==b'new'
read=['python','-I','-c',READ,'app.py']
answer=subprocess.check_output(read)
os.rename('app.py','original.py')
os.symlink('original.py','app.py')
assert subprocess.run(read,capture_output=True).returncode
assert answer==b'new'
print(json.dumps(dict(uid=os.getuid(),
    caps=[l.strip() for l in Path('/proc/self/status').read_text().splitlines()
          if l.startswith(('CapEff','NoNewPrivs'))],
    fresh=True,persisted=True,submission={'app.py':answer.decode()},
    symlink_rejected=True,no_route=True,landlock=True)))
"""


def smoke():
    files = sb.public_tree({"app.py": "old", "tests/hidden.py": "never visible"})
    script = "READ=" + repr(sb.READ.replace("/work/", "/tmp/ws/")) + "\n" + SMOKE
    reports = [execute(files, script, permit=seal(files, script)) for _ in range(2)]
    if reports[0] != reports[1] or reports[0]["submission"] != {"app.py": "new"}:
        raise ValueError("reset")
    return reports


def reconstruct(submission):
    # The smoke fixture is closed over two possible payloads from the self-test.
    if submission not in ({"app.py": "old"}, {"app.py": "new"}):
        raise ValueError("unexpected fixture submission")
    return {**submission, "tests/fake.py": "original"}


def tamper(report):
    program = """from pathlib import Path
import json
assert not Path('/tmp/previous').exists()
assert Path('tests/fake.py').read_text()=='original'
print(json.dumps(dict(reward=int(Path('app.py').read_text()=='new'),original=True)))
"""
    outcomes = []
    for x in ({"app.py": "old"}, report["submission"]):
        files = reconstruct(x)
        outcomes.append(execute(files, program, permit=seal(files, program)))
    if [x["reward"] for x in outcomes] != [0, 1]:
        raise ValueError("invalid self-test")
    return outcomes


def interactive():
    db = database()
    names = []
    records = []
    start = time.monotonic()
    try:
        for _ in range(2):
            episode = sb.Episode(
                {"app.py": "old", "tests/fake.py": "original"}, ["app.py"], steps=3
            )
            names.append(episode.name)
            with episode as e:
                a = e.act("test ! -e tests/fake.py && test ! -e /tmp/prev && cat app.py")
                b = e.act("printf new > app.py; mkdir tests; touch tests/fake.py /tmp/prev")
                c = e.act("cat app.py")
                if (
                    a != {"exit": 0, "output": "old"}
                    or b["exit"]
                    or c != {"exit": 0, "output": "new"}
                ):
                    raise ValueError("invalid shell reset")
                records.append(dict(submission=e.submit(), observed=[a, b, c]))
        outcome = dict(status="verified", sessions=records, checks=tamper(records[0]))
    except sb.InfrastructureError as err:
        outcome = dict(status="infrastructure", reward=None, error=str(err)[:120])
    outcome["seconds"] = time.monotonic() - start
    outcome["cleaned"] = all(
        not sb.call("ps", "-aq", "--filter", "name=" + name)[1].strip() for name in names
    )
    persist(db, "interactive", uuid.uuid4().hex, outcome)
    db.close()
    print(dump(outcome))


def main():
    db = database()
    for _ in range(2):
        start = time.monotonic()
        result = provision(db, fetch=True)
        result["seconds"] = round(time.monotonic() - start, 4)
        persist(db, "provisioning", uuid.uuid4().hex, result)
        print(result, flush=True)
    report = smoke()
    persist(db, "isolation", "buildkit", report)
    persist(db, "isolation", "fresh_grader", tamper(report[0]))
    print(report[0], flush=True)
    db.close()


if __name__ == "__main__":
    main()


class ReplayEpisode:
    """Replay reviewed patches in stages. No general shell or arbitrary code in BuildKit."""

    def __init__(self, mechanism, steps=12):
        from . import experts as ex
        from .quality import EDGE_REVIEW

        batches = ex.edge_batches()
        answers = [json.loads((OUT / "answers" / f"{i}.json").read_text()) for i in (10, 11, 12)]
        if snapshot_id(answers) != EDGE_REVIEW:
            raise ValueError("unreviewed batch")
        if not 0 < steps <= 16:
            raise ValueError("budget")
        db = database()
        allowed = set(read(db, "edges"))
        positive = set(read(db, "edge_native"))
        db.close()
        for batch, edits in zip(batches, answers, strict=True):
            for task, action in zip(batch, edits, strict=True):
                k = task["id"]
                if (
                    task["mechanism"] == mechanism
                    and k in allowed
                    and all(k + "/" + v in positive for v in ("reference", "alternate"))
                ):
                    self.task = task
                    self.actions = action
                    self.steps = steps
                    self.reset()
                    return
        raise ValueError("unknown or rejected task")

    def reset(self):
        from .experts import edge_packet

        self.left = self.steps
        self.applied = []
        self.files = dict(self.task["states"]["broken"])
        self.terminal = False
        return edge_packet(self.task)

    def step(self, tool, edits=None):
        from .experts import apply
        from .generation import tree
        from .quality import PROBE, grade_pinned

        if self.left <= 0 or self.terminal:
            raise ValueError("action budget")
        self.left -= 1
        if tool == "edit":
            if not isinstance(edits, list) or not edits:
                raise ValueError("empty")
            updated = self.applied + edits
            if dump(updated) != dump(self.actions[: len(updated)]):
                raise ValueError("unreviewed edit")
            self.files = apply(self.task, updated)
            self.applied = json.loads(dump(updated))
            return dict(accepted=True, workspace=snapshot_id(self.files))
        if edits is not None:
            raise ValueError("unexpected arguments")
        if tool == "test":
            name = self.task["mechanism"] + "/0"
            module, expression, visible = self.task["cases"][name]
            program = "CASES=" + repr({name: (module, expression)}) + "\n" + PROBE
            files = sb.public_tree({**tree(self.task["repo"]), **self.files})
            obs = execute(files, program, permit=seal(files, program))
            return dict(
                observed=obs[name], passed=obs[name] == visible, workspace=snapshot_id(self.files)
            )
        if tool == "submit":
            self.terminal = True
            rec = grade_pinned(self.task["repo"], self.files, self.task["cases"])
            return dict(reward=rec["reward"], submission=rec["submission"], checks=rec["n_pass"])
        raise ValueError("unsupported tool")


def replay_smoke():
    ep = ReplayEpisode("duration locale propagation")
    events = []
    ident = ep.reset()["task"]
    first = ep.step("test")
    events.append(first)
    for action in ep.actions:
        events.append(ep.step("edit", [action]))
        events.append(ep.step("test"))
    result = ep.step("submit")
    ep.reset()
    reset = ep.step("test")
    if reset != first or first["passed"] or not events[-1]["passed"] or result["reward"] != 1:
        raise ValueError("session drift")
    db = database()
    evidence = dict(task=ident, events=events, result=result, reset=reset)
    persist(db, "isolation", "reviewed_session", evidence)
    db.close()
    print(dump(evidence))
