"""Reconcile the five unscored lock diagnostics and grade twice, offline."""

import argparse
import json
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    decode,
    digest,
    encode,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools import lg3_h_native as native
from tools import lg3_h_wrapper as wrapper
from tools.lg3_h_report import _check_response
from tools.lg3_h_v5 import _submission


def observe(task, files, plan, folder, name):
    """Bind recorded grades to this exact suite and tree. Never replace an observation."""
    tree = h5_validation._tree_root(files, task["starter_modes"])
    identity = key("wrapper-check", [plan["plan_id"], name, tree])
    path = folder / (name + ".json")
    if not path.exists():
        try:
            run = native.execute(task, files, plan["environment"])
        except (sandbox.InfrastructureError, Reject, ValueError) as exc:
            run = dict(tree=tree, error=type(exc).__name__)
        h5_study.save(path, dict(identity=identity, run=run, checksum=digest(encode(run))))
    record = json.loads(path.read_bytes())
    run = record["run"]
    require(
        record["identity"] == identity
        and tree == run["tree"]
        and record["checksum"] == digest(encode(run)),
        "unbound grade",
    )
    return run


def classify(reference, grades):
    require(len(grades) == 2, "need two grades")
    if any("error" in g or native.loss(g) for g in grades):
        return "infrastructure"
    for grade in grades:
        if (
            grade["collected"] != reference["collected"]
            or sorted(grade["passed"] + grade["failed"]) != reference["passed"]
            or grade["failed"] != grade["call_failures"]
            or grade["exit_code"] != int(bool(grade["failed"]))
        ):
            return "coverage_loss"
    if grades[0]["failed"] != grades[1]["failed"]:
        return "inconsistent"
    return "semantic" if grades[0]["failed"] else "success"


def processes(root, plan):
    uri = (root / "jobs.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        slots = db.execute("SELECT * FROM jobs ORDER BY draw").fetchall()
    require([r[0] for r in slots] == list(range(plan["draws"])), "missing draw")
    seen = set()
    records = []
    for draw, binding, body in slots:
        require(binding == plan["plan_id"] and body, "wrong or unfinished job")
        folder = root / str(draw)
        run = decode(body)
        require(
            encode(json.loads((folder / "process.json").read_bytes())) == body
            and run["task_id"] == plan["task_id"]
            and run["run_id"] not in seen
            and run["time_limit_seconds"] == plan["limits"]["seconds"]
            and run["elapsed_ns"] == run["ended_monotonic_ns"] - run["started_monotonic_ns"],
            "invalid process evidence",
        )
        seen.add(run["run_id"])
        reason = None
        if run["timed_out"] or run["elapsed_ns"] >= plan["limits"]["seconds"] * 10**9:
            reason = "budget"
        elif (
            run["exit_code"]
            or not run["usage"]
            or run["model"] not in (None, plan["policy"]["model"])
        ):
            reason = "infrastructure"
        else:
            _check_response(folder, run, seen)
        records.append((draw, run["elapsed_ns"], reason))
    return records


def controls(task, initial, reference, starter):
    before, broken = initial["reference"], initial["starter"]
    for ref, start in ((before, broken), (reference, starter)):
        require(
            "error" not in ref
            and "error" not in start
            and not native.loss(ref)
            and not native.loss(start)
            and native.diagnose(task, ref, start) == "native_witness"
            and len(ref["passed"]) == 282,
            "lost original defect",
        )
    require(
        len(broken["failed"]) == 24
        and before["passed"] == reference["passed"]
        and before["collected"] == reference["collected"]
        and before["tree"] == reference["tree"]
        and broken["tree"] == starter["tree"],
        "changed wrapper evidence",
    )
    return dict(
        starter_failures=[len(broken["failed"]), len(starter["failed"])],
        same_failure_set=broken["failed"] == starter["failed"],
        change_count=len(set(broken["failed"]) ^ set(starter["failed"])),
    )


def failure_review(initial, starter, evidence):
    """Flag a shared regression for contract review without changing a single outcome."""
    passing = set(initial["passed"]) & set(starter["passed"])
    defects = set(initial["failed"]) & set(starter["failed"])
    failures = [set(cases) for cases in evidence if cases is not None]
    complete = len(failures) == len(evidence) and bool(failures)
    common = set.intersection(*failures) if complete else set()
    return dict(
        reviewed_submissions=len(failures),
        stable_starter_failures=len(defects),
        cleared_all_stable_failures=sum(not (cases & defects) for cases in failures),
        common_regressions=len(common & passing) if complete else None,
        common_unfixed_defects=len(common & defects) if complete else None,
        needs_contract_review=bool(common & passing) or not complete,
    )


def report(pool, cache, root):
    task, public, plan = wrapper.prepare(pool, cache)
    require(encode(json.loads((root / "plan.json").read_bytes())) == encode(plan), "plan changed")
    records = processes(root, plan)
    reference = observe(task, task["reference_files"], plan, root, "reference")
    starter = observe(task, task["starter_files"], plan, root, "starter")
    initial = json.loads((cache / "fresh-4419.json").read_bytes())
    require(
        key(
            "initial-wrapper-observations",
            {
                k: [v["tree"], v["collected"], v["passed"], v["failed"], v["call_failures"]]
                for k, v in initial.items()
            },
        )
        == "9024552fefd7e67cc83374ea02c8d000816216add1fdf180a5f54b0d6cf01d02",
        "changed discovery observation",
    )
    stability = controls(task, initial, reference, starter)

    def attempt(slot):
        draw, elapsed, reason = slot
        folder = root / str(draw)
        grades = []
        if not reason:
            try:
                files = _submission(task, public, folder / "source")
            except Reject:
                reason = "invalid_submission"
            else:
                grades = [observe(task, files, plan, folder, name) for name in ("grade", "repeat")]
                reason = classify(reference, grades)
        summary = dict(
            draw=draw,
            elapsed_ns=elapsed,
            reason=reason,
            failures=[len(g["failed"]) if "failed" in g else None for g in grades],
        )
        cases = grades[0]["failed"] if reason in ("success", "semantic") else None
        return summary, [g["run_id"] for g in grades if "run_id" in g], cases

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(attempt, records))
    ids = [initial[k]["run_id"] for k in ("reference", "starter")]
    ids += [reference["run_id"], starter["run_id"]] + [i for _, runs, _ in results for i in runs]
    require(len(set(ids)) == len(ids), "reused physical grade")
    return dict(
        scope="diagnostic",
        production_authorized=False,
        admitted=0,
        task_id=plan["task_id"],
        plan_id=plan["plan_id"],
        native_tests=len(reference["passed"]),
        controls=stability,
        failure_review=failure_review(
            initial["starter"], starter, [cases for _, _, cases in results]
        ),
        calibration_eligible=False,
        recorded_executions=len(ids),
        outcomes=dict(Counter(row["reason"] for row, _, _ in results)),
        attempts=[row for row, _, _ in results],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "cache", "root"):
        parser.add_argument(name, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), indent=2, sort_keys=True))
