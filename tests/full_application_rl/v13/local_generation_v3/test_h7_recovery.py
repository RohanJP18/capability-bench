"""Extend the screen without treating missing mirrors as failures or fresh tasks."""

from tools import lg3_h7_recovery as recovery


def test_only_inactive_groups_with_common_tests():
    rows = [
        dict(origin="one", fix=str(i), parent=str(i - 1), test_paths=["test_x.py"])
        for i in range(1, 5)
    ]
    census = {"missing": ["one"], "chains": [[1, 2, 3], [1, 2, 3, 4], [1, 4, 2]]}
    queue = recovery.nominate(rows, census)
    assert [r["position"] for r in queue] == [0, 1, 2]
    assert [r["state"] for r in queue] == ["prefix", "pending", "non_contiguous"]
    assert not recovery.nominate(rows, census | {"missing": []})
    rows[0]["test_paths"] = ["test_other.py"]
    assert recovery.nominate(rows, census)[1]["state"] == "no_common_test"


def test_suite_failure_is_not_a_hard_problem():
    good = {"exit_code": 0, "passed": ["a"], "failed": [], "call_failures": [], "collected": ["a"]}
    assert recovery.classify(good, good) == "unchanged"
    bad = good | {"exit_code": 1, "failed": ["a"], "passed": []}
    assert recovery.classify(good, bad) == "noncall_failure"
    assert recovery.classify(good, bad | {"call_failures": ["a"]}) == "witness"
    assert recovery.classify(bad, good) == "reference_failed"
    assert recovery.classify(good, bad | {"collected": []}) == "inventory"
