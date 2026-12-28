"""H9 verifies private observations without running any project code on the host."""

import io
import json
import os
import shutil
import signal
import subprocess
import tarfile
from types import SimpleNamespace

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, digest, encode, valid_id
from tools import lg3_h7_trials as h7
from tools import lg3_h9_guest as guest

ROOTS = ["src/demo"]
TARGET = "tests/test_demo.py::TestDemo::test_new[1]"
OTHER = "test_plain.py::test_old"
SKIP = "test_plain.py::test_other_platform"
FILES = {
    "src/demo/__init__.py": b"old = True\n",
    "test_plain.py": b"def test_old(): assert True\n",
    "tests/test_demo.py": b"class TestDemo:\n    def test_new(self):\n        assert 1 == 2\n",
}


def phase(node, when, outcome="passed", *, line=0, kind="", detail="", api=""):
    return dict(node=node, when=when, outcome=outcome, line=line, kind=kind, detail=detail, api=api)


def report(failure=None):
    return dict(
        tests=[OTHER, SKIP, TARGET],
        reports=[
            phase(OTHER, "setup"),
            phase(OTHER, "call"),
            phase(OTHER, "teardown"),
            phase(SKIP, "setup", "skipped", detail="platform"),
            phase(SKIP, "teardown"),
            phase(TARGET, "setup"),
            failure or phase(TARGET, "call"),
            phase(TARGET, "teardown"),
        ],
        collection=[],
        code=int(bool(failure)),
        log="pytest log",
        rss_kib=256,
        duration_ns=100,
    )


def assertion(detail="assert 1 == 2", line=3):
    return phase(TARGET, "call", "failed", kind="AssertionError", detail=detail, line=line)


@pytest.fixture
def docker(monkeypatch):
    """Supply only protocol records. No host execution of the worker or test tree."""
    calls = []
    packets = []

    def call(*args, **options):
        calls.append((args, options))
        return 0, encode(packets.pop(0)).decode() + "\n"

    monkeypatch.setattr(guest.sandbox, "image_id", lambda: "sha256:" + "a" * 64)
    monkeypatch.setattr(guest.sandbox, "call", call)
    monkeypatch.setattr(guest, "_dependencies", lambda files: {"_property/pin.py": b"# pin"})
    return calls, packets


def pair(docker, *packets, **options):
    docker[1].extend(packets or [report(), report()])
    return guest.run_pair(FILES, roots=ROOTS, **options)


def test_fresh_offline_overlays_retain_full_ids_and_bind_outcomes(docker):
    calls, _ = docker
    expected = guest.verify_pair(pair(docker), targets=[TARGET])
    overlay = {"src/demo/__init__.py": b"old = False\n"}
    failed = pair(docker, report(assertion()), report(assertion()), overlay=overlay)
    result = guest.verify_pair(failed, expected=expected, targets=[TARGET], failures=[TARGET])
    assert result["passed"] == [OTHER]
    assert result["skipped"] == [SKIP]
    assert result["failed"] == [TARGET]
    assert result["errors"] == []
    assert result["failures"] == {
        TARGET: {"line": 3, "type": "AssertionError", "detail": "assert 1 == 2"}
    }
    assert result["suite"] == expected["suite"] and result["tree"] != expected["tree"]
    assert failed[0]["receipt"] != failed[1]["receipt"]
    assert failed[0]["workspace"] != failed[1]["workspace"]
    assert [r["round"] for r in failed] == [1, 2]
    assert len(calls) == 4
    for args, options in calls:
        assert args[0] == "run" and "--pull=never" in args
        assert "--network=none" in args and "--read-only" in args
        assert "--user=65534:65534" in args and "--cap-drop=ALL" in args
        assert not any(a.startswith(("--mount", "--volume")) for a in args)
        assert options["timeout"] == 120
    with tarfile.open(fileobj=io.BytesIO(calls[-1][1]["data"])) as archive:
        for path, raw in (FILES | overlay).items():
            assert archive.extractfile(path).read() == raw
    assert FILES["src/demo/__init__.py"] == b"old = True\n"


