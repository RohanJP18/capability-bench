"""Integration checks for the agent boundary and quality gates."""

import json
import sqlite3

import pytest

from experiments.coding_rl import analysis, contracts, environment, runner, validation


@pytest.mark.parametrize("family", ["rack", "billing"])
def test_lifecycle(family):
    job = contracts.Job(family, 2, "development", 4)
    env = environment.RepairEnv()
    p = env.reset(job)
    assert set(p) == {"instruction", "starter", "edits", "example"}
    p.clear()
    assert env.step({"apply": []}).reward == 0
    with pytest.raises(RuntimeError):
        env.step({"apply": []})
    task = job.build()
    a = job.module.audit(task)
    assert a["ok"] and a["mask"].bit_count() == 2
    assert validation.inspect_job(job, True)["ok"]
    assert env.reset(job) == job.build()["public"]
    assert env.step(contracts.action(a["mask"])).reward == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"apply": [True]},
        {"apply": [0, 0]},
        {"apply": [4]},
        {"apply": [-1]},
        {"apply": [], "a": 1},
        None,
        4,
        "x",
    ],
)
def test_bad(bad):
    assert contracts.parse(bad) is None


def test_splits():
    assert len({contracts.Job("rack", i, "development", 0).seed for i in [1, 2, 3]}) == 3
    assert len({contracts.Job("rack", 1, n, 0).seed for n in contracts.SPLITS}) == len(
        contracts.SPLITS
    )
    with pytest.raises(ValueError):
        contracts.Job("rack", 4, "development", 0)


def test_reward_distribution():
    rows = [
        {"task": "a", "reward": 1},
        {"task": "a", "reward": 1},
        {"task": "b", "reward": 0},
        {"task": "b", "reward": 0},
        {"task": "c", "reward": None},
    ]
    r = analysis.metrics(rows, 2)
    assert r["pass1"] == 0.5 and r["mixed"] == 0 and r["excluded"] == 1
    rows[0]["reward"] = 0
    rows[2]["reward"] = 1
    r = analysis.metrics(rows, 2)
    assert r["mixed"] == 1 and r["pass1"] == 0.5 and r["pass_at_group"] == 1


def test_checkpoint(tmp_path):
    folder = tmp_path / "run"
    r = runner.validate(folder, 6, 1)
    assert r["accepted"] == 6
    assert r["swept"] == 6
    assert runner.validate(folder, 6, 1)["replayed"] == 6
    with pytest.raises(ValueError):
        runner.validate(folder, 7, 1)
    with sqlite3.connect(folder / "tasks.sqlite3") as con:
        assert con.execute("pragma integrity_check").fetchone() == ("ok",)
        assert con.execute("select count(*) from tasks").fetchone()[0] == 6
    assert json.loads((folder / "validation.json").read_text())["accepted"] == 6
    with sqlite3.connect(folder / "tasks.sqlite3") as con:
        con.execute("update tasks set status=0 where idx=0")
    with pytest.raises(ValueError):
        runner.validate(folder, 6, 1)
