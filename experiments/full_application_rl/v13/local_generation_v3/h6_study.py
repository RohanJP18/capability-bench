"""H6 development contracts. All scheduling and admission rules are inherited."""

import json
from pathlib import Path

from . import (
    h5_design,
    h5_study,
    h6_efficiency,
    h6_packaging,
    h6_query,
    require,
)


def calibration_decision(pilot, confirmation):
    """Expose empirical difficulty only after fresh confirmation on the same task IDs."""
    from . import key

    require(pilot["phase"] == "pilot")
    advanced = {tid: group for tid, group in pilot["groups"].items() if group["tier"] == "advanced"}
    require(len(advanced) == 4, "missing advanced task")
    targets = set(pilot["screened_task_ids"])
    require(
        targets
        == {
            tid
            for tid, g in advanced.items()
            if g["valid_attempt_count"] == 5 and g["successes"] in (1, 2)
        },
        "inconsistent difficulty screen",
    )
    if confirmation is not None:
        require(
            pilot["complete"]
            and confirmation["phase"] == "confirmation"
            and targets
            and set(confirmation["groups"]) == targets,
            "foreign confirmation",
        )
    decisions = {}
    for tid, g in advanced.items():
        follow = confirmation["groups"][tid] if confirmation and tid in targets else None
        if g["valid_attempt_count"] != 5:
            status = "incomplete_screen"
        elif g["successes"] > 2:
            status = "above_solve_band"
        elif not g["successes"]:
            status = "no_pilot_solves"
        elif not follow or follow["valid_attempt_count"] != 5:
            status = "missing_confirmation"
        elif follow["successes"] not in (1, 2):
            status = "outside_confirmation_band"
        else:
            status = "confirmed"
        decisions[tid] = dict(
            screen=g["successes"],
            confirmation=follow["successes"] if follow else None,
            status=status,
        )
    failures = {
        reason: sum(g["advanced_failure_counts"][reason] for g in (pilot, confirmation) if g)
        for reason in ("semantic", "performance")
    }
    passed = bool(
        pilot["complete"]
        and confirmation
        and confirmation["complete"]
        and all(d["status"] == "confirmed" for d in decisions.values())
        and all(failures.values())
    )
    require(
        passed == bool(confirmation and confirmation["sc005_met"]), "inconsistent study decision"
    )
    return dict(
        scope="development",
        sc005_met=passed,
        advanced=decisions,
        advanced_failures=failures,
        production_authorized=False,
        evidence=key(
            "h6-calibration-review",
            [pilot["summary_id"], confirmation and confirmation["summary_id"]],
        ),
    )


def verify_cost(task, files, timing, score, seen):
    """Recompute a submission's performance decision from the raw trace and CPU observations."""
    from . import encode, h5_workloads, need

    prior = timing["evidence"]
    evidence = score["evidence"]
    observed = evidence["submission"]
    require(
        evidence["calibration"] == timing["evidence_id"]
        and evidence["task_id"] == task["task_id"]
        and evidence["edition_id"] == prior["edition_id"]
        and evidence["image"] == prior["image"],
        "foreign cost calibration",
    )
    h5_workloads._submission(task, files)
    row = h6_efficiency._run(task, files, prior, replay=observed)
    require(row["run_id"] not in seen, "reused solver measurement")
    require(encode(row) == encode(observed), "altered solver measurement")
    native = row["native"]
    require(
        sorted(native["passed"] + native["failed"]) == native["collected"]
        and native["code"] == int(bool(native["failed"])),
        "solver coverage drift",
    )
    if native["failed"] or row["mismatches"] or row["wrong_outputs"]:
        verdict = h5_workloads._report("failed", evidence, "semantic")
    else:
        decisions = (row["steady_performance"], row["performance"])
        need(set(decisions) <= {"pass", "slow"}, "ambiguous solver cost")
        verdict = (
            h5_workloads._report("failed", evidence, "performance")
            if "slow" in decisions
            else h5_workloads._report("passed", evidence)
        )
    require(encode(verdict) == encode(score), "altered performance verdict")
    seen.add(row["run_id"])


_INDEXES = [103, 162, 310, 358, 748, 1024, 1083, 2535, 3330, 3473]


def catalog():
    rows = json.loads(Path(__file__).with_name("h6_catalog.json").read_bytes())
    require([r["candidate_index"] for r in rows] == _INDEXES, "altered study order")
    for field in ("origin", "task_id", "starter_root"):
        require(len({s[field] for s in rows}) == len(rows), "repeated family or task")
    query = next(s for s in rows if s["candidate_index"] == h6_query.INDEX)
    require(query["mechanism"] == h6_query.MECHANISM and query["request"] == h6_query.REQUEST)
    return rows


def design(task):
    origin = task["source"]["origin"]
    if origin == "pytest-dev/pluggy":
        return h6_query.design(task)
    if origin == "pypa/packaging":
        return h6_packaging.design(task)
    if origin == "python-validators/validators":
        paths = task["source"]["production_paths"]
        path = "src/validators/ip_address.py"
        source = task["reference_files"][path]
        require(source.count(b"strict=not host_bit") == 2, "unexpected host option")
        # A plausible fix enforces prefixes but still ignores host alignment.
        return dict(
            units=[paths],
            stages=[],
            checks="",
            effect_witness=None,
            shortcut={path: source.replace(b"strict=not host_bit", b"strict=False")},
        )
    return h5_design.design(task)


def _control(task, name, folder):
    files = h6_efficiency.control(task, name)
    if name == "alternative":
        for path in task["source"]["production_paths"]:
            require(
                (folder / "alternative" / path).read_bytes() == files[path],
                "different alternative in the calibration bundle",
            )
    return files


V6 = h5_study.Protocol(
    catalog, design, h6_efficiency, _control, h6_efficiency.verify, "h6_release.json"
)
