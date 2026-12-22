from experiments.coding_rl_v2 import independent as a


def test_minute_counter():
    r = {
        "bookings": [[1, 1, 1, 2, 1, 1, 17, 2], [1, 1, 3, 2, 1, 18, 19, 2]],
        "quotes": [[2, 1, 0, 19, 1]],
    }
    assert a.minutes(r) == [[34, 2, 17, 1, 17, 3]]


def test_extra_histories():
    out = a.challenge(6)
    assert out["billing_quotes"] == 6 * 12
    assert out["valid_certificate_trials"] and out["invalid_certificate_trials"]
    assert out["discrepancies"] == 0
