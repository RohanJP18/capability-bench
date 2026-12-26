"""Controlled receipts only. No model, workspace, clock or project execution."""

import json
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, key
from experiments.full_application_rl.v13.local_generation_v3 import h5_calibration as cal

POLICY = {"model": "fixed-version", "effort": "high", "tools": ["read", "edit"]}
NS = 10**9


def uid(*parts):
    return key("controlled", list(parts))


def manifest():
    return {
        "tasks": [
            {
                "family": f"family-{i}",
                "task_id": uid("task", i),
                "edition_id": uid("edition", i),
                "tier": "core" if i < 6 else "advanced",
                "performance": i == 9,
            }
            for i in range(10)
        ]
    }


def attempt(slot, reason="success", **overrides):
    draw = slot["slot_id"]
    data = {
        "run_id": uid("run", draw),
        "environment_id": uid("environment"),
        "evidence_id": uid("grade", draw),
        "elapsed_ns": slot["draw"] * NS,
        "reason": reason,
        "fresh": True,
        "submission_id": uid("identical submission", slot["task_id"]),
    }
    if reason in ("semantic", "performance"):
        data["replay"] = {
            "slot_id": draw,
            "evidence_id": uid("replay", draw),
            "submission_id": data["submission_id"],
            "reason": reason,
        }
    if reason == "budget":
        data.update(submission_id=None, elapsed_ns=slot["limits"]["seconds"] * NS)
    if reason == "infrastructure":
        data.update(submission_id=None)
    return cal.record(slot, **{**data, **overrides})


def population(plan, wins=2):
    return [
        attempt(
            s,
            "success"
            if s["tier"] == "core" or s["draw"] <= wins
            else "performance"
            if s["performance"]
            else "semantic",
        )
        for s in plan["slots"]
    ]


def test_plan_replay_preserves_order_and_copies_inputs():
    source, policy = manifest(), deepcopy(POLICY)
    plan = cal.freeze(source, policy)
    source["tasks"].clear()
    policy["tools"].clear()
    assert json.loads(json.dumps(plan)) == cal.freeze(manifest(), POLICY)
    assert len({s["slot_id"] for s in plan["slots"]}) == 50
    assert [s["draw"] for s in plan["slots"]] == [1, 2, 3, 4, 5] * 10
    assert [s["limits"]["seconds"] for s in plan["slots"]] == [600] * 30 + [1200] * 20
    blank = cal.summarize(plan, [])
    assert blank["valid_attempt_count"] == 0 and not blank["complete"]
    assert len(blank["missing_slot_ids"]) == 50
    assert blank["elapsed_ns_by_tier"]["core"]["median"] is None


@pytest.mark.parametrize("field", ["family", "task_id", "edition_id"])
def test_aliases_and_shortages_never_fill_seats(field):
    m = manifest()
    m["tasks"][3][field] = m["tasks"][0][field]
    with pytest.raises(Reject):
        cal.freeze(m, POLICY)
    with pytest.raises(Hold):
        cal.freeze({"tasks": m["tasks"][:3]}, POLICY)
    m = manifest()
    m["tasks"][0]["tier"] = "advanced"
    with pytest.raises((Hold, Reject)):
        cal.freeze(m, POLICY)


@pytest.mark.parametrize("wins", [0, 1, 2, 3, 4, 5])
def test_exact_screen_and_separate_confirmation(wins):
    plan = cal.freeze(manifest(), POLICY)
    rows = population(plan, wins)
    pilot = cal.summarize(plan, rows)
    assert pilot == cal.summarize(plan, rows[::-1])
    assert pilot["qualification"] == "diagnostic_only" and not pilot["sc005_met"]
    assert pilot["complete"] and pilot["valid_attempt_count"] == 50
    assert pilot["elapsed_ns_by_tier"]["advanced"]["median"] == 3 * NS
    assert pilot["elapsed_ns_by_tier"]["core"]["p90"] == 5 * NS
    assert pilot["groups"][uid("task", 9)]["successes"] == wins
    if wins not in (1, 2):
        assert not pilot["screened_task_ids"]
        with pytest.raises(Hold):
            cal.freeze(manifest(), POLICY, phase="confirmation", pilot=pilot)
        return
    assert pilot["advanced_failure_counts"] == {"semantic": 3 * (5 - wins), "performance": 5 - wins}
    follow = cal.freeze(manifest(), POLICY, phase="confirmation", pilot=pilot)
    assert len(follow["slots"]) == 20
    assert not {s["slot_id"] for s in plan["slots"]} & {s["slot_id"] for s in follow["slots"]}
    result = cal.summarize(follow, population(follow, 1))
    assert result["complete"] and result["sc005_met"]
    assert result["confirmed_task_ids"] == pilot["screened_task_ids"]
    assert not cal.summarize(follow, population(follow, 3))["sc005_met"]
    with pytest.raises(Reject):
        cal.summarize(follow, rows[-20:])
    with pytest.raises(Reject):
        cal.summarize(follow, [attempt(follow["slots"][0], run_id=rows[0]["run_id"])])


