import pytest

from experiments.full_application_rl import handoff as h


def test_controls():
    for i in (1, 2):
        for mode in ["ref", "alt", "nop"]:
            e = h.script(i, mode, lambda *_: dict(status="executed", output=""))
            assert e.reason == "submitted"
            assert e.log[0]["status"] == "invalid"
            assert bool(h.patch(i, e.submit())) == (mode != "nop")
            assert len(e.log) <= 12
    with pytest.raises(ValueError):
        h.patch(1, {"foo.py": "a"})


def test_drift(tmp_path):
    from experiments.full_application_rl import store

    with store.Ledger(tmp_path) as d:
        d.start("x", {"k": 1})
        with pytest.raises(ValueError):
            d.start("x", {"k": 1})
        d.finish("x", dict(reward=0))
        with pytest.raises(ValueError):
            d.finish("x", dict(reward=0))
        assert d.get("x") == dict(reward=0)
        d.db.execute("update runs set result='{}'")
        with pytest.raises(ValueError):
            d.get("x")
