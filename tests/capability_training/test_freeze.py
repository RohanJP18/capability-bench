import pytest

from experiments.capability_training import execution as ex
from experiments.capability_training.generation import tasks
from experiments.capability_training.training import experiment


def test_cache(tmp_path, monkeypatch):
    t = tasks()[0]
    monkeypatch.setattr(ex, "docker", lambda *args: dict(reward=1))
    g = ex.Grader(tmp_path)
    batch = [(t, t["new"])] * 2
    assert [r["from_cache"] for r in g.many(batch)] == [False, True]
    assert all(r["from_cache"] for r in g.many(batch))
    g.db.close()


def test_cpu():
    assert "SIGXCPU" in ex.SUPERVISOR and "SIGKILL" in ex.SUPERVISOR


def test_corrupt():
    ts = tasks()
    rows = [
        dict(
            id=t["id"],
            version=f,
            reward=int(f != "old"),
            reason="mismatch" if f == "old" else "pass",
            grade_key=ex.key(t, t[f]),
        )
        for t in ts
        for f in ["old", "new", "alternate"]
    ]
    experiment.require_controls(rows, ts)
    with pytest.raises(ValueError):
        experiment.require_controls(rows[:-1] + [rows[2]], ts)
    rows[0]["reason"] = "candidate_exit"
    with pytest.raises(ValueError):
        experiment.require_controls(rows, ts)
