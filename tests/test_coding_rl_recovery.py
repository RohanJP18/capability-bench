import json
import sqlite3

import pytest

from experiments.coding_rl import live
from experiments.coding_rl.reconcile import exclude_interrupted


def test_exclusion_retains_cost():
    db = sqlite3.connect(":memory:")
    live.setup(db, "proto")
    plan = {
        "phase": "confirmation",
        "order": [[0, 0], [0, 1]],
        "tasks": [{"task": "task", "job": {"family": "rack", "level": 1}}],
    }
    key = live.digest([live.digest(plan), 0, 0])
    live.reserve(db, key, "confirmation", live.HOLD)
    with pytest.raises(RuntimeError):
        exclude_interrupted(db, plan, "wrong")
    exclude_interrupted(db, plan, key)
    assert live.exposure(db) == live.HOLD
    row = json.loads(db.execute("select row from calls").fetchone()[0])
    assert row["reward"] is None and row["reason"] == "interrupted_unknown"
    with pytest.raises(RuntimeError):
        live.reserve(db, key, "confirmation", live.HOLD)
    live.reserve(db, "next", "confirmation", live.HOLD)
    assert live.exposure(db) == live.HOLD * 2
