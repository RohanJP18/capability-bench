"""Build the V9 private review ZIP or verify it from a fresh extraction root."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import zipfile
from collections import defaultdict
from contextlib import closing
from io import BytesIO
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

CODE = Path("experiments/full_application_rl")
PREVIOUS = Path("experiments/capability_training")
SPEC = Path("specs/004-interactive-training")
ROOT = Path("results/full-application-rl/v9")
OUT = ROOT / "Interactive-Repair-V9.zip"
CHECKSUMS = Path("CHECKSUMS.json")
LOCK = ROOT / "evaluation-lock.json"
FILES = {
    CODE: ("*.py",),
    CODE / "generation": ("*.py",),
    CODE / "v9": ("*.py",),
    Path("tests/full_application_rl/v9"): ("*.py",),
    SPEC: ("*.md",),
    Path("experiments/coding_rl_v2"): ("__init__.py", "package.py", "harness.py"),
    PREVIOUS: ("__init__.py", "execution.py", "fetch.py", "pilot.py", "requirements-win.txt"),
    PREVIOUS / "training": (
        "compute.py",
        "experiment.py",
        "policy.py",
        "public_data.py",
        "records.py",
    ),
    PREVIOUS / "generation": ("*.py",),
    PREVIOUS / "verification": ("audit.py",),
    PREVIOUS / "rollouts": ("harbor.py", "harbor_agent.py"),
    Path("results/capability-training"): ("weights.json", "model/LICENSE"),
    ROOT.parent / "catalog/release": (
        "manifest.json",
        "summary.json",
        "admission.json",
        "executions.json",
    ),
    ROOT: ("*.json", "*.jsonl", "jobs.sqlite", "checks.txt", "regression.txt", "report.md"),
    ROOT / "deck/output": ("*.pdf", "*.pptx"),
}
SENSITIVE = re.compile(
    rb"\b(?:sk-|hf_|gh[pousr]_|github_pat_)[a-z0-9_-]{20,}|\bbearer\s+[a-z0-9_.-]{16,}"
    rb"|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    rb"""|\b(?:api[_-]?key|password|access_token|secret)["']?\s*[:=]\s*["']?[\w./+=-]{8,}"""
    rb"|[A-Z]:[\\/]+Users[\\/]+",
    re.IGNORECASE,
)


def check_name(name):
    for part in name.split("/"):
        if (
            not re.fullmatch(r"\w[\w. ()+–—-]*", part)
            or part.endswith((" ", "."))
            or PureWindowsPath(part).is_reserved()
            or SENSITIVE.search(part.encode())
        ):
            raise ValueError("unsafe archive name")


def unlinked(path):
    if any(p.is_symlink() or p.is_junction() for p in (*reversed(path.parents), path)):
        raise ValueError(f"linked path {path}")


def check_file(path):
    unlinked(path)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"missing or linked file {path}")


def scan(path, data):
    def inspect(blob):
        if blob.startswith((b"\xff\xfe", b"\xfe\xff")):
            blob = blob.decode("utf-16").encode()
        if SENSITIVE.search(blob) or (path.suffix != ".py" and b"<think>" in blob):
            raise ValueError(f"sensitive content in {path}")

    inspect(data)
    if path.suffix == ".pptx":
        with zipfile.ZipFile(BytesIO(data)) as deck:
            for item in deck.infolist():
                if item.filename.endswith((".xml", ".rels")):
                    inspect(deck.read(item))


def publishable(path):
    if path.name.startswith((".", "~")):
        return False
    return path.suffix == ".py" or not re.search(
        r"(^|[._ -])(draft|logs?|credentials?|secrets?)[._ -]", path.name, re.I
    )


def sources():
    for directory, names in FILES.items():
        unlinked(directory)
        for name in names:
            if "*" not in name:
                yield directory / name
                continue
            items = sorted(p for p in directory.glob(name) if publishable(p))
            if not items:
                raise ValueError(f"missing {directory / name}")
            yield from items
    for seed in (17, 29, 43):
        for arm in ("sft", "relative"):
            folder = ROOT / "adapters" / f"{arm}-{seed}"
            unlinked(folder)
            if arm == "sft" or folder.exists():
                yield folder / "adapter_config.json"
                yield folder / "adapter_model.safetensors"


