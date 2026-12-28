"""Rebuild a score-blind H7 roster and run only fully verified calibration panels."""

import argparse
import json
import shutil
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    encode,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_panel as panel
from experiments.full_application_rl.v13.local_generation_v3 import h7_trials as trial
from tools import lg3_h7_trials as runner

ROOT = runner.ROOT / "h-v7"


def sources():
    from tools import (
        lg3_h7_extension,
        lg3_h7_extra,
        lg3_h7_extra2,
        lg3_h7_projection,
        lg3_h7_series,
    )

    # Freeze priority before exposure. Each producer first reconstructs its physical proofs.
    return dict(
        tomli=lambda: [runner.feature()],
        random=lambda: [runner.performance()],
        lfu=lambda: [runner.joint()],
        series=lg3_h7_series.cases,
        supplemental=lg3_h7_extra.cases,
        projection=lg3_h7_projection.cases,
        calendar=lambda: lg3_h7_projection.cases("calendar"),
        secondary=lg3_h7_extra2.cases,
        graph=lambda: lg3_h7_projection.cases("dependencies"),
        assertions=lg3_h7_extension.cases,
    )


def collect():
    cases = []
    missing = []
    for group, load in sources().items():
        try:
            result = load()
        except (Hold, FileNotFoundError):
            missing.append(group)
            continue
        need(result, "empty group")
        cases.extend(result)
    return cases, missing


def inventory(cases, excluded=()):
    origins = Counter()
    ids = set()
    starters = set()
    chosen = []
    omitted = Counter()
    for case in cases:
        arm, _ = panel.arms(case)
        plan = trial.manifest(case, arm, 1, "calibration")
        require(case.task_id not in ids, "duplicate case")
        ids.add(case.task_id)
        if case.origin in excluded:
            omitted["exposed_family"] += 1
        elif plan["starter"] in starters:
            omitted["same_starter"] += 1
        elif origins[case.origin] >= 2:
            omitted["family_cap"] += 1
        elif len(chosen) >= panel.TICKETS:
            omitted["outside_prefix"] += 1
        else:
            origins[case.origin] += 1
            chosen.append(case)
        starters.add(plan["starter"])
    return chosen, dict(validated=len(cases), omitted=dict(omitted), **panel.assess(chosen))


def previous(root):
    db = root / "calibration" / "panel.sqlite"
    need(db.is_file() and not db.is_symlink(), "missing frozen calibration")
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as c:
        ((raw,),) = c.execute("select body from study").fetchall()
    study = decode(raw)
    ident = study.pop("panel_id")
    require(
        key("h7-panel", study) == ident
        and study["phase"] == "calibration"
        and len(study["primary"]) == panel.TICKETS * panel.DRAWS,
        "damaged calibration",
    )
    known = {p["origin"] for p in study["primary"] + study["comparison"]}
    for folder in (
        ROOT / "smoke",
        ROOT / "smoke2",
        ROOT / "smoke3",
        ROOT / "challenge",
        ROOT / "ranges-clarified",
    ):
        path = folder / "trials.sqlite"
        if path.is_file():
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                known.update(
                    decode(h)["plan"]["origin"] for (h,) in db.execute("select header from stages")
                )
    return known


def capacity(folder, pending, *, free=None):
    # The original local generation reserve is re-evaluated at every dispatch wave.
    from experiments.full_application_rl.v13.local_generation import audit

    used = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
    if free is None:
        free = shutil.disk_usage(folder).free
    try:
        audit.reserve(used, pending, free)
    except audit.Incomplete as exc:
        raise Hold("insufficient physical storage for next wave") from exc


