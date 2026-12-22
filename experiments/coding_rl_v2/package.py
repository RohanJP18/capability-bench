"""Compile an already validated original program into an immutable Harbor task."""

import hashlib
import json
import re
from pathlib import Path

IMAGE = "python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b"
CONTRACT = """
## Running and grading

Edit the Python application under `/app`. You may change the implementation and add Python
modules. Only `/app` is transferred to grading. The entrypoint is `python -B worker.py` under
CPython 3.12, with the standard library only. Use stdin and stdout, with one UTF-8 JSON
value per line in order. Do not include debug output, wrapping keys, extra lines, duplicate
object keys or nonfinite numbers. Each input line is independent.
No external services, system changes or files outside the application are needed.
Treat the app as read-only at grading time. Run as a single process.

The grader starts a fresh worker in `/app` for each of two batches, functional then stress.
Each batch is at most 16 MiB of compact input, with an 8 MiB output limit, one CPU,
2 GiB of container memory and 45 seconds of elapsed worker time including I/O.
An incorrect or missing response, nonzero exit, excess output or missed deadline fails
the assignment. All responses in both batches must pass. Your implementation may differ
from the reference. We grade observable behavior.
"""
TEST = """#!/bin/sh
set -eu
mkdir -p /logs/verifier
chmod 700 /tests /logs/verifier
chmod -R a+rX,a-w /app
exec python -I -B /tests/check.py
"""
SOLVE = """#!/bin/sh
set -eu
cp -R /solution/app/. /app/
"""


def raw(v):
    return json.dumps(v, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(raw(value).encode()).hexdigest()


def manifest(path):
    return {
        p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }


def tree_hash(path):
    return digest(manifest(path))


def save(p, body):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x", encoding="utf8", newline="\n") as f:
        f.write(body.replace("\r\n", "\n").rstrip() + "\n")


def check_files(files):
    if not files or "worker.py" not in files:
        raise ValueError("missing entry")
    for name, source in files.items():
        if (
            not re.fullmatch("[a-zA-Z_][a-zA-Z0-9_]*[.]py", name)
            or name.lower() in ("sitecustomize.py", "usercustomize.py")
            or type(source) is not str
        ):
            raise ValueError("invalid filename or module")
        compile(source, name, "exec")


def export(root, family, t, *, alternate=False):
    for view in ("starter", "reference", "alternative"):
        check_files(t[view])
    compile(t["judge"], "judge.py", "exec")
    if family not in ("systems", "data"):
        raise ValueError("invalid family")
    root.mkdir(parents=True, exist_ok=False)
    limit = 1200 if family == "systems" else 1500
    save(
        root / "task.toml",
        f'''schema_version = "1.4"
artifacts = ["/app"]

[metadata]
category = "{family}"
title = {json.dumps(t["title"], ensure_ascii=False)}
language = "python"

[agent]
timeout_sec = {limit}.0

[verifier]
environment_mode = "separate"
timeout_sec = 180.0

[environment]
build_timeout_sec = 600.0
cpus = 1
memory_mb = 2048
''',
    )
    save(root / "instruction.md", t["instruction"].rstrip() + "\n\n" + CONTRACT.strip())
    save(root / "environment/Dockerfile", f"FROM {IMAGE}\nWORKDIR /app\nCOPY app/ /app/\n")
    for target, view in (
        ("environment", "starter"),
        ("solution", "alternative" if alternate else "reference"),
    ):
        for name, content in t[view].items():
            save(root / target / "app" / name, content)
    save(root / "solution/solve.sh", SOLVE)
    save(root / "tests/judge.py", t["judge"])
    save(root / "tests/check.py", Path(__file__).with_name("harness.py").read_text(encoding="utf8"))
    save(root / "tests/test.sh", TEST)
    return tree_hash(root)
