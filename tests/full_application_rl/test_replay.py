import pytest

from experiments.full_application_rl import replay as r
from experiments.full_application_rl.core import Public, reset
from experiments.full_application_rl.pilot import record
from experiments.full_application_rl.policy import transition


class Tok:
    eos_token_id = 2

    def decode(self, a, skip_special_tokens):
        return "".join(chr(x) for x in a if x != 2)

    def apply_chat_template(self, memory, **kw):
        return [1, len(memory), 3]


def create():
    view = Public("A", {"f.py": "a\n"}, [1], [2])
    e = reset(view, 0, lambda *args: dict(status="executed", output="1\n"))
    for j, a in enumerate(("test", "```sh\nread f.py\n```", "edit f.py 1 b", "submit")):
        transition(
            e,
            dict(
                action=a,
                response=a,
                complete=True,
                label=list(map(ord, a)) + [2],
                prefix=[1, j * 2 + 1, 3],
                rng=42 + j,
                slot=0,
                generated=len(a) + 1,
            ),
        )
    return view, record(e, "student")


def test_replay():
    v, x = create()
    e, info = r.verify_episode(v, x, 42, [0] * 4, Tok())
    assert (
        e.submit() == {"f.py": "b\n"}
        and info["files_read"] == ["f.py"]
        and info["public_executed"] == 1
    )
    assert info["files_edited"] == ["f.py"]


@pytest.mark.parametrize(
    "k,v",
    [
        ("rng", 3),
        ("slot", 5),
        ("output", "pass"),
        ("label", [2]),
        ("prefix", [1]),
        ("generated", 123),
        ("complete", False),
        ("action", "diff"),
        ("after", "invalid"),
    ],
)
def test_event_tampering(k, v):
    t, x = create()
    x["log"][0][k] = v
    with pytest.raises(ValueError):
        r.verify_episode(t, x, 42, [0] * 4, Tok())


def test_deadline_alignment():
    class Db:
        def get(self, k):
            return [None, 1, 1, 1, 1]

    data = dict(
        rows=[dict(log=[], reason="agent_deadline")] + [dict(log=[1], reason="submitted")] * 4,
        metrics=dict(elapsed=330, timing=[dict(active=4)]),
    )
    with pytest.raises(ValueError):
        r.slots(Db(), "fake", data)


def test_deadline():
    t, x = create()
    x["reason"] = "agent_deadline"
    with pytest.raises(ValueError):
        r.verify_episode(t, x, 42, [0] * 4, Tok())


def test_opaque_exec():
    t, x = create()
    x["log"][1]["status"] = "executed"
    with pytest.raises(ValueError):
        r.verify_episode(t, x, 42, [0] * 4, Tok())
