import pytest

from experiments.full_application_rl.v12.sandbox import InfrastructureError
from experiments.full_application_rl.v12.verification import assess, score


def test_negative_controls():
    expected = {"f/0": "x", "f/1": "a", "f/2": "z", "g/0": "y"}
    bad = {**expected, "f/0": "fail", "f/1": "fail"}
    assert assess(expected, bad, ["f"])["visible"] == {"f": 0}
    assert assess(expected, expected, ["f"]) is None
    assert assess(expected, {**expected, "f/0": "oops"}, ["f"]) is None
    assert assess(expected, bad, ["f", "g"]) is None
    assert score(expected, expected, True) == 1
    assert score(expected, expected, False) == 0
    assert score(expected, bad, True) == 0
    with pytest.raises(InfrastructureError):
        score(expected, {}, True)
    with pytest.raises(InfrastructureError):
        score({}, {}, True)
