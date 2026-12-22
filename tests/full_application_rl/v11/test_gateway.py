import pytest

from experiments.full_application_rl.v11 import api
from experiments.full_application_rl.v11 import gateway as g


def test_version():
    with pytest.raises(ValueError):
        g.reset(0, seed=1, version="repair.v1")
    ep = g.reset(0, seed=0, version=g.VERSION)
    assert ep.snapshot().files() == api.provision(0)[1].files
    with pytest.raises(ValueError):
        g.grade(1, ep)
    with pytest.raises(ValueError):
        g.grade(0, ep)
    with pytest.raises(ValueError):
        g.reset(24, seed=0, version=g.VERSION)


def test_diff():
    ep = g.reset(0, seed=7, version=g.VERSION)
    ep.step("a", "edit walk.py 5 peak = max(peak, height)", 2)
    d = ep.step("b", "diff", 1)
    for i, cmd in enumerate(["DIFF", "```bash\ndiff\n```", "DiFF"]):
        r = ep.step(str(i), cmd, 1)
        assert r["output"] == d["output"] and "peak = max" in r["output"]


def test_controller():
    assert not g.eligible(dict(accepted=True), dict(primary_signal=True), authorized=False)
    assert not g.eligible(dict(accepted=False), dict(primary_signal=True), authorized=True)
    assert not g.eligible(dict(accepted=True), dict(primary_signal=False), authorized=True)


def test_public():
    public = g.public_release()
    assert len(public) == 24
    assert all(r["schema"] == g.VERSION for r in public)
    assert "edits" not in public[0] and "expected" not in public[0]
