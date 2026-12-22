import pytest

from experiments.full_application_rl import catalog as c
from experiments.full_application_rl.generation.factory import SPLITS


def test_partition():
    groups = c.partition()
    assert len(groups) == 126 and all(len(g) == 8 for g in groups)
    assert len(set(k for g in groups for k in g)) == 168 * len(SPLITS)
    assert [len(g) for g in c.partition(10)] == [8, 2]


def test_bounded():
    with pytest.raises(ValueError):
        list(c.stream(0, []))
    with pytest.raises(ValueError):
        list(c.stream(10, []))
    assert sorted(
        x for j, rows, elapsed in c.stream(2, c.partition(9), lambda g: g) for x in rows
    ) == sorted(x for g in c.partition(9) for x in g)


def test_integrity():
    a = dict(id="foo", public="abc", private="def", ok=True)
    with pytest.raises(ValueError):
        c.validate([a, a])
    with pytest.raises(ValueError):
        c.validate([a])


def test_metrics_survive_serialization():
    row = {"interactions": [(3, 1)]}
    assert c.same_record(row, {"interactions": [[3, 1]]})
    assert not c.same_record(row, {"interactions": [[3, 2]]})
    assert not c.same_record({"a": True}, {"a": 1})
