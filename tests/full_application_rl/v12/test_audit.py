from copy import deepcopy

import pytest

from experiments.full_application_rl.v12.audit import audit_control, verify_masks


def test_never_count_mutated_controls():
    row = {
        "id": "x",
        "repo": "a",
        "functions": ["f"],
        "alternate": "alt",
        "negative": "m",
        "visible": {"f": 0},
        "failed": ["f/0", "f/1"],
        "fail_to_pass": ["f/1"],
        "pass_to_pass": ["g/2"],
        "repeats": 2,
    }
    gold = {"f/0": "0", "f/1": "1", "g/2": "2"}
    data = {
        "a/reference": gold,
        "a/alt": gold,
        "a/x": {**gold, "f/0": "bad", "f/1": "bad"},
        "a/m": {**gold, "f/1": "wrong"},
    }
    audit_control(row, data, gold)
    for key in ["a/reference", "a/alt", "a/x", "a/m"]:
        corrupt = deepcopy(data)
        corrupt[key] = gold if key in ("a/x", "a/m") else {}
        with pytest.raises(ValueError):
            audit_control(row, corrupt, gold)


def test_no_training_on_context():
    for role in ("user", "tool", "system"):
        with pytest.raises(ValueError):
            verify_masks({"messages": [{"role": role}], "loss_mask": [1]})
