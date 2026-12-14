from pathlib import Path

import pytest

from capability_bench import cli


def test_fallback(monkeypatch):
    def denied(*args, **kwargs):
        raise PermissionError

    monkeypatch.setattr(cli.subprocess, "check_output", denied)
    monkeypatch.setattr(cli, "local_head", lambda: "a" * 40)
    result = cli.provenance(Path("configs/m1_mock.yaml"))
    assert result["git_status"] == "unavailable" and result["dirty"] is True
    assert result["commit"] == "a" * 40 and len(result["fingerprint"]) == 64


def test_local_head(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    branch = tmp_path / ".git/refs/heads/test"
    branch.parent.mkdir(parents=True)
    branch.write_text("b" * 40)
    head = tmp_path / ".git/HEAD"
    head.write_text("ref: refs/heads/test")
    assert cli.local_head() == "b" * 40
    for bad in ("ref: refs/heads/../../other", "invalid"):
        head.write_text(bad)
        with pytest.raises(ValueError):
            cli.local_head()
