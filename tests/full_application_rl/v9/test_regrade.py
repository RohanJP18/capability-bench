import pytest

from experiments.full_application_rl import dataset
from experiments.full_application_rl.generation import factory as f
from experiments.full_application_rl.v9 import regrade as r


def test_join_batches():
    t = f.get("inventory", 1)
    snapshot = f.apply(t, 0)
    vote = dict(
        key=dataset.key(t, snapshot),
        reason="pass",
        reward=1,
        exit=0,
        cases=[1] * len(t["cases"]),
        elapsed=3,
    )
    jobs = {}
    r.add(jobs, t, snapshot, "p1", vote)
    r.add(jobs, t, snapshot, "p2", dict(vote, elapsed=6))
    assert len(jobs) == 1
    ev = r.report(jobs, {vote["key"]: dict(vote, elapsed=8)})
    assert ev["matches"] == 2 and ev["unique"] == 1 and ev["disagreements"] == []
    changed = dict(vote, reward=0, reason="mismatch", cases=[0] * len(t["cases"]))
    ev = r.report(jobs, {vote["key"]: changed})
    assert ev["matches"] == 0 and ev["disagreements"] == ["p1", "p2"]
    with pytest.raises(ValueError):
        r.add(jobs, t, f.apply(t, 7), "p3", vote)
    with pytest.raises(ValueError):
        r.report(jobs, {})
