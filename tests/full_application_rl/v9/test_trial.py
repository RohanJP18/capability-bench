import pytest

from experiments.full_application_rl.core import Public
from experiments.full_application_rl.v9 import trial as u


def ep(turns=24):
    return u.Episode(Public("x", {"a.py": "b\n"}, [1], [2]), 3, None, turns)


def test_24():
    e = ep()
    for _ in range(12):
        e.step("ls", 3)
    assert not e.done and e.observation().endswith("remaining: 12")
    for _ in range(12):
        e.step("z", 3)
    assert e.reason == "turn_limit"
    with pytest.raises(RuntimeError):
        e.step("submit", 1)


def test_12_and_tokens():
    e = ep(12)
    for _ in range(12):
        e.step("", 170)
    assert e.reason == "token_limit"
    e = ep(24)
    for _ in range(12):
        e.step("ls", 169)
    assert e.left == 12
    with pytest.raises(ValueError):
        e.step("ls", 13)
    e.step("submit", 12)
    assert e.reason == "submitted"


def test_truncated():
    e = ep()
    for _ in range(12):
        e.step("x", 165)
    assert e.left == 60
    e.step("", 60)
    assert e.reason == "token_limit"


def test_pack():
    a, b, c = ep(), ep(), ep()
    for _ in range(12):
        a.step("", 165)
    c.step("submit", 1)
    assert u.packs([a, b, c]) == [(60, [0]), (170, [1])]


def test_time():
    e = ep()
    u.timeout([e])
    assert e.reason == "agent_deadline"
    assert u.judge(None, e) == dict(reward=0, reason="agent_deadline")
    with pytest.raises(RuntimeError):
        u.judge(None, ep())


def test_judge_file(monkeypatch):
    t = dict(cases=[1], expected=[2])
    e = ep()
    e.step("submit", 1)
    monkeypatch.setattr(u.runtime, "grade", lambda *a: dict(reward=1, reason="pass", cases=[1]))
    assert u.judge(t, e)["reward"] == 1
