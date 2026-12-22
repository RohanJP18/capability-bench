import pytest

from experiments.full_application_rl.generation import factory as f


def test_split():
    assert len(f.SPLITS) == 6
    for name in f.SPLITS:
        task = f.get(name, 0)
        assert f.get(name, 0) == task
        assert f.get(name, 0, seed=17)["cases"] != task["cases"]
        assert f.expose(task) == f.expose(f.get(name, 0, seed=17))
        assert len(f.expose(task).inputs) == 1
        assert len(task["files"]) >= 10
        assert all(f.expose(task).files[k] != task["files"][k] for k, *_ in task["edits"])
        assert len({f.digest(f.apply(task, m)) for m in range(9)}) == 9
        with pytest.raises(ValueError):
            f.get(name, 168)
        with pytest.raises(ValueError):
            f.get("other", 0)
        with pytest.raises(ValueError):
            f.apply(task, 9)


def test_private():
    t = f.get("cache", 1)
    assert "edits" not in vars(f.expose(t))
    before = f.expose(t)
    t["cases"][1] = ["secret"]
    assert f.expose(t) == before
    t["edits"][0] = ("bad.py", "x", "y", "z")
    with pytest.raises(ValueError):
        f.apply(t, 7)


def test_qualify():
    # One public reproducer, three isolating witnesses, one shared interaction.
    outs = (
        [[0] * 5]
        + [[1] + [bool(m & (1 << j)) for j in range(3)] + [m] for m in range(1, 8)]
        + [[0] * 5]
    )
    outs = [[int(v) for v in group] for group in outs]
    good = f.evaluate([0] * 5, outs)
    assert good["ok"]
    for k in (0, 1, 3, 7, 8):
        data = [list(row) for row in outs]
        data[k] = [0] * 5 if k not in [0, 8] else [1] * 5
        assert not f.evaluate([0] * 5, data)["ok"]


def test_no_interaction():
    outputs = (
        [[0] * 5]
        + [[1] + [int(bool(m & (1 << j))) for j in range(3)] + [1] for m in range(1, 8)]
        + [[0] * 5]
    )
    assert not f.evaluate([0] * 5, outputs)["ok"]


def test_rounding_policy():
    for index in (0, 7, 14):
        t = f.get("reconciliation", index)
        assert ("ties go up" in t["ticket"]) == (t["semantic"]["rounding"] == "nearest")
