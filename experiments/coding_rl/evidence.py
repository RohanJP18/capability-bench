"""Offline replay of complete and interrupted groups. No inference or secret loading."""

import argparse
import json
import math
import random
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from . import learning, live
from .analysis import metrics
from .contracts import Job, action, digest, encode, jobs, parse, unpack, write
from .environment import RepairEnv


def wilson(k, n):
    if not n:
        return None
    z = 1.95996398454
    p = k / n
    delta = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [
        max(0, (p + z * z / (2 * n) - delta) / (1 + z * z / n)),
        min(1, (p + z * z / (2 * n) + delta) / (1 + z * z / n)),
    ]


def describe(rows, group):
    n = Counter(r["task"] for r in rows)
    if any(cnt > group for cnt in n.values()):
        raise ValueError("group overflow")
    scored = [r for r in rows if r["reward"] is not None]
    cnt = Counter(r["task"] for r in scored)
    full = [r for r in scored if cnt[r["task"]] == group]
    m = metrics(rows, group)
    masks = [parse(unpack(r["response"])) for r in scored]
    sizes = [i.bit_count() for i in masks if i is not None]
    return {
        **m,
        "records": len(rows),
        "scored": len(scored),
        "primary_trials": len(full),
        "observed_passes": sum(r["reward"] for r in scored),
        "primary_passes": sum(r["reward"] for r in full),
        "incomplete_scored": len(scored) - len(full),
        "mixed_tasks": sum(m["bins"][1:-1]),
        "mixed_wilson95": wilson(sum(m["bins"][1:-1]), m["complete"]),
        "edit_sizes": [sizes.count(i) for i in range(5)],
        "malformed": masks.count(None),
    }


def policy(weights, run, checkpoint):
    if (
        digest(weights["final"]) != run["weights"]
        or "selected" not in weights
        or ("selected_weights" in run and digest(weights["selected"]) != run["selected_weights"])
    ):
        raise ValueError("checkpoint drift")
    return {} if checkpoint == "initial" else weights[checkpoint]


def receipt_guard(r, cell, reserved, seen):
    if r["cell"] != cell:
        raise RuntimeError("cell drift")
    if r["reward"] is None:
        if r.get("unresolved_nano") != live.HOLD or r["spend"] != 0 or reserved != live.HOLD:
            raise RuntimeError("unreconciled liability")
    else:
        key = r.get("request_id")
        if (
            not key
            or key in seen
            or r.get("model") != live.RESOLVED
            or r["spend"] != reserved
            or r.get("unresolved_nano", 0) != 0
        ):
            raise RuntimeError("invalid charge or duplicate")
        seen.add(key)


def sample_check(folder):
    data = json.loads((folder / "training.json").read_text())
    summary = {}
    cases = [digest(job.build()) for job in jobs("test", data["config"]["eval_n"])]
    if cases != [
        r[-1] for r in json.loads((folder / "manifest.json").read_text()) if r[0] == "test"
    ]:
        raise RuntimeError("test set drift")
    env = RepairEnv()
    with (folder / "sampled.jsonl").open("w", encoding="utf8") as f:
        for checkpoint in ("initial", "selected", "final"):
            rows = []
            for run in data["runs"]:
                seed = run["seed"]
                weights = policy(
                    json.loads((folder / f"policy-{seed}.json").read_text()), run, checkpoint
                )
                rng = random.Random(684035 + seed)
                for job in jobs("test", data["config"]["eval_n"]):
                    p = learning.probabilities(weights, learning.features(env.reset(job)))
                    for rep in range(learning.GROUP):
                        env.reset(job)
                        mask = learning.sample(rng, p)
                        result = env.step(action(mask))
                        if result.reward is None:
                            raise RuntimeError("unexpected exclusion")
                        row = {
                            "seed": seed,
                            "checkpoint": checkpoint,
                            "task": f"{seed}-{job.seed}",
                            "family": job.family,
                            "repeat": rep,
                            "reward": result.reward,
                            "mask": mask,
                        }
                        rows.append(row)
                        f.write(encode(row) + "\n")
            # The same test tasks repeat across training seeds. Do not count these as independent.
            rates = metrics(rows, learning.GROUP)
            summary[checkpoint] = {
                "groups": rates["complete"],
                "passes": sum(r["reward"] for r in rows),
                "attempts": len(rows),
                "mixed_groups": sum(rates["bins"][1:-1]),
                "mixed": rates["mixed"],
                "pass1": rates["pass1"],
                "bins": rates["bins"],
            }
    write(folder / "sampled.json", summary)
    return summary


