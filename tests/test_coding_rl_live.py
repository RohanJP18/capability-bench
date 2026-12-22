import json
import sqlite3

import pytest

from experiments.coding_rl import live


def test_receipt(tmp_path):
    db = sqlite3.connect(tmp_path / "run.db")
    live.setup(db, "v1")
    live.reserve(db, "a", "trial", 50)
    with pytest.raises(RuntimeError):
        live.reserve(db, "b", "trial", 50)
    with pytest.raises(RuntimeError):
        live.setup(db, "new")
    with pytest.raises(RuntimeError):
        live.reserve(db, "a", "trial", 50)
    live.finish(db, "a", {"spend": 20, "reward": 1, "task": "r"}, 20)
    assert live.exposure(db) == 20
    with pytest.raises(RuntimeError):
        live.reserve(db, "a", "trial", 50)
    with pytest.raises(RuntimeError):
        live.reserve(db, "c", "trial", live.LIMIT)


def test_exclusion():
    data = {
        "usage": {"prompt_tokens": 1000, "completion_tokens": 5},
        "model": "gpt-4.1-mini-2025-04-14",
        "choices": [{"message": {"content": json.dumps({"apply": [1]})}, "finish_reason": "stop"}],
    }
    assert live.decode(data)["spend"] == 408000
    with pytest.raises(RuntimeError):
        live.decode({**data, "model": "wrong"})
    with pytest.raises(RuntimeError):
        live.decode({**data, "usage": {}})


def test_freeze_does_not_send(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "post", lambda *a: pytest.fail("inference during freeze"))
    live.freeze(tmp_path, "pilot")
    r = json.loads((tmp_path / "pilot.json").read_text())
    assert len(r["tasks"]) == 12
    assert len({t["lineage"] for t in r["tasks"]}) == 12
    assert "API_KEY" not in str(r)
    assert "mask" not in str(r["tasks"][0]["prompt"])
