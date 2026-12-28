"""H7 contract tests. Local doubles exercise control flow and never count as agent trials."""

from itertools import count

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, key
from experiments.full_application_rl.v13.local_generation_v3 import h7_trials as trial


def make_case():
    ids = count()

    def grade(stage, files, arm):
        checks = {"first": b"1" in files["x.py"]}
        if stage == 2:
            checks["second"] = b"2" in files["x.py"]
        return dict(run_id=key("unit", next(ids)), checks=checks, cost="na")

    return trial.Case("x", key("local", "x"), "test", {"x.py": b"0"}, ["do one", "do two"], grade)


def execute(root, case, arm="C", solver=None):
    if not solver:

        def solver(files, prompt, ns, folder):
            return (
                files,
                dict(
                    state="returned",
                    elapsed_ns=100,
                    thread=str(folder),
                    run_id=key("test", str(folder)),
                ),
            )

    return trial.perform(root, case, arm, 1, solver, phase="test")


def test_carry_forward_and_final_regression(tmp_path):
    calls = []

    def solver(files, prompt, ns, folder):
        calls.append((files.copy(), prompt, ns))
        return {"x.py": str(len(calls)).encode()}, dict(
            state="returned", elapsed_ns=100, thread=str(folder), run_id=key("process", str(folder))
        )

    result = execute(tmp_path, make_case(), solver=solver)
    assert result["outcome"] == "semantic"
    assert result["regressions"] == 1
    assert calls[1][0] == {"x.py": b"1"}
    assert "do two" not in calls[0][1] and "do one" in calls[1][1]
    assert calls[1][2] == calls[0][2] - 100
    assert (
        execute(tmp_path, make_case(), solver=lambda *a: pytest.fail("double dispatch")) == result
    )


def test_matched_single_ticket_and_no_joint_without_workload(tmp_path):
    case = make_case()
    seen = []

    def solve(files, prompt, ns, folder):
        seen.append(prompt)
        return {"x.py": b"12"}, dict(
            state="returned", elapsed_ns=100, thread="unique", run_id=key("test", "unique")
        )

    row = execute(tmp_path, case, "B", solve)
    assert row["outcome"] == "success" and len(seen) == 1
    assert all(s in seen[0] for s in case.stages)
    with pytest.raises(Reject):
        execute(tmp_path, case, "E", solve)


def test_interrupt_prevents_blind_retry(tmp_path):
    def broken(*args):
        raise OSError("lost process")

    with pytest.raises(OSError):
        execute(tmp_path, make_case(), solver=broken)
    with pytest.raises(Hold, match="reserved"):
        execute(tmp_path, make_case())


def test_identical_receipts_rejected(tmp_path):
    case = make_case()
    case.grade = lambda *a: dict(run_id=key("test", 1), checks={"f": True}, cost="na")
    with pytest.raises(Reject, match="receipt"):
        execute(tmp_path, case)


@pytest.mark.parametrize(
    "name", ["../x.py", "/usr/x.py", ".git/y.py", "x.txt", "tests/t.py", "a\\b.py"]
)
def test_reject_escape_and_unexpected_paths(tmp_path, name):
    case = make_case()
    case.files[name] = b"0"
    with pytest.raises(Reject):
        execute(tmp_path, case)


def test_no_missing_draw_or_test_evidence_can_satisfy_gate(tmp_path):
    assert trial.report([])["missing"] == list("ABCDE")
    rows = [execute(tmp_path, make_case())]
    assert not trial.report(rows)["qualified"]
    with pytest.raises(Reject):
        trial.report(rows * 2)


def test_grade_failure_vs_timeout(tmp_path):
    def expired(files, prompt, ns, folder):
        return files, dict(state="returned", elapsed_ns=ns, thread="lost", run_id=key("p", 0))

    row = execute(tmp_path, make_case(), solver=expired)
    assert row["outcome"] == "timeout"
    assert len(row["stages"]) == 1


