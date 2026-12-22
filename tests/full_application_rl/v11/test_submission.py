import copy
from types import SimpleNamespace

import pytest

from experiments.full_application_rl import core, runtime
from experiments.full_application_rl.v11 import submission as s


def sample():
    return {
        "id": "x",
        "files": {"worker.py": "def f():\n    return 4\n"},
        "edits": [("worker.py", "    return 4", "    return 5", "    return 2+2")],
        "cases": [1, 2],
        "expected": [4, 4],
    }


def public(task):
    return core.Public("Return four.", {"worker.py": "def f():\n    return 5\n"}, [1], [4])


def test_no_private_fields():
    t = sample()
    a = s.prompt(t, public(t), "open")
    t["id"] = "hidden"
    t["expected"].append("SECRET")
    assert a == s.prompt(t, public(t), "open")
    assert "Fault location" not in a and "return 4" not in a
    assert "Fault location" in s.prompt(t, public(t), "located")
    assert "return 4" in s.prompt(
        t, public(t), "choice", ["    return 4", "    return 3", "    return 5", "    return 7"]
    )


def test_submit_is_atomic():
    t = sample()
    v = public(t)
    for bad in (
        "edit worker.py 2 return 4",
        "submit ../worker.py 2 pass",
        "submit worker.py 2 return 4\nsubmit",
        "submit worker.py 0 return 4",
        "submit worker.py 2 return 5",
    ):
        assert s.apply(v, "open", bad) == (v.files, "invalid")
    good = s.apply(v, "open", "submit worker.py 2 return 4")
    assert good == (t["files"], "submitted") and "return 5" in v.files["worker.py"]
    m = s.apply(
        v,
        "choice",
        "B",
        ("worker.py", 2, ["    return 4", "    return 5", "    pass", "    break"]),
    )
    assert m == (v.files, "submitted")


def test_eval_identity(monkeypatch):
    t = sample()
    k = s.key(t, 81173, t["files"])
    assert k != s.key(t, 81174, t["files"])
    assert k != s.key(t, 81173, public(t).files)
    other = copy.deepcopy(t)
    other["cases"].reverse()
    assert k != s.key(other, 81173, t["files"])
    monkeypatch.setattr(s.sandbox, "IMAGE", "other")
    assert k != s.key(t, 81173, t["files"])


def test_status(monkeypatch):
    t = sample()

    def run(answer, exit):
        monkeypatch.setattr(
            runtime, "launch", lambda *args: SimpleNamespace(returncode=exit, stdout=answer)
        )
        return s.grade(t, 81173, t["files"], "invalid")

    x = run(b"4\n4\n", 0)
    assert x["official"] == 0 and x["semantic"] == 1
    assert run(b"4\n4\n", 125)["official"] is None
    for payload in (
        b"4\n4.0\n",
        b"4\n4\n5\n",
        b"4\ntrue",
        b"\xff",
        b"NaN\n4",
        b"4\n",
        b'4\n{"a":1,"a":1}\n',
    ):
        assert run(payload, 0)["semantic"] == 0
    assert run(b"4\n4", 20)["semantic"] == 0


def test_invalid_status():
    with pytest.raises(ValueError):
        s.grade(sample(), 1, {}, "garbage")
