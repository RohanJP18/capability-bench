"""Verify receipt integrity without executing any submitted code."""

import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, decode, h7_trials, key
from experiments.full_application_rl.v13.local_generation_v3 import h7_joint as joint
from experiments.full_application_rl.v13.local_generation_v3 import h7_performance as perf
from tools import lg3_h7_performance as rr


def validate(*args):
    from experiments.full_application_rl.v13.local_generation_v3 import h7_cost_audit

    return h7_cost_audit.validate(*args)


@pytest.fixture
def rr_grade(monkeypatch):
    files = {"a.py": b"pass"}
    setup = {"controls": {"starter": files}}
    summary = dict(
        proof="a" * 64,
        task_id="b" * 64,
        origin="tkem/cachetools",
        limits_ns=dict.fromkeys(perf.CELLS, 400),
    )
    inventory = ["t"]
    monkeypatch.setattr(rr, "_load", lambda output: (setup, summary, inventory))
    plan = h7_trials.manifest(rr.case(), "D", 1, "smoke")
    cells = {c: dict(samples_ns=[100] * perf.RUNS, verified=perf.RUNS + 1) for c in perf.CELLS}
    native = dict(
        collected=inventory, passed=inventory, failed=[], call_failures=[], exit_code=0, output=""
    )
    raw = dict(cells=cells, native=native, started_ns=1, elapsed_ns=2, tree_root=perf.tree(files))

    def grade():
        return rr.grade(rr.OUTPUT, files)

    monkeypatch.setattr(perf, "measure", lambda *a: dict(raw, run_id=key("h7-rr-run", raw)))
    return plan, files, raw, grade


def test_d_recomputes_every_derived_field(rr_grade):
    plan, files, raw, grade = rr_grade
    receipt = grade()
    validate(plan, 1, files, receipt)
    for change in (
        dict(cost="slow"),
        dict(run_id="1" * 64),
        dict(checks={"t": True}),
        dict(outcomes={}),
        dict(expert_ratio_ppm={}),
        dict(cells={}),
        dict(task_id="0" * 64),
    ):
        with pytest.raises(Reject):
            validate(plan, 1, files, receipt | change)
    with pytest.raises(Reject):
        validate(plan, 1, {"a.py": b"changed"}, receipt)
    with pytest.raises(Reject):
        validate(plan | {"grader": "f" * 64}, 1, files, receipt)
    slow = deepcopy(receipt)
    slow["cells"][perf.CELLS[0]]["samples_ns"] = [1000] * perf.RUNS
    slow["run_id"] = key("h7-rr-run", {k: slow[k] for k in raw})
    with pytest.raises(Reject):
        validate(plan, 1, files, slow)


def test_d_old_edition_smoke_replay_only(rr_grade):
    plan, files, _, grade = rr_grade
    old = plan | {"edition": "h7.2"}
    validate(old, 1, files, grade())
    for changes in ({"phase": "confirmation"}, {"draw": 2}, {"edition": "h7.1"}):
        with pytest.raises(Reject):
            validate(old | changes, 1, files, grade())
    with pytest.raises(Reject):
        validate(plan, 2, files, grade())


def test_d_preserves_real_failure_types(rr_grade):
    plan, files, raw, grade = rr_grade
    cell = raw["cells"][perf.CELLS[0]]
    cell["samples_ns"] = [1000] * perf.RUNS
    assert grade()["cost"] == "slow"
    validate(plan, 1, files, grade())
    cell["verified"] -= 1
    cell["samples_ns"][0] = 0
    assert grade()["cost"] == "na"
    validate(plan, 1, files, grade())
    raw["cells"] = {}
    raw["native"].update(passed=[], failed=["t"], call_failures=["t"], exit_code=1)
    validate(plan, 1, files, grade())


def test_d_rejects_incomplete_native_even_with_fresh_digest(rr_grade):
    plan, files, raw, grade = rr_grade
    raw["native"].pop("output")
    with pytest.raises(Reject):
        validate(plan, 1, files, grade())


def test_d_rejects_resealed_borderline_pass(rr_grade):
    plan, files, raw, grade = rr_grade
    receipt = grade()
    raw["cells"][perf.CELLS[0]]["samples_ns"] = [400] * perf.RUNS
    receipt["run_id"] = key("h7-rr-run", raw)
    with pytest.raises(Reject):
        validate(plan, 1, files, receipt)


def test_joint_replays_real_outputs_without_dispatch(monkeypatch):
    db_path = joint.ROOT / "h-v7" / "joint" / "controls.sqlite"
    if not (
        db_path.is_file() and joint.TIMING.is_file() and joint.sources.repo(joint.ORIGIN).is_dir()
    ):
        pytest.skip("requires diagnostic joint proofs")
    legacy = joint.prepare(legacy=True)
    current = joint.prepare()
    monkeypatch.setattr(
        joint, "prepare", lambda *, legacy=False, old=legacy: old if legacy else current
    )
    monkeypatch.setattr(joint.h5_workloads, "_backend", lambda **kw: pytest.fail("live replay"))
    case = legacy["case"]
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        a, b = [
            decode(r[0])
            for r in db.execute(
                "SELECT body FROM controls WHERE edition=? "
                "AND stage=3 AND role='expert' ORDER BY draw",
                (case.grader_id,),
            )
        ]
    files = {k: legacy["controls"]["expert"][k] for k in case.files}
    old = h7_trials.manifest(case, "E", 1, "smoke") | {"edition": "h7.2"}
    validate(old, 3, files, a)
    with pytest.raises(Reject):
        validate(old | {"phase": "confirmation"}, 3, files, a)
    new = h7_trials.manifest(current["case"], "E", 1, "smoke")
    with pytest.raises(Reject):
        validate(new, 3, files, a)
    for field in ("cpu", "checks", "native"):
        with pytest.raises(Reject):
            validate(old, 3, files, {k: v for k, v in a.items() if k != field})
    for change in (
        dict(performance="slow"),
        dict(receipt_id="1" * 64),
        dict(raw={}),
        dict(timings=[]),
    ):
        with pytest.raises(Reject):
            validate(old, 3, files, a | {"cpu": a["cpu"] | change})
    with pytest.raises(Reject):
        validate(old, 3, files | {joint.MOD: b"changed"}, a)
    # Use a physical response to exercise the new C/E decision and binding in memory.
    monkeypatch.setattr(joint.h5_validation, "execute", lambda *a_: a["native"])
    monkeypatch.setattr(
        joint.h5_workloads, "_backend", lambda **kw: (None, current["timing"]["evidence"]["image"])
    )
    run = joint.h6_efficiency._run
    monkeypatch.setattr(
        joint.h6_efficiency,
        "_run",
        lambda *args, **kw: run(*args, **kw) if "replay" in kw else a["cpu"],
    )
    for arm in ("C", "E"):
        plan = h7_trials.manifest(current["case"], arm, 1, "smoke")
        result = current["case"].grade(3, files, arm)
        validate(plan, 3, files, result)
        with pytest.raises(Reject):
            validate(plan, 3, files, result | {"cpu": b["cpu"]})
        with pytest.raises(Reject):
            validate(plan, 3, files, result | {"cost": "slow"})
