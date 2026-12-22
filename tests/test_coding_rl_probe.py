import pytest

from experiments import coding_rl_temperature as temp


def test_compare():
    group = (
        [{"reward": 1, "task": "a"}] * 6
        + [{"reward": 0, "task": "b"}] * 5
        + [{"reward": None, "task": "b"}]
    )
    other = (
        [{"reward": 0, "task": "a"}] * 3
        + [{"reward": 1, "task": "a"}] * 3
        + [{"reward": 1, "task": "b"}] * 6
    )
    r = temp.paired(group, other)
    assert r["pairs"] == 1 and r["mixed_delta"] == 1 and r["pass_delta"] == -0.5
    assert r["base_pass"] == 1 and r["test_pass"] == 0.5
    with pytest.raises(ValueError):
        temp.paired(group, other + other)


def test_exposure():
    assert temp.budget(100, 100)
    assert not temp.budget(temp.live.LIMIT, 0)
    assert not temp.budget(0, temp.live.LIMIT)
