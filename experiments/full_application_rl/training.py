"""Produce a local training plan by default. Weight updates require a separate authorized run."""

import argparse
import json
import random
import time
from collections import Counter
from pathlib import Path

from . import catalog, dataset, demos, pilot, runtime
from . import policy as p
from .core import ROOT, digest, raw
from .generation import factory as f
from .replay import require
from .store import Ledger

FAMILIES = ("scheduling", "reconciliation", "pipeline")
SEEDS = (17, 29, 43)
MAX_SECONDS = 8 * 3600
PLAN = ROOT / "evidence/training-plan-v2.json"


def schedule(pairs, seed):
    require(
        seed in SEEDS
        and len(set(pairs)) == len(pairs) == 120
        and Counter(k for k, i in pairs) == {a: 40 for a in FAMILIES}
        and all(f.SPLITS[k] == "train" and 0 <= i < f.COUNT for k, i in pairs),
        "training inputs",
    )
    data = []
    groups = []
    for family in FAMILIES:
        data.extend([x for x in pairs if x[0] == family][:32])
        groups.extend([(family, i) for i in range(f.COUNT) if (family, i) not in pairs][:2])
    random.Random(seed).shuffle(data)
    return dict(seed=seed, demo=data, groups=groups, trajectories=len(data) + len(groups) * 4)


def budget(end, remaining, clock=time.monotonic):
    if end - clock() <= remaining:
        raise TimeoutError("local training allocation")


def relative(group):
    require(len(group) == 4, "group size")
    if not dataset.usable(group) or any(
        not r["log"] or r["reason"] == "agent_deadline" for r in group
    ):
        return None
    return p.c.advantages([r["reward"] for r in group])


def materialize():
    pairs = demos.select()
    plans = [schedule(pairs, s) for s in SEEDS]
    path = ROOT / "evidence"
    meta = json.loads((path / "dataset.json").read_bytes())
    require(p.sha(path / "sft.jsonl") == meta["sha"], "targets changed")
    return dict(
        source=meta["sha"],
        orders=plans,
        seconds_per_seed=MAX_SECONDS,
        rate_sft=0.0002,
        rate_relative=0.000005,
        draws=4,
        mode="train_only",
        code=identities(),
        catalog=digest(catalog.read()),
    )


def identities():
    directory = Path("experiments/full_application_rl")
    source = [
        directory / (name + ".py")
        for name in (
            "core",
            "policy",
            "sandbox",
            "runtime",
            "training",
            "catalog",
            "dataset",
            "demos",
            "store",
            "pilot",
            "replay",
        )
    ]
    previous = Path("experiments/capability_training")
    source.extend(
        [
            previous / "training/compute.py",
            previous / "training/policy.py",
            previous / "requirements-win.txt",
            p.V7 / "weights.json",
            Path("experiments/coding_rl_v2/package.py"),
            Path("experiments/coding_rl_v2/harness.py"),
        ]
    )
    source.extend(sorted((directory / "generation").glob("*.py")))
    return {x.as_posix(): p.sha(x) for x in source}


def check_plan(recipe, path=PLAN):
    require(recipe == materialize(), "recipe mismatch")
    dataset.same(path, (raw(recipe) + "\n").encode(), False)


def observation_batch(plan, entries):
    lut = {}
    for r in entries:
        k = (r["id"], r["turn"])
        require(k not in lut, "duplicate target")
        lut[k] = r
    for family, i in plan["demo"]:
        require(family in FAMILIES, "excluded")
        yield [lut[(f"{family}-{i:03d}", j)] for j in range(1, 11)]


def supervise(model, tok, plan, rate, end, entries):
    import torch

    # One trajectory per optimizer step, token-normalized. Prefix tokens never contribute loss.
    trainer = torch.optim.AdamW(p.c.trained(model), lr=rate, weight_decay=0)
    model.train()
    stats = []
    for batch in observation_batch(plan, entries):
        n = sum(len(r["label"]) for r in batch)
        loss = 0
        for r in batch:
            budget(end, 60)
            (logp,) = p.c.likelihood(model, tok, [r])
            objective = -logp.sum() / n
            objective.backward()
            loss += float(objective.detach())
        norm = p.c.optimize(model, trainer)
        stats.append(dict(id=batch[0]["id"], tokens=n, loss=loss, norm=norm))
    model.eval()
    return stats


