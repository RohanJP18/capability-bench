"""Re-run unique submitted programs as a separate reward check. Never replace original grades."""

from .. import catalog, checks, dataset, evidence, pilot, runtime, sandbox
from ..core import digest, raw
from ..generation import factory as f
from ..replay import require
from ..store import Ledger
from . import evaluate, train
from .prepare import ROOT


def add(jobs, t, files, trial, vote):
    key = dataset.key(t, files)
    require(vote["key"] == key, "wrong replay target")
    record = jobs.setdefault(key, dict(task=t, files=files, originals=[]))
    record["originals"].append((trial, vote))


def targets(db):
    require(db.get("evaluation-complete"), "incomplete policy evaluation")
    jobs = {}
    for seed in train.SEEDS:
        for j, item in enumerate(db.get("roster")["rl"]):
            t = f.get(item["family"], item["index"])
            for r in db.get(f"group-{seed}-{j}")["group"]:
                if r["submitted"]:
                    add(jobs, t, pilot.replay(f.expose(t), r), r["id"], r["grade"])
    for cfg in db.get("eval-lock")["jobs"]:
        for t, row in zip(evaluate.tasks(cfg), db.get(cfg["job"])["rows"], strict=True):
            r = row["trial"]
            if not r["submitted"]:
                continue
            # Replay 24-action attempts with the V9 horizon, taking observations from the log.
            e = evaluate.trial.Episode(f.expose(t), cfg["rng"], None, cfg["turns"])
            for event in r["log"]:
                evidence.replay.advance(e, event)
            require(digest(e.submit()) == r["snapshot"], "replayed submission")
            add(jobs, t, e.submit(), r["id"], row["verdict"])
    return jobs


def rescore(job):
    t = job["task"]
    return runtime.grade(job["files"], t["cases"], t["expected"])


def comparable(vote):
    return [vote.get(k) for k in ("key", "exit", "reason", "reward", "cases")]


def report(jobs, regraded):
    require(jobs.keys() == regraded.keys(), "coverage")
    mismatches = []
    missing = []
    hits = 0
    for key, x in jobs.items():
        fresh = regraded[key]
        require(fresh["key"] == key, "regrade key")
        n = len(x["task"]["cases"])
        checks.grade(fresh, n)
        for name, original in x["originals"]:
            checks.grade(original, n)
            if original["reward"] is None or fresh["reward"] is None:
                missing.append(name)
            elif comparable(original) != comparable(fresh):
                mismatches.append(name)
            else:
                hits += 1
    return dict(
        unique=len(jobs),
        matches=hits,
        disagreements=mismatches,
        unscored=missing,
        seal=digest(regraded),
    )


def verify(db):
    jobs = targets(db)
    results = {key: db.get("recheck-" + key) for key in jobs}
    require(all(results.values()), "missing regrades")
    require(sum(1 for _ in db.group("recheck-")) == len(jobs), "extra controls")
    return report(jobs, results)


def run():
    sandbox.ROOT = ROOT
    with Ledger(ROOT) as db:
        jobs = targets(db)
        pending = [key for key in jobs if db.get("recheck-" + key) is None]
        for idx, ev, _ in catalog.stream(4, [jobs[k] for k in pending], rescore):
            key = pending[idx]
            db.start("recheck-" + key, dict(task=jobs[key]["task"]["id"]))
            db.finish("recheck-" + key, ev)
        proof = verify(db)
        dataset.same(ROOT / "rechecks.json", (raw(proof) + "\n").encode(), True)
        print(proof)


if __name__ == "__main__":
    run()
