"""Deterministic staged execution and binary variance for H14."""

from fractions import Fraction

from . import digest, key, need, require

STAGES = 5
ATTEMPTS = 6


def allocations(value, count):
    require(type(value) is int and value >= count, "each stage needs a positive budget")
    each, extra = divmod(value, count)
    return [each + (i < extra) for i in range(count)]


def presentations(requests, arm, seconds, calls):
    require(
        len(requests) == STAGES and all(type(s) is str and s.strip() for s in requests),
        "five requests required",
    )
    require(arm in {"whole", "staged"}, "unknown arm")
    counts = STAGES if arm == "staged" else 1
    for i, (time, turns) in enumerate(
        zip(allocations(seconds, counts), allocations(calls, counts), strict=True)
    ):
        end = i if arm == "staged" else STAGES - 1
        prompt = "\n\n".join(f"Request {j + 1}\n{r}" for j, r in enumerate(requests[: end + 1]))
        if arm == "staged":
            prompt += "\n\nImplement the latest request and preserve all prior requirements."
        yield end, prompt, dict(seconds=time, calls=turns)


def fingerprint(files):
    return key("h14/tree", {path: digest(body) for path, body in files.items()})


def transition(stage, before, after, outcomes, prior):
    require(after is None or after.keys() == before.keys(), "workspace inventory changed")
    require(
        outcomes is None
        or after is not None
        and outcomes
        and all(type(passes) is bool for passes in outcomes.values()),
        "invalid stage grade",
    )
    regressed = (
        []
        if outcomes is None
        else sorted(k for k, v in outcomes.items() if not v and prior.get(k) is True)
    )
    return dict(
        stage=stage + 1,
        parent=fingerprint(before),
        tree=fingerprint(after) if after is not None else None,
        changed=sorted(k for k in before if after is not None and before[k] != after[k]),
        checks=outcomes,
        reward=int(all(outcomes.values())) if outcomes is not None else None,
        regressed=regressed,
    )


def rollout(requests, starter, arm, seconds, calls, submit, grade):
    """Callback runner for staged and whole tasks. A grader outage cannot rewrite code."""
    code = dict(starter)
    results = []
    prior = {}
    for stage, prompt, budget in presentations(requests, arm, seconds, calls):
        proposed = submit(dict(code), prompt, budget)
        outcome = grade(stage, proposed) if proposed is not None else None
        results.append(transition(stage, code, proposed, outcome, prior))
        if proposed is None:
            break
        code = dict(proposed)
        prior = outcome if outcome is not None else prior
    return results


def dependency(collected, protected, novel, failed):
    """Seek a later test that fails when only its predecessor is removed."""
    need(protected and protected <= collected, "earlier checks lost")
    need(novel and novel <= collected and not novel & protected, "new check is not distinct")
    hits = novel & failed
    need(hits, "no later dependency witness")
    return hits


def aggregate(stages):
    if not stages:
        return dict(whole=None, final=None)
    rewards = [s["reward"] for s in stages]
    return dict(
        whole=int(all(rewards))
        if None not in rewards and stages[-1].get("stage") == STAGES
        else None,
        final=rewards[-1] if stages[-1].get("stage") == STAGES else None,
    )


def variance(rewards):
    require(all(r is None or type(r) is int and r in (0, 1) for r in rewards), "non-binary reward")
    if len(rewards) != ATTEMPTS or None in rewards:
        return None
    return Fraction(rewards.count(1) * rewards.count(0), ATTEMPTS**2)
