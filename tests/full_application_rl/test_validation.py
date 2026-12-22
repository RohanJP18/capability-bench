import pytest

from experiments.full_application_rl import validation as v


def test_abort():
    g = [dict(id="x", public="z", starter="x", private="a", ok=True)]
    w = [dict(g[0], private="b")]
    assert v.cross(g, w) == 1
    for x in [[], g, [dict(w[0], ok=False)], [dict(w[0], starter="b")]]:
        with pytest.raises(ValueError):
            v.cross(g, x)


def test_single_wire():
    ev = v.wire()
    assert ev["ok"] and len(ev["bad"]) == 0
    assert all(ev["detected"].values())


def test_rollback():
    data = [1, 1, 0, 0]
    assert v.changes(data, [0, 1, 0, 1]) == dict(regressions=1, repairs=1, intact=1, unresolved=1)
    with pytest.raises(ValueError):
        v.changes([1], [1, 1])