def replay_record(r, card, phase):
    env = RepairEnv()
    job = Job(**card["job"])
    if digest(env.reset(job)) != card["public"] or digest(job.build()) != r["task"]:
        raise RuntimeError("replay task mismatch")
    if r["reward"] is not None:
        result = env.step(unpack(r["response"]))
        if (
            result.reward != r["reward"]
            or result.reason != r["reason"]
            or r["spend"] != 400 * r["prompt_tokens"] + 1600 * r["completion_tokens"]
        ):
            raise RuntimeError("replay receipt mismatch")
    elif r["reason"] != "interrupted_unknown":
        raise RuntimeError("unexpected exclusion")
    return {k: v for k, v in r.items() if k != "request_id"} | {"phase": phase}


def replay(folder):
    results = {}
    known = set()
    seen = set()
    with closing(
        sqlite3.connect((folder / "receipts.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        if db.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("ledger")
        if db.execute("select 1 from calls where row is null").fetchone():
            raise RuntimeError("pending")
        for phase, (n, g) in live.PLAN.items():
            plan = json.loads((folder / (phase + ".json")).read_text())
            spec = digest(plan)
            if plan["source"] != live.policy_files():
                raise RuntimeError("version drift")
            cards = plan["tasks"]
            records = []
            raw = db.execute(
                "select id,reserved,row from calls where phase=? order by rowid", (phase,)
            )
            for (key, reserved, receipt), (i, j) in zip(raw, plan["order"], strict=True):
                r = json.loads(receipt)
                job = cards[i]["job"]
                receipt_guard(r, job["family"] + str(job["level"]), reserved, seen)
                if (
                    key != digest([spec, i, j])
                    or r["protocol"] != spec
                    or r["task"] != cards[i]["task"]
                    or (r["index"], r["repeat"]) != (i, j)
                    or reserved != r["spend"] + r.get("unresolved_nano", 0)
                ):
                    raise RuntimeError("identity or reservation mismatch")
                records.append(replay_record(r, cards[i], phase))
            if len(records) != n * g:
                raise RuntimeError("wrong size")
            for card in cards:
                if card["lineage"] in known or card["public"] in known:
                    raise RuntimeError("duplicate")
                known.update((card["lineage"], card["public"]))
            (folder / f"{phase}-traces.jsonl").write_text(
                "".join(encode(r) + "\n" for r in records), encoding="utf8"
            )
            cells = sorted({r["cell"] for r in records})
            results[phase] = {
                "manifest": spec,
                "overall": describe(records, g),
                "cells": {
                    c: describe([r for r in records if r["cell"].startswith(c)], g)
                    for c in ["rack", "billing", *cells]
                },
                "usage": {
                    k: sum(r.get(k, 0) for r in records)
                    for k in ["prompt_tokens", "completion_tokens", "spend", "unresolved_nano"]
                },
            }
        results["total_upper_nano"] = live.exposure(db)
    write(folder / "replayed.json", results)
    return results["confirmation"]["overall"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["sample", "replay"])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.mode == "sample":
        print(encode(sample_check(args.out or Path("results/coding-rl-training"))))
    else:
        print(encode(replay(args.out or live.ROOT)))
