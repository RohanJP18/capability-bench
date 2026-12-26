"""H V5 development calibration. No dispatch, scoring authority or production grants.

freeze takes the step-5/6 projection {"tasks": [{family, task_id, edition_id,
tier, performance}, ...]} in frozen seat order. Family is the independent group,
edition_id commits to the entire unchanged package and grading contract, and
performance is a bool indicating a published speed bound. Policy is exactly
{model: str, effort: str, tools: list[str]}. V13 tier limits are implicit.

Use record on each planned slot. IDs are lowercase 64-hex evidence references.
environment_id identifies the fixed runtime configuration for that task. A
semantic/performance failure needs replay={slot_id, submission_id, reason, evidence_id}
from a distinct matching check of the same submission. Identical independently
produced trees are allowed. A missing replay, nonfresh draw or infrastructure
incident cannot earn a score or free its slot. Outcomes are success, semantic,
performance, budget, infrastructure or inconclusive (e.g. unstable timing).
Only the first four can score. Elapsed times are agent clock ns,
never program benchmarks. Keep original receipts and externally pin plan_id and
summary_id. Hashes check consistency. The caller owns evidence authentication,
freshness checks and causal verification.

summarize returns all received rows in slot order, missing IDs, per-task groups
and valid timing distributions. For confirmation pass the entire pilot summary
as pilot= to freeze with the original inputs. Only screened advanced tasks get
fresh slots. SC-005 is descriptive for this selected diagnostic population only.
"""

from collections import Counter, defaultdict
from copy import deepcopy

from . import Reject, encode, key, need, require, valid_id
from .assembly import _expected_limits

_DRAWS = 5
_FAILURES = ("semantic", "performance")
_LOCAL = ("local_passed", "local_failed", "local_unchecked", "local_coverage_loss")
_FIELDS = {
    "slot",
    "run_id",
    "environment_id",
    "evidence_id",
    "elapsed_ns",
    "reason",
    "fresh",
    "submission_id",
    "replay",
}


def _text(value):
    return type(value) is str and value.isprintable() and value.strip() == value and bool(value)


def _same(actual, expected, reason):
    # Python equality alone would let True substitute for 1 in a frozen record.
    try:
        matches = encode(actual) == encode(expected)
    except (ValueError, TypeError, RecursionError) as exc:
        raise Reject(reason) from exc
    require(matches, reason)


def _validate(manifest, policy):
    require(type(manifest) is dict and set(manifest) == {"tasks"}, "invalid pilot manifest")
    tasks = manifest["tasks"]
    require(type(tasks) is list and len(tasks) <= 10, "invalid seat count")
    for task in tasks:
        require(
            type(task) is dict
            and set(task) == {"family", "task_id", "edition_id", "tier", "performance"}
            and _text(task["family"])
            and valid_id(task["task_id"])
            and valid_id(task["edition_id"])
            and task["tier"] in ("core", "advanced")
            and type(task["performance"]) is bool,
            "invalid task edition",
        )
    for field in ("family", "task_id", "edition_id"):
        require(len({t[field].casefold() for t in tasks}) == len(tasks), f"duplicate {field}")
    need(Counter(t["tier"] for t in tasks) == {"core": 6, "advanced": 4}, "pilot seat shortage")
    require(
        type(policy) is dict
        and set(policy) == {"model", "effort", "tools"}
        and _text(policy["model"])
        and _text(policy["effort"])
        and type(policy["tools"]) is list
        and all(map(_text, policy["tools"]))
        and len(set(policy["tools"])) == len(policy["tools"]),
        "invalid frozen policy",
    )


