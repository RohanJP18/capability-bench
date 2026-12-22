import pytest

from experiments.full_application_rl.v9 import metrics as m


def pair(vals):
    return [
        dict(
            task=str(i),
            family="a" if i < 2 else "b",
            reward=x,
            submitted=bool(x),
            submitted_changed=bool(x),
        )
        for i, x in enumerate(vals)
    ]


def test_paired_by_family():
    a, b = pair([1, 1, 0, None]), pair([0, 0, 1, 0])
    ev = m.diff(a, b, "reward")
    assert ev["delta"] == 0 and ev["wins"] == 2 and ev["losses"] == 1
    assert ev["bounds"] == [0.25, 0.5]
    assert m.diff(pair([1, 1, None, None]), b, "reward")["delta"] is None
    with pytest.raises(ValueError):
        m.diff(a, b[:3], "reward")
    with pytest.raises(ValueError):
        m.diff(a, [b[0]] + b[:-1], "reward")
    assert m.diff(a, b, "submitted_changed")["n"] == 4
    a[-1]["submitted_changed"] = None
    assert m.diff(a, b, "submitted_changed")["n"] == 3


def test_recovery():
    assert m.recovery(["invalid", "invalid", "read", "invalid"]) == dict(
        after_error=2, recovered=1, ever_recovered=True
    )
    assert m.recovery(["invalid"])["recovered"] == 0
    assert not m.recovery(["invalid", "candidate_exit"])["ever_recovered"]


def test_cell():
    rows = [
        dict(
            task=str(i),
            reward=k,
            terminal="submitted",
            result="mismatch",
            commands={"invalid": 2},
            tokens=9,
            turns=4,
            edits=1,
            targets=0,
            reads=1,
            tests=0,
            caps=0,
            after_error=1,
            recovered=0,
            ever_recovered=False,
            first_valid=False,
            submitted=True,
            submitted_changed=True,
        )
        for i, k in enumerate([0, 1, None])
    ]
    cell = m.summary(rows)
    assert cell["pass1"] == 0.5 and cell["scored"] == 2 and cell["solved"] == 1
    assert cell["submitted_changed"] == 3 and cell["bounds"] == [1 / 3, 2 / 3]
    assert cell["invalid"] == 6
