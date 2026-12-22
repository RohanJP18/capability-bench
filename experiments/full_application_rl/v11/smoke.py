"""Public projection, live Docker trust checks and an end-to-end example."""

import json
import tempfile
import time
from pathlib import Path

from .. import runtime, sandbox
from ..core import digest, raw
from ..store import Ledger
from . import api, tasks
from . import submission as s


def export():
    records = []
    for i in range(24):
        ident, view = api.provision(i)
        records.append(
            dict(
                schema=api.VERSION,
                id=ident,
                ticket=view.ticket,
                files=view.files,
                inputs=view.inputs,
                outputs=view.outputs,
                tools=api.HELP,
                image=sandbox.IMAGE,
                limits=dict(turns=24, tokens=2040, files=50, bytes=256000),
            )
        )
    return records


def inspect_flags():
    allowed = [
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
    if sandbox.flags() != allowed or "@sha256:" not in sandbox.IMAGE:
        raise ValueError("worker configuration")
    return allowed


def boundaries():
    flags = inspect_flags()
    program = """import os, json, resource, pathlib
print(json.dumps([os.getuid(),os.getgid(),os.getgroups(),sorted(os.environ),
  resource.getrlimit(resource.RLIMIT_NOFILE)[0],
  resource.getrlimit(resource.RLIMIT_FSIZE)[0],
  resource.getrlimit(resource.RLIMIT_NPROC)[0],
  pathlib.Path('/var/run/docker.sock').exists(),
  (os.statvfs('/').f_flag & os.ST_RDONLY)!=0]))
"""
    f = {"worker.py": program}
    r = sandbox.execute(f, "test", [1])
    if r["status"] != "executed":
        raise RuntimeError("worker unavailable")
    result = json.loads(r["output"])
    uid, gid, groups, keys, *constraints = result
    if (uid, gid, groups) != (65534, 65534, []) or not set(keys) <= {
        "PATH",
        "HOME",
        "LANG",
        "LC_CTYPE",
    }:
        raise ValueError("worker user or environment")
    if constraints != [64, 262144, 12, False, True]:
        raise ValueError("unexpected runtime limits")
    trusted = runtime.grade(f, [1], [result])
    if trusted["reward"] != 1:
        raise ValueError("different private boundary")
    put = sandbox.execute(f, "run echo sample > /tmp/episode-marker", [])
    probe = sandbox.execute(f, "run test ! -f /tmp/episode-marker", [])
    if any(x["status"] != "executed" for x in (put, probe)):
        raise ValueError("cross-episode state")
    controls = {}
    for name, source in [
        ("oversize", "print('x'*280000)"),
        ("nonzero", "print(1);raise SystemExit(1)"),
        ("duplicate", """print('{"a":1,"a":1}')"""),
        ("invalid_utf8", r"import sys;sys.stdout.buffer.write(b'\xff')"),
    ]:
        v = runtime.grade({"worker.py": source}, [1], [{"a": 1} if name == "duplicate" else 1])
        if v["reward"] != 0:
            raise ValueError("bad output accepted or service unavailable")
        controls[name] = v
    return dict(flags=flags, properties=result, private=trusted, fresh=True, controls=controls)


def run():
    api.configure_worker()
    s.ROOT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=s.ROOT, prefix="smoke-"))
    start = time.monotonic()
    with Ledger(out) as db:
        db.start("checks", s.contract())
        control = boundaries()
        db.finish("checks", control)
        public = export()
        (out / "public.jsonl").write_text("".join(raw(v) + "\n" for v in public), encoding="utf8")
        t = tasks.build(0)
        name, good, bad, _ = t["edits"][0]
        ident, view = api.provision(0)
        events = [
            "read " + name,
            "test",
            "patch " + raw([dict(file=name, old=bad, new=good)]),
            "test",
            "submit",
        ]
        for i in range(2):
            db.start(str(i), dict(id=ident, version=api.VERSION, public=digest(public)))
            ep = api.reset(view, seed=111, version=api.VERSION)
            for j, cmd in enumerate(events):
                # A hand-scripted client charges one accounting unit per command.
                ep.step(str(j), cmd, 1)
            grade = api.final_grade(0, ep)
            if grade["official"] != 1 or grade["snapshot"] != digest(t["files"]):
                raise ValueError("smoke repair")
            db.finish(str(i), dict(history=ep.history, grade=grade))
        left, right = [db.get(str(i)) for i in range(2)]
        if left["grade"]["contract_key"] != right["grade"]["contract_key"]:
            raise ValueError("grade identity")
        if [(x["after"], x["output"]) for x in left["history"]] != [
            (x["after"], x["output"]) for x in right["history"]
        ]:
            raise ValueError("public replay")
        receipt = dict(
            task=ident,
            public_tasks=len(public),
            scripted=True,
            seconds=time.monotonic() - start,
            primary=left["grade"]["official"],
            repeat=right["grade"]["official"],
            worker=control["properties"],
            verifier=s.contract(),
            hostile_outputs=len(control["controls"]),
        )
        (out / "receipt.json").write_text(raw(receipt) + "\n", encoding="utf8")
        print(out, receipt["primary"], receipt["repeat"], round(receipt["seconds"], 3), flush=True)


if __name__ == "__main__":
    run()
