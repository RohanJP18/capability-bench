"""Run the release tools on synthetic inputs in a separate working tree."""

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from experiments.full_application_rl.v9 import bundle

CODE = Path("experiments/full_application_rl")
SPEC = Path("specs/004-interactive-training")
V8 = Path("results/full-application-rl")
V9 = V8 / "v9"
OUT = V9 / "Interactive-Repair-V9.zip"


def write(path, data=b"{}"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def invoke(folder, flag):
    return subprocess.run(
        [sys.executable, "-E", "-B", "-S", "-m", "experiments.full_application_rl.v9.bundle", flag],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "src"
    for base in (
        CODE,
        Path("experiments/capability_training"),
        Path("experiments/coding_rl_v2"),
        Path("tests/full_application_rl/v9"),
    ):
        for src in base.rglob("*.py"):
            (root / src.parent).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, root / src)
    write(root / "experiments/capability_training/requirements-win.txt", b"example==1")
    write(root / SPEC / "README.md", b"how to verify")
    write(root / SPEC / "protocol.md")
    write(root / "results/capability-training/weights.json")
    write(root / "results/capability-training/model/LICENSE")
    for item in ("manifest", "summary", "admission", "executions"):
        write(root / V8 / f"catalog/release/{item}.json")
    for item in (
        "roster.json",
        "targets.jsonl",
        "training-lock.json",
        "outcomes.jsonl",
        "analysis.json",
        "checks.txt",
        "regression.txt",
    ):
        write(root / V9 / item)
    write(root / V9 / "report.md", b"review results")
    write(root / V9 / "deck/output/Review.pdf", b"%PDF-1.5")
    slide = root / V9 / "deck/output/Review.pptx"
    with zipfile.ZipFile(slide, "w", zipfile.ZIP_DEFLATED) as deck:
        deck.writestr("ppt/slides/slide1.xml", b"<slide/>")
    policies = {"base": hashlib.sha256(b"{}").hexdigest()}
    for arm in ("sft-17", "sft-29", "sft-43", "relative-17"):
        policies[arm] = hashlib.sha256(arm.encode()).hexdigest()
        write(root / V9 / "adapters" / arm / "adapter_config.json")
        write(root / V9 / "adapters" / arm / "adapter_model.safetensors", arm.encode())
    write(root / V9 / "evaluation-lock.json", json.dumps({"policies": policies}).encode())
    # Load the real auditor's imports, then replace only its study-specific entry point.
    auditor = root / CODE / "v9/audit.py"
    write(
        auditor,
        auditor.read_bytes()
        + b"""
from .. import training
from . import prepare, train, trial

def run():
    training.identities()
    prepare.describe('scheduling', 1)
    print('synthetic audit ran')
""",
    )
    with closing(sqlite3.connect(root / V9 / "jobs.sqlite")) as db:
        db.execute("PRAGMA journal_mode=wal")
        db.execute("CREATE TABLE test(value)")
        db.execute("INSERT INTO test VALUES (1234)")
        db.commit()
        yield root


def test_private_release_and_offline_verification(project, tmp_path):
    excluded = (
        V8 / "jobs.sqlite",
        V8 / "catalog/release/bench.json",
        V9 / "logs/output.log",
        V9 / ".env",
        V9 / ".draft.json",
        V9 / "scratch.draft.jsonl",
        V9 / "run.log.json",
        V9 / "credentials.json",
        V9 / "docker-profile/config.json",
        V9 / "adapters/sft-17/README.md",
        V9 / "deck/output/~$Review.pptx",
        CODE / "v9/__pycache__/module.pyc",
        Path("results/capability-training/model/base.safetensors"),
        Path("results/capability-training/adapters/ours-17/adapter_model.safetensors"),
    )
    for path in excluded:
        write(project / path)
    write(project / "tests/full_application_rl/v9/test_secrets.py")
    run = invoke(project, "--build")
    assert run.returncode == 0, run.stderr
    folder = tmp_path / "extracted"
    with zipfile.ZipFile(project / OUT) as z:
        manifest = json.loads(z.read("CHECKSUMS.json"))
        assert set(z.namelist()) == set(manifest) | {"CHECKSUMS.json"}
        assert len(z.namelist()) == len(manifest) + 1
        assert all(hashlib.sha256(z.read(k)).hexdigest() == v for k, v in manifest.items())
        assert not set(manifest).intersection(p.as_posix() for p in excluded)
        assert z.read("RESULTS.md") == z.read((V9 / "report.md").as_posix()) == b"review results"
        assert z.read("README.md") == z.read((SPEC / "README.md").as_posix()) == b"how to verify"
        assert "tests/full_application_rl/v9/test_bundle.py" in manifest
        assert "tests/full_application_rl/v9/test_secrets.py" in manifest
        assert (V9 / "deck/output/Review.pptx").as_posix() in manifest
        assert (V9 / "adapters/relative-17/adapter_model.safetensors").as_posix() in manifest
        z.extractall(folder)
    with closing(sqlite3.connect(folder / V9 / "jobs.sqlite")) as copy:
        assert copy.execute("SELECT * FROM test").fetchall() == [(1234,)]
    for _ in range(2):
        check = invoke(folder, "--verify")
        assert check.returncode == 0, check.stderr
        assert "synthetic audit ran" in check.stdout
    write(folder / V9 / "targets.jsonl", b"changed")
    check = invoke(folder, "--verify")
    assert check.returncode != 0 and "synthetic audit ran" not in check.stdout


@pytest.mark.parametrize(
    "name",
    [
        "../escape.py",
        "dir/../x.md",
        "dir/./x.md",
        "dir//f.py",
        r"dir\bad.py",
        "/absolute.json",
        "c:drive.md",
        "x:stream.md",
        "CON.json",
        "lpt1/x.md",
        "dir./x.py",
        "file.py ",
        "dir/.env",
        "dir/\0.py",
        "hf_" + "Z" * 32 + ".json",
    ],
)
def test_unsafe_member_names(name):
    with pytest.raises(ValueError):
        bundle.check_name(name)


@pytest.mark.parametrize(
    "data",
    [
        b"sk-" + b"X" * 32,
        b"Bearer " + b"Y" * 32,
        b"hf_" + b"Z" * 32,
        b'{"api_key": "' + b"K" * 32 + b'"}',
        b"C:" + rb"\\Users\\private",
        b"<think>private",
    ],
)
def test_sensitive_material_stops_publication(project, monkeypatch, data):
    monkeypatch.chdir(project)
    write(V9 / "targets.jsonl", data)
    with pytest.raises(ValueError, match="targets.jsonl") as exc:
        bundle.build()
    assert data not in str(exc.value).encode()
    assert not OUT.exists()


def test_secrets_in_compressed_slide_text(project, monkeypatch):
    monkeypatch.chdir(project)
    with zipfile.ZipFile(V9 / "deck/output/Review.pptx", "a", zipfile.ZIP_DEFLATED) as deck:
        deck.writestr("ppt/notesSlides/notesSlide1.xml", b"sk-" + b"K" * 32)
    with pytest.raises(ValueError, match="Review.pptx"):
        bundle.build()
    assert not OUT.exists()


def test_sensitive_powershell_output_stops_publication(project, monkeypatch):
    monkeypatch.chdir(project)
    write(V9 / "checks.txt", ("Bearer " + "K" * 32).encode("utf-16"))
    with pytest.raises(ValueError, match="checks.txt"):
        bundle.build()
    assert not OUT.exists()


def test_linked_file_rejected(project, monkeypatch):
    monkeypatch.chdir(project)
    (V9 / "unrelated.json").hardlink_to(V8 / "catalog/release/manifest.json")
    with pytest.raises(ValueError, match="linked"):
        bundle.build()
    assert not OUT.exists()


def test_missing_checkpoint_metadata_prevents_release(project, monkeypatch):
    monkeypatch.chdir(project)
    # A missing checkpoint must stop release even when the others are present.
    (V9 / "adapters/sft-29/adapter_config.json").unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        bundle.build()
    assert not OUT.exists()


@pytest.mark.parametrize(
    "change", ["changed base", "wrong seed", "missing relative", "extra relative"]
)
def test_rejects_unfrozen_policies(project, monkeypatch, change):
    monkeypatch.chdir(project)
    if change == "changed base":
        write(Path("results/capability-training/weights.json"), b'{"changed":true}')
    elif change == "wrong seed":
        write(V9 / "adapters/sft-29/adapter_model.safetensors", b"sft-17")
    elif change == "missing relative":
        (V9 / "adapters/relative-17").rename(V9 / "missing")
    else:
        write(V9 / "adapters/relative-29/adapter_config.json")
        write(V9 / "adapters/relative-29/adapter_model.safetensors", b"relative-29")
    with pytest.raises(ValueError, match="polic"):
        bundle.build()
    assert not OUT.exists()


@pytest.mark.parametrize("name", ["training-lock.json", "analysis.json", "outcomes.jsonl"])
def test_missing_evidence_prevents_release(project, monkeypatch, name):
    monkeypatch.chdir(project)
    (V9 / name).unlink()
    with pytest.raises(ValueError, match=name):
        bundle.build()
    assert not OUT.exists()


def test_existing_release_is_preserved(project, monkeypatch):
    monkeypatch.chdir(project)
    write(OUT, b"prior release")
    with pytest.raises(FileExistsError):
        bundle.build()
    assert OUT.read_bytes() == b"prior release"


def test_unlisted_and_duplicate_members_stop_audit(project, tmp_path, monkeypatch):
    monkeypatch.chdir(project)
    bundle.build()
    folder = tmp_path / "extracted"
    with zipfile.ZipFile(OUT) as z:
        z.extractall(folder)
    hidden = folder / ".env"
    write(hidden)
    check = invoke(folder, "--verify")
    assert check.returncode != 0 and "synthetic audit ran" not in check.stdout
    hidden.unlink()
    manifest = folder / "CHECKSUMS.json"
    data = manifest.read_bytes()
    write(manifest, b'{"README.md":"first",' + data[1:])
    check = invoke(folder, "--verify")
    assert check.returncode != 0 and "synthetic audit ran" not in check.stdout
