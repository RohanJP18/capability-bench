import pytest

from experiments.full_application_rl.v9 import train as t


def groups(patterns):
    return [
        dict(
            task="x" + str(i),
            group=[
                dict(
                    id=f"{i}-{j}",
                    policy="sft",
                    split="train",
                    prompt=f"p{i}",
                    log=[1],
                    reward=v,
                    reason="submitted",
                )
                for j, v in enumerate(p)
            ],
        )
        for i, p in enumerate(patterns)
    ]


def test_two_prompt_gate():
    good = [1, 0, 1, 0]
    no = [0, 0, 0, 0]
    rows = groups([good, no, no, no, no, no])
    assert not t.eligible(rows)
    rows = groups([good, no, no, no, no, good])
    assert t.eligible(rows) == [0, 5]
    rows[5]["group"][0]["reward"] = None
    assert not t.eligible(rows)
    rows[5]["task"] = rows[0]["task"]
    with pytest.raises(ValueError):
        t.eligible(rows)
    with pytest.raises(ValueError):
        t.eligible(rows[:3])


def test_exclude():
    rows = groups([[0, 0, 1, 0]] * 6)
    rows[0]["group"][0]["reason"] = "agent_deadline"
    assert t.eligible(rows) == [1, 2, 3, 4, 5]
    rows[1]["group"][1]["policy"] = "other"
    with pytest.raises(ValueError):
        t.eligible(rows)
