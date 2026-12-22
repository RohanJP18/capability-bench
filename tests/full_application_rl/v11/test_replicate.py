import pytest

from experiments.full_application_rl.v11 import calibrate as c
from experiments.full_application_rl.v11 import replicate as r


def test_replication():
    a = r.plan()
    assert a == r.plan() and len(a) == len({j["name"] for j in a}) == 48
    assert len({x for j in a for x in j["keys"]}) == 192
    assert all(j["policy"] == "clean-17" and j["mode"] == "open" for j in a)
    assert sorted(j["index"] for j in a) == sorted(list(range(24)) * 2)
    old = {k for j in c.groups() for k in j["keys"]}
    assert not old.intersection(k for j in a for k in j["keys"])


def test_notice():
    with pytest.raises(ValueError):
        r.guard({"accepted": True})
    with pytest.raises(ValueError):
        r.guard({"issues": ["x"]})
