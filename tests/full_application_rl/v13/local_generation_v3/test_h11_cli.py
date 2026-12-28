import json
from types import SimpleNamespace

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from tools import lg3_h11 as cli


@pytest.fixture(autouse=True)
def available_disk(monkeypatch):
    # Unit tests use tiny fixtures. Exercise the production floor explicitly below.
    monkeypatch.setattr(
        cli, "shutil", SimpleNamespace(disk_usage=lambda root: SimpleNamespace(free=1 << 30))
    )


def test_low_disk_blocks_before_discovery(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.shutil, "disk_usage", lambda root: SimpleNamespace(free=512 << 20))
    monkeypatch.setattr(cli, "_rows", lambda *args: pytest.fail("must not scan"))
    with pytest.raises(Hold, match="low disk"):
        cli.main(["prepare", "--source", "history-chain", "--root", str(tmp_path)])


def test_manual_cost_and_exposure_guards(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises((Reject, Hold)):
        cli.main(["prepare", "--source", "h10", "--root", str(tmp_path)])
    for flag, bad in [
        ("--seconds", "1801"),
        ("--budget-cents", "2501"),
        ("--count", "0"),
        ("--attempts", "7"),
    ]:
        with pytest.raises((Reject, Hold)):
            cli.main(["prepare", "--root", str(tmp_path), flag, bad])


@pytest.mark.parametrize(
    "tamper", [None, "outage", "missing", "empty", "reused", "no_submit", "no_task"]
)
def test_key_stays_outside_ledger_and_report(monkeypatch, tmp_path, tamper):
    from .test_h11_sources import sample

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    marker = "test-credential-DO-NOT-SAVE"
    monkeypatch.setenv("CAPABILITY_BENCH_OPENAI_API_KEY", marker)
    monkeypatch.setattr(cli.src, "preview", lambda: [dict(arm="preview", lead=dict(fix="a" * 40))])
    monkeypatch.setattr(
        cli.src, "materialize", lambda r: cli.src.build(**(sample() | dict(arm="preview")))
    )
    ids = iter(range(100))

    def run(code, suite, *, roots):
        return dict(
            roots=roots,
            execution_id=str(next(ids)),
            issues={"tests/test_delta.py::test_hidden": dict(type="AssertionError")},
        )

    def pair(*raw, code, suite, reference, role):
        passed = b"1440" in next(iter(code.values()))
        return dict(
            status="pass" if passed else "fail",
            passed=int(passed),
            failed=int(not passed),
            skipped=0,
            total=1,
            elapsed_ns=2,
            witness_nodes=[] if passed else ["tests/test_delta.py::test_hidden"],
        )

    monkeypatch.setattr(cli.grade, "run", run)
    monkeypatch.setattr(cli.grade, "pair", pair)

    def solve(code, prompt, **kwargs):
        assert kwargs["api_key"] == marker and list(code) == ["src/clock/api.py"]
        assert "test_hidden" not in prompt
        return dict(
            terminal="submitted",
            code=code,
            tokens=30,
            cost_micros=100,
            elapsed_ns=50,
            model=kwargs["model"],
            calls=[
                dict(
                    response_id_sha256="1" * 64,
                    request_sha256="2" * 64,
                    submit=True,
                    cost_micros=100,
                    input_tokens=20,
                    output_tokens=10,
                )
            ],
        )

    monkeypatch.setattr(cli.agent, "solve", solve)
    common = ["--root", str(tmp_path)]

    def cmd(*args):
        return cli.main([*args, *common])

    cmd("prepare", "--attempts", "1", "--budget-cents", "500")
    cmd("solve", "--live")
    with pytest.raises((Hold, Reject)):
        cmd("solve", "--live")
    if tamper == "outage":

        def unavailable(*args, **kwargs):
            raise Hold("sandbox unavailable or timed out")

        monkeypatch.setattr(cli.grade, "run", unavailable)
        original = cmd("grade")
        assert original["overall"]["unscored"] == 1
        monkeypatch.setattr(cli.agent, "solve", lambda *a, **kw: pytest.fail("paid relaunch"))
        monkeypatch.setattr(cli.grade, "run", run)
        recovered = cmd("grade", "--recover")
        assert recovered["overall"]["failed"] == 1
        assert recovered["overall"]["cost_micros"] == original["overall"]["cost_micros"]
        with pytest.raises(Reject):
            cmd("grade", "--recover")
        monkeypatch.setattr(cli.grade, "run", lambda *a, **kw: pytest.fail("guest on replay"))
        assert cmd("replay") == original
        assert cmd("replay", "--recover") == recovered
        assert (tmp_path / "pilot" / "recovery" / "summary.md").is_file()
        return
    if tamper:
        read = cli.store.get

        def malformed(db, name, key):
            data = read(db, name, key)
            if key.startswith("attempt/"):
                if tamper == "missing":
                    del data["calls"][0]["response_id_sha256"]
                elif tamper == "empty":
                    data.update(calls=[], cost_micros=0)
                elif tamper == "reused":
                    data["calls"][0]["cost_micros"] = 50
                    data["calls"] *= 2
                elif tamper == "no_submit":
                    data["calls"][0]["submit"] = False
                else:
                    del data["task"]
            return data

        monkeypatch.setattr(cli.store, "get", malformed)
        monkeypatch.setattr(cli.grade, "run", lambda *a, **kw: pytest.fail("invalid draw graded"))
        with pytest.raises(Reject):
            cmd("grade")
        return
    result = cmd("grade")
    assert result["overall"]["failed"] == 1
    with pytest.raises(Reject):
        cmd("grade", "--recover")
    monkeypatch.setattr(cli.grade, "run", lambda *a, **kw: pytest.fail("guest on replay"))
    monkeypatch.setattr(cli.agent, "solve", lambda *a, **kw: pytest.fail("solver on replay"))
    assert cmd("replay") == result
    assert all(marker.encode() not in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())
    assert "test_hidden" not in json.dumps(result)


def test_hidden_helpers_do_not_prove_hardness():
    private = dict(type="AttributeError", api="x.Clock._correct_utc_offset")
    with pytest.raises(Hold):
        cli.witness({"issues": {"tests/test_a.py::case": private}}, ["tests/test_a.py"])
    with pytest.raises(Hold):
        cli.witness(
            {"issues": {"tests/test_a.py::case": dict(type="unclassified")}}, ["tests/test_a.py"]
        )
    cli.witness(
        {"issues": {"tests/test_a.py::case": dict(type="AssertionError")}}, ["tests/test_a.py"]
    )


def test_invalid_offset(tmp_path):
    with pytest.raises(Reject):
        cli.main(["prepare", "--root", str(tmp_path), "--offset", "-1"])


def test_request_deadline_is_hard_and_restores_previous_handler():
    import signal
    import time

    if not hasattr(signal, "setitimer"):
        pytest.skip("requires POSIX interval timers")
    saved = signal.getsignal(signal.SIGALRM)
    with pytest.raises(TimeoutError):
        with cli.deadline(0.04):
            time.sleep(1)
    assert signal.getsignal(signal.SIGALRM) == saved
    assert signal.getitimer(signal.ITIMER_REAL)[0] == 0


def test_repeat_keeps_source_and_never_dispatches_on_replay(tmp_path):
    with cli.store.open_db(tmp_path) as db:
        cli.store.put(
            db, "root", "freeze", dict(config=dict(source="h10"), admitted=["candidate/0"])
        )
        with pytest.raises(Reject):
            cli._rows(db, dict(repeat="root/1", source="preview"))


def test_public_tasks_must_have_visible_prompts(monkeypatch, tmp_path):
    from .test_h11_sources import sample

    monkeypatch.setattr(cli.src, "preview", lambda: [dict(arm="preview", lead=dict(fix="a" * 40))])
    monkeypatch.setattr(
        cli.src,
        "materialize",
        lambda r: cli.src.build(
            **(
                sample()
                | dict(arm="preview", message="Change how private instances store the clock.")
            )
        ),
    )
    monkeypatch.setattr(
        cli.grade, "run", lambda *a, **kw: pytest.fail("ineligible prompt reached grader")
    )
    with pytest.raises(Hold, match="no valid tasks"):
        cli.main(["prepare", "--root", str(tmp_path)])
    assert json.loads((tmp_path / "pilot" / "report.json").read_text())["rejected"] == {
        "request": 1
    }


def test_private_dependency_in_changed_test_never_reaches_solver(monkeypatch, tmp_path):
    from .test_h11_sources import sample

    monkeypatch.setattr(cli.src, "preview", lambda: [dict(arm="preview", lead=dict(fix="a" * 40))])
    fields = sample() | dict(
        arm="preview", suite={"tests/test_delta.py": b"def test_hidden(): assert subject._state"}
    )
    monkeypatch.setattr(cli.src, "materialize", lambda r: cli.src.build(**fields))
    monkeypatch.setattr(
        cli,
        "controls",
        lambda *a, **kw: dict(noop=dict(witness_nodes=["tests/test_delta.py::test_hidden"])),
    )
    with pytest.raises(Hold, match="no valid tasks"):
        cli.main(["prepare", "--root", str(tmp_path)])
    assert json.loads((tmp_path / "pilot" / "report.json").read_text())["rejected"] == {
        "implementation_detail": 1
    }
