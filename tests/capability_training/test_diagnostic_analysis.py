import pytest

from experiments.capability_training.evaluation.diagnostics import summarize


def test_diagnostic_denominators():
    attempts = [
        dict(answer=dict(completed=True), record=dict(status=x, reward=y))
        for x, y in [("invalid_action", 0), ("graded", 0), ("graded", 1)]
    ]
    attempts.append(dict(answer=None, record=dict(status="TimeoutError", reward=None)))
    assert summarize(attempts) == dict(
        requests=4, complete=3, graded=2, invalid_action=1, unscored=1, passed=1, failed=2
    )
    with pytest.raises(ValueError):
        summarize(attempts + [dict(answer=None, record=None)])
