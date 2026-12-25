import pytest

from experiments.full_application_rl.v12.evaluation import select, summarize, validate_submission


def test_worker_pool():
    from concurrent.futures import ThreadPoolExecutor

    from experiments.full_application_rl.v12.evaluation import bounded

    with ThreadPoolExecutor(2) as pool:
        assert sorted(bounded(pool, abs, [-4, -2, -1])) == [(-4, 4), (-2, 2), (-1, 1)]


def test_pairs():
    ids = ["x", "y"]
    rows = [
        dict(task=i, policy=p, reward=int(p == "search"), status="graded")
        for i in ids
        for p in ("nop", "search")
    ]
    assert summarize(ids, rows)["wins"] == 2
    assert summarize(ids, rows[:-1])["incomplete"] == 1
    with pytest.raises(ValueError):
        summarize(ids, rows + rows[:1])
    assert (
        summarize(
            ids, [*rows[:-1], dict(task="y", policy="search", status="infrastructure", reward=None)]
        )["wins"]
        == 1
    )


def test_scope():
    with pytest.raises(ValueError):
        validate_submission(["a.py"], {"b.py": "print('hi')"})
    with pytest.raises(ValueError):
        validate_submission(["a.py"], {"a.py": "("})
    assert select([], 5) == []