def freeze(manifest, policy, phase="pilot", *, pilot=None):
    """Freeze five draws per task. A shortage holds the plan before dispatch."""
    _validate(manifest, policy)
    require(phase in ("pilot", "confirmation"), "invalid phase")
    tasks = manifest["tasks"]
    if phase == "confirmation":
        require(type(pilot) is dict and "attempts" in pilot, "pilot summary required")
        prior = summarize(freeze(manifest, policy), pilot["attempts"])
        _same(pilot, prior, "pilot summary changed")
        need(prior["complete"] and prior["screened_task_ids"], "no complete pilot with targets")
        tasks = [t for t in tasks if t["task_id"] in prior["screened_task_ids"]]
    else:
        require(pilot is None, "pilot cannot consume previous results")

    policy_id = key("h5-policy", [policy, _expected_limits("core"), _expected_limits("advanced")])
    plan_id = key("h5-plan-v1", [manifest, policy_id, phase, pilot and pilot["summary_id"], _DRAWS])
    slots = []
    for task in tasks:
        for draw in range(1, _DRAWS + 1):
            body = dict(
                task,
                phase=phase,
                plan_id=plan_id,
                policy_id=policy_id,
                draw=draw,
                limits=_expected_limits(task["tier"]),
            )
            slots.append({**body, "slot_id": key("h5-slot", body)})
    return {
        "qualification": "diagnostic_only",
        "manifest": deepcopy(manifest),
        "policy": deepcopy(policy),
        "phase": phase,
        "pilot": deepcopy(pilot),
        "plan_id": plan_id,
        "slots": slots,
    }


def _verify_plan(plan):
    require(type(plan) is dict and {"manifest", "policy", "phase", "pilot"} <= plan.keys())
    expected = freeze(plan["manifest"], plan["policy"], plan["phase"], pilot=plan["pilot"])
    _same(plan, expected, "altered plan")


def record(
    slot,
    *,
    run_id,
    environment_id,
    evidence_id,
    elapsed_ns,
    reason,
    fresh,
    submission_id=None,
    replay=None,
):
    """Seal one terminal observation. Budget means the exclusive wall-clock deadline."""
    require(type(slot) is dict and valid_id(slot.get("slot_id")), "invalid slot")
    require(
        slot["slot_id"] == key("h5-slot", {k: v for k, v in slot.items() if k != "slot_id"}),
        "altered slot",
    )
    require(all(map(valid_id, (run_id, environment_id, evidence_id))), "invalid receipt identity")
    require(submission_id is None or valid_id(submission_id), "invalid submitted tree")
    require(type(elapsed_ns) is int and 0 <= elapsed_ns < 2**63, "invalid elapsed time")
    require(type(fresh) is bool, "invalid freshness")
    require(
        reason in ("success", "budget", "infrastructure", "inconclusive", *_FAILURES, *_LOCAL),
        "unknown reason",
    )
    require(reason not in _LOCAL or not fresh, "local diagnostic cannot certify freshness")
    require(reason != "performance" or slot["performance"], "no performance contract")
    deadline = slot["limits"]["seconds"] * 10**9
    if reason in ("success", *_FAILURES):
        require(
            submission_id is not None and 0 < elapsed_ns < deadline, "missing or late submission"
        )
    if reason == "budget":
        require(elapsed_ns >= deadline, "premature timeout")
    if replay is not None:
        require(
            reason in _FAILURES
            and type(replay) is dict
            and set(replay) == {"slot_id", "evidence_id", "submission_id", "reason"}
            and replay["slot_id"] == slot["slot_id"]
            and valid_id(replay["evidence_id"])
            and replay["evidence_id"] != evidence_id
            and replay["submission_id"] == submission_id
            and replay["reason"] == reason,
            "mismatched failure replay",
        )
    invalid = None
    if reason in ("infrastructure", "inconclusive"):
        invalid = reason
    elif not fresh:
        invalid = "not_fresh"
    elif reason in _FAILURES and replay is None:
        invalid = "missing_replay"
    body = {
        "slot": deepcopy(slot),
        "run_id": run_id,
        "environment_id": environment_id,
        "evidence_id": evidence_id,
        "elapsed_ns": elapsed_ns,
        "reason": reason,
        "fresh": fresh,
        "submission_id": submission_id,
        "replay": deepcopy(replay),
        "invalid_reason": invalid,
        "score": int(reason == "success") if invalid is None else None,
    }
    return {**body, "attempt_id": key("h5-attempt", body)}