def test_process_runner_filters_output(tmp_path, monkeypatch):
    from tools import lg3_h7_trials as run

    def simulate(cmd, **kwargs):
        assert "--ephemeral" in cmd and "--ignore-user-config" in cmd and "disabled" in cmd
        assert "OPENAI_API_KEY" not in kwargs["env"]
        assert tmp_path not in kwargs["cwd"].parents
        assert not any((p / "AGENTS.md").exists() for p in kwargs["cwd"].parents)
        (kwargs["cwd"] / "x.py").write_bytes(b"finished")
        kwargs["stdout"].write(b'{"type":"thread.started","thread_id":"thread"}\n')
        kwargs["stdout"].write(b'{"type":"turn.completed","usage":{"input_tokens":157}}\n')

        class Response:
            def wait(self, timeout):
                return 0

        return Response()

    monkeypatch.setenv("OPENAI_API_KEY", "placeholder")
    monkeypatch.setattr(run, "isolate", lambda *args: None)
    monkeypatch.setattr(run.subprocess, "Popen", simulate)
    source, process = run.solve({"x.py": b"old"}, "fix", 10**10, tmp_path / "job")
    assert process["state"] == "returned"
    assert source == {"x.py": b"finished"}
    assert process["thread"] == "thread"


def test_disallow_symlink_submission(tmp_path):
    from tools import lg3_h7_trials as run

    (tmp_path / "x.py").symlink_to(tmp_path / "outside")
    with pytest.raises(Reject):
        run.read_workspace(tmp_path, {"x.py": b""})


def test_replay_does_not_reserve_missing_attempt(tmp_path):
    with pytest.raises(Hold, match="absent"):
        trial.perform(tmp_path, make_case(), "C", 1, None, phase="test")
    assert execute(tmp_path, make_case())["outcome"] == "semantic"


def test_replay_detects_changed_event(tmp_path):
    def solver(files, prompt, ns, folder):
        from experiments.full_application_rl.v13.local_generation_v3 import digest

        folder.mkdir()
        (folder / "events.jsonl").write_bytes(b"event")
        return files, dict(
            state="returned",
            elapsed_ns=1,
            thread=str(folder),
            run_id=key("test", str(folder)),
            events=digest(b"event"),
        )

    row = execute(tmp_path, make_case(), solver=solver)
    (tmp_path / row["stages"][0]["slot"] / "events.jsonl").write_bytes(b"changed")
    with pytest.raises(Reject, match="event"):
        execute(tmp_path, make_case())


def test_combined_fails_if_speed_missed_and_checks_pass(tmp_path):
    case = make_case()
    case.cost = "budget"
    ids = count()

    def measured(stage, files, arm):
        return dict(
            run_id=key("control", next(ids)),
            checks={"f": True},
            cost="slow" if stage == 2 else "na",
        )

    case.grade = measured
    row = execute(tmp_path, case, "E")
    assert row["outcome"] == "efficiency"
    assert not trial.report([row])["pairs"]["CE"]


def test_missing_matched_conditions_and_partial_panel(tmp_path):
    feature = make_case()
    rows = [execute(tmp_path, feature, a) for a in "BC"]
    report = trial.report(rows)
    assert report["pairs"]["BC"] == [dict(success_delta=0, active_delta_s=1e-7)]
    assert report["advanced"]["complete"] is False
    rows[1]["plan"]["seconds"] += 1
    with pytest.raises(Reject):
        trial.report(rows)


def test_recomputed_checksum_cannot_promote_a_failure(tmp_path):
    import sqlite3
    from contextlib import closing

    from experiments.full_application_rl.v13.local_generation_v3 import decode, digest, encode

    result = execute(tmp_path, make_case())
    assert result["outcome"] == "semantic"
    slot = result["stages"][-1]["slot"]
    with closing(sqlite3.connect(tmp_path / "trials.sqlite")) as db, db:
        row = decode(db.execute("select body from stages where id=?", (slot,)).fetchone()[0])
        row["outcome"] = "success"
        raw = encode(row)
        db.execute("update stages set body=?,checksum=? where id=?", (raw, digest(raw), slot))
    with pytest.raises(Reject, match="outcome"):
        execute(tmp_path, make_case())


