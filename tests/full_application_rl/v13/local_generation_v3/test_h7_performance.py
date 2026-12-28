"""Arm D. Only deterministic synthetic receipts run in this process."""

import json
import sqlite3
from contextlib import closing

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_performance as perf
from tools import lg3_h7_performance as cli


def test_margin_variance_and_invalid_measurements():
    assert perf.decision([10, 11, 12, 15, 80], 20) == "pass"
    assert perf.decision([1, 23, 24, 25, 26], 20) == "slow"
    for samples in ([20] * 5, [18] * 5, [22] * 5, [1, 1, 2, 10, 11], [5] * 4, [True] * 5):
        assert perf.decision(samples, 20) == "hold"


def native(wrong=False):
    tests = ["test_h7_rr.py::test_choice", "tests/test_rr.py::test_existing"]
    return dict(
        collected=tests,
        passed=tests[int(wrong) :],
        failed=tests[: int(wrong)],
        call_failures=tests[: int(wrong)],
        exit_code=int(wrong),
        output="",
    )


def measure(ns=10):
    return {name: dict(samples_ns=[ns] * 55, verified=56) for name in perf.CELLS}


def test_interleaved_blocks_and_every_raw_sample_are_required():
    values = [10, 11, 12, 13, 14] * 11
    assert perf.samples(values) == [10, 11, 12, 13, 14]
    # A host spike in one round does not discard any workload cell.
    assert perf.samples([100] * 5 + values[5:]) == values[:5]
    for bad in (values[:-1], values + [10], [False] + values[1:], [0] + values[1:]):
        with pytest.raises(Hold):
            perf.samples(bad)


def test_correctness_precedes_timing_and_no_cell_can_be_dropped():
    inventory = native()["collected"]
    limits = dict.fromkeys(perf.CELLS, 20)
    assert perf.evaluate(native(), measure(), inventory, limits)["cost"] == "pass"
    assert perf.evaluate(native(), measure(50), inventory, limits)["cost"] == "slow"
    wrong = perf.evaluate(native(True), {}, inventory, limits)
    assert not all(wrong["checks"].values()) and wrong["cost"] != "pass"
    for change in (dict(passed=[]), dict(exit_code=2), dict(collected=inventory[:1])):
        with pytest.raises(Hold):
            perf.evaluate(dict(native(), **change), measure(), inventory, limits)
    incorrect = measure()
    incorrect[next(iter(incorrect))]["verified"] = 55
    assert not all(perf.evaluate(native(), incorrect, inventory, limits)["checks"].values())
    with pytest.raises(Hold):
        perf.evaluate(native(), {}, inventory, limits)
    with pytest.raises(Hold):
        perf.evaluate(native(), measure(20), inventory, limits)


def test_control_limits_reject_unstable_references_and_a_slow_alternative():
    ref = measure()
    limits = perf.limits([ref, measure(12)])
    assert limits == dict.fromkeys(perf.CELLS, 48)
    with pytest.raises(Hold):
        perf.limits([ref, measure(24)])
    with pytest.raises(Hold):
        perf.limits([ref])
    with pytest.raises(Hold):
        perf.limits([ref, {}])


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    folder = tmp_path / "private"
    trees = {name: {"src/cachetools/a.py": name.encode()} for name in perf.CONTROLS}
    plan = dict(
        controls=trees,
        suite={"test_h7_rr.py": b"private"},
        args=["test_h7_rr.py"],
        manifest=dict(origin="tkem/cachetools", image="test", candidate_index=2032),
    )
    monkeypatch.setattr(cli, "plan", lambda: plan)
    monkeypatch.setattr(perf.sandbox, "image_id", lambda: "test")
    calls = []

    def guest(files, script, args, timeout):
        assert files["test_h7_rr.py"] == b"private"
        role = files["src/cachetools/a.py"].decode()
        calls.append(role)
        wrong = role == "wrong"
        samples = {} if wrong else measure(100 if role in ("starter", "slow") else 10)
        return "H5OUTPUT" + json.dumps(native(wrong)) + "\nH7OUTPUT" + json.dumps(samples)

    monkeypatch.setattr(perf.sandbox, "run", guest)
    return folder, plan, calls


