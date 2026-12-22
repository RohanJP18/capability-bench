"""Matched, family-held-out V8 panel. No optimizer or policy selection."""

import json
import time
from pathlib import Path

from . import catalog, runtime
from . import policy as p
from .core import ROOT, digest, raw
from .generation import factory as f
from .pilot import freeze, record, replay
from .store import Ledger
from .validation import changes

INDICES = (8, 40, 83, 121, 159)
SEEDS = {"workflow": 904100, "cache": 904200}


def arms():
    return [("base", 0), ("public", 17), ("ours", 17)]


def panel():
    return [f.get(name, i) for name in SEEDS for i in INDICES]


def guard(tasks, first, final, expanded):
    if not (
        first
        and first["controls"] == 3024
        and not first["failed"]
        and final
        and final["count"] == 1008
        and final["controls"] == 3024
        and not final["failures"]
        and expanded
        and expanded["tasks"] == 1008
        and expanded["wire"]["ok"]
    ):
        raise ValueError("unfinished controls")
    manifest = {r["id"]: r for r in catalog.read()}
    if len(tasks) != 10 or any(
        t["split"] != "test" or digest(t) != manifest[t["id"]]["private"] for t in tasks
    ):
        raise ValueError("unverified panel")


def resolve(t, row, control):
    submitted = replay(f.expose(t), row)
    if not row["submitted"]:
        return dict(reward=row["reward"], reason=row["reason"])
    if not control or not control["ok"] or t["id"] != control["id"]:
        raise ValueError("unverified runtime")
    (old,) = [r for r in control["records"] if r["mask"] == 7]
    ev = runtime.grade(submitted, t["cases"], t["expected"])
    if ev.get("cases") is not None:
        ev["case_transitions"] = changes(old["cases"], ev["cases"])
    return ev


def bind(db):
    tasks = panel()
    guard(tasks, db.get("runtime-audit"), db.get("final-admission"), db.get("cross-audit-v2"))
    lock = freeze()
    sources = [
        Path(__file__),
        Path(runtime.__file__),
        Path("specs/003-full-application-rl/rubric.md"),
        Path(__file__).parent / "validation.py",
        Path(__file__).parent / "gates.py",
    ]
    fields = dict(
        protocol=lock,
        arms=[list(a) for a in arms()],
        catalog=digest(catalog.read()),
        panel={t["id"]: digest(t) for t in tasks},
        seeds=SEEDS,
        files={x.name: p.sha(x) for x in sources},
    )
    path = ROOT / "transfer-lock.json"
    if not path.exists():
        with path.open("x") as fp:
            fp.write(raw(fields))
    if json.loads(path.read_bytes()) != fields:
        raise ValueError("transfer changed")
    return digest(fields)


def run():
    with Ledger() as db:
        study = bind(db)
        model, tok = p.c.initialize()
        for a, s in arms():
            p.load(model, a, s)
            for family, rng in SEEDS.items():
                key = f"transfer-{a}-{s}-{family}"
                ts = [t for t in panel() if t["family"] == family]
                cfg = dict(family=family, rng=rng, arm=a, seed=s, lock=study)
                prev = db.get(key)
                if prev:
                    if prev["config"] != cfg:
                        raise ValueError("configuration drift")
                    continue
                db.start(key, cfg)

                def save(j, episodes, *, job=key):
                    name = f"step-{job}-{j}"
                    db.start(name, dict(batch=job))
                    db.finish(name, [e.log[-1] if len(e.log) == j + 1 else None for e in episodes])

                eps, metrics = p.rollout(model, tok, [f.expose(t) for t in ts], rng, trace=save)
                rows = [record(e, f"new-{a}-{s}-{t['id']}") for t, e in zip(ts, eps, strict=True)]
                grade = []
                for t, r in zip(ts, rows, strict=True):
                    grade.append(
                        dict(**resolve(t, r, db.get("runtime2-" + t["id"])), row=digest(r))
                    )
                db.finish(key, dict(config=cfg, rows=rows, metrics=metrics, grades=grade))
                print("sealed", key, round(metrics["elapsed"], 2), flush=True)


def wait():
    with Ledger() as db:
        end = time.monotonic() + 6 * 3600
        while time.monotonic() < end:
            count = db.db.execute(
                "select count(*) from runs where name like 'batch-%' and finished is not null"
            ).fetchone()[0]
            admitted = db.db.execute(
                "select count(*) from runs where name='final-admission' and finished is not null"
            ).fetchone()[0]
            if count == 26 and admitted == 1:
                return
            time.sleep(10)
    raise RuntimeError("check admission or pilot")


if __name__ == "__main__":
    import sys

    if "--after-pilot" in sys.argv:
        wait()
    run()
