import pytest

from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store


def test_reservation(tmp_path):
    with Store(tmp_path) as db:
        db.reserve("grade", "a", {"x": 1})
        with pytest.raises(ValueError):
            db.reserve("grade", "a", {"x": 1})
    with Store(tmp_path) as db:
        assert db.resume() == 1
        assert db.read("grade", "a")["state"] == "interrupted"
        with pytest.raises(ValueError):
            db.record("grade", "a", {})
        db.reserve("grade", "b", {})
        db.record("grade", "b", {"test": "ok"})
        assert db.replay() == 2
        db.conn.execute("update jobs set result=? where slot='b'", (b"{}",))
        with pytest.raises(ValueError):
            db.replay()


def test_partial_write_cannot_publish_blob(tmp_path, monkeypatch):
    import os

    from experiments.full_application_rl.v13.local_generation_v3 import digest

    with Store(tmp_path) as db:
        data = b"evidence"
        with monkeypatch.context() as mp:

            def fail(*args):
                raise OSError("failed physical write")

            mp.setattr(os, "fsync", fail)
            with pytest.raises(OSError):
                db.put(data)
        assert not (db.blobs / digest(data)).exists()
        assert db.get(db.put(data)) == data


def test_another_worker_cannot_reclaim_live_slots(tmp_path):
    with Store(tmp_path) as first:
        first.reserve("guest", "a", {})
        with Store(tmp_path) as second:
            with pytest.raises(RuntimeError, match="live"):
                second.resume()
        assert first.read("guest", "a")["state"] == "pending"
    with Store(tmp_path) as reader:
        assert reader.resume() == 1
        assert reader.replay() == 1


def test_reserve_budget_check(tmp_path):
    with Store(tmp_path, limit=1) as db:
        with pytest.raises(RuntimeError, match="budget"):
            db.reserve("guest", "a", {})
        assert not db.read("guest", "a")


def test_failed_physical_call_terminates_reservation(tmp_path):
    with Store(tmp_path) as db:

        def guest():
            raise TimeoutError("target runtime")

        with pytest.raises(TimeoutError):
            db.perform("guest", "a", {}, guest)
        assert db.read("guest", "a")["state"] == "interrupted"
        assert db.replay() == 1
        with pytest.raises(RuntimeError):
            db.perform("guest", "a", {}, lambda: {"never": True})


def test_dashboard_can_stay_open_during_physical_dispatch(tmp_path):
    with Store(tmp_path) as writer, Store(tmp_path) as dashboard:
        writer.perform("draft", "a", {}, lambda: {"ok": True})
        writer.perform("draft", "b", {}, lambda: {"ok": True})
        rows = dashboard.entries("draft")
        assert next(rows)["slot"] == "a"
        writer.conn.execute("pragma busy_timeout=50")
        proof = writer.put(b"guest evidence")
        writer.perform("guest", "c", {}, lambda: {"blob": proof})
        assert next(rows)["slot"] == "b"
        assert dashboard.read("guest", "c")["result"]["blob"] == proof


def test_snapshot_reader_cannot_stall_writer(tmp_path):
    with Store(tmp_path) as writer, Store(tmp_path) as dashboard:
        writer.reserve("guest", "t", {})
        writer.conn.execute("pragma busy_timeout=50")
        dashboard.conn.execute("begin")
        assert dashboard.read("guest", "t")["state"] == "pending"
        writer.record("guest", "t", {"result": "ok"})
        dashboard.conn.rollback()
        assert dashboard.read("guest", "t")["state"] == "complete"
