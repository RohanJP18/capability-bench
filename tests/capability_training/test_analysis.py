import pytest

from experiments.capability_training.evaluation import evidence as ev
from experiments.capability_training.generation import tasks


def test_link():
    t = tasks()[0]
    x = {"id": t["id"], "line": t["old"], "complete": True}
    y = dict(x, grade_key=ev.key(t, t["old"]), reason="mismatch", reward=0)
    ev.verify_join(x, y, t)
    for changed in [
        dict(y, line="no"),
        dict(y, grade_key="bad"),
        dict(y, reason="pass"),
        dict(y, reward=1),
    ]:
        with pytest.raises(ValueError):
            ev.verify_join(x, changed, t)
    x = dict(x, complete=False)
    ev.verify_join(x, dict(x, reward=None, reason="truncated"), t)


def test_train_report():
    rows = [dict(id=j, draw=d, reward=int(d != 0)) for j in range(8) for d in range(4)]
    for r in rows:
        r["adv"] = (1 if r["reward"] else -3) / 3**0.5
    assert ev.check_adv(rows)["mixed"] == 8
    rows[1]["adv"] = 0
    with pytest.raises(ValueError):
        ev.check_adv(rows)


def test_robustness_includes_every_distinct_pass():
    x = dict(id="x", line="a", reward=1)
    assert ev.passing(
        [x, x, dict(x, reward=None, line="b"), dict(x, id="z"), dict(x, line="wrong", reward=0)]
    ) == [("x", "a"), ("z", "a")]
