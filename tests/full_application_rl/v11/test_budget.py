from collections import Counter

from experiments.full_application_rl import core
from experiments.full_application_rl.v11 import budget as b


def test_design():
    jobs = b.jobs()
    assert len(jobs) == len(set(x["name"] for x in jobs)) == 60
    assert len({x["index"] for x in jobs}) == 6
    assert set(Counter(x["index"] for x in jobs).values()) == {10}
    assert jobs == b.jobs()
    assert len([x for x in jobs if x["baseline"]]) == 12


def test_limited():
    e = b.Original(core.Public("a", {"worker.py": "a=0\n"}, [1], [0]), 0, 2, 10, None)
    assert e.step("1", "patch []", 1)["status"] == "invalid"
    assert e.step("2", "undo", 1)["reason"] == "turn_limit"
    assert "patch [" not in e.observe(len)[0].split("Turn 1")[0]


def test_fake():
    j = b.jobs()[0]
    t = b.tasks.build(j["index"])
    name, good, bad, _ = t["edits"][0]
    n = b.tasks.public(t).files[name].splitlines().index(bad) + 1
    replies = [f"edit {name} {n} {good.strip()}", "submit"]

    def fake(prompt, keys, cap):
        return dict(
            prefix=[1],
            elapsed=0.1,
            rows=[dict(text=replies.pop(0), complete=True, tokens=[1], rng=keys[0])],
        )

    e, log, error = b.episode(j, fake, len)
    assert e.snapshot().files() == t["files"] and e.reason == "submitted" and not error
    assert len(log) == 2


def test_timeout():
    def missing(*_):
        raise TimeoutError

    e, log, reason = b.episode(b.jobs()[0], missing, len)
    assert e.reason == "cancelled" and not log and reason == "TimeoutError"


def test_missing_eos():
    def missing(prompt, keys, cap):
        return dict(
            prefix=[1],
            elapsed=0.1,
            rows=[dict(text="submit", complete=False, tokens=[2] * cap, rng=keys[0])],
        )

    e, log, reason = b.episode(b.jobs()[0], missing, len)
    assert e.reason == "token_limit" and not reason
    assert all(r["status"] == "invalid" for r in e.history)
