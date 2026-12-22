from experiments import coding_rl_diagnosis as d
from experiments.coding_rl.contracts import Job, encode


def test_targeted_repair_only():
    assert d.patch('x = solve(obj["request"])') == "x = solve(obj)"
    assert d.patch('x = solve(req["request"])') == "x = solve(req)"
    assert d.patch('print(row["request"])') == 'print(row["request"])'
    assert d.patch("print(solve(row))") == "print(solve(row))"


def test_wire():
    for family in ("rack", "billing"):
        v = Job(family, 1, "pilot", 0).build()["public"]
        p = d.wire_message(v)
        example = v["example"]
        assert (
            "stdin\n"
            + encode(example["request"])
            + "\nExpected stdout\n"
            + encode(example["answer"])
            in p
        )
        assert "suggestions" not in p and encode(example) not in p


def test_relabel():
    from experiments.coding_rl_wire import relabel

    t = Job("rack", 2, "pilot", 1)
    card = {
        "task": d.digest(t.build()),
        "job": {"family": "rack", "level": 2, "split": "pilot", "index": 1},
        "prompt": "before",
    }
    assert relabel(card) == {**card, "prompt": d.wire_message(t.build()["public"])}
    assert card["prompt"] == "before"
