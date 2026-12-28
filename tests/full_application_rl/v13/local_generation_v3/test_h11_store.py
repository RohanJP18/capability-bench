import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from experiments.full_application_rl.v13.local_generation_v3 import h11_store as store


def test_spend_and_evidence_survive_restart(tmp_path):
    with store.open_db(tmp_path) as db:
        store.put(db, "one", "config", dict(tree={"x": b"bytes"}))
        store.reserve(db, "one", "one", 2_000_000, 3_000_000)
        with pytest.raises(Hold):
            store.reserve(db, "one", "two", 2_000_000, 3_000_000)
    with store.open_db(tmp_path) as db:
        assert store.get(db, "one", "config")["tree"] == {"x": b"bytes"}
        assert store.used(db) == 2_000_000
        with pytest.raises(Reject):
            store.reserve(db, "one", "one", 1, 3_000_000)
        with pytest.raises(Reject):
            store.settle(db, "one", "one", dict(cost_micros=2_000_001))
        store.settle(db, "one", "one", dict(cost_micros=11))
        assert store.used(db) == 11
        with pytest.raises(Reject):
            store.settle(db, "one", "one", dict(cost_micros=0))
        store.reserve(db, "two", "one", 24_999_989, 25_000_000)
        with pytest.raises(Hold):
            store.reserve(db, "three", "one", 1, 25_000_000)


def test_refuse_overwrite_and_corruption(tmp_path):
    with store.open_db(tmp_path) as db:
        store.put(db, "one", "config", {"k": "v"})
        with pytest.raises(Reject):
            store.put(db, "one", "config", {})
        db.execute("update records set body=?", (b"{}",))
        with pytest.raises(Reject):
            store.get(db, "one", "config")
