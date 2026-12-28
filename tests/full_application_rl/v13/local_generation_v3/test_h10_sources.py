import pytest

from tools import lg3_h9 as h9
from tools import lg3_h10_sources as src


def test_source_inventory_requires_matching_proof(tmp_path):
    with h9.h8_store.Store(tmp_path) as db:
        db.perform("scan", "v1", {}, lambda: dict(leads=[]))
        assert src.completed(db.conn, "scan") == dict(leads=[])
        db.conn.execute("update jobs set proof='bad'")
        with pytest.raises(h9.Reject):
            src.completed(db.conn, "scan")


def test_immutable_archive_never_contacts_github(tmp_path, monkeypatch):
    row = dict(id="a", origin="own/lib", child="f" * 40)
    monkeypatch.setattr(src, "message", lambda r: "Fix #1")
    saved = []

    def remote(o, n):
        saved.append(n)
        return dict(kind="issue", number=n, title="Title", body="")

    monkeypatch.setattr(src.requests, "github", remote)
    with h9.h8_store.Store(tmp_path) as db:
        src.capture(db, row)
        src.capture(db, row)
        assert src.read(db.conn, row)[1][0]["number"] == 1
        assert saved == [1]
        monkeypatch.setattr(src, "message", lambda r: "Fix #2")
        with pytest.raises(h9.Reject):
            src.read(db.conn, row)
