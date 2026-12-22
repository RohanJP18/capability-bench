from experiments.full_application_rl import core as c
from experiments.full_application_rl import policy as p


class Tok:
    def apply_chat_template(self, history, **kwargs):
        return [ord(x) for x in " ".join(r["content"] for r in history)]


def test_context():
    e = c.reset(c.Public("hello", {"worker.py": "a" * 2300}, [], []), 3)
    for _i in range(8):
        e.step("read worker.py")
    s = "".join(map(chr, p.observe(Tok(), e)))
    assert len(s) <= p.WIDTH and "hello" in s and "Commands remaining: 4" in s
    assert "expected" not in s


def test_no_learning():
    assert len(p.POLICIES) == 13
    assert len(set(p.POLICIES)) == 13
    assert p.POLICIES[0] == ("base", 0)
    assert len(p.verify()) == 12


def test_fake():
    e = c.reset(c.Public("sample", {"worker.py": "foo"}, [], []), 1)
    p.transition(e, dict(action="submit", generated=2, prefix=[1], label=[2, 3], rng=0))
    assert e.done and e.log[-1]["generated"] == 2
    assert e.log[-1]["label"] == [2, 3]