@pytest.mark.parametrize("path", ["test_plain.py", "src/demo/tests/test_one.py", "src/demo/x.txt"])
def test_overlay_is_production_only(docker, path):
    with pytest.raises(ValueError):
        guest.run(FILES | {path: b""}, roots=ROOTS, overlay={path: b"changed"})
    assert not docker[0]


@pytest.mark.parametrize("path", ["../x", "/bad", "x/../../t", "_property/pin.py", "TEST_plain.py"])
def test_reject_unsafe_or_colliding_input_before_execution(docker, path):
    with pytest.raises(ValueError):
        guest.run(FILES | {path: b"x"}, roots=ROOTS)
    assert not docker[0]


def test_no_download_or_run_on_missing_locked_dependency(monkeypatch, tmp_path):
    monkeypatch.setattr(guest.h8, "CACHE", tmp_path)
    monkeypatch.setattr(guest.sources, "download", lambda url: pytest.fail("network"))
    monkeypatch.setattr(guest.sandbox, "call", lambda *a, **k: pytest.fail("Docker launched"))
    with pytest.raises(RuntimeError, match="wheel"):
        guest.run(FILES | {"test_extra.py": b"import pretend"}, roots=ROOTS)


def test_pinned_support_handles_grouped_imports_without_executing_code(monkeypatch):
    def wheel(directory, pin):
        return {"_property/" + pin: b"pin"}

    monkeypatch.setattr(guest.h8, "wheel_files", wheel)
    files = {
        "test_demo.py": b"raise RuntimeError()\nimport pretend as fake, attr\n",
        "src/demo/__init__.py": b"from loguru import logger",
        "bad.py": b"def broken(",
    }
    pins = {
        guest.h8.WHEELS["pretend/1.0.9"],
        guest.h8.WHEELS["loguru/0.7.3"],
        guest.h8.lg3_h_runtime.PINS["attrs"]["sha256"],
    }
    assert guest._dependencies(files).keys() == {"_property/" + pin for pin in pins}


def test_timeout_cleans_up_exact_guest_and_never_retries(docker, monkeypatch):
    calls = []

    def timeout(*args, **kwargs):
        calls.append(args)
        if args[0] == "run":
            raise guest.sandbox.InfrastructureError("timeout")

    monkeypatch.setattr(guest.sandbox, "call", timeout)
    with pytest.raises(guest.sandbox.InfrastructureError, match="timeout"):
        guest.run(FILES, roots=ROOTS, timeout=2)
    launch, cleanup = calls
    assert cleanup == ("rm", "-f", launch[launch.index("--name") + 1])


def test_requested_api_only_at_call_site(docker):
    failed = phase(
        TARGET,
        "call",
        "failed",
        kind="ImportError",
        detail="cannot import name 'new' from 'demo'",
        line=3,
        api="demo.new",
    )
    rows = pair(docker, report(failed), report(failed))
    actual = guest.verify_pair(rows, failures=[TARGET], missing_api={TARGET: "demo.new"})
    assert actual["missing_api"] == {TARGET: "demo.new"}
    for allowed in (None, {TARGET: "demo.unrelated"}):
        with pytest.raises(ValueError, match="API"):
            guest.verify_pair(rows, failures=[TARGET], missing_api=allowed)


@pytest.mark.parametrize(
    ("kind", "when", "api"),
    [
        ("ImportError", "call", ""),
        ("ModuleNotFoundError", "call", "elsewhere.missing"),
        ("AttributeError", "call", ""),
        ("AssertionError", "setup", ""),
        ("AssertionError", "teardown", ""),
        ("RuntimeError", "call", ""),
    ],
)
def test_errors_cannot_be_accepted_as_failures(docker, kind, when, api):
    packet = report()
    index = {"setup": 5, "call": 6, "teardown": 7}[when]
    packet["reports"][index] = phase(
        TARGET, when, "failed", line=3, kind=kind, detail="assert fake", api=api
    )
    if when == "setup":
        packet["reports"].pop(6)
    packet["code"] = 1
    rows = pair(docker, packet, packet)
    assert rows[0]["errors"] == [TARGET] and not rows[0]["failed"]
    assert TARGET not in rows[0]["passed"]
    with pytest.raises(ValueError):
        guest.verify_pair(rows, failures=[TARGET])


