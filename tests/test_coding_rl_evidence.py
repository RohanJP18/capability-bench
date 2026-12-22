import pytest

from experiments.coding_rl import evidence


def test_distribution():
    rows = [
        dict(task="a", reward=0, response='{"apply":[1,3]}', cell="rack2"),
        dict(task="a", reward=1, response='{"apply":[2,3]}', cell="rack2"),
        dict(task="b", reward=None, cell="rack2"),
        dict(task="b", reward=1, response='{"apply":[1]}', cell="rack2"),
    ]
    r = evidence.describe(rows, 2)
    assert r["observed_passes"] == 2 and r["primary_passes"] == 1
    assert r["primary_trials"] == 2 and r["complete"] == 1
    assert r["excluded"] == 1 and r["mixed"] == 1
    assert r["edit_sizes"] == [0, 1, 2, 0, 0]
    with pytest.raises(ValueError):
        evidence.describe(rows + rows, 2)


def test_wilson_boundaries():
    assert 0 < evidence.wilson(0, 6)[1] < 1
    assert 0 < evidence.wilson(6, 6)[0] < 1
    assert evidence.wilson(0, 0) is None


def test_reject_bad_receipts():
    from experiments.coding_rl import live

    seen = set()
    r = {"model": live.RESOLVED, "cell": "rack2", "request_id": "one", "reward": 0, "spend": 10}
    evidence.receipt_guard(r, "rack2", 10, seen)
    for row in (
        r,
        {**r, "model": "altered"},
        {**r, "cell": "billing2"},
        {"reward": None, "cell": "rack2", "spend": 0},
    ):
        with pytest.raises(RuntimeError):
            evidence.receipt_guard(row, "rack2", 10, seen if row == r else set())
    evidence.receipt_guard(
        {"reward": None, "cell": "rack2", "spend": 0, "unresolved_nano": live.HOLD},
        "rack2",
        live.HOLD,
        seen,
    )


def test_missing_weights():
    with pytest.raises(ValueError):
        evidence.policy({"final": {}}, {"weights": evidence.digest({})}, "selected")
