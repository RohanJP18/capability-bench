import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_calendar as dates
from experiments.full_application_rl.v13.local_generation_v3 import h7_projection as project


def test_cumulative_native_selection_uses_new_historical_cases():
    assert len(dates.choose(1)) == 2
    assert dates.choose(2)[:2] == dates.choose(1)
    assert dates.choose(3)[:3] == dates.choose(2)
    assert len(dates.choose(3)) == 5
    with pytest.raises(Reject):
        dates.choose(0)


def test_no_substitution_of_native_behavior_between_fixes():
    before = b"def test_current():\n    assert something()\n"
    after = b"def test_next():\n    assert new()\n" + before
    assert project.advance(before, before, after) == after
    with pytest.raises(Reject):
        project.advance(before, b"changed unrelated", after)
    with pytest.raises(Reject):
        project.advance(before, before, b"def test_current():\n    assert True\n")
