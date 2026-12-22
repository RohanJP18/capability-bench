import pytest

from experiments.full_application_rl import evidence as ev
from experiments.full_application_rl.core import digest, reset
from experiments.full_application_rl.generation import factory as f
from experiments.full_application_rl.pilot import record


def test_gate_for_null():
    t = f.get("workflow", 8)
    e = reset(f.expose(t), 0)
    e.reason = "infrastructure"
    r = record(e, "a")
    g = dict(row=digest(r), reward=None, reason="infrastructure")
    ev.outcome(None, t, r, e, g, False)
    g["reward"] = 0
    with pytest.raises(ValueError):
        ev.outcome(None, t, r, e, g, False)


def test_case_join():
    t = f.get("cache", 8)
    e = reset(f.expose(t), 0)
    e.step("submit")
    r = record(e, "b")
    flags = [0] + [1] * (len(t["cases"]) - 1)

    class Fake:
        def get(self, key):
            return dict(records=[dict(mask=7, cases=flags)])

    g = dict(
        row=digest(r),
        reward=0,
        reason="mismatch",
        cases=flags,
        key=ev.dataset.key(t, e.files),
        exit=0,
        case_transitions=ev.validation.changes(flags, flags),
    )
    ev.outcome(Fake(), t, r, e, g, False)
    g["case_transitions"]["repairs"] = 1
    with pytest.raises(ValueError):
        ev.outcome(Fake(), t, r, e, g, False)


def test_readonly(tmp_path):
    with ev.Ledger(tmp_path) as db:
        db.start("example", {"seed": 1})
        db.finish("example", {"x": 16})
    with ev.Archive(tmp_path) as db:
        assert db.get("example") == {"x": 16}
        ev.config(db, "example", dict(seed=1))
        with pytest.raises(ValueError):
            ev.config(db, "example", dict(seed=2))
        with pytest.raises(ev.sqlite3.OperationalError):
            db.start("other", {})
