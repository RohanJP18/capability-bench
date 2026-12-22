import pytest

from experiments.capability_training.training import rl


def test_clip():
    for ratio, sign, expected in [
        (1.4, 1, 1.2),
        (0.6, 1, 0.6),
        (0.6, -1, -0.8),
        (1.4, -1, -1.4),
        (1, 1, 1),
    ]:
        assert rl.surrogate(ratio, sign) == pytest.approx(expected)


def grid():
    rewards = [[1, 0, 0, 0], [1, 1, None, 1], [1] * 4, [0] * 4] * 2
    return [
        dict(id=i, draw=j, reward=v) for i, group in enumerate(rewards) for j, v in enumerate(group)
    ]


def test_groups():
    obs = grid()
    info = rl.annotate(obs)
    assert info == dict(mixed=2, incomplete=2, positive=2, negative=2)
    assert sum(r["adv"] != 0 for r in obs) == 8
    assert sum(r["adv"] for r in obs) == pytest.approx(0)
    assert obs[0]["adv"] == pytest.approx(3**0.5)


@pytest.mark.parametrize("how", ["draw", "id", "missing"])
def test_invalid(how):
    obs = grid()
    if how == "missing":
        obs.pop()
    else:
        obs[1][how] = 3
    with pytest.raises(ValueError):
        rl.annotate(obs)


def test_sft_gate():
    a = dict(
        tokens=160,
        trace=[dict(step=j, tokens=8, loss=0.7, grad_norm=2) for j in range(20)],
        adapter=dict(reload_max_abs=0),
        trainable=640,
        protocol="lock",
    )
    rl.check_sft(a, a, "lock")
    for b in [dict(a, tokens=159), dict(a, trace=a["trace"][:-1]), dict(a, protocol="other")]:
        with pytest.raises(ValueError):
            rl.check_sft(a, b, "lock")
