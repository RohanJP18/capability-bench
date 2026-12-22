import pytest

from experiments.coding_rl import source_run as sr
from experiments.coding_rl.contracts import Job


def test_no_edits():
    task = Job("billing", 2, "pilot", 0).build()
    message = sr.message(task["public"])
    assert task["public"]["starter"] in message
    assert "proposed edits" not in message and "suggestions" not in message
    assert '"new":' not in message
    task = Job("rack", 2, "pilot", 1).build()
    assert "proposed edits" not in sr.message(task["public"])


def test_format_limits():
    assert sr.extract('{"source":"print(1)"}') == "print(1)"
    assert sr.extract('{"source":"x","source":"y"}') is None
    assert sr.extract('{"source":2}') is None
    with pytest.raises(RuntimeError):
        sr.decode({"model": "drift"})
    with pytest.raises(RuntimeError):
        sr.decode(
            {"model": sr.live.RESOLVED, "usage": {"prompt_tokens": 2, "completion_tokens": 2050}}
        )
