import pytest

from experiments.full_application_rl import checks as c
from experiments.full_application_rl.core import digest
from experiments.full_application_rl.dataset import key
from experiments.full_application_rl.generation import factory as f


def test_derived_coverage():
    t = f.get("cache", 10)
    m = dict(
        id=t["id"],
        private=digest(t),
        cases=len(t["cases"]),
        fails=[[], *[[0] for _ in range(7)], []],
    )
    rows = []
    for j in (0, 8, 7):
        files = f.apply(t, j)
        rows.append(
            dict(
                mask=j,
                exit=0,
                reward=int(j != 7),
                reason="pass" if j != 7 else "mismatch",
                identity=digest(files),
                key=key(t, files),
                cases=[int(i not in m["fails"][j]) for i in range(m["cases"])],
            )
        )
    c.control(t, m, rows, True)
    rows[2]["cases"][1] = 0
    with pytest.raises(ValueError):
        c.control(t, m, rows, True)
    rows[2]["cases"][1] = 1
    rows[0]["key"] = rows[2]["key"]
    with pytest.raises(ValueError):
        c.control(t, m, rows, True)


def test_mismatch():
    receipt = dict(reward=0, reason="pass", cases=[1, 1], exit=0)
    with pytest.raises(ValueError):
        c.grade(receipt, 2)
    c.grade(dict(reward=None, reason="infrastructure"), 2)
    c.grade(dict(reward=0, reason="candidate_exit", exit=20), 2)
    with pytest.raises(ValueError):
        c.grade(dict(reward=0, reason="deadline", exit=22), 2)


def test_secondary():
    t = f.get("pipeline", 2, seed=c.validation.SECOND)
    m = dict(family="pipeline", index=2, private=digest(t), id=t["id"])
    c.second([m], c.validation.SECOND)
    with pytest.raises(ValueError):
        c.second([m], 1)
    m["private"] = "bad"
    with pytest.raises(ValueError):
        c.second([m], c.validation.SECOND)
    with pytest.raises(ValueError):
        c.probes({})
