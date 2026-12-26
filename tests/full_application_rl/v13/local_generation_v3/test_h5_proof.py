"""Synthetic observations for the diagnostic H V5 gate, using the real R22 classifier."""

import json
from copy import deepcopy
from itertools import combinations

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import assembly, key
from experiments.full_application_rl.v13.local_generation_v3.h5_proof import assess, select
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    MAX_E2E_CANDIDATES_PER_SOURCE,
)


def _classifier(task, units, dependency):
    # Each stage produces a value that the next stage can check on the same inputs.
    field = key("field", "enabled")
    targets = [key("output", i) for i in range(units)]
    enabled = {"op": "eq", "field": field, "value": True}
    fixtures = [
        {
            "fixture_id": key("input", n),
            "values": {
                **dict.fromkeys([field, *targets], True),
                key("field", "batch_size"): n,
            },
        }
        for n in (3, 17)
    ]
    ids = sorted(f["fixture_id"] for f in fixtures)
    group = key("input-class", [task, enabled, ids])
    criteria, changes = {}, {}
    for i, target in enumerate(targets):
        linked = dependency and i > 0
        pre = {"op": "eq", "field": targets[i - 1], "value": True} if linked else enabled
        post = {"op": "eq", "field": target, "value": True}
        cid = key("acceptance-criterion", [task, target, pre, post, [group], ids])
        criteria[cid] = {
            "observable_target": target,
            "precondition": pre,
            "expected_postcondition": post,
            "input_class_ids": [group],
            "fixture_ids": ids,
        }
        node = {
            "criterion_ids": [cid],
            "function_ids": [f"pipeline.stage{i}"],
            "file_paths": ["pipeline.py"],
            "produces": [target],
            "consumes": [targets[i - 1]] if linked else [],
            "depends_on": [next(reversed(changes))] if linked else [],
        }
        changes[key("change-node", [task, *node.values()])] = node
    return {
        "fixtures": fixtures,
        "input_classes": [{"input_class_id": group, "predicate": enabled, "fixture_ids": ids}],
        "criteria": criteria,
        "change_map": changes,
    }


def _row(n=0, *, units=2, dependency=True, perf=False, family=None, mechanism=1, split="dev"):
    task = key("task", n)
    classifier = _classifier(task, units, dependency)
    public, fresh = [f["fixture_id"] for f in classifier["fixtures"]]
    tests_root = key("tests", task)
    prior = ["legacy::test_preserved"]
    witnesses = {f"upstream::stage{i}": [c, public] for i, c in enumerate(classifier["criteria"])}
    challenges = {f"blind::stage{i}": [c, fresh] for i, c in enumerate(classifier["criteria"])}
    endpoint = next(reversed(challenges))
    inventory = sorted([*prior, *witnesses, *challenges])

    def outcome(variant, failures=()):
        failed = sorted(failures)
        return {
            "task_id": task,
            "tree_root": key("tree", [task, variant]),
            "run_id": key("run", [task, variant]),
            "tests_root": tests_root,
            "state": "failed" if failed else "passed",
            "exit_code": int(bool(failed)),
            "elapsed_ns": 500,
            "collected": inventory.copy(),
            "passed": sorted(set(inventory) - set(failed)),
            "failed": failed,
            "call_failures": failed.copy(),
        }

    masks = []
    for mask in range(1 << units):
        failures = [node for bit, node in enumerate(witnesses) if not mask & (1 << bit)]
        if failures:
            failures.append(endpoint)
        masks.append(dict(outcome(mask, failures), mask=mask))
    proof = {
        "classifier": classifier,
        "mechanism": {k: key(k, mechanism) for k in ("rule", "operation", "failure")},
        "authors": {
            **{k: key("author", k) for k in ("reference", "alternative", "oracle")},
            "blind": True,
        },
        "starter_root": masks[0]["tree_root"],
        "reference_root": masks[-1]["tree_root"],
        "tests_root": tests_root,
        "prior": prior,
        "witnesses": witnesses,
        "challenges": challenges,
        "isolates": list(witnesses),
        "coupled": endpoint if units > 1 and dependency else None,
        "masks": masks,
        "alternative": outcome("alternative"),
        "shortcuts": [dict(outcome("public-only", [endpoint]), witness=endpoint)],
        "performance": None,
    }
    if perf:
        proof["performance"] = {
            "witness": endpoint,
            "limit_ns": 100,
            "reference_ns": [55, 53, 52],
            "alternative_ns": [65, 68, 67],
            "slow_ns": [210, 212, 209],
            "slow": outcome("slow"),
        }
    return {
        "task_id": task,
        "family_id": key("family", n if family is None else family),
        "split": split,
        "proof": proof,
    }


