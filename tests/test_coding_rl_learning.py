import random

import pytest

from experiments.coding_rl import learning as rl
from experiments.coding_rl.contracts import jobs
from experiments.coding_rl.environment import RepairEnv


def test_leave_one_out():
    assert rl.advantages([1, 1, 1, 1]) == [0] * 4
    assert rl.advantages([0, 0, 1, 0]) == pytest.approx([-1 / 3, -1 / 3, 1, -1 / 3])
    with pytest.raises(ValueError):
        rl.advantages([None, 0])


def test_no_public_labels():
    env = RepairEnv()
    for job in jobs("train", 6):
        view = env.reset(job)
        xs = rl.features(view)
        assert len(xs) == 4
        assert rl.probabilities({}, xs) == [0.5] * 4
        assert len(set(xs)) == 4
        assert all("mask" not in repr(x) for x in xs)


def test_positive_increases_chosen():
    xs = [(str(i),) for i in range(4)]
    w = {}
    rl.update(w, xs, [5, 10, 10], [1, 0, 0])
    p = rl.probabilities(w, xs)
    assert p[0] > 0.5 > p[1]
    assert p[2] > 0.5 > p[3]
    before = w.copy()
    rl.update(w, xs, [5, 5, 10], [0, 0, 0])
    assert before == w
    assert rl.sample(random.Random(88), [0, 1, 0, 1]) == 10


def test_learn_replicates(tmp_path):
    a = rl.run(tmp_path / "a", size=12, seeds=[4], eval_n=6)
    b = rl.run(tmp_path / "b", size=12, seeds=[4], eval_n=6)
    assert a == b
    assert a["train_rollouts"] == 96
    with pytest.raises(FileExistsError):
        rl.run(tmp_path / "b", size=12, seeds=[4], eval_n=6)
