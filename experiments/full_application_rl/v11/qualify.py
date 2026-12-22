"""Docker qualification and offline re-audit of immutable local probe ledgers."""

import argparse
import json
import time
from pathlib import Path

from .. import catalog, core, dataset, evidence, runtime, sandbox
from ..core import digest, raw
from ..generation import factory
from ..store import Ledger
from . import contracts, tasks

ROOT = core.ROOT / "v11" / "quality"
SEEDS = (81173, 92027)
VALID = {"reference", "alternate", "rewrite"}
ROSTERS = {"development": range(24), "reserve": range(24, 36)}


def programs(t):
    """Author controls from private templates only. Never execute a candidate on the host."""
    n = len(t["edits"])
    out = {"reference": t["files"], "alternate": factory.apply(t, 8)}
    other = next(
        tasks.build(i)
        for i, (report, *_) in enumerate(tasks.DEVELOPMENT + tasks.RESERVE)
        if i != t["index"] and report == t["semantic"]
    )
    out["rewrite"] = other["files"]
    for mask in range(1, 2**n):
        out[f"residual-{mask}"] = factory.apply(t, mask)
    if n == 1:
        name, good, _, _ = t["edits"][0]
        for i, line in enumerate(tasks.choices(t)[2:], 2):
            out[f"choice-{i}"] = {
                **t["files"],
                name: t["files"][name].replace(good + "\n", line + "\n"),
            }
    out["public-only"] = {
        "worker.py": f"""import sys, json
for line in sys.stdin:
    print({t["expected"][0]} if json.loads(line) == {t["cases"][0]!r} else 0)
"""
    }
    out["truncated"] = {
        **t["files"],
        "worker.py": t["files"]["worker.py"].replace(
            "request.get('events', [])", "request.get('events', [])[:2]"
        ),
    }
    if len(set(map(digest, out.values()))) != len(out):
        raise ValueError("duplicate program")
    return out


def decode(text, n):
    values = [json.loads(line) for line in text.removesuffix("\n").split("\n")]
    if len(values) != n or any(type(x) is not int for x in values):
        raise ValueError("invalid wire")
    return values


def assess(t, vectors):
    target = t["expected"]
    if vectors.keys() != programs(t).keys() or any(len(v) != len(target) for v in vectors.values()):
        raise ValueError("incomplete program coverage")
    fails = {
        name: [j for j, x in enumerate(row) if raw(x) != raw(target[j])]
        for name, row in vectors.items()
    }
    rejected = sorted(name for name in VALID if fails[name])
    survivors = sorted(name for name in vectors.keys() - VALID if not fails[name])
    n = len(t["edits"])
    full = f"residual-{2**n - 1}"
    core_names = ["reference", full] + (["choice-2", "choice-3"] if n == 1 else [])
    distinct = len({digest(vectors[k]) for k in core_names}) == len(core_names)
    singles = [f"residual-{1 << j}" for j in range(n)]
    isolated = [
        sorted(set(fails[k]).difference(*(fails[u] for u in singles if u != k))) for k in singles
    ]
    joint = [j for j in fails[full] if all(vectors[full][j] != vectors[k][j] for k in singles)]
    hidden = all(any(j > 0 for j in fails[k]) for k in vectors.keys() - VALID)
    ok = not rejected and not survivors and distinct and hidden and 0 in fails[full]
    return dict(
        ok=ok and all(isolated) and (n == 1 or bool(joint)),
        valid=len(VALID),
        invalid=len(vectors) - len(VALID),
        rejected=rejected,
        survivors=survivors,
        distinct=distinct,
        isolated=isolated,
        joint=joint,
        fails=fails,
    )


def _execute(t):
    variants = programs(t)
    data = "".join(raw(q) + "\n" for q in t["cases"])
    batch = [dict(programs=list(variants.values()), stdin=data)]
    result = sandbox.launch(factory.CONTROLS, batch, timeout=110)
    if result.returncode:
        raise RuntimeError("authored controls failed " + t["id"])
    wires = [json.loads(b) for b in result.stdout.splitlines()]
    grades = {k: runtime.grade(v, t["cases"], t["expected"]) for k, v in variants.items()}
    return dict(wires=dict(zip(variants, wires, strict=True)), grades=grades)


def _check(t, result):
    contracts.check(t["semantic"], t["cases"], t["expected"])
    wires = result["wires"]
    grades = result["grades"]
    variants = programs(t)
    if wires.keys() != variants.keys() or grades.keys() != variants.keys():
        raise ValueError("grade coverage")
    n = len(t["cases"])
    a = assess(t, {k: decode(w, n) for k, w in wires.items()})
    for k, files in variants.items():
        failed = set(a["fails"][k])
        expected = dict(
            key=dataset.key(t, files),
            exit=0,
            cases=[int(i not in failed) for i in range(n)],
            reward=int(not failed),
            reason="mismatch" if failed else "pass",
        )
        if raw(expected) != raw({key: grades[k].get(key) for key in expected}):
            raise ValueError(f"runtime disagreement {t['id']} {k}")
    return a


