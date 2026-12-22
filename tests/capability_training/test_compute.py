import pytest

from experiments.capability_training.training import compute as c


def test_sft():
    rows = [[1, 2], [3, 4]]
    assert c.pad(rows, 3, 0) == [[0, 1, 2], [0, 3, 4]]
    with pytest.raises(ValueError):
        c.pad(rows, 1, 0)
    a = [dict(label=[1] * i) for i in range(1, 41)]
    b = [dict(label=[2] * 2) for _ in a]
    plans = c.sft_plan(a, b, 17)
    assert len(plans) == 20
    assert sum(len(v[0]) for v in plans) == 160
    for x, y in plans:
        assert sum(sum(row["mask"]) for row in x) == sum(sum(row["mask"]) for row in y)
        assert len(x) == len(y) == 8


def test_group_limits():
    for batch in [[1, 0, 0, 1], [0, 0, 0, 0], [1, 1, 1, 1]]:
        assert sum(c.advantages(batch)) == pytest.approx(0.0)
    assert c.advantages([None, 0, 0, 1]) == [0.0] * 4
    with pytest.raises(ValueError):
        c.advantages([1, 0])
