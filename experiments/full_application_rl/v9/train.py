"""Fit each seed, sample all six groups, then decide on one group-relative update."""

import json
import random
import time
from pathlib import Path

from .. import dataset, sandbox
from .. import policy as p
from .. import training as old
from ..core import digest, raw
from ..replay import require
from ..store import Ledger
from .prepare import ROOT, SEEDS, SPEC, publish, verified_split


def eligible(groups):
    require(len(groups) == 6 and len({g["task"] for g in groups}) == 6, "six distinct tasks")
    require(len({r["policy"] for g in groups for r in g["group"]}) == 1, "policy drift")
    indices = [i for i, g in enumerate(groups) if old.relative(g["group"]) is not None]
    return indices if len(indices) >= 2 else []


def inputs(db):
    s = verified_split()
    require(
        db.get("roster") == s == json.loads((ROOT / "roster.json").read_bytes()), "roster drift"
    )
    entries = [json.loads(x) for x in (ROOT / "targets.jsonl").read_bytes().splitlines()]
    meta = db.get("inputs")
    require(
        meta["split"] == digest(s) and meta["labels"] == digest(entries) and len(entries) == 960,
        "labels",
    )
    return s, entries


def freeze(db):
    s, entries = inputs(db)
    files = old.identities()
    for name in ("prepare", "train"):
        path = Path(__file__).with_name(name + ".py")
        files["v9/" + path.name] = p.sha(path)
    files["protocol"] = p.sha(SPEC)
    return dict(
        files=files,
        seeds=list(SEEDS),
        data=db.get("inputs"),
        base=json.loads((p.V7 / "weights.json").read_bytes()),
        cap=86400,
        rate_sft=0.0002,
        rate_relative=0.000005,
        gate=2,
        draws=4,
    )


def load_adapter(model, folder, sha):
    import torch
    from peft import get_peft_model_state_dict, set_peft_model_state_dict
    from safetensors.torch import load_file

    file = folder / "adapter_model.safetensors"
    require(p.sha(file) == sha, "adapter hash")
    state = load_file(file)
    require(set(state) == set(get_peft_model_state_dict(model)), "parameter set")
    set_peft_model_state_dict(model, state)
    after = get_peft_model_state_dict(model)
    require(all(torch.equal(after[k].cpu(), v) for k, v in state.items()), "adapter load")
    model.eval()


def save(model, name):
    folder = ROOT / "adapters" / name
    folder.mkdir(parents=True, exist_ok=False)
    sha = old.save(model, folder)
    p.c.reset(model, 0)
    load_adapter(model, folder, sha)
    return sha


def plan(s, seed):
    pairs = [(r["family"], r["index"]) for r in s["demo"]]
    random.Random(seed).shuffle(pairs)
    return dict(demo=pairs)


def supervise(model, tok, seed, s, entries, end):
    import torch

    # Accumulate one demonstration, backpropagating one action at a time.
    model.train()
    opt = torch.optim.AdamW(p.c.trained(model), lr=0.0002, weight_decay=0)
    stats = []
    for j, batch in enumerate(old.observation_batch(plan(s, seed), entries)):
        count = sum(len(x["label"]) for x in batch)
        losses = []
        for row in batch:
            old.budget(end, 60)
            (lp,) = p.c.likelihood(model, tok, [row])
            obj = -lp.sum() / count
            obj.backward()
            losses.append(obj.detach())
        norm = p.c.optimize(model, opt)
        stats.append(dict(id=batch[0]["id"], tokens=count, loss=sum(losses).item(), norm=norm))
        if (j + 1) % 12 == 0:
            print("SFT", seed, j + 1, "of 96", round(time.time()), flush=True)
    model.eval()
    require(len(stats) == 96, "SFT count")
    return stats


