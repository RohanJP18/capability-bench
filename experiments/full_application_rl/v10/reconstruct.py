"""Reconstruct workspaces and repeat submitted grades separately."""

from .. import catalog, dataset, evidence, replay, sandbox
from ..core import digest, raw
from ..replay import require
from ..store import Ledger
from ..v9 import audit as previous
from ..v9 import regrade, trial
from . import evaluate, metrics, sampler
from .curriculum import ROOT


def rebuild(cfg, ts, records, get, item, tok=None):
    setup = records if cfg["panel"] == "challenge" else {}
    eps = [sampler.begin(t, cfg["rng"], setup.get(t["id"]), None) for t in ts]
    require(
        not cfg["grammar"] and item["config"] == cfg and len(eps) == len(item["rows"]),
        "batch mismatch",
    )
    offset = 3 if cfg["panel"] == "challenge" else 0
    require(all(len(e.log) == offset for e in eps), "setup missing")
    stats = item["stats"]
    pos = 0
    last = 0
    late = list(item["late"])
    for j in range(cfg["turns"]):
        active = trial.packs(eps)
        if not active:
            break
        for pack, (limit, indices) in enumerate(active):
            rng = cfg["rng"] + 8 * j + pack
            if pos >= len(stats):
                require(item["seconds"] >= cfg["seconds"], "early timeout")
                if late:
                    r = late.pop(0)
                    require(
                        r["turn"] == j
                        and r["pack"] == pack
                        and r["indices"] == indices
                        and cfg["seconds"] < r["seconds"] <= item["seconds"],
                        "late sample",
                    )
                    for slot, (i, d) in enumerate(zip(indices, r["decisions"], strict=True)):
                        previous.decision(eps[i], d, rng, slot, False, tok)
                trial.timeout(eps)
                break
            tick = stats[pos]
            require(
                [tick[x] for x in ("turn", "pack", "indices", "limit")]
                == [j, pack, indices, limit],
                "packing",
            )
            require(
                0 <= tick["tools"]
                and 0 <= tick["generation"]
                and last <= tick["elapsed"] <= item["seconds"]
                and last + tick["generation"] + tick["tools"] <= tick["elapsed"] + 0.001
                and tick["elapsed"] - tick["tools"] <= cfg["seconds"] + 0.001,
                "clock",
            )
            last = tick["elapsed"]
            events = []
            for i in indices:
                log = item["rows"][i]["trial"]["log"]
                require(j < len(log), "missing action")
                events.append(log[j])
            require(
                get(evaluate.tick_id(cfg, j, pack)) == dict(timing=tick, events=events),
                "turn receipt",
            )
            for slot, (i, event) in enumerate(zip(indices, events, strict=True)):
                previous.decision(eps[i], event, rng, slot, False, tok)
                replay.advance(eps[i], event)
            pos += 1
    require(pos == len(stats) and not late, "extra events")
    for t, e, row in zip(ts, eps, item["rows"], strict=True):
        r = row["trial"]
        rebuilt = sampler.student_record(e, cfg["job"] + "-" + t["id"], setup.get(t["id"]))
        require(
            row["task"] == t["id"]
            and e.done
            and len(r["log"]) == len(rebuilt["log"])
            and all(r[k] == v for k, v in rebuilt.items() if k != "log"),
            "terminal",
        )
    return eps


def add_vote(t, e, row, jobs, nop=None):
    r, v = row["trial"], row["verdict"]
    require(row["link"] == digest([r, v]), "grade link")
    changes = previous.outcome(t, e, v, nop)
    if r["submitted"]:
        regrade.add(jobs, t, e.submit(), r["id"], v)
    return changes


def late_by_task(cfg, late):
    require(len(late) <= 1, "multiple deadline packs")
    return {
        cfg["ids"][idx]: d
        for group in late
        for idx, d in zip(group["indices"], group["decisions"], strict=True)
    }


def collect(db, lock, manifest, tok=None):
    require(db.get("evaluation-complete") == evaluate.receipt(db, lock), "study incomplete")
    key = digest(lock)
    jobs = {}
    outcomes = []
    performance = []
    nticks = 0
    for cfg in lock["jobs"]:
        name = cfg["job"]
        evidence.config(db, name, dict(lock=key, job=cfg))
        data = db.get(name)
        ts = evaluate.checked_tasks(cfg, lock["tasks"])
        records = {k: db.get("setup-" + k) for k in cfg["ids"]}
        require(all(digest(x) == lock["setups"][k] for k, x in records.items()), "setup drift")
        eps = rebuild(cfg, ts, records, db.get, data, tok)
        for tick in data["stats"]:
            evidence.config(
                db, evaluate.tick_id(cfg, tick["turn"], tick["pack"]), dict(lock=key, job=name)
            )
            nticks += 1
        late = late_by_task(cfg, data["late"])
        for t, e, row in zip(ts, eps, data["rows"], strict=True):
            task = t["id"]
            nop = [int(j not in manifest[task]["fails"][7]) for j in range(len(t["cases"]))]
            changes = add_vote(t, e, row, jobs, nop)
            initial = (
                records[task]["snapshot"]
                if cfg["panel"] == "challenge"
                else manifest[task]["starter"]
            )
            outcomes.append(
                dict(
                    **metrics.project(
                        cfg, t, row["trial"], row["verdict"], initial, changes, late.get(task)
                    ),
                    trace=digest(row["trial"]),
                )
            )
        performance.append(
            dict(
                job=name,
                policy=cfg["policy"],
                panel=cfg["panel"],
                seconds=data["seconds"],
                peak=data["peak"],
                reserved=data["reserved"],
                free=data["free"],
                generation=sum(x["generation"] for x in data["stats"]),
                tools=sum(x["tools"] for x in data["stats"]),
                late=len(data["late"]),
                late_tokens=sum(x["generated"] for g in data["late"] for x in g["decisions"]),
                late_caps=sum(not x["complete"] for g in data["late"] for x in g["decisions"]),
            )
        )
    require(
        nticks == db.db.execute("SELECT COUNT(*) FROM runs WHERE name LIKE 'tick-%'").fetchone()[0],
        "extra ticks",
    )
    return jobs, outcomes, performance, nticks


def verify(db, jobs):
    recorded = {}
    for key, job in jobs.items():
        evidence.config(db, "recheck-" + key, dict(task=job["task"]["id"]))
        recorded[key] = db.get("recheck-" + key)
    require(
        sum(1 for _ in db.group("recheck-")) == len(jobs) and all(recorded.values()),
        "regrade coverage",
    )
    return regrade.report(jobs, recorded)


def run():
    sandbox.ROOT = ROOT
    with Ledger(ROOT) as db:
        manifest = evaluate.quality.verify()
        lock = evaluate.load_lock(db)
        require(evaluate.freeze(db, manifest) == lock, "lock")
        jobs, _, _, _ = collect(db, lock, manifest)
        todo = [key for key in jobs if db.get("recheck-" + key) is None]

        def claims():
            for key in todo:
                db.start("recheck-" + key, dict(task=jobs[key]["task"]["id"]))
                yield jobs[key]

        for idx, verdict, _ in catalog.stream(4, claims(), regrade.rescore):
            db.finish("recheck-" + todo[idx], verdict)
        proof = verify(db, jobs)
        dataset.same(ROOT / "rechecks.json", (raw(proof) + "\n").encode(), True)
        print(proof, flush=True)


if __name__ == "__main__":
    run()