def _verified_rows(plan, attempts):
    """Match an unordered ledger snapshot to original slots, including unscored draws."""
    slots = {s["slot_id"]: s for s in plan["slots"]}
    require(type(attempts) is list and len(attempts) <= len(slots), "surplus draws")
    rows = {}
    for row in attempts:
        require(
            type(row) is dict and set(row) == _FIELDS | {"score", "attempt_id", "invalid_reason"}
        )
        require(type(row["slot"]) is dict and valid_id(row["slot"].get("slot_id")))
        sid = row["slot"]["slot_id"]
        require(sid in slots and sid not in rows, "foreign or repeated draw")
        _same(row["slot"], slots[sid], "slot binding changed")
        expected = record(**{field: row[field] for field in _FIELDS})
        _same(row, expected, "altered attempt")
        rows[sid] = expected

    seen, environments = set(), {}
    prior = plan["pilot"]["attempts"] if plan["pilot"] else []
    for row in [*prior, *rows.values()]:
        ids = [row["run_id"], row["evidence_id"]]
        if row["replay"]:
            ids.append(row["replay"]["evidence_id"])
        for identity in ids:
            require(identity not in seen, "reused run or evidence identity")
            seen.add(identity)
        task = row["slot"]["task_id"]
        env = row["environment_id"]
        require(environments.setdefault(task, env) == env, "runtime drift")
    return [rows[i] for i in slots if i in rows], [i for i in slots if i not in rows]