def _configs(split):
    runtime_id = digest([sandbox.IMAGE, sandbox.flags(), runtime.SUPERVISOR, factory.CONTROLS])
    for i in ROSTERS[split]:
        a, b = [tasks.build(i, s) for s in SEEDS]
        if tasks.public(a) != tasks.public(b) or a["cases"] == b["cases"]:
            raise ValueError("fixture split")
        for t, s in zip((a, b), SEEDS, strict=True):
            cfg = dict(
                runtime=runtime_id,
                task=digest(t),
                public=digest(vars(tasks.public(t))),
                seed=s,
                programs=digest(programs(t)),
            )
            yield f"{t['id']}-{s}", t, cfg


def _audit(db, split, seal=False):
    if db.db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise ValueError("database integrity")
    rows = {}
    primary = {}
    for name, t, cfg in _configs(split):
        evidence.config(db, name, cfg)
        result = db.get(name)
        verdict = _check(t, result)
        rows[name] = dict(verdict, receipt=digest(result), **cfg)
        if cfg["seed"] == SEEDS[0]:
            primary[t["id"]] = cfg["task"]
    if {r[0] for r in db.db.execute("SELECT name FROM runs")} != set(rows) | (
        set() if seal else {"gate"}
    ):
        raise ValueError("roster")
    report = dict(
        primary=primary,
        manifest=digest(rows),
        panels=len(rows),
        invalid=sum(r["invalid"] for r in rows.values()),
        valid=sum(r["valid"] for r in rows.values()),
        false_accept=sum(len(r["survivors"]) for r in rows.values()),
        false_reject=sum(len(r["rejected"]) for r in rows.values()),
        quarantined=[k for k, r in rows.items() if not r["ok"]],
    )
    gate = dict(split=split, seeds=list(SEEDS))
    if seal:
        db.start("gate", gate)
        db.finish("gate", report)
    evidence.config(db, "gate", gate)
    if raw(db.get("gate")) != raw(report):
        raise ValueError("gate seal")
    return rows, report


def admitted(root: Path = ROOT, split="development"):
    """Verify SQLite receipts against regenerated fixtures and actual Docker grading keys."""
    if not (root / split / "jobs.sqlite").is_file():
        raise FileNotFoundError("no admission receipts")
    with evidence.Archive(root / split) as db:
        report = _audit(db, split)[1]
    if report["quarantined"]:
        raise ValueError("quarantined panel")
    return report["primary"]


def run(split, workers=2):
    path = ROOT / split
    started = time.monotonic()
    previous = sandbox.ROOT
    sandbox.ROOT = ROOT
    try:
        with Ledger(path) as db:

            def claims():
                for name, t, cfg in _configs(split):
                    if db.get(name) is None:
                        db.start(name, cfg)
                        yield name, t
                    else:
                        evidence.config(db, name, cfg)

            def execute(job):
                name, t = job
                return name, _execute(t), t

            for _, (name, result, t), elapsed in catalog.stream(workers, claims(), execute):
                db.finish(name, dict(result, elapsed=elapsed))
                check = _check(t, result)
                print(name, round(elapsed, 2), check["ok"], check["survivors"], flush=True)
            rows, report = _audit(db, split, seal=db.get("gate") is None)
        (path / "panels.jsonl").write_text(
            "".join(raw(dict(name=k, **v)) + "\n" for k, v in rows.items()), encoding="utf8"
        )
        (path / "gate.json").write_text(raw(report) + "\n", encoding="utf8")
        print(raw(report), round(time.monotonic() - started, 2), flush=True)
        admitted(ROOT, split)
    finally:
        sandbox.ROOT = previous


def challenge_report(rows):
    """Verifier stress is separate from the screening scores and their sealed admission."""
    keys = ("primary", "secondary", "challenge", "reference", "rewrite")
    if not rows or any(type(r[k]) is not int or r[k] not in (0, 1) for r in rows for k in keys):
        raise ValueError("incomplete challenge")
    paired = sum(r["primary"] * r["secondary"] for r in rows)
    extra = sum(r["challenge"] for r in rows)
    rejected = sum(2 - r["reference"] - r["rewrite"] for r in rows)
    return dict(
        programs=len(rows),
        valid=2 * len(rows),
        rejected=rejected,
        primary_survivors=sum(r["primary"] for r in rows),
        secondary_survivors=sum(r["secondary"] for r in rows),
        paired_survivors=paired,
        challenge_survivors=extra,
        augmented_survivors=sum(r["primary"] * r["secondary"] * r["challenge"] for r in rows),
        blocked=bool(rejected or extra or any(r[k] for r in rows for k in keys[:2])),
    )


