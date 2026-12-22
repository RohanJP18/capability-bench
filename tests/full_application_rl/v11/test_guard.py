import pytest

from experiments.full_application_rl import core, dataset
from experiments.full_application_rl.v11 import analysis, tasks
from experiments.full_application_rl.v11 import submission as s


def test_equal_task_weight():
    def rec(name, reward):
        return dict(index=name, repair=str(name), status="submitted", reward=reward, result="test")

    assert analysis.summarize([rec(1, 1), rec(1, None), rec(2, 0), rec(2, 0)])["rate"] == 0.5
    assert analysis.summarize([rec(1, None), rec(2, 1)])["rate"] is None


def test_proof():
    t = tasks.build(1)
    f = t["files"]
    v = dict(reason="pass", reward=1, exit=0, cases=[1] * len(t["cases"]), key=dataset.key(t, f))
    g = dict(
        verdict=v,
        semantic=1,
        official=1,
        status="submitted",
        snapshot=core.digest(f),
        contract_key=s.key(t, 81173, f),
    )
    assert analysis.verify_grade(t, f, 81173, "submitted", g) == 1
    for kwargs in (
        dict(exit=1),
        dict(key="other"),
        dict(cases=None),
        dict(cases=[True] * len(t["cases"])),
    ):
        with pytest.raises(ValueError):
            analysis.verify_grade(t, f, 81173, "submitted", dict(g, verdict=dict(v, **kwargs)))
    assert (
        analysis.verify_grade(t, f, 81173, "cancelled", dict(g, status="cancelled", official=None))
        is None
    )
