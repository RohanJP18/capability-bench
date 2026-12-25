import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from experiments.full_application_rl.v13 import evidence, replay


def test_tamper():
    with TemporaryDirectory() as tmp:
        run = Path(tmp) / "run"
        events = [("source", {"v": "abc"}), ("metric", {"n": 2})]
        lock = evidence.record(run, events, {"total": 2})
        assert replay.verify(run, lock)
        with pytest.raises(ValueError):
            replay.verify(run, "0" * 64)
        path = run / "report.json"
        before = path.read_bytes()
        path.write_bytes(before + b" ")
        with pytest.raises(ValueError):
            replay.verify(run, lock)
        path.write_bytes(before)
        with sqlite3.connect(run / "evidence.sqlite3") as db:
            db.execute("DELETE FROM evidence WHERE seq=1")
        db.close()
        with pytest.raises(ValueError):
            replay.verify(run, lock)


def test_extraneous_bytes_and_runtime_drift():
    with TemporaryDirectory() as tmp:
        run = Path(tmp) / "proof"
        lock = evidence.record(run, [("event", 1)], {"total": 1})
        manifest = run / "manifest.json"
        data = manifest.read_bytes()
        manifest.write_bytes(data + b" ")
        with pytest.raises(ValueError):
            replay.verify(run, lock)
        manifest.write_bytes(data)
        dbfile = run / "evidence.sqlite3"
        raw = dbfile.read_bytes()
        dbfile.write_bytes(raw + b"!")
        with pytest.raises(ValueError):
            replay.verify(run, lock)
        dbfile.write_bytes(raw)
        assert "specs/008-production-repair/contracts.md" in evidence.fingerprint()
        assert replay.verify(run, lock)