def test_failed_collection_and_no_tests_are_not_valid_runs(docker):
    for code, diagnostics in [(2, ["missing module"]), (5, [])]:
        bad = dict(report(), code=code, collection=diagnostics, tests=[], reports=[])
        with pytest.raises(ValueError):
            guest.verify_pair(pair(docker, bad, bad))


def test_reject_omitted_duplicate_skipped_or_drifted_checks(docker):
    expected = guest.verify_pair(pair(docker))
    with pytest.raises(ValueError, match="target"):
        guest.verify_pair(pair(docker), targets=[SKIP])
    for bad in [
        dict(report(), tests=[OTHER, SKIP, TARGET, TARGET]),
        dict(report(), reports=report()["reports"][:-1]),
        dict(report(), reports=report()["reports"] + [phase(TARGET, "call")]),
        dict(report(), tests=[OTHER, SKIP], reports=report()["reports"][:5]),
        dict(
            report(),
            tests=[OTHER, TARGET],
            reports=report()["reports"][:3] + report()["reports"][5:],
        ),
        dict(report(), code=1),
    ]:
        with pytest.raises(ValueError):
            guest.verify_pair(pair(docker, bad, bad), expected=expected)


def test_repeat_must_match_input_reason_and_assertion_line(docker):
    rows = pair(docker)
    other = pair(docker, overlay={"src/demo/__init__.py": b"changed"})
    for runs in ([rows[0], rows[0]], [rows[0], other[1]], rows[:1], rows[::-1]):
        with pytest.raises(ValueError):
            guest.verify_pair(runs)
    for second in (assertion(line=2), assertion("different value"), assertion(line=0)):
        with pytest.raises(ValueError):
            guest.verify_pair(pair(docker, report(assertion()), report(second)), failures=[TARGET])
    with pytest.raises(ValueError):
        guest.verify_pair(pair(docker, report(assertion()), report(assertion())))
    with pytest.raises(ValueError):
        guest.inventory(dict(rows[0], log="changed"))


def test_frozen_runtime_suite_and_skip_reasons(docker, monkeypatch):
    expected = guest.verify_pair(pair(docker))
    changed = report()
    changed["reports"][3]["detail"] = "different reason"
    with pytest.raises(ValueError, match="inventory"):
        guest.verify_pair(pair(docker, changed, changed), expected=expected)
    with pytest.raises(ValueError, match="suite"):
        docker[1].extend([report(), report()])
        rows = guest.run_pair(FILES | {"test_plain.py": b"# changed"}, roots=ROOTS)
        guest.verify_pair(rows, expected=expected)
    monkeypatch.setattr(guest, "_dependencies", lambda files: {"_property/pin.py": b"other"})
    with pytest.raises(ValueError, match="dependencies"):
        guest.verify_pair(pair(docker), expected=expected)


def test_grade_key_and_observation_scope(docker):
    key = "a" * 64
    rows = pair(docker, report(assertion()), report(assertion()), grade_key=key)
    assert {r["grade_key"] for r in rows} == {key}
    with pytest.raises(ValueError, match="target"):
        guest.verify_pair(rows, targets=[OTHER], failures=[TARGET])
    with pytest.raises(ValueError, match="grade key"):
        pair(docker, grade_key="wrong")


