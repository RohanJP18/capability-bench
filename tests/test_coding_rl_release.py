import pytest

from experiments import verify_coding_rl as release
from experiments.coding_rl.contracts import Job, digest, encode


def test_reject_counterfeit_trace():
    job = Job("rack", 1, "pilot", 2)
    task = job.build()
    card = {
        "job": dict(family="rack", level=1, split="pilot", index=2),
        "task": digest(task),
        "public": digest(task["public"]),
    }
    row = {
        "task": card["task"],
        "reward": 0,
        "reason": "incorrect",
        "response": encode({"apply": []}),
    }
    release.check_edit(card, row)
    with pytest.raises(ValueError):
        release.check_edit(card, {**row, "reward": 1})


def test_bad_file(tmp_path):
    (tmp_path / "one").write_text("wrong")
    with pytest.raises(ValueError):
        release.integrity(tmp_path, {"one": "a" * 64})
    with pytest.raises(ValueError):
        release.integrity(tmp_path, {"../other": "a" * 64})
