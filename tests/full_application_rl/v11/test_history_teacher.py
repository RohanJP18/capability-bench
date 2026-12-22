"""Teacher labels are conditional on a real V9 train-only policy prefix."""

import pytest

from experiments.full_application_rl import core
from experiments.full_application_rl.generation import factory


def test_teacher_keeps_valid_progress_and_restores_newly_broken_line():
    from experiments.full_application_rl.v11.history_teacher import corrections

    task = factory.get("scheduling", 7)
    e = core.reset(factory.expose(task), 0)
    e.step("edit handoff.py 10 ready = max(ready, slot.end + LAG)")
    e.step("edit worker.py 1 import nonsense")
    steps = corrections(task, e.files)
    assert len(steps) == 3
    assert all("handoff.py" not in cmd for cmd in steps)
    assert any(cmd.startswith("edit worker.py 1 ") for cmd in steps)
    for cmd in steps:
        assert e.step(cmd)["status"] == "edited"
    assert e.files == task["files"]


def test_holdout_and_edited_prefix_are_rejected_before_building_labels():
    from experiments.full_application_rl.v11.history_teacher import prefix

    task = factory.get("workflow", 1)
    with pytest.raises(ValueError, match="train"):
        prefix(task, {}, 2)
    task = factory.get("scheduling", 7)
    e = core.reset(factory.expose(task), 0)
    e.step("invalid")
    e.step("submit")
    data = dict(
        split="train", reward=0, id="group-17-2-1", log=e.log, prompt=core.digest(vars(e.start))
    )
    data["log"][0]["after"] = "forged"
    with pytest.raises(ValueError, match="transition"):
        prefix(task, data, 1)


def test_teacher_will_not_continue_a_terminal_or_successful_policy_run():
    from experiments.full_application_rl.v11.history_teacher import prefix

    task = factory.get("pipeline", 1)
    e = core.reset(factory.expose(task), 0)
    e.step("read worker.py")
    e.step("submit")
    data = dict(
        split="train", reward=0, id="group-17-2-1", log=e.log, prompt=core.digest(vars(e.start))
    )
    with pytest.raises(ValueError, match="prefix"):
        prefix(task, data, 2)
    data["reward"] = 1
    with pytest.raises(ValueError, match="failed"):
        prefix(task, data, 1)
