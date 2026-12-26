"""Regression tests for diagnostic evidence on two-stage H repairs."""

import json

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    key,
)
from experiments.full_application_rl.v13.local_generation_v3 import h5_validation as validation
from tools import lg3_h_contracts as contracts

STAGES = [validation.STAGE + "::test_" + x for x in ("produce", "consume", "combined")]
BLIND = validation.BLIND + "::test_extra"
NATIVE = "tests/test_real.py::test_changed"


def controls():
    a, b, c = STAGES
    nodes = sorted([a, b, c, BLIND, NATIVE])

    def run(name, failed):
        return dict(
            task_id="task",
            run_id=key("example", name),
            state="failed" if failed else "passed",
            elapsed_ns=42,
            tests_root="tests",
            tree_root=name,
            exit_code=int(bool(failed)),
            passed=sorted(set(nodes) - set(failed)),
            failed=sorted(failed),
            call_failures=sorted(failed),
            collected=nodes.copy(),
        )

    return {
        k: run(k, v)
        for k, v in {
            "mask0": nodes,
            "mask1": [b, c, NATIVE],
            "mask2": [a, c, NATIVE],
            "mask3": [],
            "alternative": [],
            "shortcut": [BLIND],
        }.items()
    }


def fail_extra(r, case):
    r["passed"].remove(case)
    r["failed"] = sorted([*r["failed"], case])
    r["call_failures"] = r["failed"].copy()
    r.update(exit_code=1, state="failed")


def test_catalog_binds_both_historical_tasks():
    specs = contracts.catalog()
    assert [s["candidate_index"] for s in specs] == [276, 5348]
    assert len({s["origin"] for s in specs}) == 2
    assert all(s["request"] and s["alternative_root"] != s["starter_root"] for s in specs)


def test_stage_effects_are_independent_of_admission(monkeypatch):
    runs = controls()
    fail_extra(runs["mask3"], BLIND)
    monkeypatch.setattr(contracts, "read_controls", lambda *args: runs)
    report = contracts.assess(None, None, None, {})
    assert report["joint"] and report["isolated"]
    assert report["state"] == "reference_failed"
    assert report["reference_challenge_failures"] == 1
    assert report["shortcut_challenge_failures"] == 1


def test_a_failing_alternative_never_counts(monkeypatch):
    runs = controls()
    fail_extra(runs["alternative"], NATIVE)
    monkeypatch.setattr(contracts, "read_controls", lambda *args: runs)
    assert contracts.assess(None, None, None, {})["state"] == "alternative_failed"


def test_shared_endpoint_does_not_demonstrate_isolation():
    runs = controls()
    fail_extra(runs["mask1"], STAGES[0])
    report = contracts.summarize(runs)
    assert report["joint"] and not report["isolated"]


def test_missing_inventory_and_setup_errors_cannot_count():
    runs = controls()
    runs["shortcut"]["call_failures"].clear()
    with pytest.raises(Reject, match="incomplete"):
        contracts.summarize(runs)
    runs = controls()
    for r in runs.values():
        r["collected"].append(validation.BLIND + "::test_skipped")
    with pytest.raises(Reject, match="skipped"):
        contracts.summarize(runs)
    with pytest.raises(Reject):
        contracts.summarize({k: v for k, v in controls().items() if k != "mask2"})


def test_replay_protects_physical_runs_and_outcome_binding(tmp_path, monkeypatch):
    runs = controls()
    monkeypatch.setattr(validation, "suite_id", lambda *args: "tests")
    monkeypatch.setattr(validation, "_tree_root", lambda files, modes: files)
    inputs = ({"starter_modes": {}}, None, {}, {name: name for name in runs})
    for k, r in runs.items():
        (tmp_path / (k + ".json")).write_text(json.dumps(r))
    seen = {}

    def read():
        return contracts.read_controls({"task_id": "task"}, inputs, tmp_path, seen)

    assert read() == runs
    assert len(seen) == 6
    with pytest.raises(Reject, match="reused execution"):
        read()
    seen.clear()
    (tmp_path / "mask1.json").write_text(json.dumps(runs["mask2"]))
    with pytest.raises(Reject, match="different control"):
        read()
