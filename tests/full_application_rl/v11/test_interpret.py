import pytest

from experiments.full_application_rl.v11 import interpret as i


def test_joint_exhaustion():
    assert i.exhausted(dict(remaining_tokens=0, remaining_turns=0)) == (True, True)
    assert i.exhausted(dict(remaining_tokens=0, remaining_turns=1)) == (False, True)


def test_missing_probe():
    with pytest.raises(ValueError):
        i.probe_report([])


def test_quantile():
    assert i.quantiles(list(range(1, 101))) == dict(p50=50, p95=95, p99=99)