def test_partial_screen_confirms_only_targets_and_keeps_entire_population():
    plan = cal.freeze(manifest(), POLICY)
    rows = population(plan)
    rows[32] = attempt(plan["slots"][32])
    pilot = cal.summarize(plan, rows)
    follow = cal.freeze(manifest(), POLICY, "confirmation", pilot=pilot)
    assert len(follow["pilot"]["attempts"]) == 50
    assert len(follow["slots"]) == 15
    assert uid("task", 6) not in {s["task_id"] for s in follow["slots"]}
    assert not cal.summarize(follow, population(follow))["sc005_met"]


def test_confirmation_must_have_both_failure_classes_across_advanced_trials():
    plan = cal.freeze(manifest(), POLICY)

    def for_wins(p):
        return [attempt(s, "success" if s["draw"] <= 2 else "semantic") for s in p["slots"]]

    pilot = cal.summarize(plan, for_wins(plan))
    follow = cal.freeze(manifest(), POLICY, "confirmation", pilot=pilot)
    assert not cal.summarize(follow, for_wins(follow))["sc005_met"]


def test_missing_invalid_and_infrastructure_are_unscored_and_cannot_be_replaced():
    plan = cal.freeze(manifest(), POLICY)
    rows = population(plan)
    slots = plan["slots"]
    rows[0] = attempt(slots[0], "budget")
    rows[1] = attempt(slots[1], fresh=False)
    rows[32] = attempt(slots[32], "infrastructure")
    rows[37] = attempt(slots[37], "semantic", replay=None)
    result = cal.summarize(plan, rows[:-1])
    assert result["attempt_count"] == 49 and result["valid_attempt_count"] == 46
    assert not result["complete"] and result["missing_slot_ids"] == [slots[-1]["slot_id"]]
    assert result["attempts"][0]["score"] == 0
    assert all(result["attempts"][n]["score"] is None for n in [1, 32, 37])
    assert result["screened_task_ids"] == [uid("task", 8)]
    assert result["reason_counts"]["infrastructure"] == 1
    assert result["invalid_reason_counts"] == {
        "not_fresh": 1,
        "infrastructure": 1,
        "missing_replay": 1,
    }
    assert result["elapsed_ns_by_tier"]["core"]["count"] == 29
    assert result["advanced_failure_counts"] == {"semantic": 7, "performance": 2}
    with pytest.raises(Hold):
        cal.freeze(manifest(), POLICY, "confirmation", pilot=result)
    with pytest.raises(Reject):
        cal.summarize(plan, [rows[32], attempt(slots[32], run_id=uid("new run"))])


@pytest.mark.parametrize("field", ["run_id", "evidence_id"])
def test_duplicate_physical_identity_even_across_tasks(field):
    plan = cal.freeze(manifest(), POLICY)
    first, last = plan["slots"][0], plan["slots"][-1]
    a = attempt(first)
    with pytest.raises(Reject):
        cal.summarize(plan, [a, attempt(last, **{field: a[field]})])
    with pytest.raises(Reject):
        cal.summarize(
            plan,
            [
                attempt(first, "semantic"),
                attempt(last, evidence_id=uid("replay", first["slot_id"])),
            ],
        )


def test_replay_cannot_move_between_draws_of_the_same_solution():
    plan = cal.freeze(manifest(), POLICY)
    a, b = plan["slots"][:2]
    replay = attempt(a, "semantic")["replay"]
    with pytest.raises(Reject):
        attempt(b, "semantic", replay=replay)
    with pytest.raises(Reject):
        attempt(a, "semantic", replay={**replay, "reason": "performance"})
    with pytest.raises(Reject):
        attempt(a, "semantic", evidence_id=replay["evidence_id"])
    result = cal.summarize(plan, [attempt(b, "inconclusive")])
    assert result["invalid_reason_counts"] == {"inconclusive": 1}
    assert result["attempts"][0]["score"] is None


