"""Private controls for the standalone attrs construction development case."""

import ast
import sqlite3
import warnings
from contextlib import closing
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    h7_feature,
    h7_series,
    h7_trials,
    key,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_construction as construction
from tools import lg3_h7_construction as driver
from tools import lg3_h7_series as series


@pytest.fixture(scope="module")
def inputs():
    if not series.DISCOVERY.is_file():
        pytest.skip("local H7 history unavailable")
    return series.inputs()


@pytest.fixture(scope="module")
def plan(inputs):
    return construction.prepare(*inputs)


def test_untrusted_profiles_or_scan_are_rejected(inputs):
    rows, scan = inputs
    changed = rows.copy()
    changed[6454] = changed[6454] | {"parent": rows[6606]["parent"]}
    for args in [(changed, scan), (rows, scan | {"missing": ["python-attrs/attrs"]})]:
        with pytest.raises(Reject):
            construction.prepare(*args)


def test_pinned_lineage_excludes_intervening_edits(inputs, plan):
    rows, _ = inputs
    meta = plan["manifest"]
    assert meta["indices"] == [6683, 6664, 6645, 6626, 6607, 6569, 6531, 6512, 6455]
    assert meta["starter"] == rows[6682]["parent"]
    for i, history in zip(meta["indices"], meta["history"], strict=True):
        row = rows[i - 1]
        assert (history["commit"], history["parent"]) == (row["fix"], row["parent"])
        assert history["production_paths"] == row["production_paths"]
    assert [s["commit"] for s in meta["stages"]] == [
        rows[i - 1]["fix"] for i in (6645, 6626, 6607, 6569, 6455)
    ]
    assert set(plan["upstream"]) == {4, 5}
    last = plan["stages"][-1]["controls"]["reference"]
    assert (
        last["src/attr/_compat.py"]
        == plan["stages"][2]["controls"]["reference"]["src/attr/_compat.py"]
    )
    assert last["src/attr/_compat.py"] != plan["upstream"][5]["src/attr/_compat.py"]
    assert last["src/attr/_funcs.py"] == plan["public"]["starter_files"]["src/attr/_funcs.py"]
    assert key("h7-feature", meta) == plan["public"]["task_id"]


def test_public_view_and_retained_suites(plan):
    public = plan["public"]
    assert set(public) == {"origin", "task_id", "starter_files", "starter_modes", "stages"}
    assert public["origin"] == "python-attrs/attrs"
    assert len(public["stages"]) == 5
    h7_trials.tree(public["starter_files"])
    retained = {}
    for n, stage in enumerate(plan["stages"], 1):
        request = public["stages"][n - 1]
        assert request.isascii() and "src/" not in request and ".py" not in request
        assert stage["suite"].keys().isdisjoint(public["starter_files"])
        assert all(stage["suite"][p] == b for p, b in retained.items())
        retained = {p: b for p, b in stage["suite"].items() if p.startswith("test_series_")}
        assert len(retained) == n
        assert (b"test_auto_attribs(" in stage["suite"]["tests/test_annotations.py"]) == (n >= 4)
        assert (b"test_multiple_inheritance(" in stage["suite"]["tests/test_make.py"]) == (n == 5)
        for files in stage["controls"].values():
            assert files.keys() == public["starter_files"].keys()
        for p, b in stage["controls"]["alternative"].items():
            if b != public["starter_files"][p]:
                # Legacy docstrings contain escaped spaces on Python 3.12.
                with warnings.catch_warnings():
                    warnings.filterwarnings("ignore", "invalid escape sequence", SyntaxWarning)
                    ast.parse(b)
        assert stage["controls"]["alternative"] != stage["controls"]["reference"]
    assert {f"omit_{i}" for i in range(1, 5)} <= stage["controls"].keys()


def test_missing_proof_never_creates_a_case(monkeypatch, tmp_path):
    path = tmp_path / "missing.sqlite"
    monkeypatch.setattr(driver, "DATABASE", path)
    with pytest.raises(Hold):
        driver.cases()
    assert not path.exists()