def test_missing_stage_and_dishonest_clock_rejected_by_report(tmp_path):
    from copy import deepcopy

    row = execute(tmp_path, make_case())
    for change in ("incomplete", "clock", "fake", "continuity", "grade"):
        altered = deepcopy(row)
        if change == "incomplete":
            altered["stages"].pop()
        elif change == "clock":
            altered["elapsed_ns"] += 1
        elif change == "fake":
            altered["outcome"] = "success"
        elif change == "grade":
            altered["stages"][1]["grades"].pop()
        else:
            altered["stages"][1]["before"] = "f" * 64
        with pytest.raises(Reject):
            trial.report([altered])


def test_lost_failed_requirement_cannot_be_treated_as_recovery(tmp_path):
    case = make_case()
    ids = count()
    case.grade = lambda stage, *a: dict(
        run_id=key("id", next(ids)), checks={str(stage): stage == 2}, cost="na"
    )
    with pytest.raises(Hold, match="earlier"):
        execute(tmp_path, case)


def test_native_binding_recomputes_proof_and_submission():
    files = {"m.py": b"result"}
    tid, suite = key("tid", 0), key("suite", 0)
    n = dict(
        task_id=tid,
        stage=1,
        collected=["example"],
        failed=[],
        call_failures=[],
        exit_code=0,
        passed=["example"],
        tree_root=trial.tree(files),
        tests_root=suite,
        started_ns=8,
        elapsed_ns=4,
    )
    n["run_id"] = key("h7-extra-run", n)
    g = dict(run_id=n["run_id"], native=n, checks={"example": True}, cost="na")
    binding = trial.NativeBinding(tid, [["example"]], [suite], trial.tree, "h7-extra-run")
    binding.verify(1, files, g)
    for change in (
        dict(task_id=key("tid", 1)),
        dict(tests_root=tid),
        dict(elapsed_ns=1),
        dict(collected=[]),
        dict(stage=2),
        dict(tree_root=tid),
    ):
        with pytest.raises(Reject):
            binding.verify(1, files, dict(g, native=n | change))
    with pytest.raises(Reject):
        binding.verify(1, {"m.py": b"different"}, g)
    with pytest.raises(Reject):
        binding.verify(1, files, dict(g, checks={"fake": True}))


def test_no_self_declared_calibration_panel():
    rows = []
    for i in range(20):
        for draw in range(1, 6):
            rows.append(
                dict(
                    plan=dict(
                        task=key("tid", i),
                        origin=str(i // 2),
                        mechanism=str(i),
                        starter=str(i),
                        phase="calibration",
                        arm="B",
                        steps=["one", "two"],
                        draw=draw,
                    ),
                    outcome="success" if draw == 1 else ("semantic" if draw == 2 else "efficiency"),
                    elapsed_ns=500 * trial.NS,
                    regressions=0,
                )
            )
    assert not trial.advanced(rows)["complete"]
    assert not trial.advanced(rows)["difficulty"]


def test_insufficient_evidence_for_real_solver(tmp_path):
    case = make_case()
    case.grader_id = key("g", "real")

    def solve(files, prompt, ns, folder):
        return files, dict(state="returned", elapsed_ns=42, thread="thread", run_id=key("r", "one"))

    with pytest.raises(Reject, match="evidence"):
        trial.perform(tmp_path, case, "C", 1, solve)


def test_solver_profile_denies_host_files_and_other_tools():
    from tools import lg3_h7_trials as run

    args = run.permissions()
    fs = next(v for v in args if "filesystem=" in v)
    assert '":minimal"="read"' in fs and '":workspace_roots"="write"' in fs
    assert '"/private/tmp"="deny"' in fs and '":root"' not in fs
    assert "permissions.h7.network.enabled=false" in args
    assert 'default_permissions="h7"' in args


def test_diagnostic_edition_cannot_be_reissued(tmp_path):
    case = make_case()
    case.grader_id = key("g", "real")
    with pytest.raises(Reject, match="diagnostic"):
        trial.perform(tmp_path, case, "C", 1, lambda: None, legacy=True)