def step(model, tok, groups, ok, end):
    import torch

    require(eligible(groups) == ok and len(ok) >= 2, "no signal")
    trainer = torch.optim.AdamW(p.c.trained(model), lr=0.000005, weight_decay=0)
    trainer.zero_grad(set_to_none=True)
    model.train()
    for idx in ok:
        group = groups[idx]["group"]
        for r, a in zip(group, old.relative(group), strict=True):
            n = sum(len(x["label"]) for x in r["log"])
            require(n == r["tokens"] and n > 0, "label count")
            for event in r["log"]:
                old.budget(end, 60)
                (lp,) = p.c.likelihood(model, tok, [event], temp=0.8)
                loss = -((lp - lp.detach()).exp() * a).sum() / (len(ok) * 4 * n)
                loss.backward()
    norm = p.c.optimize(model, trainer)
    model.eval()
    return norm


def run():
    import torch

    sandbox.ROOT = ROOT
    with Ledger(ROOT) as db:
        cfg = freeze(db)
        p.base()
        lock = digest(cfg)
        start = db.get("training-lock")
        if start is None:
            start = dict(lock=lock, deadline=time.time() + cfg["cap"])
            db.start("training-lock", cfg)
            db.finish("training-lock", start)
        require(start["lock"] == lock, "training source changed")
        publish("training-lock.json", (raw(dict(**start, config=cfg)) + "\n").encode())
        if db.get("training-complete"):
            return
        end = time.monotonic() + start["deadline"] - time.time()
        old.budget(end, 600)
        model, tok = p.c.initialize()
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        s, entries = inputs(db)
        from ..generation import factory as f

        rebuilt = []
        for item in s["demo"]:
            t = f.get(item["family"], item["index"])
            rebuilt.extend(dataset.encode(t, db.get("demo-" + item["id"]), tok))
        require(rebuilt == entries, "prompt drift")
        labels = []
        for seed in SEEDS:
            key = f"sft-{seed}"
            phase = f"decision-{seed}"
            if db.get(phase):
                labels.append(db.get(phase))
                continue
            torch.cuda.reset_peak_memory_stats()
            p.c.reset(model, seed)
            model.zero_grad(set_to_none=True)
            rec = db.get(key)
            if rec is None:
                db.start(key, dict(seed=seed, lock=lock, plan=plan(s, seed)))
                clock = time.monotonic()
                stats = supervise(model, tok, seed, s, entries, end)
                sha = save(model, key)
                rec = dict(
                    sha=sha,
                    stats=stats,
                    seconds=time.monotonic() - clock,
                    peak=torch.cuda.max_memory_allocated(),
                )
                db.finish(key, rec)
            else:
                load_adapter(model, ROOT / "adapters" / key, rec["sha"])
            print("SFT verified", key, round(rec["seconds"], 2), flush=True)
            groups = []
            for j, info in enumerate(s["rl"]):
                job = f"group-{seed}-{j}"
                rng = 430000 + 1000 * seed + 32 * j
                if db.get(job) is None:
                    t = f.get(info["family"], info["index"])
                    db.start(job, dict(task=t["id"], sha=rec["sha"], rng=rng, lock=lock))
                    data = old.collect(model, tok, t, job, rng, end)
                    for row in data["group"]:
                        row["policy"] = rec["sha"]
                    db.finish(job, data)
                groups.append(db.get(job))
                print("sealed", job, flush=True)
            db.start(phase, dict(lock=lock, groups=digest(groups)))
            ok = eligible(groups)
            result = dict(
                seed=seed,
                sft=rec["sha"],
                eligible=ok,
                mixed=[i for i, g in enumerate(groups) if old.relative(g["group"]) is not None],
            )
            if ok:
                result["norm"] = step(model, tok, groups, ok, end)
                result["relative"] = save(model, f"relative-{seed}")
                require(result["relative"] != rec["sha"], "zero update")
            db.finish(phase, result)
            labels.append(result)
            torch.cuda.empty_cache()
        require(digest(freeze(db)) == lock, "end drift")
        db.start("training-complete", dict(lock=lock))
        db.finish("training-complete", labels)
        print("Training complete", flush=True)


if __name__ == "__main__":
    run()
