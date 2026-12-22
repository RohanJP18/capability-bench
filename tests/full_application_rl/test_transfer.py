import pytest

from experiments.full_application_rl import transfer as tr
from experiments.full_application_rl.core import reset


def test_grid():
    assert len(tr.arms()) == 3
    assert len(tr.panel()) == 10
    assert len({t["id"] for t in tr.panel()}) == 10
    assert all(t["split"] == "test" for t in tr.panel())
    assert not any(
        t["family"] in ("reconciliation", "pipeline", "inventory", "scheduling") for t in tr.panel()
    )


def test_assess():
    t = tr.panel()[0]
    e = reset(tr.f.expose(t), 0)
    for _ in range(12):
        e.step("ls")
    r = tr.record(e, "fake")
    assert tr.resolve(t, r, None)["reward"] == 0
    e = reset(tr.f.expose(t), 0)
    e.step("submit")
    r = tr.record(e, "noop")
    with pytest.raises(ValueError):
        tr.resolve(t, r, dict(id=t["id"], ok=False))


def test_guard():
    rows = tr.panel()
    with pytest.raises(ValueError):
        tr.guard(rows, {"failed": [], "controls": 3024}, {"failures": [], "count": 0}, None)
