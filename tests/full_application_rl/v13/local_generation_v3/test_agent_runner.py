from experiments.full_application_rl.v13.local_generation_v3 import agent_runner, key
from experiments.full_application_rl.v13.local_generation_v3.assembly import (
    _task_package_commitment,
)


def _package():
    body = {
        "candidate_id": key("candidate", "runner"),
        "family_id": key("family", "runner"),
        "nomination": {
            "route": ["behavior", key("source", "s"), "B", "", "", None],
            "starter": {"pkg.py": b""},
        },
        "task_contract": {
            "candidate_id": key("candidate", "runner"),
            "template_id": key("task-template", "runner"),
            "task_family": "validation",
            "prompt": "Implement the requested behavior.",
            "workspace": "pkg",
            "parameters": {},
        },
        "complexity_evidence": {},
        "acceptance_checks": {},
        "complexity": {"tier": "core"},
        "policy": {"budget_id": key("budget", "runner"), "limits": {"seconds": 600}},
    }
    return body | {"package_id": key("generated-task-package", _task_package_commitment(body))}


def test_codex_runner_uses_supported_workspace_write_invocation(monkeypatch, tmp_path):
    calls = {}

    class Process:
        pid = 101
        returncode = 0

        def wait(self, timeout=None):
            return self.returncode

    def fake_popen(args, **kwargs):
        calls["args"] = args
        calls["kwargs"] = kwargs
        kwargs["stdout"].write(
            b'{"model":"test-model"}\n{"type":"turn.completed","usage":{"input_tokens":12}}\n'
        )
        response_path = args[args.index("--output-last-message") + 1]
        with open(response_path, "w", encoding="utf-8") as output:
            output.write("done")
        return Process()

    monkeypatch.setattr(agent_runner.shutil, "which", lambda _: "/usr/bin/codex")
    monkeypatch.setattr(agent_runner.subprocess, "Popen", fake_popen)
    result = agent_runner.run_codex_diagnostic(
        _package(), str(tmp_path / "workspace"), executable="codex"
    )
    args = calls["args"]
    assert args[args.index("--sandbox") + 1] == "workspace-write"
    assert "--approve-for-me" not in args
    assert result["model"] == "test-model"
    assert result["usage"] == {"input_tokens": 12}
    assert result["qualification"] == "diagnostic_only"
    assert calls["kwargs"]["start_new_session"] is True


def test_source_codex_runner_materializes_real_task_bytes(monkeypatch, tmp_path):
    calls = {}

    class Process:
        pid = 202
        returncode = 0

        def wait(self, timeout=None):
            calls["timeout"] = timeout
            return self.returncode

    def fake_popen(args, **kwargs):
        calls["args"] = args
        calls["kwargs"] = kwargs
        kwargs["stdout"].write(
            b'{"model":"test-model"}\n{"type":"turn.completed","usage":{"output_tokens":8}}\n'
        )
        response_path = args[args.index("--output-last-message") + 1]
        with open(response_path, "w", encoding="utf-8") as output:
            output.write("done")
        return Process()

    monkeypatch.setattr(agent_runner.shutil, "which", lambda _: "/usr/bin/codex")
    monkeypatch.setattr(agent_runner.subprocess, "Popen", fake_popen)
    task = {
        "task_id": key("source-task", "runner"),
        "prompt": "Fix the project behavior from its source tests.",
        "source": {"complexity_tier": "advanced", "limits": {"seconds": 1200}},
        "starter_files": {"src/project.py": b"value = 0\n"},
        "starter_modes": {"src/project.py": "100644"},
        "test_support_files": {"mock.py": b"from unittest.mock import *\n"},
    }

    result = agent_runner.run_source_codex_diagnostic(
        task, str(tmp_path / "source-workspace"), executable="codex"
    )

    assert (tmp_path / "source-workspace/src/project.py").read_bytes() == b"value = 0\n"
    assert (tmp_path / "source-workspace/mock.py").is_file()
    assert calls["args"][calls["args"].index("--sandbox") + 1] == "workspace-write"
    assert calls["timeout"] == 1200
    assert result["tier"] == "advanced"
    assert result["usage"] == {"output_tokens": 8}