def test_tamper_and_policy_changes_are_rejected():
    plan = cal.freeze(manifest(), POLICY)
    rows = population(plan)
    pilot = cal.summarize(plan, rows)
    for field, value in [("score", False), ("elapsed_ns", 42), ("retry", 1), ("fresh", 1)]:
        with pytest.raises(Reject):
            cal.summarize(plan, [{**rows[-1], field: value}])
    for field, value in [("phase", "confirmation"), ("draw", True), ("limits", {"seconds": 1800})]:
        bad = deepcopy(plan)
        bad["slots"][0][field] = value
        with pytest.raises(Reject):
            cal.summarize(bad, [])
    changed = manifest()
    changed["tasks"][9]["edition_id"] = uid("new edition")
    with pytest.raises(Reject):
        cal.freeze(changed, POLICY, "confirmation", pilot=pilot)
    for field, value in [("model", "other"), ("tools", []), ("effort", "low")]:
        with pytest.raises(Reject):
            cal.freeze(manifest(), {**POLICY, field: value}, "confirmation", pilot=pilot)
    pilot["screened_task_ids"].pop()
    with pytest.raises(Reject):
        cal.freeze(manifest(), POLICY, "confirmation", pilot=pilot)


def test_deadline_and_scoring_contract():
    plan = cal.freeze(manifest(), POLICY)
    s = plan["slots"][0]
    assert attempt(s, elapsed_ns=600 * NS - 1)["score"] == 1
    for elapsed in [True, -1, 1.5, 600 * NS]:
        with pytest.raises(Reject):
            attempt(s, elapsed_ns=elapsed)
    with pytest.raises(Reject):
        attempt(s, "budget", elapsed_ns=599 * NS)
    with pytest.raises(Reject):
        attempt(s, "performance")
    with pytest.raises(Reject):
        attempt(s, "semantic", replay=attempt(plan["slots"][5], "semantic")["replay"])
    with pytest.raises(Reject):
        cal.summarize(plan, [attempt(s), attempt(plan["slots"][1], environment_id=uid("other"))])


def test_local_checked_submission_is_never_promoted_by_cli_success():
    plan = cal.freeze(manifest(), POLICY)
    s = plan["slots"][0]
    ref = {
        "state": "passed",
        "exit_code": 0,
        "collected": ["a", "b"],
        "passed": ["a", "b"],
        "failed": [],
    }
    run = {
        "qualification": "diagnostic_only",
        "model": POLICY["model"],
        "tier": s["tier"],
        "task_id": s["task_id"],
        "time_limit_seconds": 600,
        "budget_id": key("source-task-budget", [s["task_id"], s["limits"]]),
        "run_id": key("source-codex-run", [s["task_id"], 4, 14]),
        "started_monotonic_ns": 4,
        "ended_monotonic_ns": 14,
        "elapsed_ns": 10,
        "timed_out": False,
        "exit_code": 0,
        "submission_state": "passed",
        "submission_rejection": None,
        "submission_tests": ref,
    }

    def local(row):
        return cal.record_local(
            plan,
            s["slot_id"],
            row,
            environment_id=uid("environment"),
            reference=ref,
            submission_id=uid("tree"),
        )

    checked = local(run)
    assert checked["reason"] == "local_passed" and checked["score"] is None
    assert not cal.summarize(plan, [checked])["valid_attempt_count"]
    lost = local({**run, "submission_tests": {**ref, "passed": ["a"]}})
    assert lost["reason"] == "local_coverage_loss"
    assert local({**run, "submission_rejection": "edited tests"})["reason"] == "local_unchecked"
    assert local({**run, "submission_tests": None})["reason"] == "local_unchecked"
    broken = {**ref, "state": "failed", "exit_code": 2, "collected": []}
    assert local({**run, "submission_tests": broken})["reason"] == "local_coverage_loss"
    tested = {
        **ref,
        "state": "failed",
        "exit_code": 1,
        "passed": ["a"],
        "failed": ["b"],
        "call_failures": ["b"],
    }
    assert local({**run, "submission_tests": tested})["reason"] == "local_failed"
    broken = {**tested, "call_failures": []}
    assert local({**run, "submission_tests": broken})["reason"] == "infrastructure"
    for field, value in [("model", "other"), ("elapsed_ns", 11), ("time_limit_seconds", 1200)]:
        with pytest.raises(Reject):
            local({**run, field: value})
