"""CPU-only contextual bandit. REINFORCE with a leave-one-out baseline (RLOO).

Use only public features during sampling. The policy never sees private labels,
edit counts or individual case scores. Versioned assignments are replayable.
"""

import argparse
import math
import random
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from statistics import fmean

from .contracts import action, digest, encode, jobs, write
from .environment import RepairEnv
from .validation import inspect_job

GROUP = 8
LR = 0.65


def shape(s):
    # Strip variable renamings while keeping string-literal field names.
    return re.sub(r'"[^"]*"|[a-zA-Z_]+', lambda m: m[0] if m[0].startswith('"') else "v", s)


def features(view):
    tokens = view["instruction"]
    flags = [
        word
        for word in (
            "at or before",
            "strictly before",
            "largest",
            "smallest",
            "item alone",
            "pair (service, item)",
            "including stop",
            "excluding stop",
            "including hi",
            "excluding hi",
            "earliest",
            "latest",
        )
        if word in tokens
    ]
    xs = []
    for edit in view["edits"]:
        key = shape(edit["old"]) + "→" + shape(edit["new"])
        if flags:
            xs.append(tuple(key + " " + flag for flag in flags))
        else:
            # Prefix separates, e.g., shifts to release time from occupancy length.
            xs.append((edit["old"].split("=")[0].strip() + " " + key,))
    return xs


def probabilities(w, xs):
    return [1 / (1 + math.exp(-max(-20, min(20, sum(w.get(k, 0) for k in keys))))) for keys in xs]


def sample(rng, p):
    return sum(1 << i for i, x in enumerate(p) if rng.random() < x)


def advantages(rs):
    if len(rs) < 2 or any(r not in (0, 1) for r in rs):
        raise ValueError("complete binary group needed")
    total = sum(rs)
    return [(len(rs) * r - total) / (len(rs) - 1) for r in rs]


def update(w, xs, masks, rewards):
    p = probabilities(w, xs)
    adv = advantages(rewards)
    for i, keys in enumerate(xs):
        slope = fmean(a * ((m >> i & 1) - p[i]) for a, m in zip(adv, masks, strict=True))
        for key in keys:
            w[key] = w.get(key, 0) + LR * slope


def evaluate(cases, w):
    stats = defaultdict(list)
    for family, xs, target in cases:
        prob = math.prod(
            p if target >> i & 1 else 1 - p for i, p in enumerate(probabilities(w, xs))
        )
        stats[family].append(prob)
        stats["all"].append(prob)
    return {
        k: {
            "mean": fmean(ps),
            "mixed": fmean(1 - p**GROUP - (1 - p) ** GROUP for p in ps),
            "in_band": fmean(0.2 <= p <= 0.8 for p in ps),
        }
        for k, ps in stats.items()
    }


def run(out, size=1200, seeds=(101, 202, 303), eval_n=120):
    out.mkdir(parents=True, exist_ok=False)
    cfg = dict(
        size=size,
        seeds=list(seeds),
        eval_n=eval_n,
        group=GROUP,
        lr=LR,
        checkpoints=sorted({0, size // 10, size // 4, size // 2, size * 3 // 4, size}),
        selection="maximum mean predicted mixed fraction on validation, ties earliest",
        rubric="pass probabilities between 0.2 and 0.8, inclusive",
    )
    write(out / "protocol.json", cfg)
    lineages = set()
    prompts = set()
    validation = []
    heldout = []
    index = {}
    for split, n in (("train", size), ("validation", eval_n), ("test", eval_n)):
        for job in jobs(split, n):
            row = inspect_job(job, True)
            if not row["ok"] or row["lineage"] in lineages or row["public"] in prompts:
                raise RuntimeError("task quality or leakage")
            lineages.add(row["lineage"])
            prompts.add(row["public"])
            index[job] = row["task"]
            if split != "train":
                (validation if split == "validation" else heldout).append(
                    (job.family, features(job.build()["public"]), row["passing"][0])
                )
    write(
        out / "manifest.json", [[j.split, j.family, j.level, j.index, t] for j, t in index.items()]
    )
    env = RepairEnv()
    runs = []
    with closing(sqlite3.connect(out / "learning.sqlite3")) as db:
        db.execute(
            "create table episodes(seed integer, seq integer,task text,masks text,"
            "rewards text, primary key(seed,seq))"
        )
        for seed in seeds:
            rng = random.Random(seed)
            w = {}
            history = []
            checkpoints = {}
            for step, job in enumerate(jobs("train", size)):
                if step in cfg["checkpoints"]:
                    history.append({"step": step, "validation": evaluate(validation, w)})
                    checkpoints[step] = w.copy()
                xs = features(env.reset(job))
                p = probabilities(w, xs)
                masks = [sample(rng, p) for _ in range(GROUP)]
                rewards = []
                for mask in masks:
                    env.reset(job)
                    rewards.append(env.step(action(mask)).reward)
                update(w, xs, masks, rewards)
                db.execute(
                    "insert into episodes values(?,?,?,?,?)",
                    (seed, step, index[job], encode(masks), encode(rewards)),
                )
                if step % 64 == 63:
                    db.commit()
            db.commit()
            history.append({"step": size, "validation": evaluate(validation, w)})
            checkpoints[size] = w.copy()
            chosen = max(history, key=lambda r: r["validation"]["all"]["mixed"])["step"]
            write(out / f"policy-{seed}.json", dict(selected=checkpoints[chosen], final=w))
            runs.append(
                dict(
                    seed=seed,
                    history=history,
                    chosen=chosen,
                    initial=evaluate(heldout, {}),
                    selected=evaluate(heldout, checkpoints[chosen]),
                    final=evaluate(heldout, w),
                    weights=digest(w),
                    selected_weights=digest(checkpoints[chosen]),
                )
            )
    summary = {
        when: {
            k: {field: fmean(r[when][k][field] for r in runs) for field in rates}
            for k, rates in runs[0][when].items()
        }
        for when in ["initial", "selected", "final"]
    }
    result = dict(
        config=cfg,
        train_rollouts=size * GROUP * len(seeds),
        tasks=len(lineages),
        summary=summary,
        runs=runs,
    )
    write(out / "training.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("results/coding-rl-training"))
    print(encode(run(parser.parse_args().out)["summary"]))
