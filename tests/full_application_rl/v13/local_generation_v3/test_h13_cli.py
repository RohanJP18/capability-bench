"""Exercise H11 to H13 without dispatching real jobs in CI."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from tools import lg3_h11 as cli
from tools import lg3_h13 as h13

PATH = "src/pkg/api.py"
CHECK = "tests/test_value.py"
NODE = CHECK + "::test_value"
QUOTE = "Make value equal five instead of zero."


def tree(value):
    return {PATH: f"value = {value}\n".encode()}


@pytest.fixture
def prepared(tmp_path, monkeypatch, request):
    trial = getattr(request, "param", None)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    # The grader is mocked. Exercise physical storage admission separately.
    monkeypatch.setattr(
        h13, "shutil", SimpleNamespace(disk_usage=lambda root: SimpleNamespace(free=1 << 30))
    )
    root = tmp_path / "runs"
    work = tmp_path / "workspace"
    args = ["--root", str(root), "--workspace", str(work)]
    calls = []

    def fake(files, script, args, *, timeout, property_tests):
        calls.append(files[PATH])
        success = files[PATH] in (tree("5")[PATH], tree("2 + 3")[PATH])
        issue = dict(path=CHECK, type="AssertionError", api="", line=2)
        if files[PATH] == tree("7")[PATH]:
            issue["line"] = 1
        return json.dumps(
            dict(
                challenge=args[0]["challenge"],
                worker=os.urandom(32).hex(),
                api=["pkg.api.value"],
                collected=[NODE],
                passed=[NODE] if success else [],
                failed=[] if success else [NODE],
                skipped=[],
                exit_code=0 if success else 1,
                problem="",
                issues={} if success else {NODE: issue},
            )
        )

    monkeypatch.setattr(sandbox, "batch", fake)
    task = dict(
        origin="org/pkg",
        revision="a" * 40,
        arm="preview",
        starter=tree("0"),
        reference=tree("5"),
        roots=["src/pkg"],
        prompt=QUOTE,
        suite={CHECK: b"from pkg.api import value\ndef test_value(): assert value == 5\n"},
        changed=[CHECK],
    )
    task["hashes"] = [cli.src.fingerprint(task[k]) for k in ("starter", "reference", "suite")]
    task["id"] = cli.key(
        "h11/task/v1", {k: v for k, v in task.items() if k not in ("starter", "reference", "suite")}
    )
    config = dict(
        mode="controls",
        source="preview",
        model="",
        count=1,
        attempts=3 if trial else 0,
        seconds=10,
        budget_micros=0,
        offset=0,
        scan_limit=1,
    )
    monkeypatch.setattr(cli, "_rows", lambda *a: [dict(parent=task)])
    with cli.store.open_db(root) as db:
        f = cli.prepare(db, "pilot", config)
        seen = set()
        tasks = cli.verified(db, "pilot", f, seen)
        assert tasks
        if trial:
            for i, expr in enumerate(("5", trial, None), 1):
                record = dict(
                    task=task["id"],
                    model="",
                    terminal="submitted" if expr else "transport",
                    cost_micros=0,
                    elapsed_ns=2,
                    tokens=2 if expr else 0,
                    calls=[
                        dict(
                            request_sha256="a" * 64,
                            response_id_sha256=str(i) * 64,
                            submit=True,
                            input_tokens=1,
                            output_tokens=1,
                            cost_micros=0,
                        )
                    ]
                    if expr
                    else [],
                    code=tree(expr) if expr else {},
                )
                cli.store.put(db, "pilot", f"attempt/{i}-1", record)
            cli.store.put(db, "pilot", "complete", dict(spend=0))
        cli.evaluate(db, "pilot", f, tasks, seen, replay=False)
    h13.main(["export", *args])
    assert sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file()) == [
        "request.txt",
        "starter/" + PATH,
    ]
    draft = h13.main(["inspect", *args])
    assert draft["reason"] == "review_required"
    plan = dict(
        task=task["id"],
        solver="operator-one",
        reviewer="operator-two",
        blind=True,
        clauses=[
            dict(quote=QUOTE, explanation="Value must be precisely five.", sites=draft["sites"])
        ],
    )
    (work / "review.json").write_text(json.dumps(plan))
    for folder, expr in [("solution", "2 + 3"), ("mutant-1", "4")]:
        path = work / folder / PATH
        path.parent.mkdir(parents=True)
        path.write_bytes(tree(expr)[PATH])
    return args, work, calls


def test_approval_and_replay(prepared, monkeypatch):
    args, work, calls = prepared
    pin = h13.main(["check", *args])["pin"]
    assert len(calls) == 8
    assert h13.main(["audit", *args])["reason"] == "review_required"
    monkeypatch.setattr(sandbox, "batch", lambda *a, **kw: pytest.fail("replay ran a grade"))
    assert h13.main(["score", *args, "--pin", pin])["reason"] == "reviewed"
    with pytest.raises(Reject):
        h13.main(["score", *args, "--pin", "a" * 64])
    with pytest.raises(Reject):
        h13.main(["check", *args])
    assert len(calls) == 8


@pytest.mark.parametrize(
    "folder,expr",
    [("solution", "5 # copied"), ("solution", "4"), ("mutant-1", "2 + 3"), ("mutant-1", "0")],
)
def test_degenerate_controls(prepared, folder, expr):
    args, work, calls = prepared
    (work / folder / PATH).write_bytes(tree(expr)[PATH])
    with pytest.raises((Reject, Hold)):
        h13.main(["check", *args])


def test_tainted_workspace_cannot_be_used(prepared):
    args, work, calls = prepared
    (work / "solution" / "extra.py").touch()
    with pytest.raises(Reject):
        h13.main(["check", *args])
    assert len(calls) == 4


def test_summary_has_no_unreviewed_difficulty_label():
    from experiments.full_application_rl.v13.local_generation_v3 import h11_report as report

    pair = dict(status="pass", passed=1, failed=0, skipped=0, total=1, elapsed_ns=1)
    fail = dict(pair, status="fail", passed=0, failed=1)
    draws = [
        dict(
            status="solved" if i < 3 else "failed",
            changed=1,
            elapsed_ns=1,
            cost_micros=1,
            tokens=1,
            reason="ok",
            grade=pair if i < 3 else fail,
        )
        for i in range(6)
    ]
    task = dict(
        id="a" * 64,
        origin="org/pkg",
        prompt=QUOTE,
        arm="preview",
        oracle=pair,
        noop=fail,
        draws=draws,
    )
    run = dict(
        tasks=[task],
        count=1,
        attempts=6,
        seconds=10,
        budget_micros=50,
        scanned=1,
        rejected={},
        model="example",
        mode="api",
    )
    md = report.markdown(run)
    assert "Ideal for reward variance" not in md and "H13" in md
    assert "3/6" in md


@pytest.mark.parametrize("prepared", ["3", "7"], indirect=True)
def test_agent_draws_score_only_after_site_review(prepared):
    args, work, calls = prepared
    matched = tree("3")[PATH] in calls
    pending = h13.main(["audit", *args])
    assert pending["rewards"] == [None] * 3
    pin = h13.main(["check", *args])["pin"]
    result = h13.main(["score", *args, "--pin", pin])
    assert result["rewards"] == ([1, 0, None] if matched else [None] * 3)
    assert result["requirements"] == ([[], [1], []] if matched else [[], [], []])
    assert result["reason"] == ("reviewed" if matched else "unmapped_failure")
    assert result["draw_reasons"][-1] == "transport"
    assert result["variance"] is None
    assert "test_value" not in str(result)


def test_pin_rejects_edited_ledger(prepared):
    args, work, _ = prepared
    pin = h13.main(["check", *args])["pin"]
    with cli.store.open_db(work / "evidence") as db:
        db.execute("update records set body=? where name='certificate'", (b"{}",))
    with pytest.raises(Reject, match="evidence drift"):
        h13.main(["score", *args, "--pin", pin])


def test_reused_worker_across_independent_pairs():
    seen = set()
    h13._register(seen, [dict(worker="identical", challenge="first")])
    with pytest.raises(Reject):
        h13._register(seen, [dict(worker="identical", challenge="second")])


@pytest.mark.skipif(os.environ.get("H13_LOCAL") != "1", reason="private H11 historical evidence")
@pytest.mark.parametrize(
    "edition,recover,defect,raw_fails",
    [
        ("callbacks-01", False, "private_state", 6),
        ("click-01", True, "missing_public_rule", 6),
        ("sample-01", False, "fixed_random_sequence", 6),
        ("h12-flags", False, "missing_field_rule", 3),
        ("public-demo", False, "missing_numeric_limit", 0),
    ],
)
def test_original_false_failures(edition, recover, defect, raw_fails):
    args = ["--edition", edition] + (["--recover"] if recover else [])
    with h13._readonly(cli.DEFAULT) as ledger:
        raw = cli.store.get(ledger, edition, "recovery/result" if recover else "result")
        assert raw["overall"]["failed"] == raw_fails
    decision = h13.main(["audit", *args])
    assert decision["reason"] == defect
    assert decision["failed"] == decision["solved"] == 0
    assert decision["unscored"] == raw["overall"]["attempts"]


@pytest.mark.skipif(os.environ.get("H13_LOCAL") != "1", reason="private H11 historical evidence")
@pytest.mark.parametrize(
    "edition,interruptions", [("click-01", 6), ("h12-cron", 5), ("h12-marker", 2)]
)
def test_recoveries_preserve_original(edition, interruptions):
    args = ["audit", "--edition", edition]
    original = h13.main(args)
    recovered = h13.main(args + ["--recover"])
    assert original["draw_reasons"].count("infrastructure") == interruptions
    assert "infrastructure" not in recovered["draw_reasons"]
    assert original == h13.main(args)


@pytest.mark.skipif(os.environ.get("H13_LOCAL") != "1", reason="private H13 accepted evidence")
@pytest.mark.parametrize(
    "edition,case,count,defects",
    [("public-03", 1, 1, 1), ("h12-cron", 2, 6, 2), ("h12-flags-b", 3, 6, 2)],
)
def test_replay_clean_room_and_defects(edition, case, count, defects, monkeypatch):
    monkeypatch.setattr(sandbox, "batch", lambda *a, **kw: pytest.fail("unexpected dispatch"))
    folder = cli.DEFAULT.parent / "h-v13" / f"blind-{case:02}"
    pin = (folder / "pin.txt").read_text().strip()
    args = ["score", "--edition", edition, "--pin", pin, "--workspace", str(folder)]
    checked = h13.main(args + (["--recover"] if case == 2 else []))
    assert checked["reason"] == "reviewed"
    assert checked["rewards"] == [1] * count
    assert checked["controls"] == [1] + [0] * defects
    if case == 2:
        initial = h13.main(args)
        assert initial["unscored"] == 5 and initial["failed"] == 0
        assert initial["variance"] is None


def test_no_live_submission_can_skip_screen(monkeypatch):
    task = dict(prompt="Use a smaller limit", starter={}, reference={}, suite={})
    monkeypatch.setattr(cli, "_credential", lambda: pytest.fail("accessed a credential"))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(Hold, match="incomplete public request"):
        cli.solve(None, "test", dict(attempts=1), [(task, dict(noop=dict(witness_nodes=[])))])


def test_new_run_marks_raw_results(prepared):
    args, _, _ = prepared
    result = cli.main(["replay", *args[:2]])
    raw = json.loads((Path(args[1]) / "pilot" / "report.json").read_text())
    assert raw["assessment"] == "diagnostic_only"
    assert raw["overall"] == result["overall"]


def test_partial_receipt_stays_private_and_never_creates_certificate(prepared, monkeypatch):
    args, work, calls = prepared
    run = cli.grade.run

    def interrupt(*a, **kw):
        if len(calls) == 5:
            raise Hold("sandbox unavailable or timed out")
        return run(*a, **kw)

    monkeypatch.setattr(cli.grade, "run", interrupt)
    with pytest.raises(Hold):
        h13.main(["check", *args])
    with h13._readonly(work / "evidence") as db:
        authority, state = db.execute("select edition,name from records").fetchone()
        assert state == "incomplete"
        assert len(cli.store.get(db, authority, state)["controls"][0]["receipts"]) == 1
    with pytest.raises(Hold):
        h13.main(["score", *args, "--pin", "b" * 64])
    assert len(calls) == 5


def test_public_job_cannot_export_private_inputs(prepared, monkeypatch):
    args, _, _ = prepared
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(Reject, match="local evidence"):
        h13.main(["inspect", *args])


def test_low_disk_blocks_review_before_grading(prepared, monkeypatch):
    args, work, calls = prepared
    monkeypatch.setattr(h13.shutil, "disk_usage", lambda root: SimpleNamespace(free=512 << 20))
    with pytest.raises(Hold, match="low disk"):
        h13.main(["check", *args])
    assert len(calls) == 4
    assert not (work / "evidence").exists()


def test_check_preserves_specific_rejection_reasons():
    assert cli._reason(Hold("request missing_field_rule")) == "missing_field_rule"
    assert cli._reason(Hold("missing numeric requirement")) == "missing_numeric_limit"
    assert cli._reason(Hold("request other-private-info")) == "request"
