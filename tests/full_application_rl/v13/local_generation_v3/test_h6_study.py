"""Regression tests for versioned H trials and contract evidence."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    h5_evaluation,
    h5_study,
    h5_validation,
    h6_study,
)
from tools import lg3_h_review, lg3_h_v5


def test_ipv6_parameter_is_data_and_remains_distinct():
    nodes = ["test_addr.py::test_valid[::1/128]", "test_addr.py::test_valid[abcd:ef::42:1/32]"]
    files = {"test_addr.py": b"def test_valid(address): assert address"}
    result = h5_evaluation._inputs({}, files, nodes)
    assert len(set(result.values())) == 2
    with pytest.raises(Hold, match="cannot identify"):
        h5_evaluation._inputs({}, files, ["test_addr.py::test_missing[::1]"])


def test_preserve_measured_roster_and_bind_review_clarifications():
    old = {s["origin"]: s for s in h5_validation.catalog()}
    updated = {s["origin"]: s for s in h6_study.catalog()}
    assert len(updated) == len(old) == 10
    assert updated.keys() - old.keys() == {"pytest-dev/pluggy"}
    assert old.keys() - updated.keys() == {"jmespath/jmespath.py"}
    for name in ("python-hyper/h11", "pypa/packaging"):
        assert (
            updated[name]["request"]
            == old[name]["request"] + "\n\n" + lg3_h_v5._CLARIFICATIONS[name]
        )
        assert updated[name]["starter_root"] == old[name]["starter_root"]
    assert (
        old["python-validators/validators"]["starter_root"]
        != updated["python-validators/validators"]["starter_root"]
    )


def test_calibration_changes_dispatch_without_changing_v5(tmp_path):
    edition = dict(edition_id="e", workload={"objective": "test"})
    assert h5_study.dispatch_id(edition, tmp_path, h5_study.V5) == "e"
    assert h5_study.dispatch_id(dict(edition, workload={}), tmp_path, h6_study.V6) == "e"
    path = tmp_path / "timing.json"
    path.write_text('{"evidence_id":"a","evidence":{"limit_ns_per_pair":10}}')
    first = h5_study.dispatch_id(edition, tmp_path, h6_study.V6)
    path.write_text('{"evidence_id":"a","evidence":{"limit_ns_per_pair":11}}')
    assert first != h5_study.dispatch_id(edition, tmp_path, h6_study.V6)


def test_review_cannot_grant_pilot_success():
    plan = dict(plan_id="review", pilot=None, slots=[dict(slot_id="sample")])
    report = lg3_h_review.summarize(plan, [])
    assert report["phase"] == "review" and report["missing"] == ["sample"]
    assert report["valid"] == 0 and "sc005_met" not in report


def _outcomes(phase, counts, performance=0):
    return dict(
        phase=phase,
        summary_id="receipt-" + phase,
        complete=True,
        groups={
            str(i): dict(tier="advanced", valid_attempt_count=5, successes=n)
            for i, n in enumerate(counts)
        },
        screened_task_ids=[str(i) for i, n in enumerate(counts) if n in (1, 2)],
        advanced_failure_counts=dict(semantic=1, performance=performance),
        sc005_met=False,
    )


def test_unconfirmed_or_easy_tasks_cannot_claim_advanced_difficulty():
    pilot = _outcomes("pilot", [2, 3, 0, 5])
    decision = h6_study.calibration_decision(pilot, None)
    assert not decision["sc005_met"]
    assert decision["advanced"]["0"]["status"] == "missing_confirmation"
    assert decision["advanced"]["1"]["status"] == "above_solve_band"
    assert decision["advanced"]["2"]["status"] == "no_pilot_solves"
    assert not decision["production_authorized"]
    follow = _outcomes("confirmation", [5])
    observed = h6_study.calibration_decision(pilot, follow)
    assert observed["advanced"]["0"]["status"] == "outside_confirmation_band"


def test_efficiency_failure_and_complete_confirmations_are_both_required():
    from experiments.full_application_rl.v13.local_generation_v3 import Reject

    first = _outcomes("pilot", [1, 2, 1, 2])
    final = _outcomes("confirmation", [2, 1, 1, 2])
    assert not h6_study.calibration_decision(first, final)["sc005_met"]
    final["advanced_failure_counts"]["performance"] = 1
    with pytest.raises(Reject, match="inconsistent study"):
        h6_study.calibration_decision(first, final)
    final["sc005_met"] = True
    result = h6_study.calibration_decision(first, final)
    assert result["sc005_met"] and not result["production_authorized"]
    del final["groups"]["0"]
    with pytest.raises(Reject, match="foreign confirmation"):
        h6_study.calibration_decision(first, final)


def test_published_h6_previews_follow_the_frozen_roster(tmp_path):
    from experiments.full_application_rl.v13.local_generation import sources

    roster = h6_study.catalog()
    if any(not sources.repo(s["origin"]).exists() for s in roster):
        pytest.skip("requires the H6 development mirrors")
    lg3_h_v5.export_public(tmp_path, protocol=h6_study.V6)
    assert {p.name for p in tmp_path.iterdir()} == {s["task_id"] for s in roster}
    for spec in roster:
        folder = tmp_path / spec["task_id"]
        text = (folder / "TASK.md").read_text()
        assert spec["origin"] in text and spec["fix"] not in text
        assert "blind.py" not in text and "test_h5_" not in text
        assert not list((folder / "source").rglob("test_*.py"))
        assert all((folder / "source" / p).is_file() for p in spec["production_paths"])


def test_private_solver_receipt_must_match_the_saved_edits(monkeypatch, tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3 import Reject
    from experiments.full_application_rl.v13.local_generation_v3.source_tasks import _tree_root
    from tools import lg3_h_report as report

    task = dict(
        starter_files={"app.py": b"before"},
        starter_modes={"app.py": "100644"},
        source=dict(production_paths=["app.py"]),
    )
    monkeypatch.setattr(report.h5_discovery, "hydrate", lambda _: task)
    slot = dict(slot_id="job", task_id="task", performance=False)
    row = dict(
        score=1,
        slot=slot,
        replay=None,
        submission_id=_tree_root({"app.py": b"after"}, task["starter_modes"]),
    )
    path = tmp_path / "job" / "changes" / "app.py"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"after")
    (tmp_path / "job" / "grade.json").write_text('{"run_id":"receipt"}')
    args = (tmp_path, [row], [{"task_id": "task"}], tmp_path)
    seen = set()
    assert report._audit_submissions(*args, seen) == 1
    with pytest.raises(Reject, match="reused grader run"):
        report._audit_submissions(*args, seen)
    path.write_bytes(b"tampered")
    with pytest.raises(Reject, match="recorded submission changed"):
        report._audit_submissions(*args, set())
