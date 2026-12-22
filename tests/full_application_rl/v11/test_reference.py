import pytest

from experiments.full_application_rl.v11 import calibrate as c
from experiments.full_application_rl.v11 import reference as ref


def test_qualitative_review():
    j = next(j for j in c.groups() if j["mode"] == "open")
    t, v, _, q = c.material(j)
    item = dict(ticket=j["index"], prompt=q)
    with pytest.raises(ValueError):
        ref.apply(dict(item, prompt="other"), "pass")
    assert ref.apply(item, "")[1] == v.files
    assert ref.apply(item, "")[2] == "invalid"
