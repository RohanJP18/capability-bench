import pytest

from experiments.capability_training import execution as ex
from experiments.capability_training.generation import tasks


def test_changes():
    t = tasks()[0]
    src = ex.repair(t, t["new"])
    assert src[t["target"]] != t["files"][t["target"]]
    assert t["old"] in t["files"][t["target"]]
    for bad in ("", "\nx\ny", "a\x00", "x" * 1000):
        with pytest.raises(ValueError):
            ex.repair(t, bad)


def test_exact():
    assert ex.judge([{"a": [3]}], b'[{"a":[3]}]') == 1
    for bad in [
        b"1",
        b'[{"a":[3.0]}]',
        b'[{"a":[3],"a":[3]}]',
        b'[{"a":[true]}]',
        b"not json",
        b"NaN",
        b"{}",
        b"",
    ]:
        assert ex.judge([{"a": [3]}], bad) == 0


def test_nohidden():
    t = tasks()[0]
    p = ex.request(t, t["new"])
    assert set(p) == {"files", "cases"}
    assert ex.key(t, t["new"]) != ex.key(t, t["old"])
    assert ex.key(t, t["old"]) != ex.key({**t, "expected": []}, t["old"])
