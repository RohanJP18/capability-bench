"""Frozen matched policy evaluation."""

import json
import subprocess
import sys
import time
from pathlib import Path

from .. import catalog, dataset, evidence, policy, sandbox
from ..core import digest, raw
from ..replay import require
from ..store import Ledger
from . import fit, quality, sampler
from .curriculum import ROOT


def group_jobs(jobs):
    require(jobs == sampler.schedule(), "schedule drift")
    blocks = [jobs[i : i + 12] for i in range(0, len(jobs), 12)]
    require(
        len(blocks) == 6 and all(len({x["policy"] for x in block}) == 1 for block in blocks),
        "batches",
    )
    return blocks


def checked_tasks(job, tasks):
    ts = sampler.tasks(job)
    for key, t in zip(job["ids"], ts, strict=True):
        require(
            key == t["id"] and t["split"] == "test" and tasks[key] == digest(t), "task identity"
        )
    return ts


def tick_id(job, turn, pack):
    return f"tick-{job['job']}-{turn}-{pack}"


def source():
    root = Path("experiments/full_application_rl")
    files = [
        root / (k + ".py")
        for k in (
            "evidence",
            "checks",
            "independent",
            "validation",
            "v9/audit",
            "v9/metrics",
            "v9/regrade",
        )
    ]
    files.extend(
        root / "v10" / (k + ".py")
        for k in (
            "quality",
            "parcel",
            "quota",
            "sampler",
            "evaluate",
            "metrics",
            "reconstruct",
            "audit",
        )
    )
    return {file.as_posix(): policy.sha(file) for file in files}


def variant(k):
    family, i = k.split("-")
    return quality.get(family, int(i))


def prepare(db, manifest):
    sandbox.ROOT = ROOT
    pending = [k for k in sorted(manifest) if db.get("setup-" + k) is None]
    for idx, r, elapsed in catalog.stream(4, [variant(k) for k in pending], sampler.setup):
        name = pending[idx]
        require(name == r["id"], "setup order")
        sampler.verify_setup(variant(name), r)
        db.start("setup-" + name, dict(public=manifest[name]["public"]))
        db.finish("setup-" + name, dict(**r, elapsed=elapsed))


def freeze(db, manifest):
    stamp = fit.locked(db)
    weights = fit.identities(db)
    require(db.get("training-complete") == weights and len(set(weights.values())) == 6, "policies")
    jobs = sampler.schedule()
    group_jobs(jobs)
    tasks = {k: r["private"] for k, r in manifest.items()}
    require(len(tasks) == 24 and set(tasks) == {i for j in jobs for i in j["ids"]}, "coverage")
    setups = {}
    for k in sorted(tasks):
        t = variant(k)
        require(digest(t) == tasks[k], "admission version")
        r = db.get("setup-" + k)
        evidence.config(db, "setup-" + k, dict(public=manifest[k]["public"]))
        sampler.verify_setup(t, r)
        setups[k] = digest(r)
    return dict(
        files=source(),
        training=stamp["sha"],
        admission=digest(manifest),
        jobs=jobs,
        tasks=tasks,
        setups=setups,
        policies=weights,
        cap=2040,
        response=170,
        temperature=0.8,
        context=4096,
    )


def load_lock(db):
    lock = db.get("eval-lock")
    require(
        lock == json.loads((ROOT / "evaluation-lock.json").read_bytes())
        and source() == lock["files"]
        and fit.locked(db)["sha"] == lock["training"],
        "evaluation drift",
    )
    return lock


def resume(db, lock):
    """Verify the completed prefix and every journal checkpoint before new sampling."""
    from . import reconstruct

    key = digest(lock)
    evidence.config(db, "eval-lock", dict(lock=key))
    require(db.get("eval-lock") == lock, "resume lock")
    names = {
        k
        for (k,) in db.db.execute(
            "SELECT name FROM runs WHERE name LIKE 'eval-%' OR name LIKE 'tick-%'"
        )
    }
    names.remove("eval-lock")
    count = 0
    for j, cfg in enumerate(lock["jobs"]):
        job = cfg["job"]
        if job not in names:
            continue
        require(count == j, "job gap")
        names.remove(job)
        data = db.get(job)
        evidence.config(db, job, dict(lock=key, job=cfg))
        ts = checked_tasks(cfg, lock["tasks"])
        records = {k: db.get("setup-" + k) for k in cfg["ids"]}
        require(all(digest(r) == lock["setups"][k] for k, r in records.items()), "setup identity")
        eps = reconstruct.rebuild(cfg, ts, records, db.get, data)
        for t, e, row in zip(ts, eps, data["rows"], strict=True):
            reconstruct.add_vote(t, e, row, {})
        for tick in data["stats"]:
            name = tick_id(cfg, tick["turn"], tick["pack"])
            require(name in names, "missing tick")
            names.remove(name)
            evidence.config(db, name, dict(lock=key, job=job))
        count += 1
    require(not names, "orphan ticks or unknown jobs")
    require(
        db.get("evaluation-complete") is None or count == len(lock["jobs"]), "missing sealed jobs"
    )
    return count


