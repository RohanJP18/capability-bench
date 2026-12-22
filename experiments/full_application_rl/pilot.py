"""Issue and independently grade the two-application development pilot."""

import json
import time
from pathlib import Path

from experiments.capability_training.pilot import FROZEN

from . import policy as p
from .core import ROOT, digest, original, raw, reset
from .handoff import grade
from .store import Ledger


def roster():
    return [f"pilot-{a}-{s}-{i}-{d}" for a, s in p.POLICIES for i in (1, 2) for d in range(5)]


def record(e, key):
    return dict(
        id=key,
        reason=e.reason,
        submitted=e.reason == "submitted",
        reward=None if e.reason in ("submitted", "infrastructure") else 0,
        tokens=e.tokens,
        log=e.log,
        changed=sorted(k for k in e.files if e.start.files[k] != e.files[k]),
        snapshot=digest(e.files),
        prompt=digest(vars(e.start)),
    )


def replay(task, r):
    if digest(vars(task)) != r["prompt"]:
        raise ValueError("task drift")
    e = reset(task, 0)
    for event in r["log"]:
        if event["before"] != digest(e.files):
            raise ValueError("workspace drift")
        if event["status"] not in ("candidate_exit", "executed", "deadline", "infrastructure"):
            check = e.step(event["action"], event["generated"])
            if check["status"] != event["status"] or check["output"] != event["output"]:
                raise ValueError("tool drift")
        else:
            e.tokens += event["generated"]
            e.log.append(event)
        if event["after"] != digest(e.files):
            raise ValueError("edit drift")
    if r["snapshot"] != digest(e.files) or (r["submitted"] and e.reason != "submitted"):
        raise ValueError("submission drift")
    return e.files.copy()


def gate(db):
    for i in (1, 2):
        for mode in ("nop", "ref", "alt"):
            row = db.get(f"control-{mode}{i}")
            if (
                not row
                or row["outcome"]["reward"] != int(mode != "nop")
                or row["outcome"]["source"] != FROZEN[i - 1]
            ):
                raise ValueError("missing Harbor controls")


def freeze():
    directory = Path(__file__).parent
    files = [
        directory / f"{name}.py"
        for name in ("core", "store", "pilot", "handoff", "policy", "sandbox")
    ]
    files.append(Path("specs/003-full-application-rl/protocol.md"))
    lock = dict(
        tasks=FROZEN,
        policies=p.verify(),
        base=p.base(),
        roster=roster(),
        files={x.name: p.sha(x) for x in files},
        smoke=p.sha(ROOT / "smoke.json"),
    )
    path = ROOT / "pilot-lock.json"
    if not path.exists():
        with path.open("x") as f:
            f.write(raw(lock))
    if json.loads(path.read_bytes()) != lock:
        raise ValueError("pilot changed")
    return digest(lock)


def run():
    with Ledger() as db:
        gate(db)
        lock = freeze()
        model, tok = p.c.initialize()
        for a, s in p.POLICIES:
            p.load(model, a, s)
            for i in (1, 2):
                name = f"batch-{a}-{s}-{i}"
                cfg = dict(i=i, arm=a, seed=s, lock=lock, rng=83000 + 100 * i)
                prev = db.get(name)
                if prev:
                    if prev["config"] != cfg:
                        raise ValueError("config")
                    continue
                task = original(i)
                db.start(name, cfg)

                def checkpoint(j, episodes, *, job=name):
                    key = f"step-{job}-{j}"
                    db.start(key, dict(batch=job))
                    db.finish(key, [e.log[-1] if len(e.log) == j + 1 else None for e in episodes])

                eps, timing = p.rollout(model, tok, [task] * 5, cfg["rng"], trace=checkpoint)
                rows = [record(e, f"pilot-{a}-{s}-{i}-{d}") for d, e in enumerate(eps)]
                for r in rows:
                    replay(task, r)
                db.finish(name, dict(rows=rows, config=cfg, metrics=timing))
                print("sealed", name, round(timing["elapsed"], 2), flush=True)


def process(db, batch):
    i = batch["config"]["i"]
    task = original(i)
    for r in batch["rows"]:
        key = "grade-" + r["id"]
        if db.get(key):
            continue
        files = replay(task, r)
        db.start(key, dict(row=digest(r), snapshot=digest(files)))
        if not r["submitted"]:
            outcome = dict(reward=r["reward"], reason=r["reason"])
        elif not r["changed"]:
            src = db.get(f"control-nop{i}")["outcome"]
            if src["identity"] != digest(files) or src["reward"] != 0:
                raise ValueError("no-op drift")
            outcome = dict(
                reward=0, reason="unchanged", control=f"control-nop{i}", identity=src["identity"]
            )
        else:
            outcome = grade(r["id"], i, files)
        db.finish(key, dict(**outcome, row=digest(r)))


def worker():
    with Ledger() as db:
        gate(db)
        while True:
            names = [
                x[0]
                for x in db.db.execute(
                    "SELECT name FROM runs WHERE name LIKE 'batch-%' "
                    "AND finished IS NOT NULL ORDER BY finished"
                )
            ]
            for name in names:
                process(db, db.get(name))
            if len(names) == 26:
                if not all(db.get("grade-" + n) for n in roster()):
                    raise ValueError("missing grades")
                print("graded 130", flush=True)
                return
            time.sleep(4)


if __name__ == "__main__":
    import sys

    if "grade" in sys.argv:
        worker()
    else:
        run()
