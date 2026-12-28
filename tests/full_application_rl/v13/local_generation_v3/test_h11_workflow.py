"""Verify executable Actions plumbing without needing a GitHub account."""

import re
import subprocess
from pathlib import Path

import pytest

WORKFLOW = Path(".github/workflows/generate-h-tasks.yml")


def test_existing_modes_and_manual_h11_guard():
    text = WORKFLOW.read_text()
    assert "          - preview\n          - scale\n          - h11" in text
    assert "tools/lg3_real_source_tasks.py --preview --skip-agents" in text
    assert "tools/lg3_h_scale_probe.py" in text
    body = text.split("\n  h11:\n")[1]
    assert "github.event_name == 'workflow_dispatch'" in body
    assert "github.run_attempt == 1" in body
    assert "permissions:\n  contents: read" in text
    assert "persist-credentials: false" in body
    assert "github.actor == github.repository_owner" in body
    assert "inputs.mode != 'h11'" in text


def test_credential_scoped_and_only_public_paths_uploaded():
    content = WORKFLOW.read_text().split("\n  h11:\n")[-1]
    steps = content.split("      - name:")
    secret = [s for s in steps if "secrets." in s]
    assert len(secret) == 1 and "lg3_h11 solve --live" in secret[0]
    assert "secrets.CAPABILITY_BENCH_OPENAI_API_KEY" in secret[0]
    assert all(".env" not in s for s in steps)
    upload = next(s for s in steps if "actions/upload-artifact@" in s)
    assert all(path in upload for path in ("/report.json", "/summary.md"))
    assert "*" not in upload and ".sqlite" not in upload
    assert "GITHUB_STEP_SUMMARY" in content
    order = [content.index("tools.lg3_h11 " + x) for x in ("prepare", "solve", "grade", "replay")]
    assert order == sorted(order)


def test_action_shell_parses_and_no_raw_interpolation():
    yaml = pytest.importorskip("yaml")
    parsed = yaml.safe_load(WORKFLOW.read_text())
    for step in parsed["jobs"]["h11"]["steps"]:
        if "run" in step:
            script = step["run"]
            assert "${{" not in script
            assert not re.search(r"(?m)^\s*(?:eval|source) ", script)
            subprocess.run(["bash", "-n"], input=script, text=True, check=True)


def test_manual_selection_can_advance_to_more_tasks_without_changing_cost_defaults():
    text = WORKFLOW.read_text()
    assert "      offset:" in text and "H11_OFFSET: ${{ inputs.offset }}" in text
    assert '--offset "$H11_OFFSET"' in text
    assert "if: inputs.attempts > 0" in text
    assert 'if r["overall"]["tasks"] != r["count"]' in text
