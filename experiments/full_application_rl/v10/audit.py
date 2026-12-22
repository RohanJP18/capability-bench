"""Recompute the V10 archive."""

import argparse
import json
import math
from statistics import mean

from .. import dataset, evidence, policy, replay
from ..core import digest, raw
from ..replay import require
from . import curriculum, evaluate, fit, metrics, quality, reconstruct, sampler
from .curriculum import ROOT


def seals(db):
    require(db.db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "SQLite integrity")
    keys = {}
    for name, stamp, start, finish in db.db.execute(
        "SELECT name,seal,started,finished FROM runs ORDER BY name"
    ):
        db.get(name)
        require(finish is not None and finish >= start, "ledger times")
        keys[name] = stamp
    return keys


def elapsed(deadline, finish):
    measured = finish - deadline + fit.CAP
    require(0 <= measured <= fit.CAP, "study cap")
    return measured


def inventory(db, ticks, rechecks):
    names = {name for (name,) in db.db.execute("SELECT name FROM runs")}
    fixed = {
        "roster",
        "inputs",
        "train-lock",
        "profile",
        "training-complete",
        "eval-lock",
        "evaluation-complete",
        *sampler.policies(),
    }
    fixed.update(j["job"] for j in sampler.schedule())
    fixed.update("setup-" + k for j in sampler.schedule() for k in j["ids"])
    fixed.update(curriculum.name(x, a) for x in db.get("roster") or [] for a in curriculum.ARMS)
    require(
        len(names) == len(fixed) + ticks + rechecks and fixed <= names, "unexpected ledger rows"
    )
    for key, n in (("expert-", 192), ("tick-", ticks), ("recheck-", rechecks)):
        require(sum(k.startswith(key) for k in names) == n, "record count")


def profile_proof(data, prof):
    require(max(fit.input_width(rows) for rows in data.values()) == prof["width"], "profile width")
    require(
        0 < prof["peak"] <= prof["reserved"]
        and prof["total"] > 0
        and prof["seconds"] > 0
        and math.isfinite(prof["loss"]),
        "profile memory or loss",
    )


def inputs(db, tok):
    roster, labels = curriculum.verify(db, tok)
    stamp = fit.locked(db)
    cfg = fit.config(db)
    require(stamp["sha"] == digest(cfg), "train configuration")
    evidence.config(db, "roster", dict(split=digest(roster)))
    evidence.config(db, "inputs", dict(roster=digest(roster)))
    evidence.config(db, "train-lock", cfg)
    evidence.config(db, "profile", stamp)
    require(
        json.loads((ROOT / "training-lock.json").read_bytes()) == dict(**stamp, config=cfg),
        "lock copy",
    )
    profile_proof(labels, db.get("profile"))
    changes = 0
    for item in roster:
        for a in curriculum.ARMS:
            evidence.config(db, curriculum.name(item, a), dict(task=item["private"], arm=a))
    for x, y in zip(labels["clean"], labels["recovery"], strict=True):
        different = x["prefix"] != y["prefix"]
        require(different == (x["turn"] >= 7), "unexpected prefix equality")
        changes += int(different)
    require(changes == 4 * 96, "intervention coverage")
    return cfg, stamp, labels


def training(db, tok):
    cfg, stamp, data = inputs(db, tok)
    evidence.config(db, "training-complete", stamp)
    require(fit.identities(db) == db.get("training-complete"), "identity")
    stats = []
    for job in cfg["schedule"]:
        name = job["name"]
        evidence.config(db, name, dict(lock=stamp["sha"], plan=job))
        result = db.get(name)
        steps = result["stats"]
        fit.validate_stats(steps, fit.old.observation_batch(job, data[job["arm"]]))
        require(result["seconds"] > 0 and 0 < result["peak"] <= result["reserved"], "adapter stats")
        stats.append(
            dict(
                policy=name,
                arm=job["arm"],
                seed=job["seed"],
                sha=result["sha"],
                initial=result["initial"],
                steps=len(steps),
                tokens=sum(x["tokens"] for x in steps),
                seconds=result["seconds"],
                peak=result["peak"],
                reserved=result["reserved"],
                first12=mean(s["loss"] for s in steps[:12]),
                last12=mean(s["loss"] for s in steps[-12:]),
            )
        )
    return stats


def run(local=False):
    tok = None
    if local:
        policy.base()
        tok = replay.tokenizer()
    manifest = quality.verify()
    with evidence.Archive(ROOT / "admission") as controls:
        admission = controls.get("admission")
        control_seals = seals(controls)
    with evidence.Archive(ROOT) as db:
        ledger = seals(db)
        train = training(db, tok)
        lock = evaluate.load_lock(db)
        require(evaluate.freeze(db, manifest) == lock, "lock mismatch")
        for k in ("eval-lock", "evaluation-complete"):
            evidence.config(db, k, dict(lock=digest(lock)))
        jobs, rows, batches, ticks = reconstruct.collect(db, lock, manifest, tok)
        rechecks = reconstruct.verify(db, jobs)
        require(rechecks == json.loads((ROOT / "rechecks.json").read_bytes()), "rechecks drift")
        require(
            sum(r["submitted"] for r in rows)
            == rechecks["matches"] + len(rechecks["unscored"]) + len(rechecks["disagreements"]),
            "recheck count",
        )
        inventory(db, ticks, len(jobs))
        end = db.db.execute(
            "SELECT finished FROM runs WHERE name='evaluation-complete'"
        ).fetchone()[0]
        seconds = elapsed(db.get("train-lock")["deadline"], end)
        results = dict(
            admission=admission,
            control_ledger=digest(control_seals),
            controls=len(control_seals),
            inputs=db.get("inputs"),
            profile=db.get("profile"),
            training=train,
            elapsed=seconds,
            ledger=digest(ledger),
            records=len(ledger),
            ticks=ticks,
            batch_times=batches,
            rechecks=rechecks,
            study=metrics.panel(rows),
        )
        dataset.same(ROOT / "outcomes.jsonl", "".join(raw(r) + "\n" for r in rows).encode(), local)
        dataset.same(
            ROOT / "analysis.json",
            (json.dumps(results, sort_keys=True, indent=2) + "\n").encode(),
            local,
        )
        print(
            "verified",
            len(ledger),
            "study records",
            len(control_seals),
            "admission records",
            len(rows),
            "episodes",
            results["ledger"],
            flush=True,
        )
        return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--local", action="store_true")
    run(cli.parse_args().local)
