import pytest

from experiments.full_application_rl.v11 import calibrate as c
from experiments.full_application_rl.v11 import scoring as g
from experiments.full_application_rl.v11 import submission as s


def test_completeness(monkeypatch):
    j = next(j for j in c.groups() if j["mode"] == "open")
    task, view, _, _ = c.material(j)
    name, n = s.location(task, view)
    response = f"submit {name} {n} {task['edits'][0][1].strip()}"

    def grade(task, seed, files, status):
        return dict(
            official=int(files == task["files"] and status == "submitted"),
            contract_key=s.key(task, seed, files),
        )

    monkeypatch.setattr(s, "grade", grade)
    for completed in (True, False):
        r = g.score(j, dict(text=response, complete=completed))
        assert r["primary"]["official"] == int(completed)
        assert bool(r["secondary"]) == completed


def test_no_wrong_key():
    j = c.groups()[0]
    with pytest.raises(ValueError):
        g.lock_check(j, dict(primary={}, secondary={}, prompts={}))
