import pytest

from experiments.full_application_rl import runtime


def test_status():
    assert runtime.classify(21) == "deadline"
    assert runtime.classify(22) == "infrastructure"
    assert runtime.classify(20) == "candidate_exit"
    assert runtime.classify(-9) == "infrastructure"


def test_untrusted(monkeypatch):
    monkeypatch.setattr(runtime, "launch", lambda *_: (_ for _ in ()).throw(OSError()))
    assert runtime.grade({"worker.py": "x"}, [1], [1])["reward"] is None
    with pytest.raises(ValueError):
        runtime.grade({}, [1], [1])


def test_mismatch():
    with pytest.raises(ValueError):
        runtime.grade({"worker.py": ""}, [], [])
