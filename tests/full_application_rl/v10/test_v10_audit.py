import pytest

from experiments.full_application_rl import store
from experiments.full_application_rl.v10 import audit


def test_inventory_rejects_unaccounted_records(tmp_path):
    with store.Ledger(tmp_path) as db:
        db.start("inputs", {})
        db.finish("inputs", {"count": 3})
        with pytest.raises(ValueError):
            audit.inventory(db, 0, 0)


def test_incomplete_and_tampered_seals(tmp_path):
    with store.Ledger(tmp_path) as db:
        db.start("batch", {})
        with pytest.raises(ValueError):
            audit.seals(db)
        db.finish("batch", {"n": 1})
        assert len(audit.seals(db)) == 1
        db.db.execute("update runs set result='{}'")
        with pytest.raises(ValueError):
            audit.seals(db)


def test_bounds_preserve_truth():
    assert audit.elapsed(100000, 99999) == 86399
    for end in (100001, 0):
        with pytest.raises(ValueError):
            audit.elapsed(100000, end)


def test_profile_excludes_eos():
    data = {"clean": [dict(prefix=[1, 2], label=[1, 2])], "recovery": [dict(prefix=[2], label=[9])]}
    audit.profile_proof(data, dict(width=3, peak=10, reserved=20, total=21, seconds=0.1, loss=1))
    with pytest.raises(ValueError):
        audit.profile_proof(
            data, dict(width=4, peak=10, reserved=20, total=21, seconds=0.1, loss=1)
        )
