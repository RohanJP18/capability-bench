import pytest

from experiments.full_application_rl import metrics as m


def points(items):
    return [dict(reward=k, task="same", policy="base", draw=i) for i, k in enumerate(items)]


def test_bounds():
    assert m.rates(points([1, None, 0, 0])) == dict(
        issued=4, scored=3, solved=1, nulls=1, completion=0.75, pass1=1 / 3, bounds=[0.25, 0.5]
    )
    assert m.rates(points([None]))["pass1"] is None


def test_groups():
    a = points([0, 0, 0, 0, 0])
    b = [dict(r, task="b") for r in points([0, 0, 1, 0, 1])]
    c = [dict(r, task="c") for r in points([1, 1, 1, 1, None])]
    assert m.repeats(a + b + c) == dict(groups=3, complete=2, solved=1, pass5=0.5, mixed=1)
    with pytest.raises(ValueError):
        m.repeats(a + b[:4])
    with pytest.raises(ValueError):
        m.repeats(a[:-1] + a[:1])


def test_paired():
    a = points([1, 0, 1, None])
    b = points([1, 1, None, 0])
    assert m.paired(a, b) == dict(
        complete_pairs=2, wins=0, losses=1, ties=1, delta=-0.5, bounds=[-0.25, 0.25]
    )
    with pytest.raises(ValueError):
        m.paired(a, b[1:])


def test_equal_family_weight():
    def panel(x, y):
        return [
            dict(r, task=name, family=name)
            for name, values in zip(("a", "b"), (x, y), strict=True)
            for r in points(values)
        ]

    a = panel([1, 1], [0, None])
    b = panel([0, 0], [1, 0])
    c = m.stratified(a, b)
    assert c["pooled_delta"] == pytest.approx(1 / 3) and c["delta"] == 0
    # Two wins, one loss and a missing comparison against a known zero.
    assert c["bounds"] == [0.25, 0.5] and c["by_family"]["b"]["complete_pairs"] == 1
    assert m.stratified(panel([1, 1], [None, None]), b)["delta"] is None


def test_all_baselines(monkeypatch):
    from experiments.full_application_rl.policy import POLICIES

    rows = [
        dict(row, policy=f"{arm}-{seed}", family="test")
        for arm, seed in POLICIES
        for row in points([0] * 5)
    ]
    monkeypatch.setattr(m, "describe", lambda *args: {})
    monkeypatch.setattr(m, "timing", lambda *args: {})
    result = m.summarize(rows, [], True)
    assert set(result["comparisons"]) == {
        f"{arm}-{seed} minus base-0" for arm, seed in POLICIES[1:]
    }
