import copy
import os

import pytest

from experiments.full_application_rl import sandbox
from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.v10 import quality
from experiments.full_application_rl.v10 import sampler as s


def test_schedule_matches():
    jobs = s.schedule()
    assert len(jobs) == 72 and len({j["job"] for j in jobs}) == 72
    cells = {}
    for j in jobs:
        assert (j["turns"], j["seconds"], j["grammar"]) == (24, 300, False)
        assert len(j["ids"]) == 4
        for slot, task in enumerate(j["ids"]):
            cells.setdefault((j["panel"], task), []).append((j["policy"], slot, j["rng"]))
    assert len(cells) == 48
    for values in cells.values():
        assert len(set(x[0] for x in values)) == 6 and len(values) == 6
        assert len({x[1:] for x in values}) == 1


def test_action_selection_only_public():
    for family in quality.FAMILIES:
        for idx in range(12):
            public = factory.expose(quality.get(family, idx))
            actions = s.intervention(public)
            assert actions[0] == "read worker.py" and actions[-1] == "test"
            assert actions[1].startswith("edit worker.py ")
            assert actions == s.intervention(copy.deepcopy(public))


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="Docker")
@pytest.mark.parametrize("family", ["parcel", "quota"])
def test_setup_and_budget(family, monkeypatch):
    monkeypatch.setattr(sandbox, "ROOT", s.ROOT)
    t = quality.get(family, 7)
    record = s.setup(t)
    assert record["log"][-1]["status"] == "candidate_exit"
    e = s.begin(t, 4, record, None)
    assert e.observation().endswith("remaining: 24")
    assert e.tokens == 0 and e.files != e.start.files
    for _ in range(23):
        e.step("ls", 1)
    assert not e.done
    e.step("submit", 1)
    assert e.done and e.reason == "submitted"
    trial = s.student_record(e, "key", record)
    assert len(trial["log"]) == 24 and trial["tokens"] == 24
    assert trial["log"][0]["action"] == "ls"
    bad = copy.deepcopy(record)
    bad["log"][1]["action"] = "ls"
    with pytest.raises(ValueError):
        s.begin(t, 4, bad, None)


def test_independent_resets():
    t = quality.get("quota", 4)
    a, b = (s.begin(t, 100, None, None) for _ in range(2))
    a.step("edit worker.py 1 import json as j", 7)
    assert a.files != b.files and len(b.log) == 0
    assert b.files == factory.expose(t).files
    for _ in range(12):
        b.step("", 170)
    assert b.tokens == 2040 and b.reason == "token_limit"


def test_late_action_never_applied():
    t = [quality.get("parcel", 2)]
    cfg = s.schedule()[0]
    calls = iter([0, 0, 301, 302, 303, 304])

    def late(*args):
        return [dict(action="submit", generated=2)]

    eps, times, late_records, _ = s.rollout(
        t, cfg, {}, None, late, lambda *x: None, lambda: next(calls)
    )
    assert eps[0].reason == "agent_deadline" and not eps[0].log
    assert not times and len(late_records) == 1


def test_scripted_submission():
    t = quality.get("quota", 0)
    stats = []

    def submit(*args):
        return [dict(action="submit", generated=2)]

    eps, ticks, late, elapsed = s.rollout(
        [t], s.schedule()[0], {}, None, submit, lambda *args: stats.append(args)
    )
    assert eps[0].reason == "submitted" and not late and len(ticks) == len(stats) == 1
    assert eps[0].tokens == 2 and elapsed >= 0
