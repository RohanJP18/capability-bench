from collections import Counter

import pytest

from experiments.full_application_rl import demos as d


def test_roster():
    ids = d.select()
    assert len(ids) == len(set(ids)) == 120
    assert Counter(a for a, i in ids) == {"scheduling": 40, "reconciliation": 40, "pipeline": 40}
    assert ids == d.select()
    with pytest.raises(ValueError):
        d.plan(d.f.get("cache", 42))


def test_replay():
    for name, idx in d.select()[::11]:
        t = d.f.get(name, idx)
        log = d.plan(t)
        assert len(log) == 10 and log[-1] == "submit"
        assert sum(a.startswith("edit ") for a in log) == 3
        assert sum(a.startswith("read ") for a in log) == 4
        ep = d.reset(d.f.expose(t), 0, lambda *_: dict(status="executed", output=""))
        for a in log:
            ep.step(a)
        assert ep.submit() == t["files"]