def run_panel(root, cases, phase, solver, *, workers=1, freeze_only=False):
    excluded = previous(root) if phase == "confirmation" else set()
    cohort, report = inventory(cases, excluded)
    need(report["ready"], " / ".join(report["gaps"]))
    need(
        all(case.kind == "performance" or case.native_binding for case in cohort),
        "unverified source binding",
    )
    target = root / phase
    if freeze_only:
        study = panel.freeze(target, cohort, phase=phase, exposed=excluded)
        return dict(panel_id=study["panel_id"], workload=panel.workload(study), **report)
    by_id = {case.task_id: case for case in cohort}

    def admit(wave):
        source = sum(sum(map(len, by_id[p["task"]].files.values())) for p in wave)
        capacity(target, source)

    return panel.run(
        target, cohort, solver, phase=phase, exposed=excluded, workers=workers, admission=admit
    )


def diagnostics(root, cases):
    """Replay only the original ten h7.3 observations. No silent backfill."""
    requests = [(runner.baseline(), "A")]
    roster = {
        ("hukkin/tomli", "C"): "BC",
        ("tkem/cachetools", "D"): "D",
        ("tkem/cachetools", "E"): "CE",
        ("pytest-dev/iniconfig", "C"): "BC",
        ("dateutil/dateutil", "C"): "BC",
    }
    for case in cases:
        selected = roster.pop((case.origin, panel.arms(case)[0]), "")
        requests.extend((case, arm) for arm in selected)
    need(not roster and len(requests) == 10, "missing smoke lineage")
    return trial.report([trial.perform(root, c, arm, 1, None) for c, arm in requests])


def pilot_manifest(root, cases, original, *, replay=False, clarified=False):
    """Freeze one matched pair per reviewed lead before the first exploratory attempt."""
    count = 1 if clarified else 3
    need(len(cases) == count, "missing follow-up controls")
    require(
        len({c.origin for c in cases}) == count and len({c.task_id for c in cases}) == count,
        "repeated follow-up lineage",
    )
    seen = {trial.tree(c.files) for c in original}
    tickets = {c.task_id for c in original}
    plans = []
    for case in cases:
        starter = trial.tree(case.files)
        require(starter not in seen and case.task_id not in tickets, "reused starter or task")
        require(panel.arms(case) == ("C", ["B"]), "expected standalone features")
        seen.add(starter)
        plans.extend(trial.manifest(case, arm, 1, "smoke") for arm in "BC")
    return freeze_pilot(root, plans, replay=replay)


def freeze_pilot(root, plans, *, replay):
    require(
        plans
        and len({key("h7-plan", p) for p in plans}) == len(plans)
        and all(p["phase"] == "smoke" for p in plans),
        "invalid pilot",
    )
    path = root / "pilot.sqlite"
    if replay:
        need(path.is_file() and not path.is_symlink(), "missing frozen pilot")
    else:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    uri = path.resolve().as_uri() + ("?mode=ro" if replay else "?mode=rwc")
    with closing(sqlite3.connect(uri, uri=True)) as db, db:
        if not replay:
            db.execute(
                "create table if not exists plans(id integer primary key check(id=1),body blob)"
            )
            db.execute("insert or ignore into plans values(1,?)", (encode(plans),))
        require(
            db.execute("select body from plans").fetchall() == [(encode(plans),)], "changed pilot"
        )
    return plans


def reviewed_pilot(rows, *, clarified):
    withdrawn = {} if clarified else {"pypa/packaging": "underspecified prerelease boundaries"}
    return [row for row in rows if row["plan"]["origin"] not in withdrawn], withdrawn


