"""Reference loss for small CPU controls. Inputs contain generated positions only.

Store the whole behavior distribution here to permit exact conditional KL and
support checks. This is deliberately unsuitable for retaining full LM rollouts.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import torch
from torch import Tensor


def advantages(rewards: Sequence[int | None]) -> list[float] | None:
    """One complete four-draw group. Missing and constant groups carry no signal."""
    if any(x is not None and (type(x) is not int or x not in (0, 1)) for x in rewards):
        raise ValueError("expected binary rewards")
    if len(rewards) != 4 or set(rewards) != {0, 1}:
        return None
    p = rewards.count(1) / 4
    return [(x - p) / math.sqrt(p * (1 - p)) for x in rewards if x is not None]


@dataclass(frozen=True)
class Action:
    labels: tuple[int, ...]
    temperature: float
    eos: int
    stop: str
    behavior: Tensor  # detached [positions, vocabulary], -inf outside support


def log_policy(logits: Tensor, allowed: Tensor, temperature: float) -> Tensor:
    """Same normalization for sampling and scoring, with no top-k/p filters."""
    if (
        logits.ndim != 2
        or logits.shape != allowed.shape
        or allowed.dtype != torch.bool
        or not logits.is_floating_point()
        or not torch.isfinite(logits).all()
        or not allowed.any(dim=-1).all()
        or not math.isfinite(temperature)
        or temperature <= 0
    ):
        raise ValueError("invalid logits, support or temperature")
    masked = (logits / temperature).masked_fill(~allowed, -torch.inf)
    result = masked.log_softmax(dim=-1)
    if not torch.isfinite(result[allowed]).all():
        raise ValueError("nonfinite log probability")
    return result


def _validate(a: Action) -> Tensor:
    old = a.behavior
    if (
        old.ndim != 2
        or old.requires_grad
        or not old.is_floating_point()
        or not a.labels
        or len(a.labels) != len(old)
        or any(type(t) is not int or not 0 <= t < old.size(1) for t in (*a.labels, a.eos))
        or a.stop not in {"eos", "invalid", "cap"}
        or (a.labels[-1] == a.eos) != (a.stop != "cap")
        or a.eos in a.labels[:-1]
    ):
        raise ValueError("invalid generated positions or completion boundary")
    labels = torch.tensor(a.labels, device=old.device)
    if not torch.isfinite(old.gather(1, labels[:, None])).all() or not torch.allclose(
        old.exp().sum(-1), torch.ones_like(old[:, 0])
    ):
        raise ValueError("disallowed token or unnormalized behavior")
    return labels


@torch.no_grad()
def record(
    logits: Tensor,
    allowed: Tensor,
    labels: tuple[int, ...],
    *,
    temperature: float,
    eos: int,
    stop: str,
) -> Action:
    """Freeze the actual sampling distribution before any parameter change."""
    a = Action(tuple(labels), temperature, eos, stop, log_policy(logits, allowed, temperature))
    _validate(a)
    return a


@dataclass(frozen=True)
class Score:
    loss: Tensor
    ratios: list[float]
    kl: float
    entropy: float
    clip_fraction: float


def score(
    actions: Sequence[Action],
    logits: Tensor,
    advantage: float,
    *,
    clip: float = 0.2,
    beta: float = 0.0,
) -> Score:
    """One trajectory contributes one mean over stochastic generated tokens.

    Average these losses uniformly within each qualified group, then over groups.
    Only the loss retains gradients. Clip fraction measures active clipping.
    """
    if (
        not actions
        or not math.isfinite(advantage)
        or not 0 < clip < 1
        or not math.isfinite(beta)
        or beta < 0
        or logits.ndim != 2
        or sum(len(a.labels) for a in actions) != len(logits)
        or any(a.behavior.shape != (len(a.labels), logits.size(1)) for a in actions)
    ):
        raise ValueError("invalid trajectory, advantage or loss settings")
    labels = torch.cat([_validate(a) for a in actions])
    old = torch.cat([a.behavior for a in actions])
    support = torch.isfinite(old)
    free = support.sum(-1) > 1
    if not free.any():
        raise ValueError("no stochastic decisions")
    now = torch.cat(
        [
            log_policy(chunk, torch.isfinite(a.behavior), a.temperature)
            for a, chunk in zip(
                actions, logits.split([len(a.labels) for a in actions]), strict=True
            )
        ]
    )
    # Clear both masked log probabilities before subtraction to avoid -inf - -inf.
    delta = now.masked_fill(~support, 0) - old.masked_fill(~support, 0)
    ratio = delta.gather(1, labels[:, None]).flatten()[free].exp()
    if not torch.isfinite(ratio).all() or not (ratio > 0).all():
        raise ValueError("ratio overflow or underflow")
    raw = ratio * advantage
    clipped = ratio.clamp(1 - clip, 1 + clip) * advantage
    probability = now.exp()
    kl = (probability * delta).sum(-1)[free].mean()
    entropy = -(probability * now.masked_fill(~support, 0)).sum(-1)[free].mean()
    loss = -torch.minimum(raw, clipped).mean() + beta * kl
    if not torch.isfinite(torch.stack((loss, kl, entropy))).all():
        raise ValueError("nonfinite objective")
    return Score(
        loss,
        ratio.detach().tolist(),
        kl.item(),
        entropy.item(),
        (clipped < raw).double().mean().item(),
    )
