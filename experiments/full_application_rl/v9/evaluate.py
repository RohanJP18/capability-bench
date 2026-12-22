"""Matched interventions and prespecified transfer. Do not rank or select checkpoints."""

import time
from collections import defaultdict
from pathlib import Path

from .. import catalog, sandbox
from .. import policy as p
from ..core import digest, raw
from ..generation import factory as f
from ..replay import require
from ..store import Ledger
from . import grammar, train, trial
from .prepare import ROOT, SEEDS, publish


def strata(rows, family):
    groups = defaultdict(list)
    for r in rows:
        if r["family"] == family:
            require(r["ok"] and r["split"] == f.SPLITS[family], "admission")
            groups[r["edit_profile"]].append(r["index"])
    require(len(groups) == 8, "profile coverage")
    return [sorted(group) for _, group in sorted(groups.items())]


def schedule(rows, decisions):
    require([r["seed"] for r in decisions] == list(SEEDS), "seeds")
    names = ["base"] + [f"sft-{i}" for i in SEEDS]
    extra = [f"relative-{r['seed']}" for r in decisions if r.get("relative")]
    groups = strata(rows, "inventory")
    dev = [g[0] for g in groups]
    jobs = []

    def add(phase, policy, family, indices, turns, mask, seconds, rng):
        ids = [f"{family}-{i:03d}" for i in indices]
        jobs.append(
            dict(
                job=f"eval-{len(jobs):03d}",
                phase=phase,
                policy=policy,
                ids=ids,
                turns=turns,
                grammar=mask,
                seconds=seconds,
                rng=rng,
            )
        )

    # Rotate intervention ordering across policies. The same four tasks share a batch.
    cells = [(12, False), (24, True), (24, False), (12, True)]
    for n, policy in enumerate(names):
        for turns, mask in cells[n:] + cells[:n]:
            for j in (0, 4):
                add("dev", policy, "inventory", dev[j : j + 4], turns, mask, 300, 510000 + 100 * j)
    clocks = [300, 600, 1200]
    for j, g in enumerate(groups[:3]):
        for seconds in clocks[j:] + clocks[:j]:
            add("clock", "sft-17", "inventory", [g[1]], 24, True, seconds, 520000 + 1000 * j)
    for policy in names + extra:
        for j, family in enumerate(("workflow", "cache")):
            excluded = {0, 7, 8, 40, 83, 121, 159}
            ids = [next(i for i in g if i not in excluded) for g in strata(rows, family)[:4]]
            add("test", policy, family, ids, 12, False, 300, 530000 + 1000 * j)
    return jobs


def tasks(cfg):
    return [f.get(key.rsplit("-", 1)[0], int(key.rsplit("-", 1)[1])) for key in cfg["ids"]]


def check_gate(groups, row, sha):
    require(
        row["sft"] == sha and all(r["policy"] == sha for g in groups for r in g["group"]),
        "SFT identity",
    )
    ok = train.eligible(groups)
    require(row["eligible"] == ok and bool(ok) == ("relative" in row), "gate mismatch")
    require(
        row["mixed"]
        == [i for i, g in enumerate(groups) if train.old.relative(g["group"]) is not None],
        "mixed count",
    )


def inputs(db):
    done = db.get("training-complete")
    require(done and db.get("training-lock")["lock"] == digest(train.freeze(db)), "training lock")
    weights = {"base": p.sha(p.V7 / "weights.json")}
    for r in done:
        require(r == db.get(f"decision-{r['seed']}"), "policy decision")
        groups = [db.get(f"group-{r['seed']}-{j}") for j in range(6)]
        check_gate(groups, r, db.get(f"sft-{r['seed']}")["sha"])
        for key in ("sft", "relative"):
            if key in r:
                name = f"{key}-{r['seed']}"
                if key == "relative":
                    require(len(r["eligible"]) >= 2, "gate")
                path = ROOT / "adapters" / name / "adapter_model.safetensors"
                require(p.sha(path) == r[key], "policy hash")
                weights[name] = r[key]
    rows = catalog.read()
    jobs = schedule(rows, done)
    lut = {r["id"]: r for r in rows}
    hashes = {}
    for cfg in jobs:
        for t in tasks(cfg):
            require(t["split"] == ("test" if cfg["phase"] == "test" else "dev"), "split")
            require(digest(t) == lut[t["id"]]["private"], "task drift")
            hashes[t["id"]] = digest(t)
    code = {
        name: p.sha(Path(__file__).with_name(name + ".py"))
        for name in ("grammar", "trial", "evaluate", "metrics")
    }
    return dict(jobs=jobs, tasks=hashes, policies=weights, files=code, training=digest(done))


def run():
    sandbox.ROOT = ROOT
    with Ledger(ROOT) as db:
        settings = inputs(db)
        lock = digest(settings)
        end = db.get("training-lock")["deadline"]
        if db.get("eval-lock") is None:
            db.start("eval-lock", dict(lock=lock))
            db.finish("eval-lock", settings)
        require(db.get("eval-lock") == settings, "evaluation changed")
        publish("evaluation-lock.json", (raw(settings) + "\n").encode())
        if db.get("evaluation-complete"):
            return
        require(time.time() + 900 < end, "insufficient GPU time left")
        p.base()
        model, tok = p.c.initialize()
        # Materialize the static tokenizer classification before starting any clock.
        grammar.validate(tok, {"a.py": "x\n"}, tok.encode("test", add_special_tokens=False))
        current = None
        seals = []
        for cfg in settings["jobs"]:
            key = cfg["job"]
            prior = db.get(key)
            if prior:
                require(prior["config"] == cfg, "job identity")
                seals.append(digest(prior))
                continue
            require(time.time() + cfg["seconds"] + 600 < end, "study time cap")
            policy = cfg["policy"]
            if current != policy:
                if policy == "base":
                    p.load(model, "base", 0)
                else:
                    train.load_adapter(
                        model, ROOT / "adapters" / policy, settings["policies"][policy]
                    )
                current = policy
            ts = tasks(cfg)
            require(time.time() + cfg["seconds"] + 600 < end, "study time cap")
            db.start(key, dict(lock=lock, job=cfg))

            def checkpoint(stats, events, *, job=key):
                unit = f"tick-{job}-{stats['turn']}-{stats['pack']}"
                db.start(unit, dict(job=job, lock=lock))
                db.finish(unit, dict(timing=stats, events=events))

            record = trial.play(model, tok, ts, cfg, checkpoint)
            payload = dict(config=cfg, **record)
            db.finish(key, payload)
            seals.append(digest(payload))
            print("sealed", key, cfg["phase"], policy, round(record["seconds"], 2), flush=True)
        require(settings == inputs(db), "evaluation drift")
        db.start("evaluation-complete", dict(lock=lock))
        db.finish("evaluation-complete", dict(jobs=len(seals), results=digest(seals)))
        print("Evaluation sealed", len(seals), flush=True)


if __name__ == "__main__":
    run()
