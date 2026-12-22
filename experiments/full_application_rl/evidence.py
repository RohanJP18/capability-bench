"""Offline evidence reconstruction. The full local pass also checks raw Harbor and Qwen records."""

import json
import sqlite3
from collections import Counter
from pathlib import Path

from experiments.capability_training.pilot import FROZEN, SOURCE

from . import catalog, checks, dataset, metrics, pilot, replay, transfer, validation
from . import policy as p
from .core import ROOT, digest, original, raw
from .generation import factory as f
from .replay import require
from .store import Ledger

DIR = Path(__file__).parent
SPECS = Path("specs/003-full-application-rl")
OUT = ROOT / "evidence"


class Archive(Ledger):
    def __init__(self, root=ROOT):
        self.db = sqlite3.connect(
            (root / "jobs.sqlite").resolve().as_uri() + "?mode=ro", uri=True, timeout=90
        )


def config(db, k, expected):
    row = db.db.execute("SELECT config FROM runs WHERE name=?", (k,)).fetchone()
    require(row and json.loads(row[0]) == expected, "job configuration " + k)


def locks(db):
    lock = json.loads((ROOT / "pilot-lock.json").read_bytes())
    names = ("core", "store", "pilot", "handoff", "policy", "sandbox")
    sources = [DIR / (n + ".py") for n in names] + [SPECS / "protocol.md"]
    require(
        lock
        == dict(
            tasks=FROZEN,
            policies=p.verify(),
            base=json.loads((p.V7 / "weights.json").read_bytes()),
            roster=pilot.roster(),
            files={x.name: p.sha(x) for x in sources},
            smoke=p.sha(ROOT / "smoke.json"),
        ),
        "pilot freeze",
    )
    panel = transfer.panel()
    transfer.guard(
        panel, db.get("runtime-audit"), db.get("final-admission"), db.get("cross-audit-v2")
    )
    lock2 = json.loads((ROOT / "transfer-lock.json").read_bytes())
    src = [DIR / (n + ".py") for n in ("transfer", "runtime", "validation", "gates")] + [
        SPECS / "rubric.md"
    ]
    require(
        lock2
        == dict(
            protocol=digest(lock),
            arms=[list(a) for a in transfer.arms()],
            catalog=digest(catalog.read()),
            panel={t["id"]: digest(t) for t in panel},
            seeds=transfer.SEEDS,
            files={x.name: p.sha(x) for x in src},
        ),
        "holdout freeze",
    )
    return digest(lock), digest(lock2)


def outcome(db, t, r, e, ev, local):
    require(ev["row"] == digest(r), "grade link")
    if not r["submitted"]:
        require(
            ev["reason"] == r["reason"]
            and ev["reward"] == (None if r["reason"] == "infrastructure" else 0),
            "no submission",
        )
    elif isinstance(t, int):
        if not r["changed"]:
            require(
                ev["identity"] == digest(e.files)
                and ev["control"] == f"control-nop{t}"
                and ev["reward"] == 0
                and ev["reason"] == "unchanged",
                "NOP link",
            )
        elif ev["reward"] is not None:
            checks.harbor_check(
                ev,
                e.submit(),
                e.start.files,
                FROZEN[t - 1],
                ROOT / "harbor" / r["id"] if local else None,
                f"task-{t}",
            )
        else:
            require(ev["reason"] == "infrastructure", "unscored")
    else:
        require(ev["key"] == dataset.key(t, e.submit()), "panel identity")
        checks.grade(ev, len(t["cases"]))
        if ev.get("cases") is not None:
            old = db.get("runtime2-" + t["id"])
            (nop,) = [row["cases"] for row in old["records"] if row["mask"] == 7]
            require(ev["case_transitions"] == validation.changes(nop, ev["cases"]), "regressions")
        else:
            require("case_transitions" not in ev, "unobservable")


