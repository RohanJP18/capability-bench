import copy
import os

import pytest

from experiments.full_application_rl import sandbox
from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.v10 import curriculum as c


def test_split():
    roster = c.select()
    assert len(roster) == len({i["id"] for i in roster}) == 96
    assert len({i["script"] for i in roster}) >= 80
    for family in c.FAMILIES:
        for mode in ("noop", "exit"):
            assert sum(i["family"] == family and i["mode"] == mode for i in roster) == 16
    assert c.select() == roster


def test_mask_and_order():
    for i in c.select():
        t = factory.get(i["family"], i["index"])
        a, b = (c.plan(t, i, arm) for arm in c.ARMS)
        clean = [x for x, flag in a if flag]
        recovery = [x for x, flag in b if flag]
        assert len(clean) == 10 and clean == recovery
        assert clean[-2:] == ["test", "submit"]
        assert len(a) == len(b)
        assert [v for v in b if not v[1]] != [v for v in a if not v[1]]
        assert all(x[0] == y[0] for x, y in zip(a, b, strict=True) if x[1])


def test_holdout_cannot_supply_labels():
    with pytest.raises(ValueError):
        c.plan(factory.get("cache", 0), dict(order=[0, 1, 2], mode="exit"), "recovery")


def test_label_drift():
    a = [dict(id="example", turn=j, prefix=[2], label=[1]) for j in range(960)]
    b = copy.deepcopy(a)
    b[0]["prefix"] = [3]
    c.parity(a, b)
    b[0]["label"] = [4]
    with pytest.raises(ValueError, match="unequal labels"):
        c.parity(a, b)


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="Docker")
@pytest.mark.parametrize("mode", ["noop", "exit"])
def test_live_recovery(mode, monkeypatch):
    monkeypatch.setattr(sandbox, "ROOT", c.ROOT)
    item = next(i for i in c.select() if i["mode"] == mode)
    r = c.demonstrate((item, "recovery"))
    assert r["grade"]["reward"] == 1
    assert c.encode(item, "recovery", r, None) == []
    r["log"][7]["action"] = "ls"
    with pytest.raises(ValueError):
        c.encode(item, "recovery", r, None)