def _assess(row):
    return assess(row["task_id"], row["proof"])


def test_genuine_r22_dependency_not_size_sets_the_diagnostic_tier():
    row = _row()
    frozen = deepcopy(row)
    result = _assess(row)
    assert row == frozen
    assert result["eligible"] and result["diagnostic_only"]
    assert result["classification"] == assembly.classify_complexity(
        row["task_id"], **row["proof"]["classifier"]
    )
    assert (result["tier"], result["advanced_rule"], result["seconds"]) == ("advanced", "a", 1200)
    assert result == _assess(json.loads(json.dumps(row, sort_keys=True)))
    core = _assess(_row(dependency=False, perf=True))
    assert (core["tier"], core["advanced_rule"], core["seconds"]) == ("core", None, 600)
    assert _assess(_row(units=1))["tier"] == "core"
    assert _assess(_row(units=3))["eligible"]


def test_renamed_public_fixture_cannot_be_a_fresh_challenge():
    row = _row()
    published, challenge = row["proof"]["classifier"]["fixtures"]
    challenge["values"] = dict(published["values"])
    assert not _assess(row)["eligible"]


def test_shortcut_needs_a_witness_not_just_a_failure_somewhere():
    row = _row()
    p = row["proof"]
    del p["shortcuts"][0]["witness"]
    assert not _assess(row)["eligible"]


@pytest.mark.parametrize("invalid", [None, {}, True, {"tier": "advanced"}, {"classifier": []}])
def test_missing_or_claimed_evidence_is_never_a_core_fallback(invalid):
    result = assess(key("task", 1), invalid)
    assert result["state"] == "held" and result["reason"] and not result["eligible"]
    assert result["tier"] is result["seconds"] is None


def test_cross_task_replay_forged_r22_and_spoofed_labels_hold():
    row = _row()
    proof = row["proof"]
    assert not assess(key("task", 7), proof)["eligible"]
    assert not assess(row["task_id"], dict(proof, tier="advanced"))["eligible"]
    proof["classifier"]["input_classes"][0]["input_class_id"] = key("forged", 0)
    assert not _assess(row)["eligible"]


