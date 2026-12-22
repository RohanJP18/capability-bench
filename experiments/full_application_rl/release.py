"""Assemble a local review archive from approved paths and verify a fresh extraction."""

import argparse
import hashlib
import json
import re
import sqlite3
import zipfile
from pathlib import Path

from experiments.capability_training.pilot import SOURCE

from . import cli, diagnostics, evidence, training
from . import policy as p
from .core import ROOT, raw
from .replay import require

CODE = Path("experiments/full_application_rl")
PREVIOUS = Path("experiments/capability_training")
V2 = SOURCE.parents[1]
OUT = ROOT / "Application-Repair-V8.zip"
BASE = {
    "specs/003-full-application-rl": ("*.md",),
    "experiments/full_application_rl": (
        "*.py",
        "generation/*.py",
        "generation/README.md",
        "README.md",
    ),
    "tests/full_application_rl": ("*.py",),
    "experiments/coding_rl_v2": ("__init__.py", "package.py", "harness.py"),
    str(PREVIOUS): (
        "__init__.py",
        "execution.py",
        "fetch.py",
        "pilot.py",
        "requirements-win.txt",
        "generation/*.py",
        "training/compute.py",
        "training/experiment.py",
        "training/policy.py",
        "training/public_data.py",
        "training/records.py",
        "verification/audit.py",
        "rollouts/harbor.py",
        "rollouts/harbor_agent.py",
    ),
    str(V2): (
        "frozen.json",
        "harbor-tools/requirements-windows.txt",
        "release/tasks/**/*",
        "controls/**/*",
    ),
    str(p.V7): ("weights.json", "freeze-test.json", "model/LICENSE"),
    str(ROOT): (
        "pilot-lock.json",
        "transfer-lock.json",
        "smoke.json",
        "smoke-strict.json",
        "analysis.json",
        "jobs.sqlite",
        "report.md",
        "checks-final.txt",
        "regression-final.txt",
        "catalog/release/*.json",
        "portable/README.md",
        "portable/tasks/**/*",
        "portable/summary.json",
        "public/*.jsonl",
        "evidence/training-plan-v2.json",
        "evidence/dataset.json",
        "evidence/api-controls.json",
        "evidence/scheduling-007.json",
        "evidence/demos.jsonl",
        "evidence/sft.jsonl",
        "evidence/failure-modes.jsonl",
        "evidence/pilot-traces.jsonl",
        "evidence/pilot-outcomes.jsonl",
        "evidence/transfer-traces.jsonl",
        "evidence/transfer-outcomes.jsonl",
    ),
}


def sources():
    for base, patterns in BASE.items():
        for pattern in patterns:
            if "*" not in pattern:
                yield Path(base) / pattern
            else:
                for item in sorted(Path(base).glob(pattern)):
                    if item.is_file() and "__pycache__" not in item.parts:
                        yield item
    for arm, seed in p.POLICIES[1:]:
        target = p.adapter_path(arm, seed)
        yield target
        yield target.with_name("adapter_config.json")


def check(path, data):
    allowed = {
        ".py",
        ".md",
        ".json",
        ".jsonl",
        ".txt",
        ".sqlite",
        ".safetensors",
        ".toml",
        ".sh",
        ".pptx",
        ".pdf",
        ".yaml",
    }
    require(
        not path.is_absolute()
        and not path.drive
        and not any(
            k.startswith(".")
            or ":" in k
            or k in {"runs", "profile", "docker-profile", "__pycache__"}
            for k in path.parts
        )
        and (path.suffix in allowed or path.name in {"Dockerfile", "LICENSE"}),
        "unsafe path " + str(path),
    )
    if path.suffix not in {".pptx", ".pdf", ".safetensors"}:
        require(
            not re.search(
                rb"\bsk-[A-Za-z0-9_-]{25,}|Bearer [A-Za-z0-9_.-]{25,}|[A-Za-z]:\\+Users\\+", data
            )
            and (path.suffix == ".py" or b"<think>" not in data),
            "review " + str(path),
        )


def read(path):
    require(
        path.is_file()
        and not any(x.is_symlink() or x.is_junction() for x in (path, *path.parents)),
        "missing or linked " + str(path),
    )
    if path.suffix != ".sqlite":
        return path.read_bytes()
    src = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(":memory:")
    try:
        src.backup(dst)
        require(dst.execute("PRAGMA integrity_check").fetchone() == ("ok",), "sqlite backup")
        return dst.serialize()
    finally:
        dst.close()
        src.close()


def integrity(folder):
    manifest = json.loads((folder / "CHECKSUMS.json").read_bytes())
    for name, key in manifest.items():
        path = Path(name)
        check(path, b"")
        require(path.as_posix() == name and p.sha(folder / path) == key, "integrity " + name)
    return len(manifest)


def verify():
    n = integrity(Path("."))
    print(n, "checksums match")
    report = evidence.audit()
    diagnostics.run()
    require(cli.emit(False) == dict(train=504, dev=168, test=336), "task splits")
    require(
        training.PLAN.read_bytes() == (raw(training.materialize()) + "\n").encode(),
        "training plan",
    )
    print(report["jobs"], "records", report["ledger"])


def build(slides):
    require(
        len(slides) == 2
        and {x.suffix for x in slides} == {".pdf", ".pptx"}
        and all((ROOT / "deck").resolve() in pth.resolve().parents for pth in slides),
        "slide paths",
    )
    members = [(path, path) for path in sources()]
    members.extend(
        [(Path("README.md"), CODE / "README.md"), (Path("RESULTS.md"), ROOT / "report.md")]
    )
    members.extend((Path("slides") / s.name, s) for s in slides)
    manifest = {}
    # Validate the entire positive list before opening the final archive.
    for path, src in members:
        check(path, read(src))
    with zipfile.ZipFile(OUT, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as package:
        for path, src in members:
            data = read(src)
            check(path, data)
            key = path.as_posix()
            require(key not in manifest, "duplicate member")
            manifest[key] = hashlib.sha256(data).hexdigest()
            package.writestr(key, data)
        package.writestr("CHECKSUMS.json", json.dumps(manifest, sort_keys=True, indent=2))
    with zipfile.ZipFile(OUT) as package:
        require(package.testzip() is None and len(package.namelist()) == 1 + len(manifest), "CRC")
    print(OUT, len(manifest), OUT.stat().st_size, p.sha(OUT))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("slides", nargs="*", type=Path)
    args = cli.parse_args()
    if args.slides:
        build(args.slides)
    else:
        verify()


if __name__ == "__main__":
    main()
