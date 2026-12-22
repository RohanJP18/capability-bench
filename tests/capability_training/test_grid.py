import pytest

from experiments.capability_training.evaluation import run as ev
from experiments.capability_training.generation import tasks


def test_grid():
    holdout = ev.split(tasks())
    assert len(holdout) == 40
    grid = ev.batches(holdout)
    assert len(grid) == 130
    assert (
        len({(a, s, t["id"], i) for a, s, b, group in grid for t in group for i in range(5)})
        == 2600
    )
    assert len({ev.seed(b) for a, s, b, group in grid}) == 10
    for bad in (tasks()[:-1], tasks() + [holdout[0]], tasks() + [dict(holdout[0], split="dev")]):
        with pytest.raises(ValueError):
            ev.split(bad)


def test_provenance():
    group = ev.split(tasks())[:4]
    vals = [
        dict(
            id=t["id"],
            repo=t["repo"],
            draw=d,
            rng=ev.seed(0),
            prefix=[0, 2],
            prompt_hash=ev.digest([0, 2]),
            label=[3],
            text="",
            line="",
            complete=True,
        )
        for t in group
        for d in range(5)
    ]
    ev.check_raw(vals, group, 0, 3)
    for k, v in {
        "draw": 3,
        "repo": "no",
        "rng": 32,
        "prefix": [],
        "label": [],
        "complete": False,
    }.items():
        with pytest.raises(ValueError):
            ev.check_raw([dict(vals[0], **{k: v})] + vals[1:], group, 0, 3)
