"""Transport contracts. The fake CLI treats the worker as inert bytes."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments.coding_rl.contracts import Job, digest
from experiments.coding_rl.environment import RepairEnv
from experiments.coding_rl.sandbox import CandidateError, InfrastructureError, run_worker

IMAGE = "python:3.12-slim@sha256:" + "a" * 64
CID = "b" * 64
SOURCE = "inert test source\n# never evaluated"
REQUESTS = [{"text": "private-request-fixture\nx"}, 3]
READY = b"worker-ready\n"

# Only this fixed simulator runs in the host interpreter. No worker input is evaluated.
SIMULATOR = """
import json, sys, time
mode, output, code = sys.argv[1:]
if mode == 'check':
    lines = [json.loads(line) for line in sys.stdin.buffer]
    expected = ['inert test source\\n# never evaluated', {'text': 'private-request-fixture\\nx'}, 3]
    if lines != expected:
        sys.exit(42)
sys.stdout.buffer.write(bytes.fromhex(output))
sys.stdout.flush()
if mode in ('stdout', 'stderr'):
    getattr(sys, mode).buffer.write(b'x' * 2_000_000)
if mode != 'check':
    time.sleep(20)
sys.exit(int(code))
"""


@pytest.fixture
def cli(monkeypatch):
    state = SimpleNamespace(
        calls=[], output=READY + b'{"ok": true}\n4\n', mode="check", code=0, error=None
    )
    popen = subprocess.Popen
    monkeypatch.setenv("DOCKER_HOST", "tcp://other:1234")
    monkeypatch.setenv("DOCKER_CONTEXT", "remote")
    monkeypatch.setenv("HTTPS_PROXY", "secret")
    monkeypatch.setattr(shutil, "which", lambda *_: "docker.exe")

    def record(args, options):
        state.calls.append(args)
        assert args[0] == "docker.exe" and not options.get("shell")
        assert not {"DOCKER_HOST", "DOCKER_CONTEXT", "HTTPS_PROXY"} & options["env"].keys()
        assert "--config" in args and "--host" in args
        endpoint = args[args.index("--host") + 1]
        expected = (
            "npipe:////./pipe/docker_engine_linux"
            if os.name == "nt"
            else "unix:///var/run/docker.sock"
        )
        assert endpoint == expected
        assert all(SOURCE not in arg and "private-request-fixture" not in arg for arg in args)
        assert not any(arg.startswith(("--mount", "-v", "--volume", "--env")) for arg in args)

    def control(args, **options):
        record(args, options)
        assert 0 < options["timeout"] <= 10
        if "create" in args:
            result = b"--invalid" if state.error == "bad-id" else CID.encode() + b"\n"
        elif "inspect" in args:
            assert args[-1] == CID
            result = (
                b"running 0" if state.error == "uncertain" else f"exited {state.code}\n".encode()
            )
        else:
            assert args[-3:] == ["rm", "--force", CID]
            result = b""
        if state.error in args:
            return subprocess.CompletedProcess(args, 1, b"", b"secret")
        return subprocess.CompletedProcess(args, 0, result)

    def start(args, **options):
        record(args, options)
        assert args[-4:] == ["start", "--attach", "--interactive", CID]
        if state.error == "cancel":
            raise KeyboardInterrupt()
        return popen(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                SIMULATOR,
                state.mode,
                state.output.hex(),
                str(state.code),
            ],
            **options,
        )

    monkeypatch.setattr(subprocess, "run", control)
    monkeypatch.setattr(subprocess, "Popen", start)
    return state


def test_only_inert_json_lines_cross_the_boundary_and_controls_are_explicit(cli):
    assert run_worker(SOURCE, REQUESTS, image=IMAGE) == [{"ok": True}, 4]
    create, _, _, cleanup = cli.calls
    assert {
        "create",
        "--interactive",
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=32",
        "--cpus=1",
        "--memory=256m",
        "--memory-swap=256m",
        "--log-driver=none",
        "--ipc=none",
        "--ulimit=nofile=64:64",
        "--ulimit=core=0:0",
        "--cgroupns=private",
        "--init=false",
        "--restart=no",
        "--no-healthcheck",
        "--entrypoint=/usr/local/bin/python3.12",
        IMAGE,
        "-I",
        "-S",
        "-B",
        "-u",
    } <= set(create)
    assert cleanup[-3:] == ["rm", "--force", CID]


@pytest.mark.parametrize(
    "image",
    [
        "",
        "python:3.12",
        "python@sha256:abc",
        "--privileged",
        "other/" + IMAGE,
        IMAGE + "\n",
        IMAGE.replace("3.12", "3.13"),
    ],
)
def test_unpinned_or_unapproved_image_never_launches(cli, image):
    with pytest.raises(InfrastructureError):
        run_worker(SOURCE, REQUESTS, image=image)
    assert not cli.calls


@pytest.mark.parametrize("value", [0, -1, True, float("nan"), float("inf"), 61])
def test_invalid_deadline_never_launches(cli, value):
    with pytest.raises(InfrastructureError):
        run_worker(SOURCE, REQUESTS, image=IMAGE, timeout=value)
    assert not cli.calls


def test_bad_source_is_a_candidate_failure_but_invalid_requests_are_excluded(cli):
    for source in (None, "\ud800", "é" * 32769):
        with pytest.raises(CandidateError):
            run_worker(source, REQUESTS, image=IMAGE)
    for requests in (None, [object()], [float("nan")], ["x" * (1 << 20)], [0] * 4097):
        with pytest.raises(InfrastructureError):
            run_worker(SOURCE, requests, image=IMAGE)
    assert not cli.calls


@pytest.mark.parametrize(
    "output",
    [
        b"",
        b"1\n",
        b"1\n2\n3\n",
        b"1\n\n",
        b"1\nNaN\n",
        b"1\n1e9999\n",
        b"1\n\xff\n",
        b'1\n{"a":0,"a":1}\n',
        b'1\n"\\ud800"\n',
        b"1\n" + b"[" * 1500,
    ],
)
def test_malformed_or_wrong_count_cannot_be_scored(cli, output):
    cli.output = READY + output
    with pytest.raises(CandidateError):
        run_worker(SOURCE, REQUESTS, image=IMAGE)
    assert cli.calls[-1][-3:] == ["rm", "--force", CID]


@pytest.mark.parametrize("mode", ["stdout", "stderr", "hang"])
def test_excess_output_and_hangs_abort_even_while_input_is_blocked(cli, mode):
    cli.mode = mode
    with pytest.raises(CandidateError, match="timeout" if mode == "hang" else "output"):
        run_worker(SOURCE, ["x" * 700000], image=IMAGE, timeout=1.5)
    assert cli.calls[-1][-3:] == ["rm", "--force", CID]


@pytest.mark.parametrize("code", [1, 125, 137])
def test_verified_nonzero_exit_is_a_candidate_failure_even_for_cli_codes(cli, code):
    cli.code = code
    with pytest.raises(CandidateError):
        run_worker(SOURCE, REQUESTS, image=IMAGE)
    assert cli.calls[-1][-3:] == ["rm", "--force", CID]


@pytest.mark.parametrize("failure", ["create", "inspect", "rm", "bootstrap", "bad-id", "uncertain"])
def test_infrastructure_failures_do_not_become_candidate_failures(cli, failure):
    cli.error = failure
    if failure == "bootstrap":
        cli.output = b""
    with pytest.raises(InfrastructureError) as caught:
        run_worker(SOURCE, REQUESTS, image=IMAGE)
    assert "secret" not in str(caught.value)
    if failure in {"create", "bad-id"}:
        assert len(cli.calls) == 1
    else:
        assert cli.calls[-1][-3:] == ["rm", "--force", CID]


def test_cancellation_still_removes_container(cli):
    cli.error = "cancel"
    with pytest.raises(KeyboardInterrupt):
        run_worker(SOURCE, REQUESTS, image=IMAGE)
    assert cli.calls[-1][-3:] == ["rm", "--force", CID]


def test_missing_docker_has_no_host_fallback(cli, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda *_: None)
    with pytest.raises(InfrastructureError):
        run_worker(SOURCE, REQUESTS, image=IMAGE)
    assert not cli.calls


def test_startup_timeout_is_not_a_candidate_timeout(cli):
    cli.output = b""
    cli.mode = "hang"
    with pytest.raises(InfrastructureError):
        run_worker(SOURCE, REQUESTS, image=IMAGE, timeout=0.25)
    assert cli.calls[-1][-3:] == ["rm", "--force", CID]


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="explicit Docker opt-in")
def test_live_local_image_roundtrip_and_runtime_restrictions():
    image = os.environ["CODING_RL_TEST_IMAGE"]
    worker = """