@pytest.mark.parametrize(
    "change",
    [
        {"code": False},
        {"elapsed_ns": 1, "duration_ns": 1_000_000_000},
        {"rss_kib": True},
        {"workspace": "a" * 64},
        {"collection": ["missing import"]},
        {"passed": [SKIP, TARGET]},
        {"unknown": 0},
        {"log": "different"},
    ],
)
def test_replay_rejects_invalid_payload_even_with_matching_hash(docker, change):
    row = pair(docker)[0] | change
    row.pop("receipt")
    row["receipt"] = guest.identity("receipt", row)
    with pytest.raises(ValueError):
        guest.inventory(row)


def test_malformed_phase_cannot_hide_failure(docker):
    bad = report()
    bad["reports"][6].update(kind="AssertionError", detail="wrong", line=3)
    with pytest.raises(ValueError):
        guest.verify_pair(pair(docker, bad, bad))


@pytest.mark.skipif(os.getenv("H9_GUEST_TESTS") != "1", reason="requires local offline V12 Docker")
def test_tiny_docker_smoke():
    files = {
        "src/demo/__init__.py": b"old = True\n",
        "test_plain.py": (
            b"import os, pathlib, pytest\n"
            b"def test_old():\n"
            b"    assert os.getuid() == 65534\n"
            b"    assert os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] == '1'\n"
            b"    assert not pathlib.Path('fresh').exists()\n"
            b"    pathlib.Path('fresh').touch()\n"
            b"@pytest.mark.skip(reason='platform')\n"
            b"def test_other_platform(): pass\n"
        ),
        "tests/test_demo.py": (
            b"import pytest\n"
            b"class TestDemo:\n"
            b"    @pytest.mark.parametrize('value', [1])\n"
            b"    def test_new(self, value):\n"
            b"        from demo import new\n"
            b"        assert new == value\n"
        ),
    }
    clean = guest.run_pair(files, roots=ROOTS, overlay={"src/demo/__init__.py": b"new = 1"})
    expected = guest.verify_pair(clean, targets=[TARGET])
    assert expected["passed"] == [OTHER, TARGET] and expected["skipped"] == [SKIP]
    rows = guest.run_pair(files, roots=ROOTS)
    guest.verify_pair(rows, expected=expected, failures=[TARGET], missing_api={TARGET: "demo.new"})
    assert rows[0]["failures"][TARGET]["line"] == 5
    check = guest.run(files, roots=ROOTS, overlay={"src/demo/__init__.py": b"new = 2"})
    assert check["failures"][TARGET]["line"] == 6
    assert "assert 2 == 1" in check["failures"][TARGET]["detail"]
    broken = guest.run(files | {"test_import.py": b"from demo import new"}, roots=ROOTS)
    assert broken["collection"] and "ImportError" in str(broken["collection"])
    with pytest.raises(ValueError):
        guest.inventory(broken)

    diagnostic = guest.run(
        {
            "src/demo/__init__.py": b"def crash(): assert False",
            "test_diagnostics.py": (
                b"import pytest, demo\n"
                b"def test_internal(): demo.crash()\n"
                b"def test_dependency(): import missing_dependency\n"
                b"@pytest.mark.xfail(reason='known')\n"
                b"def test_known(): assert False\n"
                b"@pytest.mark.xfail(reason='unexpected')\n"
                b"def test_unexpected_pass(): pass\n"
            ),
        },
        roots=ROOTS,
    )
    assert diagnostic["failed"] == []
    assert diagnostic["skipped"] == ["test_diagnostics.py::test_known"]
    assert diagnostic["errors"] == [
        "test_diagnostics.py::test_dependency",
        "test_diagnostics.py::test_internal",
        "test_diagnostics.py::test_unexpected_pass",
    ]


PUBLIC = {"src/demo/__init__.py": b"old = True\n"}
NS = 10**9