def block(index):
    sandbox.ROOT = ROOT
    with Ledger(ROOT) as db:
        lock = load_lock(db)
        key = digest(lock)
        deadline = fit.locked(db)["deadline"]
        fit.reserve(deadline, 900)
        jobs = group_jobs(lock["jobs"])[index]
        prefix = resume(db, lock)
        require(0 <= index < 6 and index * 12 <= prefix < (index + 1) * 12, "block order")
        name = jobs[0]["policy"]
        policy.base()
        model, tok = policy.c.initialize()
        fit.load_adapter(model, fit.checkpoint(name), lock["policies"][name])
        for cfg in jobs:
            job = cfg["job"]
            if db.get(job) is not None:
                require(db.get(job)["config"] == cfg, "old batch")
                continue
            ts = checked_tasks(cfg, lock["tasks"])
            records = {k: db.get("setup-" + k) for k in cfg["ids"]}
            require(all(digest(v) == lock["setups"][k] for k, v in records.items()), "prefix drift")
            fit.reserve(deadline, cfg["seconds"] + 300)
            db.start(job, dict(lock=key, job=cfg))

            def checkpoint(stats, events, *, config=cfg):
                tick = tick_id(config, stats["turn"], stats["pack"])
                db.start(tick, dict(lock=key, job=config["job"]))
                db.finish(tick, dict(timing=stats, events=events))

            record = sampler.play(model, tok, ts, cfg, records, checkpoint)
            db.finish(job, record)
            print("sealed", job, name, cfg["panel"], round(record["seconds"], 2), "s", flush=True)
        require(lock == load_lock(db), "source drift")


def receipt(db, lock):
    stamps = []
    for job in lock["jobs"]:
        data = db.get(job["job"])
        require(data["config"] == job and len(data["rows"]) == len(job["ids"]), "incomplete")
        stamps.append(digest(data))
    return dict(lock=digest(lock), batches=len(stamps), results=digest(stamps))


def seal(db, lock, result, deadline):
    if db.get("evaluation-complete") is None:
        fit.reserve(deadline, 1)
        db.start("evaluation-complete", dict(lock=digest(lock)))
        db.finish("evaluation-complete", result)
    require(db.get("evaluation-complete") == result, "end mismatch")
    require(
        db.db.execute("SELECT finished FROM runs WHERE name='evaluation-complete'").fetchone()[0]
        <= deadline,
        "late seal",
    )


def run():
    manifest = quality.verify()
    with Ledger(ROOT) as db:
        require(db.get("training-complete"), "complete fitting first")
        deadline = fit.locked(db)["deadline"]
        if db.get("evaluation-complete") is None:
            fit.reserve(deadline, 900)
            prepare(db, manifest)
        lock = freeze(db, manifest)
        if db.get("eval-lock") is None:
            db.start("eval-lock", dict(lock=digest(lock)))
            db.finish("eval-lock", lock)
        dataset.same(ROOT / "evaluation-lock.json", (raw(lock) + "\n").encode(), True)
        require(load_lock(db) == lock, "lock mismatch")
        resume(db, lock)
        for i, jobs in enumerate(group_jobs(lock["jobs"])):
            if all(db.get(j["job"]) is not None for j in jobs):
                continue
            fit.reserve(deadline, 900)
            subprocess.run(
                [sys.executable, "-B", "-u", "-m", __spec__.name, "block", str(i)],
                check=True,
                timeout=deadline - time.time(),
            )
        require(freeze(db, quality.verify()) == lock, "end drift")
        require(resume(db, lock) == len(lock["jobs"]), "missing job")
        result = receipt(db, lock)
        seal(db, lock, result, deadline)
        print("sealed", result, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "block":
        block(int(sys.argv[2]))
    else:
        run()
