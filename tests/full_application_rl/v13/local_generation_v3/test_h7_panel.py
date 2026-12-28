"""Ensure discovery and development scores never masquerade as held-out claims."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    key,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_panel as panel
from experiments.full_application_rl.v13.local_generation_v3 import h7_trials as trial


def example(i):
    return trial.Case(
        f"project{i // 2}",
        key("id", i),
        f"mechanism{i % 5}",
        {"main.py": str(i).encode()},
        ["first", "next", "last"],
        lambda *a: None,
        cost="timing" if i == 0 else "",
        grader_id=key("grade", i),
    )


def test_no_refill_or_duplicate_credit():
    cases = [example(i) for i in range(20)]
    assert not panel.assess(cases)["gaps"]
    assert panel.assess(cases[:4])["gaps"]
    cases[3].files = cases[4].files
    with pytest.raises(Reject, match="starter"):
        panel.assess(cases)
    with pytest.raises(Reject):
        panel.assess([cases[2], cases[2]])


def test_research_pilot_is_not_a_calibration_panel(tmp_path):
    cases = [example(1)]
    with pytest.raises(Hold):
        panel.freeze(tmp_path, cases)
    assert not (tmp_path / "panel.sqlite").exists()


def test_freeze_precedes_runs_and_cannot_change(tmp_path):
    cases = [example(i) for i in range(20)]
    study = panel.freeze(tmp_path, cases)
    assert len(study["primary"]) == 100
    assert len(study["comparison"]) == 105
    assert study == panel.freeze(tmp_path, cases)
    cases[-1].stages[-1] = "changed"
    with pytest.raises(Reject):
        panel.freeze(tmp_path, cases)


def test_concentrated_sources_and_missing_mechanisms():
    cases = [example(i) for i in range(20)]
    for case in cases:
        case.origin = "same"
        case.mechanism = "same"
    check = panel.assess(cases)
    assert len(check["gaps"]) >= 2
    assert not check["ready"]


def test_protect_previous_calibration_families(tmp_path):
    cases = [example(i) for i in range(20)]
    with pytest.raises(Reject):
        panel.freeze(tmp_path, cases, phase="confirmation", exposed={"project0"})
    with pytest.raises(Hold):
        panel.freeze(tmp_path, cases, phase="confirmation")


def test_inventory_applies_cap_before_any_scores():
    from tools import lg3_h7_panel as run

    cases = [example(i) for i in range(20)]
    extra = example(20)
    extra.origin = "project0"
    eligible, report = run.inventory([*cases, extra])
    assert eligible == cases
    assert report["validated"] == 21 and report["ready"]
    assert report["omitted"] == {"family_cap": 1}
    assert "main.py" not in repr(report) and "timing" not in repr(report)
    with pytest.raises(Reject):
        run.inventory([cases[0], cases[0]])


def test_no_synthetic_calibration_or_underfilled_dispatch(tmp_path):
    from tools import lg3_h7_panel as run

    with pytest.raises(Hold):
        run.run_panel(tmp_path, [example(1)], "calibration", lambda *a: pytest.fail("dispatched"))
    assert not tmp_path.joinpath("calibration").exists()


def test_unseen_family_confirmation_requires_previous_exposure_list(tmp_path):
    from tools import lg3_h7_panel as run

    with pytest.raises(Hold, match="calibration"):
        run.run_panel(tmp_path, [example(i) for i in range(20)], "confirmation", None)


def test_pending_proof_retains_other_sources(monkeypatch):
    from tools import lg3_h7_panel as run

    def pending():
        raise FileNotFoundError("sealed proof not present")

    case = example(2)
    monkeypatch.setattr(run, "sources", lambda: {"a": pending, "b": lambda: [case]})
    assert run.collect() == ([case], ["a"])


def test_rounds_preserve_all_keys_and_isolate_timing(tmp_path):
    cases = [example(i) for i in range(20)]
    study = panel.freeze(tmp_path, cases)
    waves = panel.schedule(study, cases, 3)
    all_plans = study["primary"] + study["comparison"]
    assert sorted(key("plan", p) for wave in waves for p in wave) == sorted(
        key("plan", p) for p in all_plans
    )
    for wave in waves:
        assert 1 <= len(wave) <= 3 and len({p["origin"] for p in wave}) == len(wave)
        if any(p["task"] == cases[0].task_id for p in wave):
            assert len(wave) == 1
    assert panel.workload(study) == dict(primary=100, comparison=105, stages=415, receipts=830)
    with pytest.raises(Reject):
        panel.schedule(study, cases, 0)


def test_resource_admission_fails_before_launch(tmp_path):
    from tools import lg3_h7_panel as run

    with pytest.raises(Hold):
        run.capacity(tmp_path, 20, free=1)
    assert not list(tmp_path.iterdir())
    run.capacity(tmp_path, 20, free=4 << 30)


def test_progress_preserves_absent_in_flight_and_unverified(tmp_path):
    import sqlite3

    from experiments.full_application_rl.v13.local_generation_v3 import encode

    frozen = panel.freeze(tmp_path, [example(i) for i in range(20)])
    info = panel.progress(tmp_path)
    assert info["absent"] == 415 and not (tmp_path / "trials.sqlite").exists()
    assert not info["verified"]
    first = frozen["primary"][0]
    with sqlite3.connect(tmp_path / "trials.sqlite") as db:
        db.execute("create table stages(id text,header blob,body blob,checksum text)")
        db.execute(
            "insert into stages values(?,?,NULL,NULL)",
            (trial.key("h7-slot", [first, 1]), encode(dict(plan=first, stage=1))),
        )
    status = panel.progress(tmp_path)
    assert status["reserved"] == 1 and status["absent"] == 414
    with sqlite3.connect(tmp_path / "trials.sqlite") as db:
        db.execute("update stages set body=?,checksum=?", (b"{}", "tampered"))
    with pytest.raises(Reject):
        panel.progress(tmp_path)


def test_reproduce_named_diagnostics_without_dispatch(tmp_path, monkeypatch):
    from tools import lg3_h7_panel as run

    items = [example(i) for i in range(6)]
    for index, origin in enumerate(
        (
            "hukkin/tomli",
            "tkem/cachetools",
            "tkem/cachetools",
            "pytest-dev/iniconfig",
            "dateutil/dateutil",
            "other",
        )
    ):
        items[index].origin = origin
        items[index].cost = "time" if index in (1, 2) else ""
    items[1].kind = "performance"
    items[1].stages = ["optimize"]
    baseline = example(100)
    monkeypatch.setattr(run.runner, "baseline", lambda: baseline)
    calls = []

    def observe(folder, case, arm, draw, solver):
        assert solver is None
        calls.append((case.task_id, arm))

    monkeypatch.setattr(trial, "perform", observe)
    monkeypatch.setattr(trial, "report", lambda rows: len(rows))
    assert run.diagnostics(tmp_path, items) == 10
    assert (items[5].task_id, "C") not in calls
    assert (items[2].task_id, "B") not in calls
    with pytest.raises(Hold):
        run.diagnostics(tmp_path, items[:-2])


def crashed(root, case, terminal=False):
    def crash(files, prompt, ns, directory):
        directory.mkdir()
        raw = b'{"type":"thread.started"}\n{"type":"turn.started"}\n'
        if terminal:
            raw += b'{"type":"turn.completed"}\n'
        (directory / "events.jsonl").write_bytes(raw)
        raise RuntimeError("interruption")

    with pytest.raises(RuntimeError, match="interruption"):
        trial.perform(root, case, "C", 1, crash, phase="calibration")


def test_audited_interruption_never_reissued_or_graded(tmp_path):
    import sqlite3

    cases = [example(i) for i in range(20)]
    study = panel.freeze(tmp_path, cases)
    crashed(tmp_path, cases[1])
    with pytest.raises(Hold, match="reserved"):
        trial.perform(tmp_path, cases[1], "C", 1, None, phase="calibration")
    status = panel.progress(tmp_path)
    slot = key("h7-slot", [study["primary"][5], 1])
    assert status["reservations"] == [slot]
    with pytest.raises(Reject):
        panel.interrupt(tmp_path, [key("wrong", 0)])
    with panel.exclusive(tmp_path), pytest.raises(Hold):
        panel.interrupt(tmp_path, [slot])
    panel.interrupt(tmp_path, [slot])
    with sqlite3.connect(tmp_path / "trials.sqlite") as db:
        assert db.execute("select body,checksum from stages").fetchall() == [(None, None)]
    status = panel.progress(tmp_path)
    assert not status["reserved"] and status["interrupted"] == 1 and status["withheld"] == 2
    assert status["absent"] == 412 and status["receipts"] == status["primary_finished"] == 0
    with pytest.raises(Reject):
        panel.interrupt(tmp_path, [slot])
    row = trial.perform(tmp_path, cases[1], "C", 1, lambda *a: pytest.fail(), phase="calibration")
    assert row["outcome"] == "interrupted" and row["elapsed_ns"] is None
    assert len(row["stages"]) == 1 and not row["stages"][0]["grades"]
    report = trial.report([row])["advanced"]
    assert report["metrics"]["valid"] == 0 and not report["complete"]
    assert report["metrics"]["times_s"] == []
    (tmp_path / slot / "events.jsonl").write_bytes(b"")
    with pytest.raises(Reject):
        trial.perform(tmp_path, cases[1], "C", 1, None, phase="calibration")


def test_interruption_cannot_discard_completed_turn_or_partial_batch(tmp_path):
    cases = [example(i) for i in range(20)]
    panel.freeze(tmp_path, cases)
    crashed(tmp_path, cases[1])
    crashed(tmp_path, cases[2], terminal=True)
    reserved = panel.progress(tmp_path)["reservations"]
    with pytest.raises(Reject):
        panel.interrupt(tmp_path, reserved[:1])
    with pytest.raises(Reject, match="turn"):
        panel.interrupt(tmp_path, reserved)
    assert panel.progress(tmp_path)["reserved"] == 2


def test_checkpoint_is_readonly_and_never_counts_missing_work(tmp_path):
    cases = [example(i) for i in range(20)]
    panel.freeze(tmp_path, cases)
    crashed(tmp_path, cases[1])
    path = tmp_path / "trials.sqlite"
    before = path.stat().st_mtime_ns
    report = panel.checkpoint(tmp_path, cases)
    assert report["primary"]["valid"] == 0 and report["pending"] == dict(
        primary=100, comparison=105
    )
    assert path.stat().st_mtime_ns == before
    panel.interrupt(tmp_path, panel.progress(tmp_path)["reservations"])
    report = panel.checkpoint(tmp_path, cases)
    assert report["pending"]["primary"] == 99 and report["primary"]["outcomes"] == {
        "interrupted": 1
    }
    assert report["receipts"] == report["observed_stages"] == 0
    assert "incomplete_evidence" in report["unreachable"]
    assert not report["qualified"]
    cases[1].stages[0] = "different"
    with pytest.raises(Reject):
        panel.checkpoint(tmp_path, cases)


def test_mathematical_limits_respect_denominator_and_even_median():
    metrics = dict(attempts=50, valid=50, solved=40, times_s=[470] * 50)
    assert not panel.unreachable(metrics, 100)
    metrics.update(attempts=51, valid=51, solved=41, times_s=[470] * 51)
    assert set(panel.unreachable(metrics, 100)) == {"above_success_band", "short_median"}
    metrics.update(attempts=80, valid=80, solved=0, times_s=[500] * 80)
    assert not panel.unreachable(metrics, 100)
    metrics.update(attempts=81, valid=81, solved=0, times_s=[901] * 81)
    assert set(panel.unreachable(metrics, 100)) == {"below_success_band", "long_median"}


def test_follow_up_pilot_freezes_all_mates_and_rejects_reuse(tmp_path):
    from tools import lg3_h7_panel as run

    cases = [example(i) for i in (2, 4, 6)]
    plan = run.pilot_manifest(tmp_path, cases, [])
    assert [r["arm"] for r in plan] == ["B", "C"] * 3
    assert all(r["phase"] == "smoke" and r["draw"] == 1 for r in plan)
    assert run.pilot_manifest(tmp_path, cases, [], replay=True) == plan
    with pytest.raises(Reject):
        run.pilot_manifest(tmp_path, cases[::-1], [])
    with pytest.raises(Reject):
        run.pilot_manifest(tmp_path, cases, [cases[0]])
    with pytest.raises(Reject):
        run.pilot_manifest(tmp_path, [*cases[:2], cases[1]], [])
    with pytest.raises(Hold):
        run.pilot_manifest(tmp_path / "absent", cases, [], replay=True)
    assert not (tmp_path / "absent").exists()


def test_no_later_dispatch_or_removed_reservation_after_seal(tmp_path):
    import sqlite3

    from experiments.full_application_rl.v13.local_generation_v3 import encode

    cases = [example(i) for i in range(20)]
    frozen = panel.freeze(tmp_path, cases)
    plan = frozen["primary"][5]
    crashed(tmp_path, cases[1])
    panel.interrupt(tmp_path, panel.progress(tmp_path)["reservations"])
    with sqlite3.connect(tmp_path / "trials.sqlite") as db:
        db.execute(
            "insert into stages(id,header) values(?,?)",
            (key("h7-slot", [plan, 2]), encode(dict(plan=plan, stage=2))),
        )
    with pytest.raises(Reject):
        panel.checkpoint(tmp_path, cases)
    with sqlite3.connect(tmp_path / "trials.sqlite") as db:
        db.execute("delete from stages")
    for check in (lambda: panel.progress(tmp_path), lambda: panel.checkpoint(tmp_path, cases)):
        with pytest.raises(Reject):
            check()
