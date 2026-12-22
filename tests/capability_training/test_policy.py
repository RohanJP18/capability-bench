import pytest

from experiments.capability_training.training import policy as p


def test_observation():
    t = {"ticket": "ticket", "files": {"mod.py": "s=1"}, "old": "s=1", "target": "mod.py"}
    assert p.prompt(t) == p.prompt(
        dict(**t, expected="secret", new="x", defect="x", alternate="x", cases=[[1, 2]])
    )
    assert all(x in p.prompt(t) for x in ("mod.py", "s=1", "ticket"))


def test_response():
    assert p.action(" x = 1  ") == "x = 1"
    assert p.action("```python\n x = 1\n```") == "x = 1"
    assert p.action("x=1\nx=2") == ""
    assert p.action("```python\nx=1\n```\nexplanation") == ""


def test_balanced():
    a = [[1, 2], [3, 4, 5]]
    assert sum(sum(row) for row in p.mask(a, 4, 777)) == 4
    assert p.mask(a, 4, 777) == p.mask(a, 4, 777)
    with pytest.raises(ValueError):
        p.mask(a, 6, 3)


def test_weights():
    assert p.advantage([1, 1, 1, 1]) == [0] * 4
    assert p.advantage([0, 0, 1, 1]) == [-1, -1, 1, 1]
    assert sum(p.advantage([1, 0, 0, 0])) == pytest.approx(0)
    with pytest.raises(ValueError):
        p.advantage([1, None, 1, 0])


def test_sample():
    rows = [dict(id=str(i), split="train") for i in range(16)]
    flat = p.schedule(rows, "uniform", {}, 42)
    assert len({t["id"] for t in flat}) == 8
    assert p.schedule(rows, "adaptive", {}, 42) == flat
    assert p.schedule(rows, "adaptive", {"2": [1, 0, 1, 0]}, 42) != flat
    with pytest.raises(ValueError):
        p.schedule([*rows, dict(id="test", split="test")], "uniform", {}, 42)
