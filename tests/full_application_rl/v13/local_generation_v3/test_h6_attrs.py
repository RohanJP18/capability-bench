"""Boundary checks for the follow-up attrs development task."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from tools import lg3_h_attrs as attrs


def task():
    paths = [attrs.MAKE, attrs.SETTERS]
    starter = {p: b"starter" for p in paths}
    starter["tests/test_case.py"] = b"protected"
    return dict(
        task_id=attrs.TASK,
        prompt="old",
        source=dict(
            roots=["src"],
            production_paths=paths,
            origin="python-attrs/attrs",
            acceptance_test_paths=["tests/test_case.py"],
        ),
        starter_files=starter,
        starter_modes={p: "100644" for p in starter},
        reference_files={
            attrs.MAKE: b"working",
            attrs.SETTERS: b"return c(new_value, instance, attrib)",
        },
    )


def test_attrs_masks_and_shortcut():
    t = task()
    design = attrs.design(t)
    start, producer, consumer, full = attrs.h5_validation.mask_files(t, design)
    assert producer[attrs.MAKE] == full[attrs.MAKE]
    assert consumer[attrs.MAKE] == start[attrs.MAKE]
    assert producer[attrs.SETTERS] == start[attrs.SETTERS]
    assert consumer[attrs.SETTERS] == full[attrs.SETTERS]
    shortcut = attrs.h5_validation.overlay(t, design["shortcut"])
    assert shortcut not in (start, producer, consumer, full)
    assert all(
        row["tests/test_case.py"] == b"protected"
        for row in [start, producer, consumer, full, shortcut]
    )


def test_attrs_cannot_use_a_foreign_or_changed_repair():
    t = task()
    with pytest.raises(Reject):
        attrs.design(dict(t, task_id="a" * 64))
    t["reference_files"][attrs.SETTERS] = b"unexpected"
    with pytest.raises(Reject, match="unexpected conversion"):
        attrs.design(t)


def test_no_protected_inputs_in_preview(tmp_path, monkeypatch):
    t = task()
    monkeypatch.setattr(attrs.h5_discovery, "hydrate", lambda _: t)
    dest = tmp_path / "preview"
    attrs.preview(dest)
    assert sorted(str(p.relative_to(dest).as_posix()) for p in dest.rglob("*") if p.is_file()) == [
        "TASK.md",
        attrs.MAKE,
        attrs.SETTERS,
    ]
    assert "1200 seconds" in (dest / "TASK.md").read_text()
    assert all((dest / p).read_bytes() == b"starter" for p in t["source"]["production_paths"])
    with pytest.raises(FileExistsError):
        attrs.preview(dest)


def test_only_a_verified_advanced_case_can_enter_the_diagnostic(monkeypatch):
    from tools import lg3_h_attrs_diagnostic as diagnostic

    for decision, tier in [("reference_failed", None), ("verified_controls", "core")]:
        controls = dict(result=dict(state=decision, tier=tier))
        monkeypatch.setattr(attrs, "run", lambda *args, value=controls: value)
        with pytest.raises(Reject, match="controls unavailable"):
            diagnostic.prepare(None, None, None)


def test_solver_jobs_are_frozen_before_launch_and_cannot_be_overwritten(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    from tools import lg3_h_attrs_diagnostic as diagnostic

    public = {"task_id": attrs.TASK}
    plan = {"draws": 5, "plan_id": "test"}
    root = tmp_path / "diagnostic"
    monkeypatch.setattr(diagnostic.cli, "check_cli", lambda: None)

    def observe(visible, folder, draw):
        assert visible == public
        with closing(sqlite3.connect(folder / "jobs.sqlite")) as db:
            assert db.execute("select draw,plan from jobs order by draw").fetchall() == [
                (k, "test") for k in range(5)
            ]
        return dict(draw=draw)

    monkeypatch.setattr(diagnostic.wrapper, "launch", observe)
    diagnostic.launch(public, plan, root)
    with pytest.raises(FileExistsError):
        diagnostic.launch(public, plan, root)
    with closing(sqlite3.connect(root / "jobs.sqlite")) as db:
        assert db.execute("select count(body) from jobs").fetchone() == (5,)


def test_replay_never_reruns_a_missing_grade(tmp_path, monkeypatch):
    from tools import lg3_h_attrs_diagnostic as diagnostic

    monkeypatch.setattr(attrs.h5_validation, "suite_id", lambda *args: "tests")
    missing = tmp_path / "grade"
    with pytest.raises(FileNotFoundError):
        diagnostic.grade(task(), {}, {}, missing, {}, True)
    assert not missing.exists()