@pytest.fixture
def solver(tmp_path, monkeypatch):
    """Only fakes can touch the solver process or signal its process group."""
    state = SimpleNamespace(
        folder=tmp_path / "attempt",
        now=NS,
        version="codex-cli 0.180.0",
        workspaces=[],
        commands=[],
        signals=[],
        exit=0,
        timeout=False,
        survivor=False,
        duration=12 * NS,
        edit=lambda path: None,
        events=[
            {"type": "thread.started", "thread_id": "session-a"},
            {"type": "turn.started", "turn_id": "request-a"},
            {
                "type": "turn.completed",
                "usage": {"input_tokens": 10, "cached_input_tokens": 4, "output_tokens": 3},
            },
        ],
    )

    def version(command, **kwargs):
        assert command == ["/fake/codex", "--version"]
        return SimpleNamespace(returncode=0, stdout=state.version + "\n")

    def probe(command, workspace):
        assert command == "/fake/codex" and not list(workspace.iterdir())
        assert tmp_path not in workspace.parents
        state.workspaces.append(workspace)
        state.now += 99 * NS

    def signal_group(pid, sig):
        assert pid == state.pid
        if sig == 0 and not state.survivor:
            raise ProcessLookupError
        if sig == signal.SIGKILL:
            state.signals.append(sig)
            state.survivor = False

    def launch(cmd, **kwargs):
        state.commands.append(cmd)
        state.pid = 100_000_000 + len(state.commands)
        workspace = kwargs["cwd"]
        assert workspace == state.workspaces[-1]
        assert (workspace / "src/demo/__init__.py").read_bytes() == PUBLIC["src/demo/__init__.py"]
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["start_new_session"] is True
        assert kwargs["env"]["PYTHONDONTWRITEBYTECODE"] == "1"
        assert "OPENAI_API_KEY" not in kwargs["env"]
        assert "H9_PRIVATE" not in kwargs["env"]
        state.release = state.now
        state.now += 2 * NS
        state.edit(workspace)
        for event in state.events:
            data = event if isinstance(event, bytes) else json.dumps(event).encode()
            kwargs["stdout"].write(data + b"\n")

        def wait(timeout=None):
            if timeout is None:
                assert state.signals == [signal.SIGKILL]
                state.now += NS
                return -signal.SIGKILL
            assert timeout == 1798
            state.now = state.release + state.duration
            if state.timeout:
                raise subprocess.TimeoutExpired("fake", timeout)
            return state.exit

        return SimpleNamespace(pid=state.pid, wait=wait)

    monkeypatch.setenv("OPENAI_API_KEY", "do-not-copy")
    monkeypatch.setenv("H9_PRIVATE", "private")
    monkeypatch.setattr(shutil, "which", lambda command: "/fake/codex")
    monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=1 << 30))
    monkeypatch.setattr(subprocess, "run", version)
    monkeypatch.setattr(subprocess, "Popen", launch)
    monkeypatch.setattr(h7, "isolate", probe)
    monkeypatch.setattr(os, "killpg", signal_group, raising=False)
    monkeypatch.setattr(guest, "time", SimpleNamespace(monotonic_ns=lambda: state.now))
    return state


def test_solver_only_exposes_production_and_seals_new_modules(solver):
    def edit(path):
        (path / "src/demo/__init__.py").write_bytes(b"from .extra import old\n")
        (path / "src/demo/extra.py").write_bytes(b"old = False\n")

    solver.edit = edit
    files, meta = guest.solve(PUBLIC, "Implement the public behavior.", solver.folder, roots=ROOTS)
    assert files == {
        "src/demo/__init__.py": b"from .extra import old\n",
        "src/demo/extra.py": b"old = False\n",
    }
    assert not solver.workspaces[0].exists()
    (cmd,) = solver.commands
    assert cmd[:8] == [
        "/fake/codex",
        "exec",
        "--ignore-user-config",
        "--model",
        "gpt-6.3-astra",
        "--effort",
        "medium",
        "--ephemeral",
    ]
    assert cmd[8:-1] == [
        *h7.permissions(),
        "-c",
        'approval_policy="never"',
        "--disable",
        "plugins",
        "--disable",
        "apps",
        "--disable",
        "memories",
        "--no-subagents",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--cd",
        str(solver.workspaces[0]),
        "--json",
    ]
    assert cmd[-1].startswith("Implement the public behavior.")
    assert "1800 seconds" in cmd[-1] and "new" in cmd[-1]
    assert str(solver.folder) not in cmd[-1]
    identifiers = {k: meta[k] for k in ("session", "request", "process", "workspace")}
    assert all(valid_id(v) for v in identifiers.values()) and len(set(identifiers.values())) == 4
    assert meta == dict(
        **identifiers,
        start_ns=100 * NS,
        seal_ns=112 * NS,
        stop_ns=112 * NS,
        terminal="submitted",
        transcript=digest((solver.folder / "events.jsonl").read_bytes()),
        isolated=True,
        integrity=True,
        cost_micros=0,
        tokens=13,
    )


