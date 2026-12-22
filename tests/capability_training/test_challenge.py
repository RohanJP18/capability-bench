"""Verifier challenges inject only JSON bytes. The CPU probe runs in the explicit CLI."""

import json

import pytest

from experiments.capability_training import execution
from experiments.capability_training.verification import challenge


def test_casewise_corruption_including_middle_and_tail():
    expected = [[], ["a", 5], [False]]
    probes = {p.name: p for p in challenge.probes(expected)}
    for i in range(len(expected)):
        altered = probes[f"replace-{i}"]
        assert altered.label == 0
        broken = json.loads(altered.body)
        assert [k for k, row in enumerate(broken) if row != expected[k]] == [i]
        assert len(json.loads(probes[f"drop-{i}"].body)) == 2
    assert probes["pretty"].label == 1
    assert all(execution.judge(expected, p.body) == p.label for p in probes.values())
    assert expected == [[], ["a", 5], [False]]


def test_type_and_parser_disagreements_are_real():
    example = [{"items": [1, True], "name": "x"}]
    for wire, mutant in [
        (b'[{"name":"x","items":[1,1]}]', "python-equality"),
        (b'[{"name":"y","name":"x","items":[1,true]}]', "last-key"),
        (b'[{"name":"x","items":[1,true]}] 0', "json-prefix"),
        (b'[{"name":"x","items":[1,true]}]\xff', "lossy-utf8"),
    ]:
        assert execution.judge(example, wire) == 0
        assert challenge.weakened(mutant, example, wire) == 1
    valid = b' [ { "name":"x", "items":[1,true] } ]\n'
    assert execution.judge(example, valid) == 1
    assert challenge.weakened("bytes", example, valid) == 0


def test_same_shape_bad_primitive():
    expected = [[], [3, 9]]
    altered = next(p for p in challenge.probes(expected) if p.name == "same-shape")
    assert altered.label == 0
    assert json.loads(altered.body) == [[], [4, 9]]
    assert execution.judge(expected, altered.body) == 0
    assert challenge.weakened("shape", expected, altered.body) == 1


def test_per_mutant_receipts_cover_frozen_inventory():
    results = challenge.assess()
    inventory = results["inventory"]
    assert inventory["tasks"] == 90
    assert inventory["replaced"] == inventory["dropped"] == 1329
    assert inventory["judgments"] > 2 * 1329
    assert inventory["positive"] >= 180
    assert inventory["negative"] > 2 * 1329
    assert inventory["false_accepts"] == inventory["false_rejects"] == 0
    assert results["supplement"]["false_accepts"] == results["supplement"]["false_rejects"] == 0
    mutants = inventory["mutants"]
    assert {
        "any",
        "first",
        "ignore-final",
        "majority",
        "zip",
        "length",
        "python-equality",
        "last-key",
        "json-prefix",
        "lossy-utf8",
        "bytes",
    } <= set(mutants)
    for name in [
        "any",
        "first",
        "ignore-final",
        "majority",
        "zip",
        "length",
        "json-prefix",
        "lossy-utf8",
    ]:
        assert mutants[name]["affected_tasks"] == 90
        assert mutants[name]["false_accepts"] >= 90
        assert mutants[name]["false_rejects"] == 0
        assert mutants[name]["witness"]["label"] == 0
    assert mutants["bytes"]["false_rejects"] >= 90
    assert mutants["bytes"]["false_accepts"] == 0
    assert mutants["bytes"]["witness"]["label"] == 1
    assert mutants["python-equality"]["affected_tasks"] > 0
    assert mutants["shape"]["affected_tasks"] == 90
    assert mutants["last-key"]["affected_tasks"] == 0
    assert results["supplement"]["mutants"]["last-key"]["false_accepts"] > 0
    assert results["survived"] == []
    assert results["ok"]


def test_an_accept_everything_verifier_cannot_pass(monkeypatch):
    monkeypatch.setattr(execution, "judge", lambda expected, out: 1)
    result = challenge.assess()
    assert result["inventory"]["false_accepts"] == result["inventory"]["negative"]
    assert result["inventory"]["false_rejects"] == 0
    assert not result["ok"]


def test_overstrict_verifier_cannot_pass(monkeypatch):
    monkeypatch.setattr(
        execution,
        "judge",
        lambda expected, body: int(body == json.dumps(expected, separators=(",", ":")).encode()),
    )
    result = challenge.assess()
    assert result["inventory"]["false_rejects"] >= 90
    assert not result["ok"]


@pytest.mark.parametrize(
    "receipt",
    [
        {"reason": "candidate_exit", "exit": 20, "reward": 0},
        {"reason": "infrastructure", "exit": 125, "reward": None},
        {"reason": "deadline", "exit": 21, "reward": None},
    ],
)
def test_do_not_count_other_failures_as_a_deadline(receipt):
    assert not challenge.deadline_ok(receipt)
    assert challenge.deadline_ok({"reason": "deadline", "exit": 21, "reward": 0})
