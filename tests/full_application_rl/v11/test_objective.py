"""Hand-computed policy probabilities and gradients, all on CPU."""

import math
from dataclasses import replace

import pytest

torch = pytest.importorskip("torch")
from experiments.full_application_rl.v11 import objective as obj  # noqa: E402


def zeros(n, width=2):
    return torch.zeros(n, width, dtype=torch.float64, requires_grad=True)


def action(labels=(0,), stop="cap"):
    return obj.record(
        zeros(len(labels)),
        torch.ones(len(labels), 2, dtype=torch.bool),
        labels,
        temperature=1,
        eos=1,
        stop=stop,
    )


def test_mask_before_normalization_and_original_behavior_snapshot():
    old = torch.tensor([[0.0, math.log(3) / 2, 300.0]], dtype=torch.float64, requires_grad=True)
    allowed = torch.tensor([[True, True, False]])
    a = obj.record(old, allowed, (1,), temperature=0.5, eos=1, stop="eos")
    assert a.behavior.exp().tolist()[0] == pytest.approx([0.25, 0.75, 0])
    with torch.no_grad():
        old.zero_()
        allowed.fill_(True)
    current = zeros(1, 3)
    result = obj.score((a,), current, 1)
    assert result.ratios == pytest.approx([2 / 3])
    assert result.entropy == pytest.approx(math.log(2))
    assert result.kl == pytest.approx(0.5 * math.log(4 / 3))
    result.loss.backward()
    assert old.grad is None
    assert current.grad[0].tolist() == pytest.approx([2 / 3, -2 / 3, 0])


@pytest.mark.parametrize(
    ("advantage", "odds", "ratio", "loss", "clipped"),
    [
        (1, 3, 1.5, -1.2, 1),
        (-1, 1 / 3, 0.5, 0.8, 1),
        (-1, 3, 1.5, 1.5, 0),
        (1, 1 / 3, 0.5, -0.5, 0),
    ],
)
def test_clipping_only_when_the_unclipped_gain_is_larger(advantage, odds, ratio, loss, clipped):
    x = torch.tensor([[math.log(odds), 0.0]], dtype=torch.float64, requires_grad=True)
    result = obj.score((action(),), x, advantage)
    assert result.ratios == pytest.approx([ratio])
    assert result.loss.item() == pytest.approx(loss)
    assert result.clip_fraction == clipped
    result.loss.backward()
    assert (x.grad.norm().item() == 0) == bool(clipped)


def test_exact_kl_penalty_has_gradient_even_when_surrogate_clips():
    x = torch.tensor([[math.log(3), 0.0]], dtype=torch.float64, requires_grad=True)
    result = obj.score((action(),), x, 1, beta=0.5)
    expected = 0.75 * math.log(1.5) + 0.25 * math.log(0.5)
    assert result.loss.item() == pytest.approx(-1.2 + 0.5 * expected)
    result.loss.backward()
    assert x.grad[0, 0].item() == pytest.approx(0.5 * 0.75 * 0.25 * math.log(3))


def test_generated_invalid_action_eos_and_capped_tokens_count_but_forced_tokens_do_not():
    forced = obj.record(
        zeros(1), torch.tensor([[False, True]]), (1,), temperature=1, eos=1, stop="eos"
    )
    x = zeros(4)
    result = obj.score((action((0, 1), "invalid"), forced, action()), x, 1)
    assert result.ratios == [1, 1, 1]
    result.loss.backward()
    assert x.grad[:, 0].tolist() == pytest.approx([-1 / 6, 1 / 6, 0, -1 / 6])
    with pytest.raises(ValueError):
        obj.score((forced,), zeros(1), 1)


@pytest.mark.parametrize(
    ("labels", "stop"),
    [
        ((0,), "eos"),
        ((1,), "cap"),
        ((1, 0), "cap"),
        ((1, 1), "eos"),
        ((-1,), "cap"),
        ((2,), "cap"),
        ((), "cap"),
        ((True,), "eos"),
        ((1,), "deadline"),
    ],
)
def test_bad_label_or_boundary_fails_closed(labels, stop):
    with pytest.raises(ValueError):
        action(labels, stop)


def test_fail_closed_on_disallowed_choice_nonfinite_and_wrong_support():
    for mask in ([[False, False]], [[False, True]]):
        with pytest.raises(ValueError):
            obj.record(zeros(1), torch.tensor(mask), (0,), temperature=1, eos=1, stop="cap")
    for bad in (0, -1, math.inf, math.nan):
        with pytest.raises(ValueError):
            obj.record(
                zeros(1), torch.tensor([[True, True]]), (0,), temperature=bad, eos=1, stop="cap"
            )
    a = action()
    for x in (torch.tensor([[float("nan"), 0.0]]), zeros(1, 3), zeros(2)):
        with pytest.raises(ValueError):
            obj.score((a,), x, 1)
    with pytest.raises(ValueError):
        obj.score((replace(a, behavior=zeros(1)),), zeros(1), 1)
    with pytest.raises(ValueError):
        obj.score((a,), zeros(1), math.nan)


def test_population_returns_with_mixed_constant_and_missing_rewards():
    assert obj.advantages((1, 0, 0, 0)) == pytest.approx([math.sqrt(3), *([-1 / math.sqrt(3)] * 3)])
    for rewards in [(0,) * 4, (1,) * 4, (1, 0, 0, None), (0, 1, 0)]:
        assert obj.advantages(rewards) is None
    with pytest.raises(ValueError):
        obj.advantages((1, 0, 0, True))


def test_single_and_multiturn_trajectories_get_equal_weight():
    x = zeros(1)
    short = obj.score((action(),), x, 1)
    long = obj.score((action((0,) * 6), action((0,) * 2)), x.expand(8, -1), 1)
    assert long.loss.item() == short.loss.item()
    assert torch.equal(torch.autograd.grad(short.loss, x)[0], torch.autograd.grad(long.loss, x)[0])


@pytest.mark.parametrize("logits", [[-1000.0, 0.0], [0.0, -1000.0]])
def test_unrepresentable_behavior_ratios_do_not_get_silently_clipped(logits):
    a = obj.record(
        torch.tensor([logits]),
        torch.ones(1, 2, dtype=torch.bool),
        (0,),
        temperature=1,
        eos=1,
        stop="cap",
    )
    with pytest.raises(ValueError, match="ratio"):
        obj.score((a,), torch.tensor([logits[::-1]]), 1)