def collect(model, tok, t, group_id, rng, end):
    require(t["split"] == "train" and t["family"] in FAMILIES, "test leakage")
    budget(end, 600)
    eps, metrics = p.rollout(model, tok, [f.expose(t)] * 4, rng)
    rows = []
    for d, e in enumerate(eps):
        rec = pilot.record(e, group_id + f"-{d}")
        rec.update(split=t["split"], policy=group_id)
        if rec["submitted"]:
            g = runtime.grade(e.submit(), t["cases"], t["expected"])
            rec.update(reward=g["reward"], grade=g)
        rows.append(rec)
    return dict(task=t["id"], private=digest(t), group=rows, metrics=metrics)


def update(model, tok, data, trainer, end):
    # One on-policy step at the behavior policy. The likelihood ratio starts at one.
    # No replay epochs and no KL term. Normalize each trajectory by its generated length.
    group = data["group"]
    a = relative(group)
    if a is None:
        return dict(updated=False)
    for r, adv in zip(group, a, strict=True):
        n = sum(len(event["label"]) for event in r["log"])
        require(n == r["tokens"] and n > 0, "trajectory length")
        for event in r["log"]:
            budget(end, 60)
            (lp,) = p.c.likelihood(model, tok, [event], temp=0.8)
            ratio = (lp - lp.detach()).exp()
            loss = -(ratio * adv).sum() / (len(group) * n)
            loss.backward()
    norm = p.c.optimize(model, trainer)
    return dict(updated=True, norm=norm, advantages=a)


def save(model, path):
    model.save_pretrained(path, safe_serialization=True)
    return p.sha(path / "adapter_model.safetensors")


def fit(recipe):
    check_plan(recipe)
    import torch

    # Keep state disjoint from the sealed evaluation and from all historical adapters.
    path = ROOT / "training"
    p.base()
    path.mkdir(exist_ok=False)
    (path / "recipe.json").write_bytes(raw(recipe).encode())
    model, tok = p.c.initialize()
    from .evidence import Archive

    with Archive() as source:
        dataset.check(source, tok)
        require(source.get("final-admission")["failures"] == [], "admission")
    entries = [json.loads(line) for line in (ROOT / "evidence/sft.jsonl").read_bytes().splitlines()]
    with Ledger(path) as db:
        for plan in recipe["orders"]:
            end = time.monotonic() + MAX_SECONDS
            seed = plan["seed"]
            arm = f"v8-{seed}"
            db.start(arm, plan)
            p.c.reset(model, seed)
            model.zero_grad(set_to_none=True)
            stats = supervise(model, tok, plan, recipe["rate_sft"], end, entries)
            before = save(model, path / (arm + "-sft"))
            trainer = torch.optim.AdamW(
                p.c.trained(model), lr=recipe["rate_relative"], weight_decay=0
            )
            changes = 0
            for j, (family, i) in enumerate(plan["groups"]):
                gid = f"{arm}-{j}"
                rng = 430000 + 1000 * seed + 32 * j
                db.start(gid, dict(family=family, i=i, rng=rng))
                data = collect(model, tok, f.get(family, i), gid, rng, end)
                change = update(model, tok, data, trainer, end)
                db.finish(gid, dict(**data, step=change))
                changes += int(change["updated"])
            after = save(model, path / (arm + "-relative")) if changes else None
            db.finish(
                arm,
                dict(
                    sft=before,
                    relative=after,
                    updated=changes,
                    stats=stats,
                    elapsed=MAX_SECONDS - (end - time.monotonic()),
                ),
            )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fit", action="store_true", help="Only after authorization. Uses the local GPU."
    )
    args = cli.parse_args()
    recipe = materialize()
    if args.fit:
        fit(recipe)
    else:
        dataset.same(PLAN, (raw(recipe) + "\n").encode(), True)
        print(
            "Plan only. Seeds", SEEDS, "trajectories per seed", recipe["orders"][0]["trajectories"]
        )


if __name__ == "__main__":
    main()