def project(db, t, r, ev, cfg, d, slots, tok, local):
    pilot_task = isinstance(t, int)
    policy = f"{cfg['arm']}-{cfg['seed']}"
    if pilot_task:
        family = {1: "gateway", 2: "billing"}[t]
        name = f"pilot-{policy}-{t}-{d}"
        task = family
        v = original(t)
        solution = SOURCE / f"task-{t}" / "solution/app"
        targets = {k for k, x in v.files.items() if (solution / k).read_text(encoding="utf8") != x}
        config(db, "grade-" + name, dict(row=digest(r), snapshot=r["snapshot"]))
    else:
        family = t["family"]
        task = t["id"]
        v = f.expose(t)
        name = f"new-{policy}-{task}"
        targets = {x[0] for x in t["edits"]}
    require(r["id"] == name and len(targets) == 3, "roster")
    e, info = replay.verify_episode(v, r, cfg["rng"], slots, tok)
    outcome(db, t, r, e, ev, local)
    return dict(
        **info,
        id=name,
        policy=policy,
        task=task,
        family=family,
        draw=d if pilot_task else 0,
        submitted=r["submitted"],
        changed=r["changed"],
        terminal=r["reason"],
        reward=ev["reward"],
        outcome=ev["reason"],
        tokens=r["tokens"],
        truncated=sum(not x["complete"] for x in r["log"]),
        commands=Counter(x["status"] for x in r["log"]),
        transitions=ev.get("case_transitions"),
        target_reads=sorted(targets.intersection(info["files_read"])),
        target_edits=sorted(targets.intersection(info["files_edited"])),
        target_count=len(targets),
        snapshot=r["snapshot"],
        trace=ev["row"],
        grade=digest(ev),
    )


def schedule(first, second):
    for a, s in p.POLICIES:
        for i in (1, 2):
            yield (
                f"batch-{a}-{s}-{i}",
                dict(i=i, arm=a, seed=s, lock=first, rng=83000 + 100 * i),
                [i] * 5,
            )
    for a, s in transfer.arms():
        for family, rng in transfer.SEEDS.items():
            yield (
                f"transfer-{a}-{s}-{family}",
                dict(family=family, rng=rng, arm=a, seed=s, lock=second),
                [f.get(family, i) for i in transfer.INDICES],
            )


def jsonl(name, records, write):
    dataset.same(
        OUT / (name + ".jsonl"), "".join(raw(row) + "\n" for row in records).encode(), write
    )


def cohort(db, batches, tok, write):
    local = tok is not None
    times = []
    summary = []
    evidence = []
    ispilot = batches[0][0].startswith("batch-")
    for name, cfg, tasks in batches:
        data = db.get(name)
        config(db, name, cfg)
        require(data and data["config"] == cfg, "policy configuration")
        times.append(data["metrics"])
        slots = replay.slots(db, name, data)
        for j in range(len(data["metrics"]["timing"])):
            config(db, f"step-{name}-{j}", dict(batch=name))
        grades = [db.get("grade-" + r["id"]) for r in data["rows"]] if ispilot else data["grades"]
        for d, (r, t, g, order) in enumerate(zip(data["rows"], tasks, grades, slots, strict=True)):
            row = project(db, t, r, g, cfg, d, order, tok, local)
            summary.append(row)
            evidence.append(dict(id=row["id"], batch=name, trial=r, grade=g))
    k = "pilot" if ispilot else "transfer"
    require(len({r["id"] for r in summary}) == len(evidence) == (130 if ispilot else 30), "count")
    jsonl(k + "-traces", evidence, write)
    jsonl(k + "-outcomes", summary, write)
    return metrics.summarize(summary, times, ispilot)


def audit(local=False):
    tok = None
    if local:
        p.base()
        tok = replay.tokenizer()
    with Archive() as db:
        require(db.db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "SQLite integrity")
        index = {}
        for n, seal in db.db.execute("SELECT name,seal FROM runs ORDER BY name"):
            db.get(n)
            index[n] = seal
        first, second = locks(db)
        schedule_list = list(schedule(first, second))
        require(
            {k for k in index if k.startswith(("batch-", "transfer-"))}
            == {k for k, _, _ in schedule_list},
            "batch set",
        )
        require(
            {k for k in index if k.startswith("grade-")} == {"grade-" + n for n in pilot.roster()},
            "grade set",
        )
        require(
            sum(k.startswith("step-") for k in index)
            == sum(len(db.get(k)["metrics"]["timing"]) for k, _, _ in schedule_list),
            "turn set",
        )
        require(sum(k.startswith("demo-") for k in index) == 120, "demos")
        result = dict(
            ledger=digest(index),
            jobs=len(index),
            pilot_lock=first,
            transfer_lock=second,
            handoffs=checks.handoffs(db, local),
            controls=checks.controls(db),
            training=dataset.check(db, tok),
            pilot=cohort(db, schedule_list[:26], tok, local),
            transfer=cohort(db, schedule_list[26:], tok, local),
        )
        dataset.same(
            ROOT / "analysis.json",
            (json.dumps(result, sort_keys=True, indent=2) + "\n").encode(),
            local,
        )
        return result


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--local",
        action="store_true",
        help="Check raw trial records and Qwen tokenizer. Create missing exports.",
    )
    obj = audit(cli.parse_args().local)
    print("Verified", obj["jobs"], "ledger entries", obj["ledger"])
    for name in ("pilot", "transfer"):
        print(name, obj[name]["all"])