def challenge(original, solver, *, clarified=False):
    from tools import lg3_h7_construction, lg3_h7_protocol, lg3_h7_ranges

    require(clarified or solver is None, "original pilot is replay only")
    if clarified:
        candidates = lg3_h7_ranges.cases(clarified=True)
        (previous_case,) = lg3_h7_ranges.cases()
        (current,) = candidates
        require(
            current.task_id != previous_case.task_id
            and current.files == previous_case.files
            and current.stages[::2] == previous_case.stages[::2]
            and current.native_binding.suites == previous_case.native_binding.suites,
            "revision changes topology or grading",
        )
    else:
        candidates = [
            *lg3_h7_construction.cases(),
            *lg3_h7_protocol.cases(),
            *lg3_h7_ranges.cases(),
        ]
    need(all(c.native_binding for c in candidates), "missing control binding")
    root = ROOT / ("ranges-clarified" if clarified else "challenge")
    need(solver is not None or root.is_dir(), "pilot has not run")
    with panel.exclusive(root):
        plans = pilot_manifest(
            root, candidates, original, replay=solver is None, clarified=clarified
        )
        rows = []
        by_id = {c.task_id: c for c in candidates}
        for plan in plans:
            case = by_id[plan["task"]]
            if solver is not None:
                capacity(root, sum(map(len, case.files.values())))
            row = trial.perform(root, case, plan["arm"], 1, solver)
            require(row["plan"] == plan, "different pilot")
            rows.append(row)
            if solver is not None:
                need(row["outcome"] not in ("unscored", "infrastructure"), "inspect pilot evidence")
        trial.report(rows)  # Check physical identity across all records, including withdrawn ones.
        rows, withdrawn = reviewed_pilot(rows, clarified=clarified)
        return dict(
            withdrawn_pairs=withdrawn,
            pilot_id=key("h7-pilot", plans),
            **trial.report(rows),
            by_origin={
                c.origin: {
                    r["plan"]["arm"]: trial._stats([r])
                    for r in rows
                    if r["plan"]["origin"] == c.origin
                }
                for c in candidates
                if c.origin not in withdrawn
            },
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "inventory",
            "smoke",
            "calibration",
            "confirmation",
            "progress",
            "diagnostics",
            "interrupt",
            "checkpoint",
            "challenge",
            "range-check",
        ),
    )
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "panel-v1")
    parser.add_argument("--origin", help="restrict a new smoke to one additional origin")
    parser.add_argument("--slots", nargs="+", help="all reviewed interrupted calibration slot IDs")
    args = parser.parse_args()
    require(bool(args.slots) == (args.action == "interrupt"), "review the exact reservation set")
    if args.action == "interrupt":
        require(
            not args.freeze_only and not args.replay and not args.origin, "incorrect audit mode"
        )
        print(json.dumps(panel.interrupt(args.output / "calibration", args.slots), indent=2))
        return
    require(
        not args.freeze_only
        or (not args.replay and args.action in ("calibration", "confirmation")),
        "incorrect freeze mode",
    )
    require(not args.origin or args.action == "smoke", "no panel cherry-picking")
    if args.action == "progress":
        print(json.dumps(panel.progress(args.output / "calibration"), indent=2))
        return
    cases, missing = collect()
    selected, record = inventory(cases)
    solver = None if args.replay else runner.solve
    if args.action == "inventory":
        result = dict(record, missing_proofs=missing, ready=record["ready"] and not missing)
    elif args.action in ("challenge", "range-check"):
        need(not missing, "missing original evidence")
        result = challenge(cases, solver, clarified=args.action == "range-check")
    elif args.action == "checkpoint":
        need(not missing and record["ready"], "missing panel inputs")
        result = panel.checkpoint(args.output / "calibration", selected)
    elif args.action == "diagnostics":
        result = diagnostics(ROOT / "smoke3", selected)
    elif args.action == "smoke":
        rows = []
        for case in selected:
            if args.origin and args.origin != case.origin:
                continue
            primary, comparisons = panel.arms(case)
            for arm in [*comparisons, primary]:
                rows.append(trial.perform(ROOT / "smoke3", case, arm, 1, solver))
        need(rows, "no matching smoke cases")
        result = trial.report(rows)
    else:
        need(not missing, "unavailable proof groups: " + ", ".join(missing))
        result = run_panel(
            args.output,
            cases,
            args.action,
            solver,
            workers=args.workers,
            freeze_only=args.freeze_only,
        )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
