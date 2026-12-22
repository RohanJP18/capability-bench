import pytest

from experiments.full_application_rl import training as tr


def test_splits():
    pairs = [(a, i) for a in tr.FAMILIES for i in range(40)]

    def plan(seed):
        return tr.schedule(pairs, seed)

    p = plan(17)
    assert len(p["demo"]) == 96 and len(p["groups"]) == 6 and p["trajectories"] == 120
    assert len(set(p["demo"])) == 96 and p == plan(17) and p != plan(29)
    assert all(x not in pairs for x in p["groups"])
    assert set(plan(43)["demo"]) == set(p["demo"])
    assert p["groups"] == plan(29)["groups"]
    with pytest.raises(ValueError):
        tr.schedule(pairs[:-1] + [("cache", 7)], 17)
    with pytest.raises(ValueError):
        plan(18)


def test_timeout():
    with pytest.raises(TimeoutError):
        tr.budget(10, 20, clock=lambda: 1)
    tr.budget(21, 5, clock=lambda: 1)


def test_no_advantage_from_failure():
    group = [
        dict(
            split="train",
            reward=k,
            policy="x",
            prompt="same",
            id=str(i),
            log=[{}],
            reason="submitted",
        )
        for i, k in enumerate([0, 0, 0, 0])
    ]
    assert tr.relative(group) is None
    group[0]["reward"] = 1
    a = tr.relative(group)
    assert sum(a) == pytest.approx(0) and sum(v * v for v in a) == pytest.approx(4)
    group[1]["reason"] = "agent_deadline"
    assert tr.relative(group) is None
    group[0]["split"] = "test"
    with pytest.raises(ValueError):
        tr.relative(group)


def test_plan_guard(tmp_path, monkeypatch):
    recipe = {"rate": 0.01}
    monkeypatch.setattr(tr, "materialize", lambda: recipe)
    path = tmp_path / "plan.json"
    with pytest.raises(FileNotFoundError):
        tr.check_plan(recipe, path)
    path.write_bytes((tr.raw(recipe) + "\n").encode())
    tr.check_plan(recipe, path)
    recipe["rate"] = 0.2
    with pytest.raises(ValueError):
        tr.check_plan(recipe, path)