def test_solver_keeps_real_identifiers_distinct_and_reuse_observable(solver):
    def dispatch(index):
        return guest.solve(PUBLIC, "task", solver.folder.with_name(str(index)), roots=ROOTS)[1]

    first = dispatch(1)
    solver.events[0]["thread_id"] = "session-b"
    solver.events[1]["turn_id"] = "request-b"
    second = dispatch(2)
    assert all(first[k] != second[k] for k in ("session", "request", "process", "workspace"))
    duplicate = dispatch(3)
    assert all(duplicate[k] == second[k] for k in ("session", "request"))


def test_solver_accepts_only_exact_deadline_seal(solver):
    solver.duration = 1800 * NS
    solver.events[1].pop("turn_id")
    files, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert files == PUBLIC and meta["terminal"] == "deadline"
    assert valid_id(meta["request"]) and meta["seal_ns"] - meta["start_ns"] == 1800 * NS


def test_solver_accepts_unchanged_older_source(solver):
    def edit(path):
        os.utime(path / "src/demo/__init__.py", (1, 1))

    solver.edit = edit
    submitted, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert submitted == PUBLIC and meta["terminal"] == "submitted"


def test_solver_rejects_unfinished_group_before_seal(solver):
    solver.survivor = True
    result, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert not result and meta["terminal"] == "infrastructure"
    assert solver.signals == [signal.SIGKILL] and "seal_ns" not in meta


@pytest.mark.parametrize("fault", ["wrong_turn", "wrong_thread", "model", "duplicate", "failed"])
def test_solver_checks_actual_turn_and_preserves_observed_identity(solver, fault):
    if fault == "wrong_turn":
        solver.events[-1]["turn_id"] = "another"
    elif fault == "wrong_thread":
        solver.events[-1]["thread_id"] = "another"
    elif fault == "model":
        solver.events[1]["model"] = "fallback"
    elif fault == "duplicate":
        solver.events[-1] = (
            b'{"type":"turn.failed","type":"turn.completed",'
            b'"usage":{"input_tokens":1,"output_tokens":2}}'
        )
    else:
        solver.events[-1] = {"type": "turn.failed"}
    files, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert not files and meta["terminal"] == "transport"
    assert valid_id(meta["session"]) and valid_id(meta["request"])


@pytest.mark.parametrize("reason", ["timeout", "late", "survivor"])
def test_solver_never_backdates_or_grades_untrusted_deadline(solver, reason):
    solver.duration = 1800 * NS + 1
    solver.timeout = reason == "timeout"
    solver.survivor = reason == "survivor"
    files, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert files == {} and meta["terminal"] == "infrastructure"
    assert meta.get("seal_ns") is None
    assert meta["stop_ns"] == solver.now
    assert len(solver.commands) == 1
    assert solver.signals == ([] if reason == "late" else [signal.SIGKILL])


