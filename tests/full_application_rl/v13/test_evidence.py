import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from experiments.full_application_rl.v13 import evidence


def test_atomic_and_ordered():
    with TemporaryDirectory() as tmp:
        run = Path(tmp) / "proof"
        rows = [("source", {"role": "train"}), ("admission", {"state": "blocked"})]
        receipt = evidence.record(run, rows, {"qualified": 0})
        assert receipt and evidence.read(run) == rows
        assert (run / "report.json").is_file()
        with pytest.raises(FileExistsError):
            evidence.record(run, [], {})
        with pytest.raises(ValueError):
            evidence.record(Path(tmp) / "duplicate", rows + rows, {})
        assert not (Path(tmp) / "duplicate/report.json").exists()
        with sqlite3.connect(run / "evidence.sqlite3") as db:
            assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        db.close()


def test_journal_retains_observations_on_interrupt():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        run = tmp_path / "stopped"
        with pytest.raises(InterruptedError), evidence.Journal(run) as write:
            write("begin", "a", {"n": 1})
            write("observed", "a", ["real"])
            write("begin", "b", {"n": 2})
            raise InterruptedError
        assert not (run / "manifest.json").exists()
        assert evidence.inspect_attempts(run) == [
            ("a", "observed", ["real"]),
            ("b", "unknown", None),
        ]
        with pytest.raises(FileExistsError), evidence.Journal(run):
            pass


def test_journal_input_binding():
    with TemporaryDirectory() as tmp:
        run = Path(tmp) / "ordered"
        with evidence.Journal(run) as write:
            write("begin", "first", ["a", "train"])
            write("observed", "first", 3)
        assert evidence.inspect_attempts(run, inputs={"first": ["a", "train"]}) == [
            ("first", "observed", 3)
        ]
        for missing in ({"first": ["a", "sealed"]}, {}, {"different": ["a", "train"]}):
            with pytest.raises(ValueError):
                evidence.inspect_attempts(run, inputs=missing)


def test_noncanonical_journal_and_summary_keys_cannot_shadow_originals():
    with TemporaryDirectory() as tmp:
        run = Path(tmp) / "attempts"
        with evidence.Journal(run) as writer:
            writer("begin", "case", {"k": 2})
            with writer.db:
                writer.db.execute("update objects set body=?", ('{"k":1,"k":2}',))
        with pytest.raises(ValueError):
            evidence.inspect_attempts(run)
        full = Path(tmp) / "report"
        evidence.record(full, [("test", {"key": 1})], {"passed": False})
        shadow = '{"passed":true,"passed":false}'
        with sqlite3.connect(full / "evidence.sqlite3") as db:
            db.execute("update summary set body=?", (shadow,))
            db.commit()
            db.execute("pragma wal_checkpoint(TRUNCATE)")
        db.close()
        (full / "report.json").write_bytes((shadow + "\n").encode())
        with pytest.raises(ValueError):
            evidence.read(full)
