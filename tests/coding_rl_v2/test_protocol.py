import pytest

from experiments.coding_rl_v2 import protocol as p


def test_estimation_does_not_drop_missing():
    result = p.metrics([[1, 0, 0, 0, 0], [1] * 5, [0] * 5, [1, None, 0, 0, 0]])
    assert result["pass@1"] == pytest.approx(0.4)
    assert result["pass@2"] == pytest.approx(1.4 / 3)
    assert result["mixed_fraction"] == pytest.approx(1 / 3)
    assert result["unscored_groups"] == 1
    assert p.metrics([])["pass@1"] is None
    for bad in ([[1] * 4], [[False] * 5], [[2] * 5]):
        with pytest.raises(ValueError):
            p.metrics(bad)
    assert p.wilson(1, 5) == pytest.approx([0.0362, 0.6245], abs=0.001)
    assert p.training_weights(
        {"a": ("dev", [1, 0, 0, 0, 0]), "b": ("dev", [1] * 5), "c": ("dev", [1, 1, 0, 0, 0])}
    ) == pytest.approx({"a": 0.4, "c": 0.6})
    with pytest.raises(ValueError):
        p.training_weights({"a": ("confirmation", [1, 0, 0, 0, 0])})


def example():
    rows = []
    for name, k in (("oracle", 1), ("nop", 1), ("codex", 5)):
        for i in range(k):
            ident = f"{name}-{i}"
            rows.append(
                dict(
                    id=ident,
                    name=name,
                    job=name,
                    checksum="c",
                    env="modal",
                    retries=0,
                    n=k,
                    agent_model=p.MODEL if k == 5 else None,
                    effort="high" if k == 5 else None,
                    valid=True,
                    reward=int(i == 0 and name != "nop"),
                    cost_usd=0.5,
                    trace=p.digest(ident) if k == 5 else None,
                )
            )
    return rows


@pytest.mark.parametrize(
    "patch",
    [
        dict(checksum="d"),
        dict(name="agent"),
        dict(env="docker"),
        dict(retries=1),
        dict(agent_model="other"),
        dict(effort="low"),
        dict(valid=False),
        dict(n=6),
        dict(id="oracle-0"),
        dict(trace=p.digest("codex-0")),
        dict(cost_usd=None),
        dict(reward=None),
        dict(job="other"),
    ],
)
def test_drift(patch):
    rows = example()
    rows[-1].update(patch)
    with pytest.raises(ValueError):
        p.admit(rows, "c")


def test_review():
    rows = example()
    assert p.admit(rows, "c")["status"] == "requires provenance and failure review"
    rows[-1]["reward"] = rows[-2]["reward"] = 1
    assert p.admit(rows, "c")["status"] == "outside OA difficulty band"
    with pytest.raises(ValueError):
        p.admit(rows[:6], "c")
    with pytest.raises(ValueError):
        p.admit(rows * 2, "c")