def _timing(values):
    """Integer ns, median rounded down and nearest-rank p90 over scored attempts."""
    values = sorted(values)
    n = len(values)
    return {
        "count": n,
        "min": values[0] if n else None,
        "median": (values[(n - 1) // 2] + values[n // 2]) // 2 if n else None,
        "p90": values[(9 * n - 1) // 10] if n else None,
        "max": values[-1] if n else None,
    }


def summarize(plan, attempts):
    """Replay and report. Missing or invalid draws never reduce the screen denominator."""
    _verify_plan(plan)
    rows, missing = _verified_rows(plan, attempts)
    by_task, times, errors = defaultdict(list), defaultdict(list), Counter()
    for row in rows:
        slot = row["slot"]
        by_task[slot["task_id"]].append(row)
        if row["score"] is not None:
            times[slot["tier"]].append(row["elapsed_ns"])
            if slot["tier"] == "advanced" and row["reason"] in _FAILURES:
                errors[row["reason"]] += 1
    groups = {}
    targets = []
    for slot in plan["slots"]:
        tid = slot["task_id"]
        if tid in groups:
            continue
        group = by_task[tid]
        scores = [r["score"] for r in group if r["score"] is not None]
        wins = sum(scores)
        groups[tid] = {
            "family": slot["family"],
            "tier": slot["tier"],
            "attempt_count": len(group),
            "valid_attempt_count": len(scores),
            "successes": wins,
            "complete": len(scores) == _DRAWS,
            "reason_counts": dict(Counter(r["reason"] for r in group)),
        }
        if slot["tier"] == "advanced" and len(scores) == _DRAWS and wins in (1, 2):
            targets.append(tid)
    complete = all(g["complete"] for g in groups.values())
    pilot = plan["pilot"]
    confirmed = targets if pilot else []
    result = {
        "qualification": "diagnostic_only",
        "plan_id": plan["plan_id"],
        "phase": plan["phase"],
        "expected_attempts": len(plan["slots"]),
        "attempt_count": len(rows),
        "valid_attempt_count": sum(map(len, times.values())),
        "complete": complete,
        "attempts": rows,
        "missing_slot_ids": missing,
        "groups": groups,
        "reason_counts": dict(Counter(r["reason"] for r in rows)),
        "invalid_reason_counts": dict(
            Counter(r["invalid_reason"] for r in rows if r["invalid_reason"])
        ),
        "elapsed_ns_by_tier": {tier: _timing(times[tier]) for tier in ("core", "advanced")},
        "advanced_failure_counts": {reason: errors[reason] for reason in _FAILURES},
        "screened_task_ids": list(pilot["screened_task_ids"]) if pilot else targets,
        "confirmed_task_ids": confirmed,
        "sc005_met": complete
        and len(confirmed) == 4
        and all(errors[r] or pilot["advanced_failure_counts"][r] for r in _FAILURES),
    }
    return {**result, "summary_id": key("h5-summary", result)}


def _local_outcome(run, reference, submission_id):
    if run["timed_out"]:
        return "budget"
    if run["exit_code"] != 0:
        return "infrastructure"
    tested = run.get("submission_tests")
    if run.get("submission_rejection") or tested is None or submission_id is None:
        return "local_unchecked"
    require(type(tested) is dict, "invalid submission tests")
    if tested.get("state") == "infrastructure_hold":
        return "infrastructure"
    require(
        type(reference) is dict
        and reference.get("state") == "passed"
        and reference.get("passed")
        and not reference.get("failed"),
        "missing clean reference",
    )
    if reference.get("collected") != tested.get("collected") or reference.get(
        "property_tests"
    ) != tested.get("property_tests"):
        return "local_coverage_loss"
    for result in (reference, tested):
        require(
            type(result.get("exit_code")) is int
            and all(
                type(result.get(k)) is list and all(map(_text, result[k]))
                for k in ("collected", "passed", "failed")
            )
            and Counter(result["passed"]) <= Counter(result["collected"]),
            "invalid local test result",
        )
    require(reference["exit_code"] == 0 and not reference.get("call_failures"))
    if tested.get("state") == "failed":
        calls = tested.get("call_failures", [])
        if (
            tested["exit_code"] == 1
            and type(calls) is list
            and all(map(_text, calls))
            and Counter(calls) <= Counter(tested["failed"])
            and set(calls).intersection(reference["passed"])
        ):
            return "local_failed"
        return "infrastructure"
    require(
        tested.get("state") == "passed"
        and tested["exit_code"] == 0
        and not tested["failed"]
        and not tested.get("call_failures")
    )
    preserved = Counter(reference["passed"]) <= Counter(tested["passed"])
    return "local_passed" if preserved else "local_coverage_loss"


def record_local(plan, slot_id, run, *, environment_id, reference=None, submission_id=None):
    """Import run_source_codex_diagnostic, optionally with V4 submission_tests.

    The caller checks the workspace and supplies its tree ID plus reference tests.
    Ignore reported submission_state and recheck coverage. No paths are opened or
    exposed. The CLI cannot attest freshness, effort or tool policy. Even a checked
    success consumes the slot without credit. Keep local diagnostic plans separate.
    """
    _verify_plan(plan)
    slot = next((s for s in plan["slots"] if s["slot_id"] == slot_id), None)
    require(slot is not None and type(run) is dict, "unknown local slot")
    tid, limits = slot["task_id"], slot["limits"]
    start, end = run.get("started_monotonic_ns"), run.get("ended_monotonic_ns")
    require(
        run.get("qualification") == "diagnostic_only"
        and run.get("task_id") == tid
        and run.get("tier") == slot["tier"]
        and run.get("model") in (None, plan["policy"]["model"])
        and type(start) is int
        and type(end) is int
        and 0 <= start <= end
        and type(run.get("elapsed_ns")) is int
        and run["elapsed_ns"] == end - start
        and type(run.get("exit_code")) is int
        and type(run.get("timed_out")) is bool
        and type(run.get("time_limit_seconds")) is int
        and run["time_limit_seconds"] == limits["seconds"]
        and run.get("budget_id") == key("source-task-budget", [tid, limits])
        and run.get("run_id") == key("source-codex-run", [tid, start, end]),
        "inconsistent source diagnostic",
    )
    reason = _local_outcome(run, reference, submission_id)
    if end - start >= limits["seconds"] * 10**9 and reason in _LOCAL:
        reason = "budget"
    return record(
        slot,
        run_id=run["run_id"],
        environment_id=environment_id,
        evidence_id=key("h5-local", [run, reference, submission_id]),
        elapsed_ns=end - start,
        reason=reason,
        fresh=False,
        submission_id=submission_id,
    )
