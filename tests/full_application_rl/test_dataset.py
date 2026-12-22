import pytest

from experiments.full_application_rl import dataset as d
from experiments.full_application_rl import demos
from experiments.full_application_rl.core import reset

from .test_replay import Tok


class Encoder(Tok):
    def encode(self, text, add_special_tokens=False):
        return list(map(ord, text))


def fixture():
    t = d.f.get("scheduling", 1)
    e = reset(d.f.expose(t), 8257, lambda *a: dict(status="executed", output="1\n"))
    for a in demos.plan(t):
        e.step(a)
    return t, dict(
        id=t["id"],
        public=d.digest(vars(e.start)),
        kind="scripted_reference",
        split="train",
        log=e.log,
        grade=dict(reward=1, key=d.key(t, e.submit()), cases=[1] * len(t["cases"])),
    )


def test_assistant_labels():
    t, r = fixture()
    data = d.encode(t, r, Encoder())
    assert len(data) == 10
    for j, x in enumerate(data):
        assert x["prefix"] == [1, j * 2 + 1, 3]
        assert set(x) == {"id", "turn", "prefix", "label"}
        assert x["label"][-1] == 2
        assert Encoder().decode(x["label"], True) == r["log"][j]["action"]
    with pytest.raises(ValueError):
        d.encode(d.f.get("inventory", 3), r, Encoder())


def test_grade_identity():
    t, r = fixture()
    r["grade"]["key"] = None
    with pytest.raises(ValueError):
        d.encode(t, r, Encoder())
    t, r = fixture()
    r["log"][0]["action"] = "read foo.py"
    with pytest.raises(ValueError):
        d.encode(t, r, Encoder())


def test_group_gate():
    def group(rewards):
        return [
            dict(id=f"trial{i}", prompt="g", policy="p", split="train", reward=v)
            for i, v in enumerate(rewards)
        ]

    assert d.usable(group([0, 1, 1, 0]))
    assert not d.usable(group([0, 0, 0, 0]))
    assert not d.usable(group([0, 1, None, 0]))
    for k, v in [("policy", "q"), ("split", "dev"), ("prompt", "h"), ("id", "trial2")]:
        rows = group([0, 1, 1, 0])
        rows[0][k] = v
        with pytest.raises(ValueError):
            d.usable(rows)
