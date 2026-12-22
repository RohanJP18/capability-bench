import pytest

from experiments.full_application_rl import core, pilot, policy
from experiments.full_application_rl.v9 import audit as a


def test_refuse_non_submission():
    t = a.f.get("inventory", 1)
    e = a.trial.Episode(a.f.expose(t), 1, None, 12)
    e.reason = "agent_deadline"
    with pytest.raises(ValueError):
        a.outcome(t, e, dict(reward=1, reason="pass"), None)
    a.outcome(t, e, dict(reward=0, reason="agent_deadline"), None)
    with pytest.raises(ValueError):
        a.outcome(t, e, dict(reward=None, reason="agent_deadline"), None)


def test_replay_null():
    t = a.f.get("pipeline", 1)
    e = core.reset(a.f.expose(t), 10, lambda *args: dict(status="infrastructure", output="no"))
    event = dict(
        action="test",
        response="test",
        prefix=[3],
        label=[4, 5],
        generated=2,
        complete=True,
        slot=0,
        rng=10,
    )
    policy.transition(e, event)
    r = pilot.record(e, "row")
    r["policy"] = "initial"
    r["split"] = "train"
    a.check_training_row(t, r, 10, [0], None)
    r["reward"] = 0
    with pytest.raises(ValueError):
        a.check_training_row(t, r, 10, [0], None)


def test_tail_token_cap():
    t = a.f.get("inventory", 1)
    e = a.trial.Episode(a.f.expose(t), 10, None, 24)
    for _ in range(12):
        e.step("x", 165)
    event = dict(
        action="",
        response="incomplete",
        prefix=[3],
        label=[4] * 60,
        generated=60,
        complete=False,
        slot=0,
        rng=10,
    )
    a.decision(e, event, 10, 0, False, None)
    event["label"].pop()
    event["generated"] = 59
    with pytest.raises(ValueError):
        a.decision(e, event, 10, 0, False, None)


def test_stats_order():
    cfg = {
        "job": "example",
        "ids": ["inventory-001"],
        "grammar": False,
        "rng": 900,
        "turns": 12,
        "seconds": 300,
        "phase": "dev",
        "policy": "base",
    }
    t = a.f.get("inventory", 1)
    e = a.trial.Episode(a.f.expose(t), 900, None, 12)
    k = dict(
        action="submit",
        response="submit",
        label=[1],
        prefix=[2],
        generated=1,
        complete=True,
        slot=0,
        rng=900,
    )
    event = policy.transition(e, k)
    stats = dict(turn=0, pack=0, indices=[0], limit=170, elapsed=1.0, generation=0.9, tools=0.1)

    class Mock:
        def get(self, k):
            return dict(timing=stats, events=[event])

    data = dict(
        config=cfg,
        stats=[stats],
        late=[],
        seconds=1.0,
        rows=[dict(trial=pilot.record(e, "example-inventory-001"))],
    )
    assert a.rebuild(Mock(), cfg, data, [t], None)[0].reason == "submitted"
    stats["indices"] = [1]
    with pytest.raises(ValueError):
        a.rebuild(Mock(), cfg, data, [t], None)
