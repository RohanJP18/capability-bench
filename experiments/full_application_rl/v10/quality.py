"""Admit the two held-out application families and reconstruct both fixture panels offline."""

import json
from collections import Counter
from functools import cache
from importlib import import_module

from experiments.coding_rl_v2.harness import finite, strict

from .. import catalog, core, dataset, evidence, independent, runtime, sandbox, validation
from ..core import digest, raw
from ..generation import factory
from ..replay import require
from ..store import Ledger

ROOT = core.ROOT / "v10"
FAMILIES = ("parcel", "quota")
COUNT = 12
SEEDS = (8191, 17239)
WORKERS = 4


def get(family, index, *, seed=8191):
    require(family in FAMILIES and type(index) is int and 0 <= index < COUNT, "unknown task")
    t = import_module(f"{__package__}.{family}").build(index, seed=seed)
    require(set(t) == {"ticket", "files", "cases", "expected", "semantic", "edits"}, "fields")
    core.validate(t["files"])
    require(
        10 <= len(t["files"])
        and "worker.py" in t["files"]
        and len({e[0] for e in t["edits"]}) == len(t["edits"]) == 3
        and len({digest(q) for q in t["cases"]}) == len(t["cases"]) == len(t["expected"])
        and 12 <= len(t["cases"]) <= 32,
        "invalid panel",
    )
    return dict(t, family=family, index=index, id=f"{family}-{index:03d}", split="test")


def _identity(t):
    public = vars(factory.expose(t))
    require(
        digest(public)
        == digest(
            dict(
                ticket=t["ticket"],
                files=factory.apply(t, 7),
                inputs=t["cases"][:1],
                outputs=t["expected"][:1],
            )
        ),
        "public projection",
    )
    return dict(
        public=digest(public),
        starter=digest(public["files"]),
        healthy=digest(t["files"]),
        rules=digest(t["semantic"]),
        edit_profile=digest(t["edits"]),
    )


@cache
def _legacy():
    """Regenerate prior family identities once in the coordinator, without prior ledgers."""
    return frozenset(
        pair
        for family in factory.SPLITS
        for i in range(factory.COUNT)
        for pair in _identity(factory.get(family, i)).items()
    )


def _panels():
    panels = {}
    prior = set(_legacy())
    version = digest([sandbox.IMAGE, sandbox.flags(), factory.CONTROLS, runtime.SUPERVISOR])
    for family in FAMILIES:
        seen = set()
        for index in range(COUNT):
            primary, second = [get(family, index, seed=s) for s in SEEDS]
            identity = _identity(primary)
            require(identity == _identity(second), "changed program or public view")
            require(
                set(map(digest, primary["cases"])) != set(map(digest, second["cases"])),
                "reused fixtures",
            )
            for pair in identity.items():
                # An edit pattern can recur across settings of the same application.
                require(
                    pair not in prior and (pair[0] == "edit_profile" or pair not in seen),
                    f"duplicate {pair[0]} for {primary['id']}",
                )
                seen.add(pair)
            for seed, task in zip(SEEDS, (primary, second), strict=True):
                key = f"admit-{task['id']}-{seed}"
                panels[key] = (
                    task,
                    dict(identity, seed=seed, private=digest(task), version=version),
                )
        prior.update(seen)
    return panels


def _execute(job):
    """One authored-control container and nine separate student runtime containers."""
    name, t = job
    programs = [factory.apply(t, mask) for mask in range(9)]
    data = "".join(raw(q) + "\n" for q in t["cases"])
    result = sandbox.launch(factory.CONTROLS, [dict(programs=programs, stdin=data)], timeout=110)
    wire = [json.loads(line) for line in result.stdout.splitlines()]
    grades = [runtime.grade(files, t["cases"], t["expected"]) for files in programs]
    return name, dict(exit=result.returncode, wire=wire, grades=grades)


