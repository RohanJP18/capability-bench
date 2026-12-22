"""Package private V10 evidence or verify it from a clean extraction root."""

import argparse
import hashlib
import json
import os
import zipfile
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from ..v9 import bundle as v9

ROOT = Path("results/full-application-rl/v10")
OUT = ROOT / "Recovery-Training-V10.zip"
LOCK = ROOT / "evaluation-lock.json"
SPEC = Path("specs/005-recovery-training")
CODE = v9.CODE / "v10"
TESTS = Path("tests/full_application_rl/v10")
CHECKSUMS = Path("CHECKSUMS.json")
LEDGERS = (ROOT / "jobs.sqlite", ROOT / "admission/jobs.sqlite")
POLICIES = tuple(f"{arm}-{seed}" for arm in ("clean", "recovery") for seed in (17, 29, 43))
REQUIRED = (
    CODE / "audit.py",
    CODE / "bundle.py",
    *(SPEC / f"{name}.md" for name in ("README", "spec", "plan", "tasks", "protocol")),
    ROOT / "inputs.json",
    ROOT / "clean.jsonl",
    ROOT / "recovery.jsonl",
    ROOT / "training-lock.json",
    LOCK,
    ROOT / "outcomes.jsonl",
    ROOT / "rechecks.json",
    ROOT / "analysis.json",
)

# Retain the offline source closure, base metadata and V8 release inputs only.
FILES = {
    folder: patterns
    for folder, patterns in v9.FILES.items()
    if folder.parts[0] == "experiments"
    or folder in (Path("results/capability-training"), ROOT.parent / "catalog/release")
} | {
    CODE: ("*.py",),
    TESTS: ("*.py",),
    SPEC: ("*.md",),
    ROOT: ("*.json", "*.jsonl", "checks.txt", "regression.txt", "report.md"),
    ROOT / "deck/output": ("*.pdf", "*.pptx"),
}


def sources():
    for folder, patterns in FILES.items():
        v9.unlinked(folder)
        for pattern in patterns:
            if "*" not in pattern:
                yield folder / pattern
                continue
            paths = sorted(p for p in folder.glob(pattern) if v9.publishable(p))
            if not paths:
                raise ValueError(f"missing {folder / pattern}")
            yield from paths
    yield from LEDGERS
    for name in POLICIES:
        yield ROOT / "adapters" / name / "adapter_config.json"
        yield ROOT / "adapters" / name / "adapter_model.safetensors"


def members():
    files = {"README.md": SPEC / "README.md", "RESULTS.md": ROOT / "report.md"}
    for path in sources():
        name = path.as_posix()
        v9.check_name(name)
        v9.check_file(path)
        files[name] = path
    for path in REQUIRED:
        if path.as_posix() not in files:
            raise ValueError(f"missing {path}")
    if len({name.casefold() for name in files}) != len(files):
        raise ValueError("conflicting archive names")
    return files


def check_policies(manifest, lock):
    frozen = json.loads(lock, object_pairs_hook=v9.unique)
    saved = {
        name: manifest[(ROOT / "adapters" / name / "adapter_model.safetensors").as_posix()]
        for name in POLICIES
    }
    if not isinstance(frozen, dict) or frozen.get("policies") != saved:
        raise ValueError("policy set or weights differ from evaluation lock")


def build():
    files = members()
    with TemporaryDirectory(dir=ROOT, prefix=".bundle-") as staging:
        temp = Path(staging) / OUT.name
        manifest = {}
        with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED, compresslevel=5) as package:
            for name, src in files.items():
                if src in LEDGERS:
                    data = v9.backup(src, temp.with_name(src.parent.name + ".sqlite"))
                else:
                    data = src.read_bytes()
                v9.scan(src, data)
                manifest[name] = hashlib.sha256(data).hexdigest()
                package.writestr(name, data)
            package.writestr(CHECKSUMS.name, json.dumps(manifest, sort_keys=True, indent=2))
        with zipfile.ZipFile(temp) as package:
            check_policies(manifest, package.read(LOCK.as_posix()))
            if package.testzip() is not None or len(package.namelist()) != len(files) + 1:
                raise ValueError("ZIP integrity")
        os.link(temp, OUT)
    print(OUT, len(files), OUT.stat().st_size, v9.sha(OUT))


def verify():
    v9.check_file(CHECKSUMS)
    manifest = json.loads(CHECKSUMS.read_bytes(), object_pairs_hook=v9.unique)
    files = members()
    if not isinstance(manifest, dict) or manifest.keys() != files.keys():
        raise ValueError("unexpected manifest members")
    children = defaultdict(set)
    for name in [*files, CHECKSUMS.name]:
        path = Path(name)
        v9.check_file(path)
        while path.parts:
            children[path.parent].add(path.name)
            path = path.parent
    for directory, names in children.items():
        if {item.name for item in directory.iterdir()} != names:
            raise ValueError(f"unexpected files in {directory}")
    for name, src in files.items():
        if v9.sha(Path(name)) != manifest[name] or manifest[name] != manifest[src.as_posix()]:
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
