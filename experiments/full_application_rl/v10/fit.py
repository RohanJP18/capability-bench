"""Paired local fitting."""

import math
import random
import subprocess
import sys
import time
from pathlib import Path

from .. import dataset
from .. import policy as p
from .. import training as old
from ..core import digest, raw
from ..replay import require
from ..store import Ledger
from ..v9.train import load_adapter
from . import curriculum as c
from .curriculum import ARMS, ROOT, SEEDS

CAP = 86400
DIR = Path("experiments/full_application_rl")
RATE = 0.0002


def schedule(roster):
    plans = []
    for i, seed in enumerate(SEEDS):
        rows = [[r["family"], r["index"]] for r in roster]
        random.Random(seed).shuffle(rows)
        for arm in ARMS[:: 1 if i % 2 == 0 else -1]:
            plans.append(dict(arm=arm, seed=seed, demo=rows, name=f"{arm}-{seed}"))
    return plans


def chunks(batch):
    require(len(batch) == 10, "need ten labels")
    return [batch[i : i + 2] for i in range(0, 10, 2)]


def reserve(deadline, secs):
    if time.time() + secs >= deadline:
        raise TimeoutError("study budget")


def validate_stats(stats, batches):
    require(len(stats) == 96, "trajectory count")
    for b, r in zip(batches, stats, strict=True):
        require(
            r["id"] == b[0]["id"]
            and r["tokens"] == sum(len(x["label"]) for x in b)
            and all(math.isfinite(r[k]) and r[k] >= 0 for k in ("loss", "norm")),
            "step identity",
        )


def config(db):
    hashes = old.identities()
    for fp in [
        c.SPEC,
        *(
            DIR / s
            for s in (
                "v10/curriculum.py",
                "v10/fit.py",
                "v9/train.py",
                "v9/trial.py",
                "v9/grammar.py",
            )
        ),
    ]:
        hashes[fp.as_posix()] = p.sha(fp)
    return dict(
        files=hashes,
        inputs=db.get("inputs"),
        schedule=schedule(db.get("roster")),
        cap=CAP,
        rate=RATE,
        microbatch=2,
    )


def locked(db):
    cfg = config(db)
    rec = db.get("train-lock")
    require(rec is not None and rec["sha"] == digest(cfg), "training drift")
    return rec


def input_width(group):
    # The last answer token is the target and has no subsequent prediction.
    return max(len(x["prefix"]) + len(x["label"]) - 1 for x in group)


def profile():
    p.base()
    with Ledger(ROOT) as db:
        roster, labels = c.verify(db)
        cfg = config(db)
        if db.get("train-lock") is None:
            db.start("train-lock", cfg)
            db.finish("train-lock", dict(sha=digest(cfg), deadline=time.time() + CAP))
        stamp = locked(db)
        dataset.same(
            ROOT / "training-lock.json", (raw(dict(**stamp, config=cfg)) + "\n").encode(), True
        )
        if db.get("profile"):
            return
        reserve(stamp["deadline"], 600)
        db.start("profile", stamp)
        import torch

        model, tok = p.c.initialize()
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        require(c.verify(db, tok) == (roster, labels), "training prefixes")
        groups = (
            g
            for arm in ARMS
            for batch in old.observation_batch(cfg["schedule"][0], labels[arm])
            for g in chunks(batch)
        )
        group = max(groups, key=input_width)
        model.train()
        p.c.reset(model, 17)
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()
        start = time.monotonic()
        n = sum(len(r["label"]) for r in group)
        loss = -sum(v.sum() for v in p.c.likelihood(model, tok, group)) / n
        loss.backward()
        torch.cuda.synchronize()
        require(math.isfinite(loss.item()), "nonfinite profile")
        record = dict(
            seconds=time.monotonic() - start,
            width=input_width(group),
            peak=torch.cuda.max_memory_allocated(),
            reserved=torch.cuda.max_memory_reserved(),
            loss=loss.item(),
            model=torch.cuda.get_device_name(),
            total=torch.cuda.get_device_properties(0).total_memory,
            torch=str(torch.__version__),
        )
        db.finish("profile", record)
        print("profile", record, flush=True)