@pytest.mark.parametrize(
    "damage",
    [
        "changed_tests",
        "cross_task",
        "tree_reuse",
        "run_reuse",
        "skipped",
        "duplicate",
        "collection",
        "setup",
        "boolean_exit",
        "wrong_failure",
        "lost_prior",
        "false_success",
        "missing_mask",
        "boolean_mask",
        "swapped_masks",
        "missing_isolate",
        "missing_endpoint",
        "uncoupled_dependency",
        "surviving_partial",
        "extra_control_field",
        "unbound_fixture",
        "lost_criterion",
        "seen_challenge",
        "no_shortcut",
        "shortcut_pass",
        "shortcut_wrong_node",
        "not_blind",
        "same_author",
        "alternative_failure",
        "no_preservation",
        "missing_alternative",
    ],
)
def test_corrupted_controls_are_held(damage):
    row = _row(units=3)
    p = row["proof"]
    starter, partial, full = p["masks"][0], p["masks"][1], p["masks"][-1]
    alt, shortcut = p["alternative"], p["shortcuts"][0]

    def un_fail(record, node):
        record["failed"].remove(node)
        record["call_failures"].remove(node)
        record["passed"].append(node)
        record["passed"].sort()

    if damage == "changed_tests":
        alt["tests_root"] = key("other", 0)
    elif damage == "cross_task":
        partial["task_id"] = key("task", 8)
    elif damage == "tree_reuse":
        alt["tree_root"] = full["tree_root"]
    elif damage == "run_reuse":
        shortcut["run_id"] = starter["run_id"]
    elif damage == "skipped":
        alt["passed"].pop()
    elif damage == "duplicate":
        full["passed"].append(full["passed"][0])
    elif damage == "collection":
        starter["collected"].pop()
    elif damage == "setup":
        starter["call_failures"].clear()
    elif damage == "boolean_exit":
        partial["exit_code"] = True
    elif damage == "wrong_failure":
        un_fail(partial, p["isolates"][1])
    elif damage == "lost_prior":
        node = p["prior"][0]
        partial["passed"].remove(node)
        partial["failed"].append(node)
        partial["call_failures"].append(node)
    elif damage == "false_success":
        full["state"] = "failed"
    elif damage == "missing_mask":
        del p["masks"][3]
    elif damage == "boolean_mask":
        partial["mask"] = True
    elif damage == "swapped_masks":
        p["masks"][1:3] = p["masks"][2:0:-1]
    elif damage == "missing_isolate":
        p["isolates"][1] = p["isolates"][0]
    elif damage == "missing_endpoint":
        un_fail(partial, p["coupled"])
    elif damage == "uncoupled_dependency":
        p["coupled"] = None
    elif damage == "surviving_partial":
        partial.update(
            {k: full[k] for k in ("state", "exit_code", "passed", "failed", "call_failures")}
        )
    elif damage == "extra_control_field":
        alt["tampered"] = True
    elif damage == "unbound_fixture":
        p["witnesses"][p["isolates"][0]][1] = key("fake", 1)
    elif damage == "lost_criterion":
        p["challenges"].pop(next(iter(p["challenges"])))
    elif damage == "seen_challenge":
        p["challenges"][p["coupled"]][1] = p["witnesses"][p["isolates"][0]][1]
    elif damage == "no_shortcut":
        p["shortcuts"] = []
    elif damage == "shortcut_pass":
        shortcut.update(
            {k: full[k] for k in ("state", "exit_code", "passed", "failed", "call_failures")}
        )
    elif damage == "shortcut_wrong_node":
        shortcut["witness"] = next(iter(p["challenges"]))
    elif damage == "not_blind":
        p["authors"]["blind"] = 1
    elif damage == "same_author":
        p["authors"]["alternative"] = p["authors"]["reference"]
    elif damage == "alternative_failure":
        alt.update(
            {k: starter[k] for k in ("state", "exit_code", "passed", "failed", "call_failures")}
        )
    elif damage == "no_preservation":
        p["prior"] = []
    elif damage == "missing_alternative":
        del p["alternative"]
    result = _assess(row)
    assert not result["eligible"] and result["reason"] and result["tier"] is None


@pytest.mark.parametrize(
    "field, value",
    [
        ("slow_ns", [101, 100, 102]),
        ("reference_ns", [70, 104, 71]),
        ("alternative_ns", [1]),
        ("limit_ns", True),
        ("slow", {}),
        ("witness", "bogus"),
    ],
)
def test_inconclusive_performance_does_not_admit(field, value):
    row = _row(perf=True)
    row["proof"]["performance"][field] = value
    assert not _assess(row)["eligible"]


def _pilot():
    return [
        *[_row(i, units=1) for i in range(6)],
        *[_row(i, mechanism=i, perf=i == 6) for i in range(6, 10)],
    ]


def test_selection_reserves_a_scarce_family_and_preserves_input_order():
    rows = [_row(13, units=1, family=6), *_pilot(), _row(14, units=1)]
    original = deepcopy(rows)
    result = select(rows)
    assert rows == original and select(json.loads(json.dumps(rows, sort_keys=True))) == result
    assert result["state"] == "ready" and result["diagnostic_only"]
    assert result["refill_count"] == 0 and not any(result["shortages"].values())
    assert [s["task_id"] for s in result["seats"]] == [r["task_id"] for r in rows[1:11]]
    assert len(result["decisions"]) == len(rows)
    assert select(rows[::-1])["manifest_root"] != result["manifest_root"]


