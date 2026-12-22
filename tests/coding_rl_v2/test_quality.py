import pytest

from experiments.coding_rl_v2 import engine as e
from experiments.coding_rl_v2 import pipeline as p
from experiments.coding_rl_v2 import quality as q


def test_wire_order():
    assert q.encode([{"z": 2, "a": 1}]) == b'{"z":2,"a":1}\n'


@pytest.mark.parametrize("index", [0, 1])
def test_replay(index):
    job = list(e.proposals(2, p.COHORT))[index]
    _, result, _ = e.evaluate(job)
    r = dict(job=job, result=result, decision="selected")
    report = q.verify(r, stress=False)
    assert report["fairness"]["failures"] == [report["fairness"]["case"]]
    assert len(report["cross_module_calls"]) >= 3
    assert report["functional"]["reference"]["elapsed"] < 10
    assert report["single_bad_response_grade"] == 0
    assert report["functional"]["different_valid"] > 0 or index == 1
    assert report["failed_example"]["input"]
    assert report["public_examples"] >= 1
    assert report["mutants"] and all(report["mutants"].values())
    r["result"]["version"] = "bad"
    with pytest.raises(ValueError):
        q.verify(r, stress=False)
