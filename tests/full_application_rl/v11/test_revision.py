import pytest

from experiments.full_application_rl import core
from experiments.full_application_rl.v11 import contracts, tasks
from experiments.full_application_rl.v11 import revision as v


@pytest.mark.parametrize("i", [0, 2, 14, 21, 25, 35])
def test_coverage(i):
    t = tasks.build(i)
    updated = v.panel(i)
    assert updated["id"] != t["id"] and updated["cases"][: len(t["cases"])] == t["cases"]
    assert len(updated["cases"]) == len(updated["expected"])
    assert tasks.public(t) == tasks.public(updated)
    assert len(updated["cases"]) > 2100
    assert len(set(len(q.get("events", [])) for q in updated["cases"])) == 65
    assert len(core.raw(updated["cases"]).encode()) < 200000
    assert any(
        len(q.get("events", [])) == 6
        and contracts.answer(t["semantic"], {"events": q["events"][1:]}) != y
        for q, y in zip(updated["cases"], updated["expected"], strict=True)
    )


def test_revision_rejects_incomplete():
    with pytest.raises(ValueError):
        v.accept([("good", 1, 1)], expected=2)
    with pytest.raises(ValueError):
        v.accept([("good", 1, None)], expected=1)
    with pytest.raises(ValueError):
        v.accept([("good", 1, 1), ("good", 1, 1)], expected=2)
    assert not v.accept([("good", 1, 1), ("bad", 0, 1)], expected=2)
