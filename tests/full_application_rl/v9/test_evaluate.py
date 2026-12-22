from collections import Counter

from experiments.full_application_rl import catalog
from experiments.full_application_rl.v9 import evaluate as e


def decisions():
    return [dict(seed=i, sft=str(i)) for i in (17, 29, 43)]


def test_schedule():
    d = decisions()
    meta = catalog.read()
    jobs = e.schedule(meta, d)
    assert jobs == e.schedule(meta, d)
    assert len(jobs) == len({j["job"] for j in jobs}) == 49
    assert Counter(j["phase"] for j in jobs for _ in j["ids"]) == dict(dev=128, clock=9, test=32)
    dev = [r for r in jobs if r["phase"] == "dev"]
    assert len({(tuple(r["ids"]), r["rng"]) for r in dev}) == 2
    assert all(r["seconds"] == 300 for r in dev)
    clocks = [r for r in jobs if r["phase"] == "clock"]
    assert len({r["ids"][0] for r in clocks}) == 3
    assert {r["ids"][0] for r in clocks}.isdisjoint({i for r in dev for i in r["ids"]})
    for i in range(0, 9, 3):
        chunk = clocks[i : i + 3]
        assert len({r["rng"] for r in chunk}) == 1
        assert {r["seconds"] for r in chunk} == {300, 600, 1200}
    test = [r for r in jobs if r["phase"] == "test"]
    assert len({i for r in test for i in r["ids"]}) == 8
    assert not any(
        int(i.split("-")[-1]) in (0, 7, 8, 40, 83, 121, 159) for r in test for i in r["ids"]
    )
    d[0].update(relative="result", eligible=[2, 3])
    jobs = e.schedule(meta, d)
    assert len(jobs) == 51
    assert all(j["phase"] == "test" for j in jobs if j["policy"].startswith("relative"))


def test_recheck_gate():
    import pytest

    g = [
        dict(
            task=str(j),
            group=[
                dict(
                    id=f"{j}-{i}",
                    policy="x",
                    split="train",
                    prompt=str(j),
                    log=[{}],
                    reward=int(i == 0 and j < 2),
                    reason="submitted",
                )
                for i in range(4)
            ],
        )
        for j in range(6)
    ]
    row = dict(seed=17, sft="x", eligible=[0, 1], mixed=[0, 1], relative="y")
    e.check_gate(g, row, "x")
    with pytest.raises(ValueError):
        e.check_gate(g, row, "z")
    del row["relative"]
    with pytest.raises(ValueError):
        e.check_gate(g, row, "x")
