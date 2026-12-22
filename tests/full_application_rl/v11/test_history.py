"""Regression checks for the independent diagnostic replay."""

import json
import sqlite3

import pytest

from experiments.full_application_rl import core, sandbox
from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.store import Ledger
from experiments.full_application_rl.v9 import trial
from experiments.full_application_rl.v10 import quality, sampler


def test_unsafe_archive_is_refused_and_readonly_is_enforced(tmp_path):
    from experiments.full_application_rl.v11.history import archive

    with Ledger(tmp_path) as db:
        db.start("row", {})
        db.finish("row", {"ok": True})
    path = tmp_path / "jobs.sqlite-wal"
    path.write_bytes(b"in flight")
    with pytest.raises(ValueError, match="WAL"):
        with archive(tmp_path):
            pass
    path.write_bytes(b"")
    with archive(tmp_path) as db:
        assert db.get("row") == {"ok": True}
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            db.start("bad", {})


def test_replay_checks_hashes_and_excludes_setup_actions():
    from experiments.full_application_rl.v11.history import states

    task = quality.get("parcel", 0)
    public = factory.expose(task)

    def public_failure(files, cmd, requests):
        return dict(status="candidate_exit", output="SyntaxError")

    e = trial.Episode(public, 0, public_failure, 24)
    for action in sampler.intervention(public):
        e.step(action)
    setup = dict(id=task["id"], log=e.log.copy(), snapshot=core.digest(e.files))
    e = sampler.begin(task, 0, setup, None)
    e.step("edit worker.py 1 # changed")
    e.step("invalid")
    record = sampler.student_record(e, "test", setup)
    frames = list(states(task, record, 24, setup))
    assert [i for i, _ in frames] == [0, 1]
    assert core.digest(frames[0][1]) == setup["snapshot"]
    assert frames[1][1] == e.files
    record["log"][1]["after"] = "corrupt"
    with pytest.raises(ValueError, match="transition"):
        list(states(task, record, 24, setup))


def test_grade_identity_covers_executor_panel_answers_and_snapshot(monkeypatch):
    from experiments.full_application_rl.v11.history import identity

    task = factory.get("scheduling", 7)
    files = task["files"]
    key = identity(task, files)
    assert key["snapshot"] == core.digest(files)
    assert key["image"] == sandbox.IMAGE
    assert key["flags"] == sandbox.flags()
    assert key["comparator"] and key["version"]
    assert identity({**task, "expected": []}, files)["oracle"] != key["oracle"]
    assert identity({**task, "cases": []}, files)["panel"] != key["panel"]
    assert identity(task, {})["snapshot"] != key["snapshot"]
    monkeypatch.setattr(sandbox, "flags", lambda: ["different"])
    assert identity(task, files) != key


def test_mask_table_distinguishes_residual_and_repaired_faults():
    from experiments.full_application_rl.v11.history import masks

    table = list(masks())
    assert len(table) == 8
    assert table[2]["faults"] == ["bookings.py"]
    assert table[5]["faults"] == ["handoff.py", "placement.py"]
    assert table[5]["lines"]["bookings.py"] == "clear = slot.end + CLEAN"
    assert table[2]["lines"]["handoff.py"] == "ready = max(ready, slot.end + LAG)"


def test_docker_response_rejects_duplicate_keys_and_separates_infrastructure():
    from experiments.full_application_rl.v11.history import verdict

    out = verdict(0, b'{"x":0,"x":1}\n2\n', [{"x": 1}, 2])
    assert out["reason"] == "mismatch" and out["cases"] == [0, 1]
    assert verdict(20, b"", [0])["reward"] == 0
    assert verdict(21, b"", [0])["reason"] == "deadline"
    assert verdict(125, b"", [0])["reward"] is None
    assert verdict(0, b"1\n2\n3\n", [1, 2])["cases"] is None
    assert verdict(0, b"\xff", [1])["reward"] == 0


def test_stage_preserves_original_and_deduplicates_only_physical_grades(tmp_path):
    from experiments.full_application_rl.v11.history import grade_id, store

    task = factory.get("scheduling", 7)
    with store(tmp_path) as db:
        a = grade_id(db, task, task["files"])
        b = grade_id(db, task, task["files"])
        assert a == b
        assert db.execute("SELECT count(*) FROM states").fetchone()[0] == 1
        assert grade_id(db, task, factory.apply(task, 7)) != b
        proof = db.execute("SELECT identity FROM states WHERE id=?", (a,)).fetchone()[0]
        assert core.digest(json.loads(proof)) == a
