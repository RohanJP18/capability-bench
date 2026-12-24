import pytest

from experiments.full_application_rl.v12 import calibration as c
from experiments.full_application_rl.v12.provision import database


def test_hard_budget_and_no_reissue(tmp_path):
    db = database(tmp_path)
    req = c.request(c.MODELS[0], "one")
    c.reserve(db, "a", req)
    with pytest.raises(ValueError):
        c.reserve(db, "a", req)
    with pytest.raises(ValueError):
        c.request("other", "one")
    with pytest.raises(ValueError):
        c.request(c.MODELS[0], "a" * 10000)
    for i in range(200):
        try:
            c.reserve(db, str(i), req)
        except ValueError:
            break
    assert i < 199
    assert c.spent(db) <= 30000000
    db.close()


def test_pair_balance():
    rows = c.development()
    assert len(rows) == 10
    assert len({tuple(r["functions"]) for r in rows}) == 10
    assert all(r["split"] == "development" for r in rows)
    assert len(c.schedule()) == 60
    assert len({(k, m, i) for k, m, i in c.schedule()}) == 60
    assert sum(c.reserve_max(m) for k, m, i in c.schedule()) * 2 <= 30000000


def test_pass_estimate():
    assert c.metrics([0, 0, 1]) == pytest.approx([1 / 3, 2 / 3, 1.0])
    with pytest.raises(ValueError):
        c.metrics([0, 1, None])
    with pytest.raises(ValueError):
        c.metrics([1])


def test_cache_accounting_and_holdout():
    usage = {
        "input_tokens": 100,
        "output_tokens": 2,
        "input_tokens_details": {
            "cached_tokens": 20,
            "cache_write_tokens": 60,
            "cache_write_tokens_details": {"ttl_12h_tokens": 10, "ttl_30m_tokens": 50},
        },
    }
    assert c.price(c.MODELS[0], usage) == pytest.approx(
        (20 * 8 + 20 * 0.4 + 50 * 10 + 10 * 20 + 2 * 40) / 1e6
    )
    with pytest.raises(ValueError):
        c.prompt({"split": "test"})
    with pytest.raises(ValueError):
        c.price(c.MODELS[0], {**usage, "input_tokens": 10})


def test_actual_recovery_denominator():
    assert c.recovery([{"recovery_eligible": False, "reward": 1}]) == (0, None)
    assert c.recovery(
        [{"recovery_eligible": True, "reward": 1}, {"recovery_eligible": True, "reward": 0}]
    ) == (2, 0.5)
    with pytest.raises(ValueError):
        c.recovery([{"recovery_eligible": True, "reward": None}])