import json, os, socket, sys
from pathlib import Path
assert os.getuid() == 65534
assert os.getppid() == 1
assert os.statvfs('/').f_flag & os.ST_RDONLY
for _, name in socket.if_nameindex():
    if name != 'lo':
        assert (Path('/sys/class/net') / name / 'operstate').read_text().strip() == 'down'
assert not Path('/proc/net/route').read_text().splitlines()[1:]
assert 'HTTPS_PROXY' not in os.environ
for line in sys.stdin:
    print(json.dumps(json.loads(line)))
"""
    assert run_worker(worker, REQUESTS, image=image) == REQUESTS
    with pytest.raises(CandidateError, match="timeout"):
        run_worker("import time; time.sleep(30)", REQUESTS, image=image, timeout=3)


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="explicit Docker opt-in")
def test_live_local_image_reference_and_nop():
    image = os.environ["CODING_RL_TEST_IMAGE"]
    observations = []
    for family in ("rack", "billing"):
        job = Job(family, 3, "development", 0)
        task = job.build()
        mask = job.module.audit(task)["mask"]
        for policy, edits, expected in (("reference", mask, 1), ("nop", 0, 0)):
            env = RepairEnv()
            public = env.reset(job)
            source = public["starter"]
            for i, edit in enumerate(public["edits"]):
                if edits & (1 << i):
                    assert source.count(edit["old"]) == 1
                    source = source.replace(edit["old"], edit["new"])
            start = time.perf_counter()
            result = env.submit_source(source, image=image)
            elapsed = time.perf_counter() - start
            assert result.terminated and not result.truncated
            assert result.reward == expected
            assert result.reason == ("pass" if expected else "incorrect")
            observations.append(
                {
                    "job": asdict(job),
                    "task_digest": digest(task),
                    "cases": len(task["cases"]),
                    "policy": policy,
                    "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                    "seconds": elapsed,
                    **asdict(result),
                }
            )
    if os.getenv("CODING_RL_TEST_PROOF") == "1":
        target = Path("results/coding-rl-docker/proof.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        proof = {
            "recorded_at": datetime.now(UTC).isoformat(),
            "transport": "RepairEnv.submit_source",
            "image": image,
            "timeout_seconds": 10,
            "nop": "unchanged starter",
            "observations": observations,
        }
        with target.open("x", encoding="utf-8") as output:
            json.dump(proof, output, indent=2)
            output.write("\n")
