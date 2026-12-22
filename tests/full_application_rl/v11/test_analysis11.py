import pytest

from experiments.full_application_rl.v11 import analysis as a


def test_grouping():
    assert a.window([1, 0, 1, 1])["mixed"] is True
    assert a.window([1, 1, 1, 1])["any4"] is True
    assert not a.window([1, 1, 1, 1])["mixed"]
    zero = a.window([0] * 4)
    assert not zero["any4"] and zero["wilson"][1] > 0
    m = a.window([1, None, 1, None])
    assert m["bounds"] == [0.5, 1] and m["mixed"] is None and m["any4"] is None
    assert a.window([None] * 4)["wilson"] is None
    with pytest.raises(ValueError):
        a.window([1, 1, 1])
    with pytest.raises(ValueError):
        a.window([1, 0, 2, 1])


def test_invalid_promotion():
    yes = dict(mixed=True)
    no = dict(mixed=False)
    assert a.confirm(yes, yes, [1, 1])
    assert not a.confirm(yes, no, [1])
    assert not a.confirm(yes, yes, [1, None])
    assert not a.confirm(yes, yes, [1, 0])
    assert not a.confirm(yes, yes, [])


def test_cluster():
    out = a.paired({"a": [0.25, 0.25], "b": [-0.25, 0]})
    assert out["mean"] == 0.0625
    assert out["ci"][0] <= out["mean"] <= out["ci"][1]
    assert a.paired({"a": [0] * 4})["ci"] is None
    assert a.paired({"a": [1, None]})["mean"] is None
