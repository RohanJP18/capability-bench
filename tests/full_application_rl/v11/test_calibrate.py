from collections import Counter

import pytest

from experiments.full_application_rl.v11 import calibrate as c
from experiments.full_application_rl.v11 import submission as s
from experiments.full_application_rl.v11 import tasks


def test_groups():
    p = c.groups()
    assert p == c.groups() and len({r["name"] for r in p}) == len(p) == 216
    assert sum(len(r["keys"]) for r in p) == 648
    assert Counter((r["policy"], r["mode"]) for r in p) == {
        (policy, m): n for policy, n in [("base", 48), ("clean-17", 24)] for m in s.MODES
    }
    for mode in s.MODES:
        assert (
            len(
                set(
                    key
                    for j in p
                    if j["policy"] == "base" and j["mode"] == mode
                    for key in j["keys"]
                )
            )
            == 192
        )


def test_tasks():
    for j in c.groups():
        t, v, menu, p = c.material(j)
        assert t["index"] < 24 and t["split"] == "development"
        if j["mode"] == "choice":
            assert menu[2] == s.options(t)
            ix = menu[2].index(t["edits"][0][1])
            assert s.apply(v, "choice", "ABCD"[ix], menu)[0] == t["files"]
        else:
            assert menu is None
    with pytest.raises(ValueError):
        c.material(dict(index=24, mode="open"))


def test_bad_sample():
    job = c.groups()[0]
    with pytest.raises(ValueError):
        c.validate(job, {"rows": []})


def test_strict():
    assert c.validate_admission({t["id"]: c.digest(t) for t in map(tasks.build, range(24))})
    with pytest.raises(ValueError):
        c.validate_admission({})