def _check(t, record):
    require(record and record["exit"] == 0 and len(record["grades"]) == 9, "control execution")
    outputs = [
        [
            json.loads(line, object_pairs_hook=strict, parse_constant=finite, parse_float=finite)
            for line in text.removesuffix("\n").split("\n")
        ]
        for text in record["wire"]
    ]
    verdict = factory.evaluate(t["expected"], outputs)
    require(verdict["ok"], "invalid witnesses for " + t["id"])
    for mask, grade in enumerate(record["grades"]):
        failed = set(verdict["fails"][mask])
        expected = dict(
            key=dataset.key(t, factory.apply(t, mask)),
            exit=0,
            reward=int(not failed),
            reason="mismatch" if failed else "pass",
            cases=[int(j not in failed) for j in range(len(t["cases"]))],
        )
        require(
            raw({k: grade.get(k) for k in expected}) == raw(expected),
            f"runtime disagreement {t['id']} mask {mask}",
        )
    comparison = independent.compare(t["expected"])
    require(not comparison["errors"] and len(comparison["exposed"]) == 9, "grader mutants")
    return dict(
        verdict,
        comparison=comparison,
        id=t["id"],
        family=t["family"],
        index=t["index"],
        split=t["split"],
        cases=len(t["cases"]),
    )


def _audit(db, panels, *, write=False):
    """Derive admission from the raw wires and sealed runtime receipts, never a stored verdict."""
    require(db.db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "SQLite integrity")
    names = {key for (key,) in db.db.execute("SELECT name FROM runs")}
    require(names == set(panels) | (set() if write else {"admission"}), "admission coverage")
    rows = {}
    receipts = {}
    mutants = Counter()
    for name, (task, cfg) in panels.items():
        evidence.config(db, name, cfg)
        record = db.get(name)
        rows[name] = dict(cfg, **_check(task, record))
        receipts[name] = digest(record)
        mutants.update(rows[name]["comparison"]["exposed"])
    wire = validation.wire()
    require(wire["ok"] and len(wire["detected"]) == 5, "wire mutants")
    primary = {r["id"]: r for r in rows.values() if r["seed"] == SEEDS[0]}
    summary = dict(
        tasks=len(primary),
        panels=len(rows),
        controls=len(rows) * 9,
        cases=sum(r["cases"] for r in rows.values()),
        manifest=digest(rows),
        records=digest(receipts),
        mutants=dict(mutants),
        wire=wire,
    )
    config = dict(
        workers=WORKERS, seeds=list(SEEDS), roster=digest([v[1] for v in panels.values()])
    )
    if write:
        db.start("admission", config)
        db.finish("admission", summary)
    evidence.config(db, "admission", config)
    require(raw(db.get("admission")) == raw(summary), "admission summary")
    return primary, summary


def verify():
    """Read-only CPU replay of both fixture seeds. Return the primary evaluation manifest."""
    with evidence.Archive(ROOT / "admission") as db:
        return _audit(db, _panels())[0]


def run():
    panels = _panels()
    with Ledger(ROOT / "admission") as db:
        pending = []
        for name, (task, cfg) in panels.items():
            if db.get(name) is None:
                pending.append((name, task))
            else:
                evidence.config(db, name, cfg)

        def claims():
            for name, task in pending:
                db.start(name, panels[name][1])
                yield name, task

        write = db.get("admission") is None
        require(write or not pending, "missing sealed panels")
        previous = sandbox.ROOT
        try:
            sandbox.ROOT = ROOT
            for n, (_, (name, record), elapsed) in enumerate(
                catalog.stream(WORKERS, claims(), _execute), 1
            ):
                db.finish(name, dict(record, elapsed=elapsed))
                if n % 8 == 0:
                    print("Admission panels", n, "of", len(pending), flush=True)
        finally:
            sandbox.ROOT = previous
        summary = _audit(db, panels, write=write)[1]
    print(summary, flush=True)
    return summary
