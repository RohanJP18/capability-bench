"""Privileged scripted demonstrations. Never counted as student attempts."""

import random
from collections import defaultdict

from . import catalog, runtime, sandbox
from .core import ROOT, digest, raw, reset
from .generation import factory as f
from .store import Ledger


def select():
    rng = random.Random(8257)
    out = []
    for family, split in f.SPLITS.items():
        if split != "train":
            continue
        bins = defaultdict(list)
        for i in range(f.COUNT):
            t = f.get(family, i)
            bins[digest(t["edits"])].append(i)
        for values in bins.values():
            rng.shuffle(values)
        pool = list(bins.values())
        rng.shuffle(pool)
        choices = []
        while len(choices) < 40:
            choices.extend((family, values.pop()) for values in pool if values)
        out.extend(choices[:40])
    return out


def plan(t):
    if t["split"] != "train" or f.SPLITS[t["family"]] != "train":
        raise ValueError("excluded family")
    files = f.expose(t).files
    actions = ["read worker.py", "test"]
    for name, good, bad, _ in t["edits"]:
        lines = files[name].splitlines()
        if lines.count(bad) != 1:
            raise ValueError("ambiguous target")
        actions += [f"read {name}", f"edit {name} {lines.index(bad) + 1} {good.strip()}"]
    return actions + ["test", "submit"]


def demonstrate(pair):
    t = f.get(*pair)
    view = f.expose(t)
    e = reset(view, 8257, sandbox.execute)
    for action in plan(t):
        r = e.step(action)
        if r["status"] not in {"read", "executed", "edited", "submitted"}:
            raise ValueError((t["id"], r["status"]))
    if e.submit() != t["files"]:
        raise ValueError("reference drift")
    g = runtime.grade(e.submit(), t["cases"], t["expected"])
    if g["reward"] != 1:
        raise ValueError("failed demonstration")
    return dict(
        id=t["id"],
        kind="scripted_reference",
        split="train",
        public=digest(vars(view)),
        log=e.log,
        grade=g,
    )


def export():
    rows = {r["id"]: r for r in catalog.read()}
    jobs = select()
    with Ledger() as db:
        missing = []
        for j in jobs:
            t = f.get(*j)
            if rows[t["id"]]["private"] != digest(t):
                raise ValueError("drift")
            if db.get("demo-" + t["id"]) is None:
                missing.append(j)
        for k, (idx, item, elapsed) in enumerate(catalog.stream(2, missing, demonstrate), 1):
            name = "demo-" + item["id"]
            db.start(name, dict(pair=missing[idx], private=rows[item["id"]]["private"]))
            db.finish(name, dict(**item, elapsed=elapsed))
            if k % 20 == 0:
                print("scripted", k, flush=True)
        data = [db.get("demo-" + f.get(*j)["id"]) for j in jobs]
    out = ROOT / "evidence"
    out.mkdir(parents=True, exist_ok=True)
    payload = "".join(raw(r) + "\n" for r in data).encode()
    path = out / "demos.jsonl"
    if path.exists() and path.read_bytes() != payload:
        raise ValueError("export drift")
    if not path.exists():
        path.write_bytes(payload)
    print(len(data), digest(data))


if __name__ == "__main__":
    export()