def test_offline_replay_is_not_a_fresh_grade_and_public_projection_is_narrow(prepared, monkeypatch):
    folder, plan, calls = prepared
    summary = cli.prepare(folder)
    assert summary["executions"] == len(calls) == 10
    assert summary["states"] == dict(perf.CONTROLS)
    assert cli.replay(folder) == summary
    public = cli.public(folder)
    assert set(public) == {"task_id", "prompt", "files"}
    assert public["files"] == plan["controls"]["starter"]
    assert all(str(n) in public["prompt"] for n in summary["limits_ns"].values())
    assert len(calls) == 10
    for invalid in ({}, {"tests/test.py": b""}, dict(public["files"], extra=b"")):
        with pytest.raises(Reject):
            cli.grade(folder, invalid)
    left, right = [cli.grade(folder, public["files"]) for _ in range(2)]
    assert len(calls) == 12 and left["run_id"] != right["run_id"]
    assert all(left["checks"].values()) and left["cost"] == right["cost"] == "slow"
    assert left["task_id"] == public["task_id"]
    monkeypatch.setattr(perf.sandbox, "run", lambda *a, **k: pytest.fail("duplicate run"))
    assert cli.replay(folder) == summary
    with pytest.raises((Reject, FileExistsError)):
        cli.prepare(folder)
    plan["manifest"]["candidate_index"] = 42
    with pytest.raises(Reject):
        cli.replay(folder)


def test_tampered_control_and_unfinished_calibration_cannot_be_used(prepared, monkeypatch):
    folder, plan, calls = prepared
    cli.prepare(folder)
    with closing(sqlite3.connect(folder / "proof.sqlite")) as db, db:
        db.execute("UPDATE runs SET body=x'00' WHERE role='reference'")
    with pytest.raises(Reject):
        cli.public(folder)
    interrupted = folder.parent / "incomplete"
    monkeypatch.setattr(perf.sandbox, "run", lambda *a, **kw: "missing output")
    with pytest.raises(Hold):
        cli.prepare(interrupted)
    with pytest.raises((Hold, Reject)):
        cli.public(interrupted)
    with pytest.raises((Reject, FileExistsError)):
        cli.prepare(interrupted)


def test_rejected_control_and_ambiguous_measurements_do_not_set_budgets():
    for problem in [dict(verified=55), dict(samples_ns=[10] * 54 + [-1])]:
        reference = measure()
        reference[perf.CELLS[0]].update(problem)
        with pytest.raises(Hold):
            perf.limits([reference, measure()])


def test_case_is_only_d_with_fresh_grades(prepared):
    folder, setup, calls = prepared
    proof = cli.prepare(folder)
    case = cli.case(folder)
    manifest = cli.h7_trials.manifest(case, "D", 1, "smoke")
    assert manifest["grader"] == proof["proof"]
    assert manifest["task"] == proof["task_id"]
    assert len(manifest["steps"]) == 1
    assert case.cost and case.cost in cli.public(folder)["prompt"]
    with pytest.raises(Reject):
        cli.h7_trials.manifest(case, "E", 1, "smoke")
    with pytest.raises(Reject):
        case.grade(1, case.files, "E")
    assert len(calls) == 10
    records, status = cli.h7_trials._receipt_pair(case, "D", 1, setup["controls"]["alternative"])
    assert status == "success" and len(records) == 2 and len(calls) == 12


def test_slow_alternative_denies_admission(prepared):
    folder, setup, _ = prepared
    setup["controls"]["alternative"] = setup["controls"]["slow"]
    with pytest.raises(Hold, match="alternative"):
        cli.prepare(folder)


def test_guest_drift_above_original_bound_withholds_budget():
    assert perf.limits([measure(100), measure(150)]) == dict.fromkeys(perf.CELLS, 600)
    with pytest.raises(Hold, match="unstable reference"):
        perf.limits([measure(100), measure(151)])
