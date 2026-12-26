"""Check that local discovery can continue without rerunning a capped sample."""

import sqlite3
from contextlib import closing

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, digest, encode
from tools import lg3_h_backlog as backlog


def survey(db):
    db.execute("CREATE TABLE probes(id TEXT PRIMARY KEY,body BLOB,checksum TEXT)")
    rows = []
    for i, (origin, split, result) in enumerate(
        [
            ("a", "unrelated_edits", None),
            ("a", "exact", "reference_failed"),
            ("b", "missing_mirror", None),
            ("c", "exact", "joint_and_isolated"),
            ("a", "exact", None),
            ("c", "exact", None),
        ]
    ):
        item = dict(task_id=str(i), origin=origin, candidate_index=i, split=split)
        if result:
            item["state"] = result
        raw = encode(item)
        db.execute("INSERT INTO probes VALUES(?,?,?)", (str(i), raw, digest(raw)))
        rows.append(
            dict(
                item,
                production_file_count=1,
                analysis=dict(function_count=2, possible_calls=[["f", "g"]]),
                changed_test_case_count=2,
            )
        )
    db.commit()
    return rows


def test_keep_original_order_and_reject_changed_variants():
    with closing(sqlite3.connect(":memory:")) as db:
        rows = survey(db)
        assert list(backlog.pending(rows, db)) == ["4", "5"]
        db.execute("UPDATE probes SET checksum='incorrect' WHERE id='3'")
        with pytest.raises(Reject, match="damaged probe"):
            backlog.pending(rows, db)
    expected = dict(trees=["a", "b", "c", "d"])
    with pytest.raises(Reject, match="changed split"):
        backlog.check(dict(state="passed", trees=["a", "b", "X", "d"]), expected)


def test_no_extra_execution_on_resume(tmp_path, monkeypatch):
    with closing(sqlite3.connect(tmp_path / "jobs.sqlite")) as db:
        rows = survey(db)
    out = tmp_path / "new"
    monkeypatch.setattr(backlog, "_pool", lambda _: (rows, dict(stream="same")))
    monkeypatch.setattr(
        backlog.functions,
        "run",
        lambda *_: dict(resumed=6, nominated=6, profile="same", policy="code", decisions="prior"),
    )
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(backlog, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(backlog, "probe", lambda row: dict(row, state="reference_failed"))
    first = backlog.run(None, tmp_path, out, 2)
    assert first["nominated"] == 2 and first["admitted"] == 0
    monkeypatch.setattr(backlog, "probe", lambda _: pytest.fail("repeated execution"))
    replay = backlog.run(None, tmp_path, out, 1)
    assert replay["resumed"] == 2 and replay["decisions"] == first["decisions"]
    with closing(sqlite3.connect(out / "jobs.sqlite")) as db:
        db.execute("UPDATE probes SET checksum='incorrect' WHERE id='4'")
        db.commit()
    with pytest.raises(Reject, match="damaged result"):
        backlog.run(None, tmp_path, out, 1)


def test_remaining_batch_only_visits_untested_exact_splits(monkeypatch):
    from contextlib import nullcontext

    from tools import lg3_h_remaining as remaining

    rows = [dict(origin="a", candidate_index=i, task_id=str(i)) for i in range(4)]
    items = [
        dict(rows[0], split="ambiguous_definition"),
        dict(rows[1], split="exact", state="reference_failed"),
        dict(rows[2], split="unrelated_edits"),
        dict(rows[3], split="exact", trees=["unchanged"]),
    ]
    jobs = remaining.pending(rows, items)
    assert jobs == [(rows[3], items[3])]
    with pytest.raises(Reject, match="order"):
        remaining.pending(rows, list(reversed(items)))
    with pytest.raises(Reject, match="first probe"):
        remaining.pending(rows, items[:-1] + [dict(items[-1], state="again")])
    monkeypatch.setattr(remaining.recovery, "project_history", lambda *_: nullcontext())
    monkeypatch.setattr(backlog, "probe", lambda row: dict(items[3], trees=["other"], state="pass"))
    with pytest.raises(Reject, match="changed split"):
        remaining.project(({}, jobs))
