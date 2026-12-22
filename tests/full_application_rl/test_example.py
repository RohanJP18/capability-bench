import pytest

from experiments.full_application_rl import example as ex
from experiments.full_application_rl.core import digest
from experiments.full_application_rl.generation import factory as f


def test_worked_example():
    t = f.get("scheduling", 7)
    ops = ex.commands(t, 1)
    assert [a.split()[0] for a in ops] == ["read", "test", "read", "edit", "test", "submit"]
    assert "slot.end + LAG" in ops[3]
    with pytest.raises(ValueError):
        ex.commands(t, 4)


def test_api_evidence():
    t = f.get("workflow", 7)

    class Echo:
        def reset(self, *a):
            pass

        def step(self, action):
            return "x", 0, action == "submit", False, dict(snapshot=digest(f.apply(t, 7)))

    assert ex.run(Echo(), t, 0)["mode"] == "nop"
    with pytest.raises(ValueError):
        ex.run(Echo(), t, 3)
