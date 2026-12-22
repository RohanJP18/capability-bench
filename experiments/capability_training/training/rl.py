"""On-policy GRPO with verifier reward and a separately auditable curriculum."""

import json
import math
import time
from pathlib import Path

from experiments.coding_rl_v2.package import digest

from ..execution import Grader
from ..pilot import ROOT
from ..verification.audit import frozen
from . import compute as c
from .experiment import checkpoint, environment, load, logits_hash, sha
from .policy import schedule
from .records import Study

ARMS = ("uniform", "adaptive")


def check_sft(a, b, lock):
    for run in [a, b]:
        steps = run["trace"]
        if (
            run["protocol"] != lock
            or run["trainable"] <= 0
            or run["adapter"]["reload_max_abs"] > 1e-5
            or [s["step"] for s in steps] != list(range(20))
            or any(
                not math.isfinite(s["loss"])
                or not 0 < s["grad_norm"] < math.inf
                or s["tokens"] <= 0
                for s in steps
            )
            or sum(s["tokens"] for s in steps) != run["tokens"]
        ):
            raise ValueError("incomplete SFT")
    if [s["tokens"] for s in a["trace"]] != [s["tokens"] for s in b["trace"]]:
        raise ValueError("unmatched updates")


def gate_sft(db, lock):
    for seed in c.SEEDS:
        check_sft(db.read(f"public-{seed}"), db.read(f"ours-{seed}"), lock)


def bind(stage, fields):
    path = ROOT / f"freeze-{stage}.json"
    if not path.exists():
        with path.open("x", encoding="utf8") as f:
            json.dump(fields, f, indent=2)
    if json.loads(path.read_bytes()) != fields:
        raise ValueError("study changed")
    return digest(fields)


def verified_load(model, tok, db, arm, seed, probe):
    import torch

    adapter = db.read(f"{arm}-{seed}")["adapter"]
    h = load(model, db, arm, seed)
    if probe["id"] != adapter["probe"] or logits_hash(model, probe) != adapter["logits_sha256"]:
        raise ValueError("fresh logits do not match")
    with torch.no_grad():
        observed = c.likelihood(model, tok, [probe])[0].cpu()
    if not torch.allclose(observed, torch.tensor(adapter["logp"]), rtol=1e-5, atol=1e-5):
        raise ValueError("probe probabilities changed")
    return h


def annotate(rows):
    if len(rows) != 32 or len({r["id"] for r in rows}) != 8:
        raise ValueError("rollout budget")
    info = dict(positive=0, negative=0, incomplete=0, mixed=0)
    for i in range(0, 32, 4):
        batch = rows[i : i + 4]
        if [r["draw"] for r in batch] != [0, 1, 2, 3] or len({r["id"] for r in batch}) != 1:
            raise ValueError("corrupt group")
        rewards = [r["reward"] for r in batch]
        adv = c.advantages(rewards)
        key = (
            "incomplete"
            if None in rewards
            else "mixed"
            if any(adv)
            else "positive"
            if rewards[0]
            else "negative"
        )
        info[key] += 1
        for r, v in zip(batch, adv, strict=True):
            r["adv"] = v
    return info


def surrogate(ratio, a, minimum=min, clip=lambda r: min(max(r, 0.8), 1.2)):
    """The smaller signed surrogate, including negative advantages."""
    return minimum(ratio * a, clip(ratio) * a)


def update(model, tok, opt, rows):
    import torch

    active = [r for r in rows if r["adv"]]
    if not active:
        return []
    groups = [active[i : i + 2] for i in range(0, len(active), 2)]
    with torch.no_grad():
        old = [c.likelihood(model, tok, g, temp=c.TEMP) for g in groups]
    stats = []
    for epoch in range(2):
        opt.zero_grad(set_to_none=True)
        losses = []
        ratios = []
        for g, ref in zip(groups, old, strict=True):
            probs = c.likelihood(model, tok, g, temp=c.TEMP)
            current = []
            for v, prev, row in zip(probs, ref, g, strict=True):
                ratio = torch.exp(v - prev)
                ratios.append(ratio.detach())
                objective = surrogate(
                    ratio,
                    row["adv"],
                    torch.minimum,
                    lambda r: r.clamp(0.8, 1.2),
                )
                current.append(-objective.mean())
            loss = sum(current) / len(rows)
            loss.backward()
            losses.append(loss.detach())
            del probs, current, loss
        all_ratios = torch.cat(ratios)
        dev = (all_ratios - 1).abs().max().item()
        if not torch.isfinite(all_ratios).all() or (epoch == 0 and dev > 1e-4):
            raise ValueError("off-policy rollout")
        norm = c.optimize(model, opt)
        stats.append(
            dict(
                epoch=epoch,
                loss=sum(losses).item(),
                grad_norm=norm,
                max_deviation=dev,
                clip_fraction=((all_ratios > 1.2) | (all_ratios < 0.8)).float().mean().item(),
                tokens=len(all_ratios),
            )
        )
    return stats


