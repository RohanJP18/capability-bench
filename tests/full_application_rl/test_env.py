import pytest

from experiments.full_application_rl import demos, env
from experiments.full_application_rl.core import digest
from experiments.full_application_rl.generation import factory as f


def make(monkeypatch, grade, execute=None):
    t = f.get("scheduling", 1)
    monkeypatch.setattr(env, "roster", lambda: {t["id"]: digest(t)})
    monkeypatch.setattr(env.runtime, "grade", grade)
    if execute:
        monkeypatch.setattr(env.sandbox, "execute", execute)
    return env.ApplicationEnv(), t


def test_positive(monkeypatch):
    def grade(files, req, y):
        assert files == t["files"] and req == t["cases"] and y == t["expected"]
        return dict(reward=1, reason="pass", cases=[1] * len(y))

    def tool(files, cmd, req):
        assert cmd == "test" and req == t["cases"][:1]
        return dict(status="executed", output="[]")

    e, t = make(monkeypatch, grade, tool)
    with pytest.raises(ValueError):
        e.reset("cache", 1)
    obs, info = e.reset("scheduling", 1)
    assert t["ticket"] in obs and "cases" not in info and "private" not in info
    for action in demos.plan(t):
        text, r, done, cut, meta = e.step(action)
        assert "cases" not in meta
        if action == "submit":
            assert r == 1 and done and not cut
        else:
            assert r == 0 and not done and not cut
    with pytest.raises(RuntimeError):
        e.step("submit")
    assert e.reset("scheduling", 1)[0] == obs
    assert "No changes" in e.step("diff")[0]


def test_exhaust(monkeypatch):
    e, t = make(monkeypatch, None)
    e.reset("scheduling", 1)
    with pytest.raises(ValueError):
        e.step("submit", generated=171)
    for _ in range(12):
        _, reward, term, cut, meta = e.step("oops")
    assert cut and not term and reward == 0 and meta["reason"] == "turn_limit"


def test_null(monkeypatch):
    e, t = make(monkeypatch, lambda *a: dict(reason="infrastructure", reward=None))
    e.reset("scheduling", 1)
    _, r, term, trunc, info = e.step("submit")
    assert r is None and trunc and not term
    e.close()
    with pytest.raises(RuntimeError):
        e.step("diff")


def test_drift(monkeypatch):
    e, t = make(monkeypatch, None)
    monkeypatch.setattr(env, "roster", lambda: {t["id"]: "x"})
    with pytest.raises(ValueError):
        env.ApplicationEnv().reset("scheduling", 1)
