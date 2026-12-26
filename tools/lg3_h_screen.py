"""Reproduce native regressions outside the pilot. No authority to grant a seat."""

import argparse
from collections import Counter
from pathlib import Path

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    h5_discovery,
    h5_study,
    h5_validation,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _has_failure_witness,
)
from tools.lg3_h_profile import triage
from tools.lg3_h_report import _pool


def diagnose(task, reference, starter):
    if reference["state"] != "passed":
        return "reference_failed"
    if starter["failed"] != starter["call_failures"]:
        return "noncall_failure"
    if reference["collected"] != starter["collected"] or sorted(reference["passed"]) != sorted(
        starter["passed"] + starter["failed"]
    ):
        return "coverage_loss"
    if starter["state"] == "passed":
        return "already_passed"
    if not _has_failure_witness(task, reference, starter):
        return "unrelated_failure"
    return "native_witness"


def screen(row, folder):
    if not sources.repo(row["origin"]).exists():
        return "mirror_unavailable"
    task = h5_discovery.hydrate(row)
    outcomes = {}
    for tree in ("reference", "starter"):
        try:
            run = h5_validation.execute(task, task[tree + "_files"], {})
        except Hold as exc:
            if str(exc) == "test collection or execution failed":
                return tree + "_collection_or_execution_failed"
            return tree + "_runner_unavailable"
        h5_study.save(folder / (tree + ".json"), run)
        outcomes[tree] = run
        if tree == "reference" and run["state"] != "passed":
            return "reference_failed"
    return diagnose(task, **outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows, meta = _pool(args.profiles)
    queue = triage(rows, {s["origin"] for s in h5_validation.catalog()})
    first = queue["review"][: queue["projects"]]
    require(len({item["origin"] for item in first}) == len(first))
    root = args.output
    root.mkdir(parents=True, mode=0o700)
    h5_study.save(root / "plan.json", dict(profile=meta["stream"], proposals=first))
    attempts = []
    for item in first:
        row = rows[item["candidate_index"] - 1]
        require(row["task_id"] == item["task_id"])
        folder = root / item["task_id"]
        folder.mkdir(mode=0o700)
        status = screen(row, folder)
        attempts.append(dict(item, status=status))
        h5_study.save(folder / "status.json", attempts[-1])
        print(item["origin"], status, flush=True)
    h5_study.save(
        root / "report.json",
        dict(
            attempts=attempts,
            outcomes=dict(Counter(a["status"] for a in attempts)),
            admissions=0,
            agent_runs=0,
        ),
    )


if __name__ == "__main__":
    main()
