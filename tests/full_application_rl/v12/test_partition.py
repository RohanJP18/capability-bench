import pytest

from experiments.full_application_rl.v12.partition import assignment, separate


def test_leakage():
    train = {"repo": "more", "id": "x", "prints": ["one"]}
    held = {"repo": "toolz", "id": "y", "prints": ["two"]}
    assert assignment("more") != assignment("toolz")
    assert len(separate([train, held])[0]) == 2
    assert separate([train, {**held, "prints": ["one"]}])[1] == ["x"]
    with pytest.raises(ValueError):
        separate([train, train])
