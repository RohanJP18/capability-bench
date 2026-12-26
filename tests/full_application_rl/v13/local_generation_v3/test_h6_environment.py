"""An environment probe cannot modify historical files or waive earlier failures."""

import io
import zipfile

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, digest
from tools import lg3_h_environment as env


def snapshot():
    return dict(
        source=dict(origin="a", production_paths=["a.py", "b.py"], test_paths=["test_a.py"]),
        starter_files={"a.py": b"a", "b.py": b"b"},
        reference_files={"a.py": b"A", "b.py": b"B"},
        test_support_files={"test_a.py": b"test"},
    )


def install_fixture(monkeypatch, path, name):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as wheel:
        wheel.writestr(name, b"data")
    data = stream.getvalue()
    wheel = path / (digest(data) + ".whl")
    wheel.write_bytes(data)
    monkeypatch.setattr(env, "PROJECTS", {"a": ("pkg",)})
    monkeypatch.setattr(env, "WHEELS", {"pkg": digest(data)})
    return wheel


def test_archive_is_verified_before_use_and_only_changes_support(tmp_path, monkeypatch):
    wheel = install_fixture(monkeypatch, tmp_path, "pkg.py")
    original = snapshot()
    prepared = env.support(original, tmp_path)
    assert original == snapshot()
    assert prepared["test_support_files"] == {"test_a.py": b"test", "_property/pkg.py": b"data"}
    assert prepared["reference_files"] == original["reference_files"]
    assert prepared["starter_files"] == original["starter_files"]
    original["starter_files"]["_property/pkg.py"] = b"original"
    with pytest.raises(Reject, match="collision"):
        env.support(original, tmp_path)
    wheel.write_bytes(b"altered")
    with pytest.raises(Reject, match="digest"):
        env.prepare(tmp_path, False)
    with pytest.raises(Reject, match="digest"):
        env.support(original, tmp_path)


def test_no_relative_paths_in_a_guest_dependency(tmp_path, monkeypatch):
    install_fixture(monkeypatch, tmp_path, "../test_a.py")
    with pytest.raises(Reject, match="unsafe"):
        env.support(snapshot(), tmp_path)


@pytest.mark.parametrize("stage", ["reference", "starter", "partial"])
def test_incomplete_runs_keep_their_actual_loss_stage(tmp_path, monkeypatch, stage):
    install_fixture(monkeypatch, tmp_path, "pkg.py")
    monkeypatch.setattr(env.h5_discovery, "hydrate", lambda _: snapshot())
    monkeypatch.setattr(env.h5_validation, "overlay", lambda task, edits: edits)
    monkeypatch.setattr(env, "diagnose", lambda *_: "native_witness")

    def execute(task, edits, checks):
        assert task["test_support_files"]["_property/pkg.py"] == b"data"
        current = {2: "reference", 0: "starter", 1: "partial"}[len(edits)]
        if current == stage:
            raise Hold("test collection or execution failed")
        return {"state": "passed" if len(edits) == 2 else "failed"}

    monkeypatch.setattr(env.h5_validation, "execute", execute)
    result = env.probe((dict(task_id="id", origin="a"), tmp_path))
    assert result["state"] == stage + "_collection_or_execution"
    assert len(result["runs"]) == ["reference", "starter", "partial"].index(stage)
