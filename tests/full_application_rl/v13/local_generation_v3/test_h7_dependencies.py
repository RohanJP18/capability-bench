import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_dependencies as group


def test_selected_tests_cannot_change():
    a = b"def test_old():\n    check()\n"
    b = b"def test_new():\n    second()\n"
    assert group.augment(a, a, b + a, ["test_old"]) == b + a
    for new in (b, b + a.replace(b"check()", b"pass"), b + a + a):
        with pytest.raises(Reject):
            group.augment(a, a, new, ["test_old"])
    with pytest.raises(Reject):
        group.augment(a, b, b + a, ["test_old"])


def test_retained_native_contracts():
    for i in (1, 2):
        assert set(group.choose(i)) < set(group.choose(i + 1))
    assert all("spy" not in x for x in group.choose(3))
    with pytest.raises(Reject):
        group.choose(4)
