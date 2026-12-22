"""Replay the public API controls and demonstrate a plausible but incorrect submission."""

from . import catalog, dataset, runtime
from .core import ROOT, digest, raw
from .env import ApplicationEnv
from .generation import factory as f
from .replay import require


def commands(t, n):
    require(n in (0, 1, 3), "control")
    ops = ["read worker.py", "test"]
    for fn, good, bad, _ in t["edits"][:n]:
        num = f.expose(t).files[fn].splitlines().index(bad) + 1
        ops.extend([f"read {fn}", f"edit {fn} {num} {good.strip()}"])
    if n:
        ops.append("test")
    return [*ops, "submit"]


def run(e, t, n):
    e.reset(t["family"], t["index"])
    events = []
    for action in commands(t, n):
        obs, reward, term, cut, info = e.step(action)
        events.append(
            dict(
                action=action,
                observation=digest(obs),
                reward=reward,
                terminated=term,
                truncated=cut,
                info=info,
            )
        )
    require(
        term
        and not cut
        and reward == int(n == 3)
        and info["snapshot"] == digest(f.apply(t, {0: 7, 1: 6, 3: 0}[n])),
        t["id"],
    )
    return dict(task=t["id"], mode={0: "nop", 1: "partial", 3: "ref"}[n], events=events)


def proof():
    rows = []
    for name, split in f.SPLITS.items():
        e = ApplicationEnv(split)
        t = f.get(name, 7)
        rows.extend(run(e, t, n) for n in (0, 3))
        e.close()
    dataset.same(ROOT / "evidence/api-controls.json", (raw(rows) + "\n").encode(), True)
    return len(rows)


def example():
    t = f.get("scheduling", 7)
    m = next(x for x in catalog.read() if x["id"] == t["id"])
    env = ApplicationEnv()
    env.reset("scheduling", 7)
    log = []
    for action in commands(t, 1):
        obs, reward, term, cut, info = env.step(action)
        log.append(
            dict(
                action=action,
                observation=obs,
                reward=reward,
                terminated=term,
                truncated=cut,
                info=info,
            )
        )
    files = f.apply(t, 6)
    require(term and not cut and reward == 0 and info["snapshot"] == digest(files), "terminal")
    grade = runtime.grade(files, t["cases"], t["expected"])
    failed = [i for i, x in enumerate(grade["cases"]) if not x]
    require(failed == m["fails"][6] and len(failed) == 14 and 0 not in failed, "witness")
    receipt = dict(
        id=t["id"],
        mask=6,
        failed=failed,
        log=log,
        grade_key=grade["key"],
        cases=len(grade["cases"]),
    )
    dataset.same(ROOT / "evidence/scheduling-007.json", (raw(receipt) + "\n").encode(), True)
    return receipt


if __name__ == "__main__":
    print(proof(), "API checks")
    witness = example()
    print(witness["log"][-2]["observation"])
    print("Reward", witness["log"][-1]["reward"], "Failed requests", witness["failed"])
