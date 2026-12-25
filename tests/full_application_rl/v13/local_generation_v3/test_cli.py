import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import __main__ as cli


def _run_cli(capsys, argv):
    status = cli.main(argv)
    captured = capsys.readouterr()
    assert captured.err == ""
    return status, json.loads(captured.out)


def test_scored_cli_holds_without_independent_custody(capsys):
    status, payload = _run_cli(capsys, ["check", "--profile", "scored"])

    assert status == 2
    assert payload == {
        "state": "held",
        "reason": "scored profile only supports verify",
        "qualification": "HOLD",
        "production": "BLOCKED",
    }


def test_scored_cli_checks_pins_then_replays_stores_and_stays_review_pending(capsys, monkeypatch):
    custody = "/private/tmp/lg3-evaluation"
    registry = {
        "roots": {"evaluation": custody},
        "final": "1" * 64,
        "roles": "3" * 64,
        "grants": [["a" * 64, "2" * 64, "evaluation", "evaluation", 4_000_000_000]],
    }
    calls = []
    monkeypatch.setattr(cli, "pinned_producer_manifest", lambda root: calls.append(("pin", root)))
    monkeypatch.setattr(
        cli, "load_production_registry", lambda root: calls.append(("registry", root)) or registry
    )
    monkeypatch.setattr(cli, "grant_commitment", lambda _registry: "4" * 64)
    monkeypatch.setattr(
        cli,
        "authorize",
        lambda _registry, actor, view, role: calls.append(("authorize", actor, view, role)),
    )
    monkeypatch.setattr(
        cli,
        "verify_production_custody",
        lambda _root: {"final": "5" * 64, "stores": [{"receipts": 7}] * 15},
    )

    status, payload = _run_cli(
        capsys,
        [
            "verify",
            "--profile",
            "scored",
            "--custody",
            custody,
            "--custody-lock",
            "1" * 64,
            "--grants-lock",
            "4" * 64,
            "--roles-lock",
            "3" * 64,
        ],
    )

    assert status == 0
    assert payload["state"] == "review_pending"
    assert payload["reason"] == (
        "automated custody replay passed; three independent reviews required"
    )
    assert payload["qualification"] == "HOLD"
    assert payload["production"] == "BLOCKED"
    assert payload["final"] == "5" * 64
    assert payload["stores"] == 15
    assert payload["receipts"] == 105
    assert [call[0] for call in calls] == ["pin", "registry", "authorize"]


@pytest.mark.parametrize(
    "argv",
    [
        ["verify", "--profile", "discovery", "--profile", "scored"],
        ["verify", "--run", "run-a", "--run", "run-b", "--lock", "0" * 64],
        ["verify", "--unknown", "value"],
        ["verify", "--profiled", "discovery"],
        ["verify", "--run"],
    ],
)
def test_cli_rejects_duplicate_unknown_and_malformed_arguments(capsys, argv):
    status, payload = _run_cli(capsys, argv)

    assert status == 1
    assert payload["state"] == "held"
    assert payload["production"] == "BLOCKED"
    assert payload["qualification"] == "HOLD"


@pytest.mark.parametrize("locator", ["relative/path", "/tmp/../private", "file:///tmp/store"])
def test_scored_cli_rejects_malformed_custody_locator(capsys, monkeypatch, locator):
    monkeypatch.setattr(cli, "pinned_producer_manifest", lambda _root: [])
    monkeypatch.setattr(cli, "load_production_registry", lambda _root: pytest.fail("registry read"))

    status, payload = _run_cli(
        capsys,
        [
            "verify",
            "--profile",
            "scored",
            "--custody",
            locator,
            "--custody-lock",
            "1" * 64,
            "--grants-lock",
            "2" * 64,
            "--roles-lock",
            "3" * 64,
        ],
    )

    assert status == 1
    assert payload["reason"] == "malformed custody locator"
    assert payload["state"] == "held"


def test_discovery_check_is_bounded_and_never_dispatches(capsys, monkeypatch):
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v2.audit.check",
        lambda *_args, **_kwargs: pytest.fail("read-only CLI dispatched LG2 work"),
    )

    status, payload = _run_cli(
        capsys,
        ["check", "--profile", "discovery", "--input", "flow", "--run", "cli-check"],
    )

    assert status == 2
    assert payload["state"] == "held"
    assert payload["reason"] == "discovery collection requires LG3 intent adapter"
    assert payload["production"] == "BLOCKED"


def test_discovery_verify_rejects_legacy_lg2_lock(capsys, monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import audit

    monkeypatch.setattr(
        audit,
        "verify",
        lambda *_args: pytest.fail("LG3 CLI must not accept a legacy lock"),
    )
    release = "a" * 64

    status, payload = _run_cli(capsys, ["verify", "--run", "cli-verify", "--lock", release])

    assert status == 2
    assert payload["state"] == "held"
    assert payload["reason"] == "LG3 cold verifier unavailable; legacy locks are not accepted"
    assert payload["qualification"] == "HOLD"
    assert payload["production"] == "BLOCKED"


def test_discovery_verify_holds_for_missing_or_unsealed_run(capsys, monkeypatch):
    monkeypatch.setattr(cli, "store_order", lambda: pytest.fail("do not load legacy records"))
    status, payload = _run_cli(capsys, ["verify", "--run", "cli-verify", "--lock", "b" * 64])

    assert status == 2
    assert payload["reason"] == "LG3 cold verifier unavailable; legacy locks are not accepted"
    assert payload["state"] == "held"


def test_cli_subprocess_emits_one_json_status_line():
    root = Path(__file__).resolve().parents[4]
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "experiments.full_application_rl.v13.local_generation_v3",
            "check",
            "--profile",
            "scored",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )

    assert result.returncode == 2
    assert result.stderr == ""
    assert len(result.stdout.splitlines()) == 1
    payload = json.loads(result.stdout)
    assert payload["state"] == "held"
    assert payload["production"] == "BLOCKED"


def test_cli_subprocess_rejects_duplicate_options_as_json():
    root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "experiments.full_application_rl.v13.local_generation_v3",
            "verify",
            "--run",
            "first",
            "--run",
            "second",
            "--lock",
            "e" * 64,
        ],
        cwd=root,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )

    assert result.returncode == 1
    assert result.stderr == ""
    assert len(result.stdout.splitlines()) == 1
    assert json.loads(result.stdout)["reason"] == "duplicate argument"


def test_argument_shape_rejects_incompatible_mode_flags(capsys):
    status, payload = _run_cli(
        capsys,
        ["verify", "--run", "cli-verify", "--lock", "c" * 64, "--input", "flow"],
    )

    assert status == 1
    assert payload["reason"] == "verify accepts only run and lock"


@pytest.mark.parametrize("run", ["../escape", "UPPER", "con", "x" * 49])
def test_invalid_run_locator_is_rejected(capsys, run):
    status, payload = _run_cli(capsys, ["verify", "--run", run, "--lock", "d" * 64])

    assert status == 1
    assert payload["reason"] == "invalid run name"
