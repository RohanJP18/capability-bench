import copy

import pytest

from experiments.full_application_rl.v10 import fit
from experiments.full_application_rl.v10.curriculum import ARMS, SEEDS


def test_matched_training_plan():
    items = [dict(family="scheduling", index=j) for j in range(96)]
    plans = fit.schedule(items)
    assert len(plans) == 6
    for i, seed in enumerate(SEEDS):
        pair = plans[2 * i : 2 * i + 2]
        assert [x["seed"] for x in pair] == [seed, seed]
        assert pair[0]["demo"] == pair[1]["demo"]
        assert {x["arm"] for x in pair} == set(ARMS)
        assert sorted(k for f, k in pair[0]["demo"]) == list(range(96))
    assert plans[0]["demo"] != plans[2]["demo"]


def test_microbatches():
    rows = [dict(label=[1] * (j + 1), prefix=[42]) for j in range(10)]
    groups = fit.chunks(rows)
    assert [len(g) for g in groups] == [2] * 5
    assert sum(groups, []) == rows
    with pytest.raises(ValueError):
        fit.chunks(rows[:-1])


def test_stats_bound_to_order_and_tokens():
    batch = [dict(id="sample", label=[1, 2])] * 10
    first = dict(id="sample", tokens=20, loss=1.1, norm=0.5)
    fit.validate_stats([first] * 96, [batch] * 96)
    for k, v in [("id", "wrong"), ("norm", -1), ("loss", float("nan")), ("tokens", 19)]:
        bad = copy.copy(first)
        bad[k] = v
        with pytest.raises(ValueError):
            fit.validate_stats([bad] + [first] * 95, [batch] * 96)
    with pytest.raises(ValueError):
        fit.validate_stats([first] * 95, [batch] * 95)


def test_profile_width_excludes_eos():
    assert fit.input_width([dict(prefix=[1, 2], label=[4, 5, 6]), dict(prefix=[2], label=[6])]) == 4


def test_stop_on_budget():
    with pytest.raises(TimeoutError):
        fit.reserve(0, 60)
