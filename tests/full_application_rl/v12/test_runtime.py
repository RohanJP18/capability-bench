import pytest

from experiments.full_application_rl.v12.runtime import record, valid_actions
from experiments.full_application_rl.v12.sandbox import Episode, InfrastructureError


def test_offline_trace_rejects_unobservable_or_leaky_actions():
    for actions in ([], [""], ["x" * 16001], ["echo Bearer abcdefghijklmnop"], ["read"] * 17):
        with pytest.raises(ValueError):
            valid_actions(actions)
    assert valid_actions(["cat module.py", "pytest"]) == ["cat module.py", "pytest"]


def test_separate_infrastructure_outcomes():
    row = {"id": "a", "split": "train", "functions": ["a"]}

    def broken(*args):
        raise InfrastructureError("worker unavailable")

    r = record(row, ["cat a.py"], "scripted", session=broken)
    assert r["status"] == "infrastructure" and r["reward"] is None
    with pytest.raises(ValueError):
        record({**row, "split": "test"}, ["x"], "scripted", session=broken)


def test_episode_budget():
    ep = Episode({"a.py": "x=1"}, ["a.py"], steps=0)
    with pytest.raises(ValueError):
        ep.act("ls")
