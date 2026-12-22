import pytest

from experiments.full_application_rl import pilot as p
from experiments.full_application_rl.core import original, reset


def test_roster():
    ids = p.roster()
    assert len(ids) == 130 and len(set(ids)) == 130
    assert all("pilot" in k for k in ids)


def test_horizon():
    e = reset(original(2), 6)
    for _ in range(12):
        e.step("ls")
    a = p.record(e, "x")
    assert a["reason"] == "turn_limit" and not a["changed"] and a["reward"] == 0
    assert p.replay(e.start, a) == e.files
    a["log"][0]["after"] = "broken"
    with pytest.raises(ValueError):
        p.replay(e.start, a)
    e = reset(original(1), 1)
    e.reason = "infrastructure"
    assert p.record(e, "x")["reward"] is None


def test_replay():
    e = reset(original(1), 7)
    e.step("edit worker.py 1 print('hello')")
    e.step("submit")
    x = p.record(e, "x")
    assert x["changed"] == ["worker.py"] and x["submitted"]
    assert p.replay(e.start, x) == e.files
