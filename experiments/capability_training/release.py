"""Positive-list archive for local review. Original snapshots stay untouched."""

import hashlib
import json
import re
import sqlite3
import zipfile
from pathlib import Path

from .evaluation.evidence import require
from .pilot import ROOT, SOURCE
from .training.experiment import sha
from .verification.offline import accept_path, verify

CODE = Path("experiments/capability_training")
SPECS = Path("specs/002-capability-training")
VER = SOURCE.parents[1]
FIXED = {
    ROOT / f
    for f in [
        "freeze.json",
        "freeze-final.json",
        "freeze-grpo.json",
        "freeze-reload.json",
        "freeze-test.json",
        "weights.json",
        "model/LICENSE",
        "development.json",
        "study.sqlite",
        "pilot.sqlite",
        "grades.sqlite",
        "report.md",
        "regression.txt",
        "checks.txt",
    ]
}
FIXED.update(VER / f for f in ["frozen.json", "harbor-tools/requirements-windows.txt"])
FIXED.update(
    Path("experiments/coding_rl_v2") / f for f in ["__init__.py", "package.py", "harness.py"]
)
FOLDERS = [
    CODE,
    SPECS,
    Path("tests/capability_training"),
    SOURCE,
    VER / "controls",
    ROOT / "evidence",
    ROOT / "public",
    ROOT / "generation",
    ROOT / "adapters",
]


def allowed(path):
    return path in FIXED or any(base in path.parents for base in FOLDERS)


def check(path, blob):
    accept_path(path)
    if path.suffix in (".safetensors", ".pptx", ".pdf"):
        return
    if re.search(
        rb"\bsk-[A-Za-z0-9_-]{25,}|Bearer [A-Za-z0-9_.-]{25,}|[A-Za-z]:\\Users\\",
        blob,
    ) or (path.suffix != ".py" and b"<think>" in blob):
        raise ValueError(f"review {path}")


def read(path):
    require(path.is_file() and not path.is_symlink(), f"unavailable {path}")
    if path.suffix != ".sqlite":
        return path.read_bytes()
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    dest = sqlite3.connect(":memory:")
    try:
        db.backup(dest)
        require(dest.execute("PRAGMA integrity_check").fetchone() == ("ok",), "database")
        return dest.serialize()
    finally:
        db.close()
        dest.close()


def files():
    items = set(FIXED)
    for folder in FOLDERS:
        for path in folder.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                items.add(path)
    for path in sorted(items):
        require(allowed(path), str(path))
        if "adapters" in path.parts and path.name not in {
            "adapter_model.safetensors",
            "adapter_config.json",
        }:
            continue
        yield path


def build(deck=None):
    verify()
    out = ROOT / "Qwen-repair-study.zip"
    manifest = {}
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as z:

        def add(p, data):
            check(p, data)
            k = p.as_posix()
            require(k not in manifest, "duplicate")
            manifest[k] = hashlib.sha256(data).hexdigest()
            z.writestr(k, data)

        for p in files():
            add(p, read(p))
        add(Path("README.md"), read(CODE / "README.md"))
        add(Path("RESULTS.md"), read(ROOT / "report.md"))
        if deck:
            for p in deck:
                require(
                    (ROOT / "deck").resolve() in p.resolve().parents
                    and p.suffix in (".pptx", ".pdf"),
                    "unexpected slide path",
                )
                add(Path("slides") / p.name, read(p))
        z.writestr("CHECKSUMS.json", json.dumps(manifest, sort_keys=True, indent=2))
    with zipfile.ZipFile(out) as z:
        require(len(z.namelist()) == len(manifest) + 1 and z.testzip() is None, "archive")
        require(
            all(hashlib.sha256(z.read(k)).hexdigest() == v for k, v in manifest.items()), "payload"
        )
    h = sha(out)
    out.with_suffix(".zip.sha256.txt").write_text(h + "  " + out.name + "\n", encoding="utf8")
    print(out, h, len(manifest), out.stat().st_size)


if __name__ == "__main__":
    import sys

    build([Path(x) for x in sys.argv[1:]])
