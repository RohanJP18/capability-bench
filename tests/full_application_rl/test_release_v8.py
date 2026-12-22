from pathlib import Path

import pytest

from experiments.full_application_rl import release as p
from experiments.full_application_rl.store import Ledger


def test_block():
    for name in (
        "../a.md",
        "x/.env",
        "/abs",
        "junk.bin",
        "x/profile/name.json",
        "script.bat",
        "a:ads",
        "d/a.pyc",
    ):
        with pytest.raises(ValueError):
            p.check(Path(name), b"")
    with pytest.raises(ValueError):
        p.check(Path("a.md"), b"sk-" + b"A" * 40)
    p.check(Path("hello.txt"), b"hi")


def test_backup(tmp_path):
    with Ledger(tmp_path) as db:
        db.start("example", {"seed": 0})
        db.finish("example", {"ok": True})
        payload = p.read(tmp_path / "jobs.sqlite")
        d = tmp_path / "output"
        d.mkdir()
        (d / "jobs.sqlite").write_bytes(payload)
        with p.evidence.Archive(d) as copied:
            assert copied.get("example") == {"ok": True}


def test_tamper(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"ok")
    (tmp_path / "CHECKSUMS.json").write_text('{"a.txt":"wrong"}')
    with pytest.raises(ValueError):
        p.integrity(tmp_path)


def test_includes():
    items = set(p.sources())
    assert Path("experiments/full_application_rl/core.py") in items
    assert not any("runs" in x.parts or "qa-" in x.name or "profile" in x.parts for x in items)
    assert sum(x.name == "adapter_model.safetensors" for x in items) == 12
