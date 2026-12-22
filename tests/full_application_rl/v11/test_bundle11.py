import json

import pytest

from experiments.full_application_rl.v11 import bundle as b


def test_inventory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = tmp_path / "sample.json"
    f.write_text("{}")
    files = {"sample.json": f}
    b.CHECK.write_text(json.dumps({"sample.json": b.sha(f)}))
    b.inventory(files)
    f.write_text('{"x":1}')
    with pytest.raises(ValueError):
        b.inventory(files)
    with pytest.raises(ValueError):
        b.inventory({})


def test_pin_drift(tmp_path):
    item = tmp_path / "rules.md"
    item.write_text("v1")
    pins = {"rules.md": b.sha(item)}
    b.validate_pins(pins, [item])
    item.write_text("v2")
    with pytest.raises(ValueError):
        b.validate_pins(pins, [item])
    with pytest.raises(ValueError):
        b.validate_pins(pins, [])


def test_navigable_copy(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src = b.SPEC / "README.md"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"[study](protocol.md) [report](../../results/x)")
    assert (
        b.payload("README.md", src)
        == b"[study](specs/006-critique-remediation/protocol.md) [report](results/x)"
    )
    assert b.payload(src.as_posix(), src) == src.read_bytes()


def test_no_hot_snapshot(tmp_path):
    f = tmp_path / "jobs.sqlite"
    f.write_bytes(b"sql")
    for suffix in ("-wal", "-journal"):
        other = tmp_path / (f.name + suffix)
        other.write_bytes(b"live")
        with pytest.raises(ValueError):
            b.quiescent(f)
        other.write_bytes(b"")
    b.quiescent(f)
