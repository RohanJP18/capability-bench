"""Public multi-turn editing followed by an isolated, hash-checked Harbor handoff."""

import hashlib
import json

from experiments.capability_training.pilot import FROZEN, SOURCE, tree_hash
from experiments.capability_training.rollouts import harbor

from .core import ROOT, digest, original, reset, validate
from .sandbox import execute
from .store import Ledger


def patch(i, files):
    validate(files)
    initial = original(i).files
    if set(files) != set(initial):
        raise ValueError("submission scope")
    return {k: v for k, v in files.items() if initial[k] != v}


def grade(name, i, files):
    changes = patch(i, files)
    expected = digest({f: hashlib.sha256(v.encode()).hexdigest() for f, v in files.items()})
    ev = harbor.run(SOURCE / f"task-{i}", changes, ROOT / "harbor" / name)
    if ev["reward"] is not None and (ev["app"] != expected or ev["source"] != FROZEN[i - 1]):
        raise ValueError("artifact drift")
    return dict(ev, identity=digest(files))


def script(i, mode, runner=execute):
    t = original(i)
    e = reset(t, 0, runner)
    e.step("edit unknown.py 1 pass")
    e.step("read worker.py")
    e.step("test")
    if mode != "nop":
        alt = SOURCE.parents[1] / "controls" / f"task-{i}"
        source = SOURCE / f"task-{i}" if mode == "ref" else alt
        if mode == "alt":
            lock = json.loads((SOURCE.parents[1] / "frozen.json").read_bytes())
            if tree_hash(alt) != lock[i - 1]["alternate"]:
                raise ValueError("control changed")
        for f in sorted((source / "solution/app").glob("*.py")):
            text = f.read_text(encoding="utf8")
            if t.files[f.name] != text:
                e.step(f"write {f.name}\n{text}")
        e.step("test")
    e.step("submit")
    return e


def controls():
    with Ledger() as db:
        for mode in ("nop", "ref", "alt"):
            for i in (1, 2):
                name = f"control-{mode}{i}"
                row = db.get(name)
                if row is None:
                    db.start(name, dict(source=FROZEN[i - 1]))
                    e = script(i, mode)
                    ev = grade(name, i, e.submit())
                    row = dict(i=i, mode=mode, log=e.log, outcome=ev)
                    db.finish(name, row)
                print(name, row["outcome"]["reason"], row["outcome"]["reward"], flush=True)
                if row["outcome"]["reward"] != int(mode != "nop"):
                    raise ValueError("Harbor gate")


if __name__ == "__main__":
    controls()
