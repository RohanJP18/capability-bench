"""Integrity check, distinct from re-executing a workload."""

import json
from pathlib import Path

from . import evidence
from .records import digest


def verify(run, expected):
    run = Path(run)
    raw = (run / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (evidence.encode(manifest) + "\n").encode() != raw or evidence.file_hash(
        run / "evidence.sqlite3"
    ) != manifest.get("database"):
        raise ValueError("noncanonical manifest or changed database bytes")
    if digest(manifest) != expected or manifest["files"] != evidence.fingerprint():
        raise ValueError("unrecognized lock or source drift")
    evidence.read(run)
    return True
