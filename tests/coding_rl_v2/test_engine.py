import sqlite3

import pytest

from experiments.coding_rl_v2 import engine as e


def test_lineages_and_hashes():
    rows = list(e.proposals(10000, 19))
    assert len(rows) == 10000 and len({r["id"] for r in rows}) == 10000
    assert len({(r["family"], r["variant"], r["level"]) for r in rows[:48]}) == 48
    assert len({r["seed"] for r in rows}) == 10000
    assert {r["split"] for r in rows} == {"dev", "validation", "confirmation", "test"}
    assert e.canonical({"x.py": "x=3; print(x)"}) == e.canonical({"x.py": "y=3; print(y)"})
    assert e.canonical({"x.py": "x=3; print(x)"}) != e.canonical({"x.py": "x=4; print(x)"})
    assert list(e.proposals(7, 19)) == rows[:7]
    with pytest.raises(ValueError):
        list(e.proposals(-1, 12))


def test_controls():
    a = dict(
        ok=True,
        interaction=True,
        reasons=[],
        compared=6,
        witnesses={"p": 0, "q": 1},
        masks={"0": [], "1": [0, 2], "2": [1, 2], "3": [0, 1]},
    )
    assert e.cover(a["masks"]) == [0, 1]
    assert not e.reject(a, ["p", "q"])
    for bad in [
        dict(masks={}),
        dict(masks={**a["masks"], "0": [0]}),
        dict(witnesses={}),
        dict(ok=False),
        dict(interaction=False),
        dict(compared=0),
    ]:
        assert e.reject({**a, **bad}, ["p", "q"])
    assert e.reject(a, ["p"])
    with pytest.raises(ValueError):
        e.cover({"0": [], "1": []})


def test_resume(tmp_path):
    path = tmp_path / "x.sqlite"
    with e.ledger(path, 100, 17) as db:
        to_do = list(e.queue(db, 10))
        assert len(to_do) == 10
        task = to_do[0]
        result = {"status": "excluded", "reasons": ["example"]}
        e.record(db, task, result, 0.5)
    with e.ledger(path, 100, 17) as db:
        assert list(e.queue(db, 10)) == to_do[1:]
        with pytest.raises(sqlite3.IntegrityError):
            e.record(db, task, result, 1.0)
    with pytest.raises(ValueError), e.ledger(path, 110, 17):
        pass
    with sqlite3.connect(path) as db:
        db.execute("UPDATE audits SET body='{}'")
    with pytest.raises(ValueError), e.ledger(path, 100, 17):
        pass