def _stress(t):
    # Wrong parser treats the first reading of a six-element packet as a header.
    # All other lengths retain the original behavior.
    mutant = {
        **t["files"],
        "worker.py": t["files"]["worker.py"].replace(
            "print(json.dumps(solve(request.get('events', []))))",
            "events = request.get('events', [])\n"
            "    print(solve(events[1:] if len(events)==6 else events))",
        ),
    }
    if mutant == t["files"]:
        raise ValueError("parser mutation missing")
    other = tasks.build(t["index"], SEEDS[1])
    q, y = contracts.challenge(t["semantic"])
    stress = dict(cases=q, expected=y)
    return dict(
        primary=(mutant, t),
        secondary=(mutant, other),
        challenge=(mutant, stress),
        reference=(t["files"], stress),
        rewrite=(programs(t)["rewrite"], stress),
    )


def _grade_stress(t):
    return {
        k: runtime.grade(files, panel["cases"], panel["expected"])
        for k, (files, panel) in _stress(t).items()
    }


def _stress_config(t):
    return dict(
        image=sandbox.IMAGE,
        flags=sandbox.flags(),
        keys={k: dataset.key(panel, files) for k, (files, panel) in _stress(t).items()},
    )


def _stress_audit(db, seal=False):
    rows = {}
    receipts = {}
    for i in range(36):
        t = tasks.build(i)
        name = t["id"]
        cfg = _stress_config(t)
        evidence.config(db, name, cfg)
        result = db.get(name)
        receipts[name] = digest(result)
        row = {}
        for k, (_, panel) in _stress(t).items():
            flags = []
            for q, y in zip(panel["cases"], panel["expected"], strict=True):
                if k in ("primary", "secondary", "challenge") and len(q.get("events", [])) == 6:
                    flags.append(
                        int(contracts.answer(t["semantic"], {"events": q["events"][1:]}) == y)
                    )
                else:
                    flags.append(1)
            expected = dict(
                exit=0,
                reward=int(all(flags)),
                key=cfg["keys"][k],
                cases=flags,
                reason="pass" if all(flags) else "mismatch",
            )
            if raw({f: result[k].get(f) for f in expected}) != raw(expected):
                raise ValueError("challenge discrepancy " + name + " " + k)
            row[k] = expected["reward"]
            if k == "challenge":
                row["counterexamples"] = flags.count(0)
                row["first_witness"] = panel["cases"][flags.index(0)] if 0 in flags else None
        rows[name] = dict(row, split=t["split"])
    if {r[0] for r in db.db.execute("SELECT name FROM runs")} != set(rows) | (
        set() if seal else {"guard"}
    ):
        raise ValueError("challenge roster")
    report = challenge_report(list(rows.values()))
    report.update(
        rows=rows,
        manifest=digest(receipts),
        development=challenge_report([r for r in rows.values() if r["split"] == "development"]),
    )
    cfg = dict(study="separate-differential-v1", count=36)
    if seal:
        db.start("guard", cfg)
        db.finish("guard", report)
    evidence.config(db, "guard", cfg)
    if raw(db.get("guard")) != raw(report):
        raise ValueError("challenge drift")
    return report


def promotion_safe(root: Path = ROOT):
    """A failed challenge blocks promotion under the original verifier, without rescoring."""
    if not (root / "challenge" / "jobs.sqlite").is_file():
        raise FileNotFoundError("missing challenge receipts")
    for split in ROSTERS:
        admitted(root, split)
    with evidence.Archive(root / "challenge") as db:
        return not _stress_audit(db)["blocked"]


def stress(workers=2):
    start = time.monotonic()
    for split in ROSTERS:
        admitted(ROOT, split)
    path = ROOT / "challenge"
    previous = sandbox.ROOT
    sandbox.ROOT = ROOT
    try:
        with Ledger(path) as db:

            def claims():
                for i in range(36):
                    t = tasks.build(i)
                    if db.get(t["id"]) is None:
                        db.start(t["id"], _stress_config(t))
                        yield t

            def execute(t):
                return t["id"], _grade_stress(t)

            for _, (name, result), elapsed in catalog.stream(workers, claims(), execute):
                db.finish(name, result)
                print(
                    name, {k: v["reward"] for k, v in result.items()}, round(elapsed, 2), flush=True
                )
            report = _stress_audit(db, seal=db.get("guard") is None)
        (path / "report.json").write_text(raw(report) + "\n", encoding="utf8")
        print({k: v for k, v in report.items() if k != "rows"}, round(time.monotonic() - start, 2))
    finally:
        sandbox.ROOT = previous


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=[*ROSTERS, "challenge"])
    parser.add_argument("--workers", type=int, choices=[1, 2, 4], default=2)
    args = parser.parse_args()
    if args.split == "challenge":
        stress(args.workers)
    else:
        run(args.split, args.workers)
