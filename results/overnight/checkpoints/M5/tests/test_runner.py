import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from capability_bench.config import load_config
from capability_bench.evaluation.clients import MockModelClient
from capability_bench.evaluation.runner import StaticRunner, make_job
from capability_bench.families.constraints import AllocationFamily
from capability_bench.schemas import ModelConfig, Protocol, PublicTask


class MemoryStore:
    def reserve_job(self, job):
        return True

    def finalize_result(self, record):
        self.record = record


class Spy(MockModelClient):
    def __init__(self):
        self.seen = []

    async def generate(self, messages, config, tools=None):
        assert tools is None and len(messages) == 1
        assert type(messages[0]) is PublicTask
        assert set(messages[0].model_dump()) == {"instructions", "data", "output_schema"}
        assert set(messages[0].data.model_dump()) == {
            "projects",
            "resources",
            "eligibility",
            "fixed",
        }
        self.seen.append(messages)
        return await super().generate(messages, config, tools)


def test_injection(monkeypatch):
    cfg = load_config(Path("configs/m1_mock.yaml"))
    family = AllocationFamily()
    task = family.generate(cfg, 123)
    protocol = Protocol(config=cfg, manifest_hash="test")
    client = Spy()
    store = MemoryStore()
    runner = StaticRunner(family, client, store)

    def run(name):
        job = make_job(task, family.render(task), ModelConfig(model_id="mock-" + name), protocol)
        record = asyncio.run(runner.run(job, task, protocol))
        assert record is store.record
        return record

    assert run("valid").verification.reward == 1
    for name in ("invalid", "empty", "malformed"):
        assert run(name).verification.reward == 0
    assert client.seen[0] is not client.seen[1]
    failure = run("infra-error")
    assert failure.status == "failed_infra" and failure.verification is None

    def broken(*args):
        raise RuntimeError("broken")

    monkeypatch.setattr(family, "verify", broken)
    failure = run("valid")
    assert failure.status == "invalid_task" and failure.verification is None


def test_cli_replay(tmp_path):
    db = tmp_path / "replay.sqlite3"

    def cli(*args):
        return subprocess.check_output(
            [sys.executable, "-m", "capability_bench.cli", *args, "--db", str(db)],
            env=os.environ | {"PYTHONPATH": "src"},
            text=True,
        )

    def snapshot():
        with closing(sqlite3.connect(db)) as conn:
            return [
                conn.execute("SELECT * FROM " + name).fetchall()
                for name in ("tasks", "experiments", "jobs", "results", "request_attempts")
            ]

    args = ("demo", "--config", "configs/m1_mock.yaml")
    assert cli(*args).count("completed") == 2
    before = snapshot()
    assert list(map(len, before)) == [1, 1, 2, 2, 2]
    provenance = json.loads(before[1][0][3])
    assert len(provenance["commit"]) == 40 and type(provenance["dirty"]) is bool
    assert "src/capability_bench/cli.py" in provenance["files"]
    assert "configs/m1_mock.yaml" in provenance["files"]
    assert cli(*args).count("skipped") == 2
    assert before == snapshot()
    summary = json.loads(cli("analyze", "--experiment", "m1-mock-v1"))
    assert summary["fraction"] == 0.5 and summary["scored"] == 2
