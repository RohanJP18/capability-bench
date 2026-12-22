"""Held-out policy comparison. All 13 checkpoints are fixed before the first sample."""

import time
from collections import Counter
from pathlib import Path

from experiments.coding_rl_v2.package import digest

from ..execution import Grader
from ..training import compute as c
from ..training.experiment import environment, sha
from ..training.policy import action
from ..training.records import Study
from ..training.rl import bind, lock_rl, validate_branch, verified_load
from ..verification.audit import frozen
from .paired import ARMS

CONF = {"notepad", "telemetry", "rides", "pagecache"}
OOD = {"moduleset", "downtime", "payroll", "ballotbox"}
POLICIES = [("base", 0)] + [(a, s) for a in ARMS[1:] for s in c.SEEDS]


def split(rows):
    tests = [r for r in rows if r["split"] == "test"]
    rest = {r["repo"] for r in rows if r["split"] != "test"}
    if (
        len(rows) != 90
        or len({r["id"] for r in rows}) != 90
        or rest & (CONF | OOD)
        or Counter(t["repo"] for t in tests) != {k: 5 for k in CONF | OOD}
    ):
        raise ValueError("holdout changed")
    return tests


def batches(holdout):
    return [(a, s, b, holdout[4 * b : 4 * b + 4]) for a, s in POLICIES for b in range(10)]


def seed(batch):
    return 27182800 + batch


def check_raw(rows, group, b, eos):
    expected = [(t["id"], t["repo"], d) for t in group for d in range(5)]
    if len(rows) != 20 or [(r["id"], r["repo"], r["draw"]) for r in rows] != expected:
        raise ValueError("bad roster")
    for r in rows:
        ids = r["label"]
        if (
            r["rng"] != seed(b)
            or not r["prefix"]
            or digest(r["prefix"]) != r["prompt_hash"]
            or not 1 <= len(ids) <= 48
            or r["complete"] != (ids[-1] == eos)
            or eos in ids[:-1]
            or not r["complete"]
            and len(ids) != 48
            or action(r["text"]) != r["line"]
        ):
            raise ValueError("sampling provenance")


def freeze_eval(db, lock):
    rl = lock_rl(db, lock)
    hashes = {}
    for a, s in POLICIES[1:]:
        if a in ("uniform", "adaptive"):
            validate_branch(db, a, s, rl)
        obj = db.read(f"{a}-{s}")["adapter"]
        h = sha(Path(obj["file"]))
        if h != obj["sha256"]:
            raise ValueError("adapter drift")
        hashes[f"{a}-{s}"] = h
    return bind(
        "test",
        dict(
            training=rl,
            verified_adapters=hashes,
            runner=sha(Path(__file__)),
            seeds=list(map(seed, range(10))),
            policies=[list(t) for t in POLICIES],
        ),
    )


def load_all(model, tok, db, probe, lock):
    import torch

    checks = {}
    for arm, s in POLICIES[1:]:
        checks[f"{arm}-{s}"] = verified_load(model, tok, db, arm, s, probe)
    c.reset(model, 0)
    if any(torch.count_nonzero(p) for n, p in model.named_parameters() if "lora_B" in n):
        raise ValueError("base changed")
    checks["base-0"] = "zero LoRA B"
    bind("reload", dict(lock=lock, verified=checks))
    return checks


def name(a, s, b):
    return f"test-{a}-{s}-{b}"


def run():
    import torch

    config = environment()
    tasks = frozen()
    test = split(tasks)
    with Study() as db:
        lock = freeze_eval(db, config)
        model, tok = c.initialize()
        probe = c.encode(tok, next(t for t in tasks if t["split"] == "train"))
        policy = load_all(model, tok, db, probe, lock)
        print("verified 12 fresh adapters and base", flush=True)
        grader = Grader()
        for a, s, b, group in batches(test):
            key = name(a, s, b)
            cfg = dict(
                arm=a,
                seed=s,
                rng=seed(b),
                lock=lock,
                adapter=policy[f"{a}-{s}"],
                ids=[t["id"] for t in group],
            )
            if b == 0 and a != "base":
                verified_load(model, tok, db, a, s, probe)
            if not db.done(key):
                db.claim(key, cfg)
                torch.cuda.reset_peak_memory_stats()
                start = time.monotonic()
                raw = c.sample(model, tok, group, 5, seed(b), batch_size=20)
                for r in raw:
                    r.update(arm=a, seed=s, trace_id=f"test:{a}:{s}:{r['id']}:{r['draw']}")
                db.commit(
                    key,
                    dict(
                        rows=raw,
                        cfg=cfg,
                        elapsed=time.monotonic() - start,
                        peak_gpu=torch.cuda.max_memory_allocated(),
                    ),
                )
            sample = db.read(key)
            if sample["cfg"] != cfg:
                raise ValueError("test drift")
            check_raw(sample["rows"], group, b, tok.eos_token_id)
            if not db.done(key + "-grade"):
                db.claim(key + "-grade", dict(sample_hash=digest(sample)))
                start = time.monotonic()
                rows = c.assess(grader, group, sample["rows"])
                db.commit(
                    key + "-grade",
                    dict(rows=rows, sample_hash=digest(sample), elapsed=time.monotonic() - start),
                )
            if b == 9:
                print("sealed", a, s, 200, flush=True)


if __name__ == "__main__":
    run()