@pytest.fixture(scope="module")
def proofs(plan):
    if not driver.DATABASE.is_file():
        pytest.skip("local construction proof unavailable")
    with closing(sqlite3.connect(driver.DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return h7_feature.read_admission(db, plan["public"]["task_id"])


def test_both_real_passes_separate_all_controls(plan, proofs):
    summary = h7_series.verify(plan, proofs)
    assert summary["executions"] == 56
    for batch in proofs:
        for i, controls in enumerate(batch, 1):
            assert not controls["reference"]["failed"] and not controls["alternative"]["failed"]
            assert controls["shortcut"]["failed"] == [f"test_series_{i}.py::test_edge"]
            assert "tests/test_slots.py::test_basic_attr_funcs" in controls["starter"]["passed"]
            if i > 1:
                previous = controls["previous"]
                assert set(batch[i - 2]["reference"]["passed"]) <= set(previous["passed"])
    with pytest.raises((Hold, Reject)):
        h7_series.verify(plan, [proofs[0], deepcopy(proofs[0])])


def test_case_replays_without_executing_and_binds_grades(plan, proofs, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("replay must not run historical code")

    monkeypatch.setattr(h7_feature, "execute", forbidden)
    (case,) = driver.cases()
    assert isinstance(case, h7_trials.Case) and case.native_binding
    b, c = (h7_trials.manifest(case, arm, 1, "test") for arm in "BC")
    assert b["starter"] == c["starter"] and b["steps"] == c["steps"]
    assert "auto_attribs" not in h7_trials.ticket(c, 3)
    assert "auto_attribs" in h7_trials.ticket(c, 4)
    run = proofs[0][-1]["alternative"]
    files = plan["stages"][-1]["controls"]["alternative"]
    grade = dict(run_id=run["run_id"], native=run, checks=dict.fromkeys(run["passed"], True))
    case.native_binding.verify(5, files, grade)
    with pytest.raises(Reject):
        case.native_binding.verify(5, case.files, grade)
    with pytest.raises(Reject):
        case.grade(1, case.files, "B")


@pytest.mark.parametrize("table", ["runs", "upstream"])
def test_ledger_requires_original_receipts(table, proofs, monkeypatch, tmp_path):
    path = tmp_path / "copy.sqlite"
    uri = driver.DATABASE.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(path)) as dst:
        src.backup(dst)
        with dst:
            dst.execute(f"DELETE FROM {table}")
    monkeypatch.setattr(driver, "DATABASE", path)
    with pytest.raises((Hold, Reject)):
        driver.cases()


def test_failed_guest_has_a_durable_disposition_and_no_admission(monkeypatch, plan):
    def unavailable(*args):
        raise Hold("guest unavailable")

    monkeypatch.setattr(h7_feature, "execute", unavailable)
    with closing(sqlite3.connect(":memory:")) as db:
        with pytest.raises(Hold, match="guest unavailable"):
            driver._prove(db, plan)
        assert db.execute("SELECT attempt, reason FROM holds").fetchall() == [
            (1, "guest unavailable")
        ]
        assert not series._registered(db)
        with pytest.raises(Hold):
            h7_feature.read_admission(db, plan["public"]["task_id"])


def test_repeated_upstream_observation_cannot_supply_two_passes(plan, proofs):
    uri = driver.DATABASE.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(":memory:")) as db:
        src.backup(db)
        (attempt,) = db.execute("SELECT attempt FROM admissions").fetchone()
        with db:
            db.execute(
                "UPDATE upstream SET body=(SELECT body FROM upstream WHERE "
                "attempt=? AND stage=5 AND batch=1) WHERE attempt=? AND stage=5 AND batch=2",
                (attempt, attempt),
            )
        with pytest.raises(Reject, match="reused guest"):
            driver._verify(db, attempt, plan, proofs)


def test_fresh_whole_and_staged_grades_detect_a_lost_earlier_requirement(plan, proofs):
    (case,) = driver.cases()
    submitted = plan["stages"][-1]["controls"]["omit_2"]
    known = proofs[0][-1]["omit_2"]
    grades = [case.grade(5, submitted, arm) for arm in "BC"]
    assert len({known["run_id"], *(g["run_id"] for g in grades)}) == 3
    for grade in grades:
        case.native_binding.verify(5, submitted, grade)
        assert grade["native"]["failed"] == known["failed"]
        assert grade["checks"]["test_series_5.py::test_feature"]
        assert not grade["checks"]["test_series_2.py::test_feature"]
        assert not grade["checks"]["test_series_5.py::test_joint"]
