import pytest

from experiments.full_application_rl.v12 import quality as q


def test_grade_incomplete_and_wrong():
    gold = {"a": "1", "b": "2"}
    base = {"tests": ["x"], "passed": ["x"]}
    good = {"tests": ["x"], "passed": ["x"], "failed": [], "code": 0}
    assert q.compare(gold, gold, good, base)["reward"] == 1
    assert q.compare(gold, {"a": "0", "b": "2"}, good, base)["reward"] == 0
    with pytest.raises(ValueError):
        q.compare(gold, {}, good, base)
    with pytest.raises(ValueError):
        q.compare(gold, gold, {**good, "tests": []}, base)
    assert not q.compare(gold, gold, {**good, "passed": [], "failed": ["x"], "code": 1}, base)[
        "reward"
    ]


def test_refuse_digest_drift():
    with pytest.raises(ValueError):
        q.reviewed([[["changed"]]])
