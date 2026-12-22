"""Exercise the private V10 release entirely on synthetic study artifacts."""

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import ExitStack, closing
from pathlib import Path

import pytest

from experiments.full_application_rl.v10 import bundle

CODE = Path("experiments/full_application_rl")
SPEC = Path("specs/005-recovery-training")
TESTS = Path("tests/full_application_rl/v10")
V8 = Path("results/full-application-rl")
ROOT = V8 / "v10"
OUT = ROOT / "Recovery-Training-V10.zip"
LOCK = ROOT / "evaluation-lock.json"
POLICIES = ("clean-17", "clean-29", "clean-43", "recovery-17", "recovery-29", "recovery-43")
EVIDENCE = (
    "inputs.json",
    "clean.jsonl",
    "recovery.jsonl",
    "training-lock.json",
    "outcomes.jsonl",
    "rechecks.json",
    "analysis.json",
    "checks.txt",
    "regression.txt",
)


def write(path, data=b"{}"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def invoke(folder, flag):
    return subprocess.run(
        [
            sys.executable,
            "-E",
            "-B",
            "-S",
            "-m",
            "experiments.full_application_rl.v10.bundle",
            flag,
        ],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "src"
    for base in (CODE, Path("experiments/capability_training"), Path("experiments/coding_rl_v2")):
        for src in base.rglob("*.py"):
            (root / src.parent).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, root / src)
    for src in TESTS.glob("*.py"):
        write(root / src, src.read_bytes())
    # Exercise the offline import closure and frozen source inventory, without fitting or grading.
    write(
        root / CODE / "v10/audit.py",
        b"""
from .. import training
from . import fit, quality

def run():
    training.identities()
    print("synthetic audit ran")
""",
    )
    write(root / "experiments/capability_training/requirements-win.txt", b"example==1")
    write(root / "results/capability-training/weights.json")
    write(root / "results/capability-training/model/LICENSE")
    for item in ("manifest", "summary", "admission", "executions"):
        write(root / V8 / f"catalog/release/{item}.json")
    for name in ("spec", "protocol", "tasks", "plan"):
        write(root / SPEC / f"{name}.md")
    write(root / SPEC / "README.md", b"offline instructions")
    for name in EVIDENCE:
        write(root / ROOT / name)
    write(root / ROOT / "report.md", b"review results")
    write(root / ROOT / "deck/output/Review.pdf", b"%PDF-1.5")
    with zipfile.ZipFile(root / ROOT / "deck/output/Review.pptx", "w") as deck:
        deck.writestr("ppt/slides/slide1.xml", b"<slide/>")
    policies = {}
    for name in POLICIES:
        folder = root / ROOT / "adapters" / name
        write(folder / "adapter_config.json")
        write(folder / "adapter_model.safetensors", name.encode())
        policies[name] = hashlib.sha256(name.encode()).hexdigest()
    write(root / LOCK, json.dumps({"policies": policies}).encode())
    with ExitStack() as handles:
        for index, path in enumerate(("jobs.sqlite", "admission/jobs.sqlite")):
            dbpath = root / ROOT / path
            dbpath.parent.mkdir(parents=True, exist_ok=True)
            db = handles.enter_context(closing(sqlite3.connect(dbpath)))
            db.execute("PRAGMA journal_mode=wal")
            db.execute("CREATE TABLE test(value)")
            db.execute("INSERT INTO test VALUES (?)", (index,))
            db.commit()
        yield root


def test_build_and_verify_private_release_with_both_wal_snapshots(project, tmp_path):
    excluded = (
        "specs/004-interactive-training/README.md",
        "tests/full_application_rl/v9/test_bundle.py",
        "results/capability-training/model/base.safetensors",
        V8 / "catalog/release/private.json",
        V8 / "jobs.sqlite",
        V8 / "v9/analysis.json",
        V8 / "v9/adapters/sft-17/adapter_model.safetensors",
        ROOT / "admission/extra.json",
        ROOT / "logs/debug.json",
        ROOT / "qa-fixture/private.json",
        ROOT / "credentials.json",
        ROOT / "scratch.draft.jsonl",
        ROOT / ".env",
        ROOT / "adapters/recovery-43/README.md",
        ROOT / "adapters/other-43/adapter_model.safetensors",
        ROOT / "deck/output/~$Review.pptx",
    )
    for path in excluded:
        write(project / path)
    result = invoke(project, "--build")
    assert result.returncode == 0, result.stderr
    dest = tmp_path / "extracted"
    with zipfile.ZipFile(project / OUT) as z:
        manifest = json.loads(z.read("CHECKSUMS.json"))
        assert len(z.namelist()) == len(manifest) + 1
        assert set(z.namelist()) == set(manifest) | {"CHECKSUMS.json"}
        assert all(hashlib.sha256(z.read(k)).hexdigest() == v for k, v in manifest.items())
        assert not set(manifest).intersection(Path(p).as_posix() for p in excluded)
        assert z.read("RESULTS.md") == z.read((ROOT / "report.md").as_posix()) == b"review results"
        assert (
            z.read("README.md")
            == z.read((SPEC / "README.md").as_posix())
            == b"offline instructions"
        )
        expected = [
            TESTS / "test_bundle.py",
            CODE / "v9/bundle.py",
            CODE / "generation/factory.py",
            ROOT / "deck/output/Review.pptx",
            ROOT / "deck/output/Review.pdf",
            LOCK,
            *(SPEC / f"{s}.md" for s in ("plan", "tasks", "protocol", "spec")),
            *(ROOT / name for name in EVIDENCE),
            *(
                V8 / f"catalog/release/{s}.json"
                for s in ("manifest", "summary", "admission", "executions")
            ),
            *(
                ROOT / "adapters" / policy / file
                for policy in POLICIES
                for file in ("adapter_config.json", "adapter_model.safetensors")
            ),
        ]
        assert {p.as_posix() for p in expected} <= manifest.keys()
        z.extractall(dest)
    for i, name in enumerate(("jobs.sqlite", "admission/jobs.sqlite")):
        with closing(sqlite3.connect(dest / ROOT / name)) as db:
            assert db.execute("SELECT * FROM test").fetchall() == [(i,)]
            assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    for _ in range(2):
        verified = invoke(dest, "--verify")
        assert verified.returncode == 0, verified.stderr
        assert "synthetic audit ran" in verified.stdout


@pytest.mark.parametrize("case", ["extra", "missing", "duplicate", "drift"])
def test_publish_only_the_six_frozen_policy_weights(project, monkeypatch, case):
    monkeypatch.chdir(project)
    data = json.loads(LOCK.read_bytes())
    if case == "extra":
        data["policies"]["base"] = "0" * 64
        write(LOCK, json.dumps(data).encode())
    elif case == "missing":
        del data["policies"]["recovery-43"]
        write(LOCK, json.dumps(data).encode())
    elif case == "duplicate":
        write(LOCK, b'{"policies": {},' + LOCK.read_bytes()[1:])
    else:
        write(ROOT / "adapters/recovery-29/adapter_model.safetensors", b"clean-17")
    with pytest.raises(ValueError, match="polic|duplicate"):
        bundle.build()
    assert not OUT.exists()


@pytest.mark.parametrize(
    "path",
    [
        CODE / "v10/audit.py",
        SPEC / "protocol.md",
        LOCK,
        *(ROOT / name for name in EVIDENCE),
        ROOT / "adapters/clean-29/adapter_config.json",
    ],
)
def test_missing_evidence_prevents_release(project, monkeypatch, path):
    monkeypatch.chdir(project)
    path.rename("missing")
    with pytest.raises(ValueError, match=path.name):
        bundle.build()
    assert not OUT.exists()


@pytest.mark.parametrize("case", ["hard link", "private trace", "UTF-16", "slide notes"])
def test_publication_rejects_linked_or_sensitive_inputs(project, monkeypatch, case):
    monkeypatch.chdir(project)
    if case == "hard link":
        (ROOT / "alias.json").hardlink_to(ROOT / "analysis.json")
    elif case == "private trace":
        write(ROOT / "outcomes.jsonl", b"<think>hidden")
    elif case == "UTF-16":
        write(ROOT / "checks.txt", ("Bearer " + "X" * 32).encode("utf-16"))
    else:
        deck = ROOT / "deck/output/Review.pptx"
        with zipfile.ZipFile(deck, "a", zipfile.ZIP_DEFLATED) as slides:
            slides.writestr("ppt/notesSlides/notesSlide1.xml", b"sk-" + b"X" * 32)
    with pytest.raises(ValueError, match="sensitive|linked") as err:
        bundle.build()
    assert "X" * 32 not in str(err.value)
    assert not OUT.exists()


def test_existing_release_stays_intact(project, monkeypatch):
    monkeypatch.chdir(project)
    write(OUT, b"existing release")
    with pytest.raises(FileExistsError):
        bundle.build()
    assert OUT.read_bytes() == b"existing release"


@pytest.mark.parametrize(
    "case", ["changed", "alias", "extra", "duplicate", "missing", "policy", "premature import"]
)
def test_reject_tampering_before_importing_study_modules(project, monkeypatch, tmp_path, case):
    monkeypatch.chdir(project)
    bundle.build()
    dest = tmp_path / "extracted"
    with zipfile.ZipFile(OUT) as z:
        z.extractall(dest)
    checksums = dest / "CHECKSUMS.json"
    manifest = json.loads(checksums.read_bytes())
    if case == "changed":
        write(dest / ROOT / "outcomes.jsonl", b"changed")
    elif case == "extra":
        write(dest / ROOT / "admission/extra.json")
    elif case == "duplicate":
        write(checksums, b'{"README.md":"first",' + checksums.read_bytes()[1:])
    elif case == "missing":
        del manifest["README.md"]
        write(checksums, json.dumps(manifest).encode())
    elif case == "premature import":
        write(dest / CODE / "v10/curriculum.py", b'print("study code executed")')
    else:
        # Recomputing an individual digest cannot override an alias or the policy lock.
        path = (
            Path("RESULTS.md")
            if case == "alias"
            else (ROOT / "adapters/clean-43/adapter_model.safetensors")
        )
        write(dest / path, b"replacement")
        manifest[path.as_posix()] = hashlib.sha256(b"replacement").hexdigest()
        write(checksums, json.dumps(manifest).encode())
    result = invoke(dest, "--verify")
    assert result.returncode != 0
    assert "synthetic audit ran" not in result.stdout
    assert "study code executed" not in result.stdout