def checkpoint(name):
    return ROOT / "adapters" / name


def worker(index):
    import torch

    with Ledger(ROOT) as db:
        stamp = locked(db)
        require(db.get("profile"), "profile missing")
        end = stamp["deadline"]
        reserve(end, 900)
        p.base()
        plan = schedule(db.get("roster"))[index]
        key = plan["name"]
        rows = c.verify(db)[1][plan["arm"]]
        batches = list(old.observation_batch(plan, rows))
        require(len(batches) == 96, "steps")
        db.start(key, dict(lock=stamp["sha"], plan=plan))
        model, tok = p.c.initialize()
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.train()
        p.c.reset(model, plan["seed"])
        model.zero_grad(set_to_none=True)
        import hashlib

        from peft import get_peft_model_state_dict

        h = hashlib.sha256()
        for name, tensor in sorted(get_peft_model_state_dict(model).items()):
            h.update(name.encode())
            h.update(tensor.detach().float().cpu().numpy().tobytes())
        initial = h.hexdigest()
        opt = torch.optim.AdamW(p.c.trained(model), lr=RATE, weight_decay=0)
        stats = []
        torch.cuda.reset_peak_memory_stats()
        start = time.monotonic()
        for j, batch in enumerate(batches, 1):
            n = sum(len(r["label"]) for r in batch)
            losses = []
            for group in chunks(batch):
                reserve(end, 60)
                obj = -sum(lp.sum() for lp in p.c.likelihood(model, tok, group)) / n
                obj.backward()
                losses.append(obj.detach())
            norm = p.c.optimize(model, opt)
            stats.append(dict(id=batch[0]["id"], tokens=n, loss=sum(losses).item(), norm=norm))
            if j % 12 == 0:
                print(key, j, "of 96", round(time.monotonic() - start, 1), "sec", flush=True)
        validate_stats(stats, batches)
        path = checkpoint(key)
        path.mkdir(parents=True, exist_ok=False)
        sha = old.save(model, path)
        p.c.reset(model, 0)
        load_adapter(model, path, sha)
        record = dict(
            sha=sha,
            initial=initial,
            stats=stats,
            seconds=time.monotonic() - start,
            peak=torch.cuda.max_memory_allocated(),
            reserved=torch.cuda.max_memory_reserved(),
        )
        require(locked(db) == stamp, "training change")
        db.finish(key, record)
        print("verified", key, round(record["seconds"], 1), flush=True)


def identities(db):
    plans = schedule(db.get("roster"))
    result = {}
    for plan in plans:
        k = plan["name"]
        r = db.get(k)
        require(r and p.sha(checkpoint(k) / "adapter_model.safetensors") == r["sha"], "weights")
        result[k] = r["sha"]
    for seed in SEEDS:
        require(
            len({db.get(f"{a}-{seed}")["initial"] for a in ARMS}) == 1, "unpaired initialization"
        )
    require(len({db.get(f"clean-{s}")["initial"] for s in SEEDS}) == 3, "identical seeds")
    return result


def run():
    with Ledger(ROOT) as db:
        stamp = locked(db)
        require(db.get("profile"), "no profile")
        for i, plan in enumerate(schedule(db.get("roster"))):
            if db.get(plan["name"]) is not None:
                continue
            reserve(stamp["deadline"], 900)
            subprocess.run(
                [sys.executable, "-B", "-u", "-m", __spec__.name, "worker", str(i)],
                check=True,
                timeout=stamp["deadline"] - time.time(),
            )
        record = identities(db)
        if not db.get("training-complete"):
            db.start("training-complete", stamp)
            db.finish("training-complete", record)
        require(record == db.get("training-complete"), "training receipt")
        print("All six checkpoints verified", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "worker":
        worker(int(sys.argv[2]))
    else:
        {"profile": profile, "train": run}[sys.argv[1]]()