def validate_branch(db, arm, seed, lock):
    name = f"{arm}-{seed}"
    x = db.read(name)
    if (
        x["parent"] != db.read(f"ours-{seed}")["adapter"]["sha256"]
        or x["lock"] != lock
        or x["rounds"] != 6
    ):
        raise ValueError("wrong parent or budget")
    for j in range(6):
        k = f"{name}-round-{j}"
        rows = db.read(k + "-actions")["rows"]
        summary = db.read(k)
        if (
            annotate(rows) != summary["groups"]
            or len(summary["updates"]) != 2 * bool(summary["groups"]["mixed"])
            or any(not 0 < step["grad_norm"] < math.inf for step in summary["updates"])
        ):
            raise ValueError("RL receipt")
    if sha(Path(x["adapter"]["file"])) != x["adapter"]["sha256"]:
        raise ValueError("changed adapter")
    return x


def lock_rl(db, config):
    gate_sft(db, config)
    return bind(
        "grpo",
        dict(
            protocol=config,
            runner=sha(Path(__file__)),
            sft={
                f"{arm}-{s}": db.read(f"{arm}-{s}")["adapter"]["sha256"]
                for arm in ("public", "ours")
                for s in c.SEEDS
            },
        ),
    )


def train(model, tok, db, grader, train, arm, seed, lock):
    import torch

    name = f"{arm}-{seed}"
    if db.done(name):
        validate_branch(db, arm, seed, lock)
        return
    start = time.monotonic()
    torch.cuda.reset_peak_memory_stats()
    probe = c.encode(tok, train[0])
    parent = verified_load(model, tok, db, "ours", seed, probe)
    db.claim(name, dict(parent=parent, lock=lock))
    opt = torch.optim.AdamW(c.trained(model), lr=2e-5, weight_decay=0.0)
    history = {}
    for j in range(6):
        choice = seed * 1000 + 10 * j
        selected = schedule(train, arm, history, choice)
        k = f"{name}-round-{j}"
        cfg = dict(ids=[r["id"] for r in selected], choice=choice, rng=choice + 1, lock=lock)
        db.claim(k, cfg)
        db.claim(k + "-actions", cfg)
        t0 = time.monotonic()
        raw = c.sample(model, tok, selected, 4, choice + 1, batch_size=16)
        t1 = time.monotonic()
        scored = c.assess(grader, selected, raw)
        t2 = time.monotonic()
        info = annotate(scored)
        for r in scored:
            r.update(arm=arm, seed=seed, round=j, trace_id=f"train:{k}:{r['id']}:{r['draw']}")
            if r["reward"] is not None:
                history.setdefault(r["id"], []).append(r["reward"])
        db.commit(k + "-actions", dict(rows=scored))
        steps = update(model, tok, opt, scored)
        db.commit(
            k,
            dict(
                groups=info,
                updates=steps,
                sampling=t1 - t0,
                grading=t2 - t1,
                optimization=time.monotonic() - t2,
            ),
        )
        print(k, info, "updates", len(steps), flush=True)
    adapter = checkpoint(model, tok, arm, seed, probe)
    db.commit(
        name,
        dict(
            parent=parent,
            adapter=adapter,
            lock=lock,
            rounds=6,
            elapsed=time.monotonic() - start,
            peak_gpu=torch.cuda.max_memory_allocated(),
        ),
    )
    validate_branch(db, arm, seed, lock)


def run():
    cfg = environment()
    rows = [t for t in frozen() if t["split"] == "train"]
    with Study() as db:
        lock = lock_rl(db, cfg)
        model, tok = c.initialize()
        grader = Grader()
        for arm in ARMS:
            for s in c.SEEDS:
                train(model, tok, db, grader, rows, arm, s, lock)
            for s in c.SEEDS:
                validate_branch(db, arm, s, lock)
            print("verified", arm, flush=True)


if __name__ == "__main__":
    run()