def test_pilot_will_not_cross_splits_or_reuse_a_family_even_when_short():
    rows = _pilot()
    rows[-1]["split"] = "sealed"
    rows += [_row(11, family=8, mechanism=11), _row(12, family=9, mechanism=12)]
    result = select(rows)
    assert result["state"] == "held" and result["shortages"]["advanced"] == 1
    assert len({s["family_id"] for s in result["seats"]}) == len(result["seats"]) == 9
    assert all(s["split"] == "dev" for s in result["seats"])
    assert result["refill_count"] == 0


def test_coverage_shortages_survive_ten_seats_and_no_evidence_is_counted():
    rows = _pilot()[:6] + [_row(i) for i in range(6, 10)]
    result = select(rows)
    assert result["state"] == "held"
    assert result["shortages"] == {
        "core": 0,
        "advanced": 0,
        "advanced_mechanisms": 2,
        "performance": 1,
        "semantic": 0,
    }
    assert (
        select(_pilot()[:6] + [_row(i, perf=True) for i in range(6, 10)])["shortages"]["semantic"]
        == 1
    )
    assert select([])["shortages"]["core"] == 6
    rows[0]["proof"] = None
    assert select(rows)["shortages"]["core"] == 1


def test_distinct_mechanisms_override_an_earlier_duplicate_during_initial_selection():
    rows = _pilot()[:6] + [_row(i, perf=i == 6) for i in range(6, 10)]
    rows.extend([_row(10, mechanism=2), _row(11, mechanism=3)])
    result = select(rows)
    assert result["state"] == "ready"
    assert [seat["task_id"] for seat in result["seats"][-4:]] == [
        rows[i]["task_id"] for i in (6, 7, 10, 11)
    ]


def test_per_family_attempt_cap_counts_missing_evidence_without_refill():
    rows = [dict(_row(i, family=0), proof=None) for i in range(MAX_E2E_CANDIDATES_PER_SOURCE)]
    rows.append(_row(100, family=0))
    result = select(rows)
    assert not result["seats"]
    assert result["decisions"][-1]["reason"] == "family_attempt_cap"


def test_conflicting_starters_and_forged_decision_rows_never_count_twice():
    left, right = _row(1), _row(2)
    proof = right["proof"]
    proof["starter_root"] = proof["masks"][0]["tree_root"] = left["proof"]["starter_root"]
    result = select([left, right, dict(_row(3), tier="advanced"), _assess(_row(4))])
    assert not result["seats"]
    assert [d["reason"] for d in result["decisions"]] == [
        "family_conflict",
        "family_conflict",
        "invalid_candidate",
        "invalid_candidate",
    ]


def test_a_physical_control_run_cannot_be_claimed_by_two_different_tasks():
    left, right = _row(1), _row(2, perf=True)
    right["proof"]["performance"]["slow"]["run_id"] = left["proof"]["alternative"]["run_id"]
    result = select([left, right])
    assert not result["seats"]
    assert all(d["reason"] == "reused_control_run" for d in result["decisions"])


def test_frozen_order_and_fresh_runs_are_in_the_manifest_commitment():
    rows = _pilot()
    original = select(rows)
    rows[0]["proof"]["alternative"]["run_id"] = key("run", "repeated")
    replay = select(rows)
    assert original["manifest_root"] != replay["manifest_root"]
    assert original["seats"][0]["proof_root"] != replay["seats"][0]["proof_root"]
    assert "call_failures" not in json.dumps(original)


def test_interleaved_family_selection_matches_exhaustive_feasible_rosters():
    # The early families have multiple mechanisms. Two later families supply
    # scarce mechanisms already represented by earlier tempting choices.
    options = [(4, 1), (5, 2), (4, 2), (5, 3), (4, 3), (5, 4), (4, 4), (6, 1), (7, 1), (8, 2)]
    rows = [_row(i, family=f, mechanism=m, perf=f == 7) for i, (f, m) in enumerate(options)]
    rows.extend(_row(i, units=1) for i in range(10, 16))
    expected = next(
        indices
        for indices in combinations(range(len(options)), 4)
        if len({options[i][0] for i in indices}) == 4
        and len({options[i][1] for i in indices}) >= 3
        and any(options[i][0] == 7 for i in indices)
    )
    result = select(rows)
    assert result["state"] == "ready"
    assert tuple(s["candidate_index"] - 1 for s in result["seats"][:4]) == expected
