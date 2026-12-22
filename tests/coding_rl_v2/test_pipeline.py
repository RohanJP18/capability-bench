import json

import pytest

from experiments.coding_rl_v2 import engine as e
from experiments.coding_rl_v2 import pipeline as p
from experiments.coding_rl_v2 import quality as q
from experiments.coding_rl_v2.package import tree_hash


def test_run_and_resume(tmp_path):
    result = p.generate(tmp_path, 12, 12, 271828, 2)
    assert result["evaluated"] == 12 and result["decisions"]["selected"] == 2
    assert result["decisions"]["rejected"] >= 4
    repeated = p.generate(tmp_path, 12, 12, 271828, 1)
    assert repeated["new"] == 0
    assert repeated["manifest"] == result["manifest"]
    assert json.loads((tmp_path / "build.json").read_text())["manifest"] == result["manifest"]
    with pytest.raises(ValueError):
        p.generate(tmp_path, 12, 13, 271828, 2)
    with pytest.raises(ValueError):
        p.generate(tmp_path, 12, 12, 999, 2)
    assert p.freeze(tmp_path)[0]["job"]["id"] == 0
    with pytest.raises(FileExistsError):
        p.freeze(tmp_path)
    assert sorted(q.name for q in (tmp_path / "release/tasks").iterdir()) == ["task-1", "task-2"]
    rows = p.read(tmp_path / "frozen.json")
    q.validate(tmp_path, rows)
    with pytest.raises(ValueError):
        q.validate(tmp_path, [rows[0], dict(rows[1], name="task-1")])
    task = tmp_path / "release/tasks/task-2"
    (task / "instruction.md").write_text("different ticket")
    with pytest.raises(ValueError):
        q.validate(tmp_path, [rows[0], dict(rows[1], tree=tree_hash(task))])


def test_reject_split_collision():
    rows = [dict(job=j, result=e.evaluate(j)[1]) for j in e.proposals(2, 271828)]
    rows.append(
        dict(
            job={**rows[0]["job"], "id": 30, "variant": 5, "split": "validation"},
            result=rows[0]["result"],
        )
    )
    with pytest.raises(ValueError):
        e.select(rows)


def test_hard_exclusions():
    with pytest.raises(ValueError):
        list(e.parallel([], 0))
    with pytest.raises(ValueError):
        e.module(dict(family="data", split="dev", variant=6))
