import pytest

from experiments.full_application_rl.v12 import coupled as co


def test_real_call_edges_and_two_file_controls():
    specs = co.generate()
    assert len(specs) >= 8
    assert len({s["id"] for s in specs}) == len(specs)
    for s in specs:
        assert len(s["files"]) == 2
        assert set(s["states"]) == {
            "reference",
            "alternate",
            "broken",
            "caller_only",
            "helper_only",
            "negative",
        }
        assert len(s["states"]["broken"]) == 2
        assert len(s["states"]["caller_only"]) == 1
        assert len(s["states"]["helper_only"]) == 1
        assert "states" not in co.public(s)
        assert len(co.public(s)["fixtures"]) == 1


def test_reject_weak_partial_and_drift():
    gold = {"1": "a", "2": "b", "3": "c", "4": "d"}
    bad = {**gold, "1": "?", "2": "?"}
    data = {
        "reference": gold,
        "alternate": gold,
        "broken": bad,
        "caller_only": bad,
        "helper_only": gold,
        "negative": bad,
    }
    with pytest.raises(ValueError):
        co.validate(gold, data, data)
    with pytest.raises(ValueError):
        co.validate(gold, data, {**data, "broken": gold})


def test_profile_conditions_next_generation():
    assert co.target({"profile": "ceiling"})["functions"] == 3
    assert co.target({"profile": "mixed"})["functions"] == 2
    with pytest.raises(ValueError):
        co.target({"profile": "unknown"})
    item = co.chain()
    assert len(item["files"]) == 3
    assert len(item["states"]) == 7