def members():
    files = {"README.md": SPEC / "README.md", "RESULTS.md": ROOT / "report.md"}
    for path in sources():
        name = path.as_posix()
        check_name(name)
        check_file(path)
        files[name] = path
    for path in (
        SPEC / "README.md",
        SPEC / "protocol.md",
        CODE / "v9/audit.py",
        ROOT / "roster.json",
        ROOT / "targets.jsonl",
        ROOT / "training-lock.json",
        ROOT / "analysis.json",
        ROOT / "outcomes.jsonl",
        LOCK,
    ):
        if path.as_posix() not in files:
            raise ValueError(f"missing {path}")
    if len({name.casefold() for name in files}) != len(files):
        raise ValueError("conflicting archive names")
    return files


def backup(path, target):
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        # Make the snapshot readable without creating WAL files in the extraction.
        dst.execute("PRAGMA journal_mode=DELETE")
        if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("corrupt SQLite snapshot")
    return target.read_bytes()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_policies(manifest, lock):
    expected = json.loads(lock, object_pairs_hook=unique)["policies"]
    saved = {"base": manifest["results/capability-training/weights.json"]}
    for name, digest in manifest.items():
        if name.endswith("/adapter_model.safetensors"):
            saved[Path(name).parent.name] = digest
    if saved != expected:
        raise ValueError("policy set or weights differ from evaluation lock")


def build():
    files = members()
    with TemporaryDirectory(dir=ROOT, prefix=".bundle-") as staging:
        temp = Path(staging) / OUT.name
        manifest = {}
        with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED, compresslevel=5) as package:
            for name, src in files.items():
                if src == ROOT / "jobs.sqlite":
                    data = backup(src, temp.with_name("jobs.sqlite"))
                else:
                    data = src.read_bytes()
                scan(src, data)
                manifest[name] = hashlib.sha256(data).hexdigest()
                package.writestr(name, data)
            package.writestr(CHECKSUMS.name, json.dumps(manifest, sort_keys=True, indent=2))
        with zipfile.ZipFile(temp) as package:
            check_policies(manifest, package.read(LOCK.as_posix()))
            if package.testzip() is not None or len(package.namelist()) != len(files) + 1:
                raise ValueError("ZIP integrity")
        # Publish only the finished archive. An existing release must remain intact.
        os.link(temp, OUT)
    print(OUT, len(files), OUT.stat().st_size, sha(OUT))


def unique(pairs):
    parsed = dict(pairs)
    if len(parsed) != len(pairs):
        raise ValueError("duplicate checksum entry")
    return parsed


def verify():
    check_file(CHECKSUMS)
    manifest = json.loads(CHECKSUMS.read_bytes(), object_pairs_hook=unique)
    files = members()
    if not isinstance(manifest, dict) or manifest.keys() != files.keys():
        raise ValueError("unexpected manifest members")
    # Check only the expected directories. Never follow an unlisted path.
    children = defaultdict(set)
    for name in [*files, CHECKSUMS.name]:
        path = Path(name)
        check_file(path)
        while path.parts:
            children[path.parent].add(path.name)
            path = path.parent
    for directory, names in children.items():
        if {item.name for item in directory.iterdir()} != names:
            raise ValueError(f"unexpected files in {directory}")
    for name, src in files.items():
        if sha(Path(name)) != manifest[name] or manifest[name] != manifest[src.as_posix()]:
            raise ValueError("checksum mismatch " + name)
    check_policies(manifest, LOCK.read_bytes())
    print(len(files), "checksums match")
    from . import audit

    audit.run()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--verify", action="store_true")
    if cli.parse_args().build:
        build()
    else:
        verify()


if __name__ == "__main__":
    main()