@pytest.mark.parametrize(
    "failure", ["exit", "broken", "repeated", "missing", "bad_usage", "error", "trailing"]
)
def test_solver_transport_preserves_raw_log_but_no_submission(solver, failure):
    if failure == "exit":
        solver.exit = 1
    elif failure == "broken":
        solver.events.append(b"{")
    elif failure == "repeated":
        solver.events.append(solver.events[-1])
    elif failure == "missing":
        solver.events.pop()
    elif failure == "bad_usage":
        solver.events[-1]["usage"]["input_tokens"] = True
    elif failure == "error":
        solver.events.insert(2, {"type": "turn.failed"})
    elif failure == "trailing":
        solver.events.append(None)
    files, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert files == {} and meta["terminal"] == "transport"
    assert meta["transcript"] == digest((solver.folder / "events.jsonl").read_bytes())
    assert len(solver.commands) == 1


@pytest.mark.parametrize(
    "name",
    [
        "outsider.py",
        "src/other/extra.py",
        "src/demo/conftest.py",
        "src/demo/pytest.ini",
        "src/demo/tests/test_extra.py",
        "src/demo/test_extra.py",
        "src/demo/extra_test.py",
        "src/demo/thing_tests/helper.py",
        "src/demo/extra.pyi",
        "src/demo/.config/override.py",
        "src/demo/setup.py",
        "src/demo/module-with-dashes.py",
        "src/demo/pyproject.toml",
        "src/demo/.git/config",
        "src/demo/sitecustomize.py",
    ],
)
def test_solver_invalid_edits_cannot_reach_grading(solver, name):
    def edit(workspace):
        target = workspace / name
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(b"forbidden")

    solver.edit = edit
    files, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert files == {} and meta["integrity"] is False and meta["terminal"] == "invalid"


@pytest.mark.parametrize("problem", ["symlink", "hardlink", "removed", "directory", "oversized"])
def test_solver_rejects_unsafe_workspace(solver, problem):
    def edit(workspace):
        old = workspace / "src/demo/__init__.py"
        new = old.with_name("other.py")
        if problem == "symlink":
            new.symlink_to(old)
        elif problem == "hardlink":
            os.link(old, new)
        elif problem == "removed":
            old.unlink()
        elif problem == "directory":
            (workspace / ".codex").mkdir()
        else:
            new.write_bytes(b"x" * ((2 << 20) + 1))

    solver.edit = edit
    result, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert not result and meta["integrity"] is False


def test_solver_profile_and_private_tree_fail_before_dispatch(solver):
    with pytest.raises(ValueError):
        guest.solve(FILES, "private", solver.folder, roots=ROOTS)
    solver.version = "codex-cli 0.181.0"
    with pytest.raises(Hold):
        guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert not solver.commands


def test_solver_probe_failure_never_exposes_files(solver, monkeypatch):
    def reject(command, workspace):
        assert not list(workspace.iterdir())
        raise Hold("isolation failed")

    monkeypatch.setattr(h7, "isolate", reject)
    with pytest.raises(Hold, match="isolation"):
        guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
    assert not solver.commands


def test_solver_metadata_enters_trials_only_after_seal(solver):
    from experiments.full_application_rl.v13.local_generation_v3 import h9_trials

    def submit(slot):
        files, meta = guest.solve(PUBLIC, "task", solver.folder, roots=ROOTS)
        bound = {p: digest(raw) for p, raw in files.items()}
        return dict(meta, clock=slot["clock"], submission=guest.identity("tree", bound))

    slot = {
        k: digest(k.encode())
        for k in (
            "clock",
            "policy",
            "edition",
            "task",
            "view",
            "suite",
            "runtime",
            "image",
            "grader",
            "prompt",
            "starter",
            "reference",
            "blind",
            "freeze",
        )
    }
    slot.update(
        mode="synthetic",
        limit_ns=1800 * NS,
        profile=guest.identity("profile", h7.trial.POLICY),
        round=1,
        ordinal=1,
        checks={TARGET: dict(clause="test", lines=[3], missing_api=None)},
        skips={},
    )
    slot["id"] = guest.identity("assignment", slot)
    requests = []
    event = h9_trials.attempt(slot, submit, requests.append)
    assert requests == [h9_trials.grade_requests(event["draw"])[0]]
    assert event["draw"]["terminal"] == "submitted"
