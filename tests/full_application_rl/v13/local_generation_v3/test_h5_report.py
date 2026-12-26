import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from tools.lg3_h_report import coverage


def test_does_not_promote_a_sample_to_population():
    row = dict(
        candidate_index=101,
        task_id="a",
        starter_root="starter",
        origin="project",
        exact_edit="x",
        shape="s",
        tier="core",
        analysis=dict(signals=[], function_count=2),
    )
    published = {"a": dict(tier="core", mechanism_id="rule")}
    attempts = [
        dict(slot=dict(task_id="a"), reason="success", score=1),
        dict(slot=dict(task_id="a"), reason="infrastructure", score=None),
    ]
    prefixes = coverage(
        [dict(candidate_index=i + 1, rejection="bad case") for i in range(100)] + [row],
        published,
        attempts,
    )
    assert prefixes["100"]["verified_tasks"] == 0
    assert prefixes["101"]["verified_tasks"] == 1
    assert prefixes["101"]["agent_runs"] == 2
    assert prefixes["101"]["valid_attempts"] == 1
    assert prefixes["101"]["observed_outcomes"] == {"success": 1, "infrastructure": 1}
    assert prefixes["101"]["demonstrated_mechanisms"] == 1
    with pytest.raises(Reject):
        coverage([row], {}, attempts)


def test_screen_never_credits_collection_errors_or_lost_coverage():
    from tools.lg3_h_screen import diagnose

    task = {"source": {"test_paths": ["tests/test_x.py"]}}
    changed = "tests/test_x.py::test_fixed"
    prior = "tests/test_prior.py::test_ok"
    ref = dict(
        state="passed",
        exit_code=0,
        collected=[changed, prior],
        passed=[changed, prior],
        failed=[],
        call_failures=[],
    )
    starter = dict(
        ref, state="failed", exit_code=1, passed=[prior], failed=[changed], call_failures=[changed]
    )
    assert diagnose(task, ref, starter) == "native_witness"
    assert diagnose(task, ref, dict(starter, passed=[])) == "coverage_loss"
    assert diagnose(task, ref, dict(starter, call_failures=[])) == "noncall_failure"
    assert diagnose(task, ref, ref) == "already_passed"
    assert diagnose(task, starter, ref) == "reference_failed"


def test_no_reused_process_or_forged_success(tmp_path):
    from tools.lg3_h_report import _check_grade, _check_response

    events = tmp_path / "source.codex-events.jsonl"
    events.write_text(
        '{"type":"thread.started","thread_id":"unique"}\n'
        '{"type":"turn.completed","usage":{"input_tokens":72}}\n'
    )
    run = dict(usage={"input_tokens": 72}, exit_code=0, timed_out=False)
    seen = set()
    _check_response(tmp_path, run, seen)
    with pytest.raises(Reject):
        _check_response(tmp_path, run, seen)
    reference = dict(tests_root="s", collected=["a"], passed=["a"])
    grade = dict(reference, passed=[], failed=["a"], call_failures=["a"], exit_code=1)
    with pytest.raises(Reject, match="classification"):
        _check_grade(dict(reason="success"), grade, reference)


def test_interface_audit_preserves_grades_and_rejects_a_different_submission(monkeypatch, tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.source_tasks import _tree_root
    from tools import lg3_h_report as report

    spec = dict(origin="sample", task_id="task", production_paths=["lib.py"])
    task = dict(
        source=spec,
        starter_files={"lib.py": b"start"},
        starter_modes={"lib.py": "100644"},
        reference_files={"lib.py": b"ok"},
    )
    probe = report.h5_validation.BLIND + "::test_example"
    original = "test_compatibility"
    tests = sorted([probe, original])
    monkeypatch.setattr(report.h5_validation, "catalog", lambda: [spec])
    monkeypatch.setattr(report.h5_discovery, "hydrate", lambda _: task)
    monkeypatch.setattr(report.h5_validation, "suite", lambda *_: {})

    def execute(task, files, checks):
        if files == task["reference_files"]:
            return dict(state="passed", collected=tests, passed=tests)
        return dict(collected=tests, passed=[probe], failed=[original], call_failures=[original])

    monkeypatch.setattr(report.h5_validation, "execute", execute)
    submission = _tree_root(task["starter_files"], task["starter_modes"])
    attempt = dict(slot=dict(task_id="task", slot_id="trial"), score=0, submission_id=submission)
    args = (tmp_path, [attempt], "sample", b"", "test_example", original)
    counts = report._compare_interfaces(*args)
    assert counts == dict(
        submissions=1, passed_example=1, passed_direct_call=0, example_passed_direct_call_failed=1
    )
    assert attempt["score"] == 0
    edit = tmp_path / "trial" / "changes" / "lib.py"
    edit.parent.mkdir(parents=True)
    edit.write_bytes(b"ok")
    with pytest.raises(Reject, match="different audit submission"):
        report._compare_interfaces(*args)
