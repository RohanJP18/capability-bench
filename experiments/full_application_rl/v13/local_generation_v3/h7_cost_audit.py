"""Replay final H7 cost and LFU semantic evidence without running submissions.

Replay the six h7.2 smoke2 diagnostics with the original plans via
    .venv/bin/python -m tools.lg3_h7_trials all --replay --legacy

Pluggy A and tomli B/C use native replay. D uses the unchanged v4-isolated proof. For LFU
C/E use h7_joint.prepare(legacy=True) and lg3_h7_joint.controls(data) read-only.
Old C had no workload, and old E had no native/workload link. They can only
reproduce the old observations, never certify parity or enter confirmation.
The trial ledger must check run_id and cpu.run_id uniqueness across receipts.
"""

from statistics import median

from . import Hold, Reject, encode, h7_joint, h7_trials, key, require
from . import h7_performance as perf


def _bind(plan, case, files, *, legacy=False):
    expected = h7_trials.manifest(case, plan["arm"], plan["draw"], plan["phase"])
    if legacy or (plan["arm"] == "D" and plan["edition"] == "h7.2"):
        require(plan["phase"] == "smoke" and plan["draw"] == 1, "diagnostic replay only")
        expected["edition"] = "h7.2"
    require(encode(plan) == encode(expected), "changed grader plan")
    require(files.keys() == case.files.keys(), "different submission paths")
    h7_trials.tree(files)


def _rr(plan, files, receipt):
    # Rebuild the original admission and inventory, never accept limits from a grade.
    from tools import lg3_h7_performance as rr

    setup, summary, inventory = rr._load(rr.OUTPUT)
    limits = summary["limits_ns"]
    case = h7_trials.Case(
        summary["origin"],
        summary["task_id"],
        "random replacement",
        setup["controls"]["starter"],
        [perf.TICKET],
        rr.grade,
        cost=perf.cost_ticket(limits),
        grader_id=summary["proof"],
        kind="performance",
    )
    _bind(plan, case, files)
    require(sum(map(len, files.values())) <= 8 << 20, "oversized D submission")
    raw = {k: receipt[k] for k in ("native", "cells", "started_ns", "elapsed_ns", "tree_root")}
    require(raw["tree_root"] == perf.tree(files), "different D submission")
    for field in ("started_ns", "elapsed_ns"):
        require(type(raw[field]) is int and raw[field] > 0, "invalid D clock")
    native, cells = raw["native"], raw["cells"]
    require(
        type(cells) is dict
        and native.keys()
        == {"collected", "passed", "failed", "call_failures", "exit_code", "output"}
        and type(native["exit_code"]) is int
        and type(native["output"]) is str
        and len(native["output"]) <= 6000,
        "invalid D worker",
    )
    for cell in cells.values():
        samples, count = cell["samples_ns"], cell["verified"]
        require(
            cell.keys() == {"samples_ns", "verified"}
            and type(count) is int
            and 0 <= count <= perf.RUNS + 1
            and type(samples) is list
            and len(samples) == perf.RUNS
            and all(type(x) is int and x >= 0 for x in samples)
            and samples.count(0) <= perf.RUNS + 1 - count,
            "invalid D measurements",
        )
    result = perf.evaluate(native, cells, inventory, limits)
    ratios = {
        c: 4_000_000 * median(perf.samples(row["samples_ns"])) // limits[c]
        for c, row in cells.items()
        if result["cost"] != "na"
    }
    expected = dict(
        raw,
        run_id=key("h7-rr-run", raw),
        task_id=summary["task_id"],
        **result,
        expert_ratio_ppm=ratios,
    )
    require(encode(receipt) == encode(expected), "changed D grade")


def validate(case_or_plan, stage_num, files, receipt):
    """Validate one raw grade against a frozen manifest and submitted public bytes.

    Return None on agreement. Reject malformed or inconsistent evidence. The
    caller supplies native inventory binding for LFU and checks distinct runs.
    """
    plan = case_or_plan
    try:
        require(type(plan) is dict and type(files) is dict and type(receipt) is dict)
        require(type(stage_num) is int and stage_num == len(plan["steps"]), "not a final grade")
        if plan["arm"] == "D":
            _rr(plan, files, receipt)
        else:
            require(
                plan["arm"] in ("C", "E") and plan["origin"] == h7_joint.ORIGIN, "unknown workload"
            )
            legacy = plan["grader"] == h7_joint.LEGACY_GRADER
            data = h7_joint.prepare(legacy=legacy)
            _bind(plan, data["case"], files, legacy=legacy)
            full = data["task"]["starter_files"] | files
            h7_joint.replay(data, stage_num, full, plan["arm"] == "E", receipt)
    except Reject:
        raise
    except (
        Hold,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        RecursionError,
    ) as exc:
        raise Reject("invalid cost evidence") from exc
