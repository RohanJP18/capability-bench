"""Synthetic P1 control-plane tests. No external transport."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from experiments.full_application_rl.v13 import ledger as l
from experiments.full_application_rl.v13 import records as r


def test_proof_cannot_dispatch():
    assert hasattr(r, "content_id") and hasattr(r, "Receipt")
    v = {"a": 1, "b": "é"}
    assert r.content_id("a", v) != r.content_id("b", v)
    assert r.content_id("a", v) == r.content_id("a", {"b": "é", "a": 1})
    for b in [b'{"x":2,"x":3}', b'{"x":0.1}', b"NaN", b'"e\\u0301"', b'{"x": 2}']:
        with pytest.raises(ValueError):
            r.decode_strict(b)
    assert r.decode_strict(r.canonical(v).encode()) == v
    h = r.content_id("fixture", v)
    receipt = r.Receipt("C01", h, h, (), h, h, (r.Blob.of(b"{}"),), "ACCEPT", "OK", "controller", 1)
    assert r.Receipt.read(receipt.wire()) == receipt
    assert receipt.id != replace(receipt, attempt=2).id
    for kw in [
        {"scope": "live"},
        {"actor": "policy"},
        {"attempt": True},
        {"stage": "bad"},
        {"parents": (h, h)},
        {"producer": ""},
        {"state": "BLOCKED"},
    ]:
        with pytest.raises(ValueError):
            replace(receipt, **kw)
    with pytest.raises(ValueError):
        r.Receipt.read({**receipt.wire(), "unexpected": 1})
    with pytest.raises(ValueError):
        receipt.artifacts[0].verify(b"[]")
    assert not receipt.authorizes_live


def test_unknown_after_send():
    import subprocess
    import sys

    assert hasattr(l, "Ledger"), "missing durable fixture writer"
    with TemporaryDirectory() as directory:
        root = Path(directory)
        child = """
from experiments.full_application_rl.v13.ledger import Ledger
from pathlib import Path
import os,sys
with Ledger(Path(sys.argv[1]),clock=lambda:100) as db:
    db.freeze()
    a=db.claim(0)
    db.reserve(a,40)
    db.send(a,40)
    db.settle(a,db.response(a,40))
    b=db.claim(1)
    db.reserve(b,50)
    db.send(b,50)
    os._exit(77)
"""
        res = subprocess.run(
            [sys.executable, "-B", "-c", child, directory], check=False, timeout=15
        )
        assert res.returncode == 77
        authority = l.FixtureSigner(b"a" * 32)
        with l.Ledger(root, clock=lambda: 200, adjudicator=authority.verify) as db:
            db.freeze()
            assert db.audit()["balances"] == [100, 40, 50]
            assert db.audit()["sends"] == 2
            assert db.audit()["states"] == {"SETTLED": 1, "UNKNOWN": 1}
            with pytest.raises(ValueError):
                db.claim(1)
            with pytest.raises(ValueError):
                db.claim(2)
            lease = db.historical(1)
            late = db.response(lease, 20)
            with pytest.raises(ValueError):
                db.settle(lease, late)
            assert db.queue_late(lease, late) == db.queue_late(lease, late)
            proof = authority.sign(lease, late)
            with pytest.raises(ValueError):
                db.reconcile(lease, late, "invalid")
            with pytest.raises(ValueError):
                db.reconcile(lease, db.response(lease, 22), proof)
            receipt = db.reconcile(lease, late, proof)
            assert receipt == db.reconcile(lease, late, proof)
            assert db.audit()["balances"] == [100, 60, 0]
            assert db.audit()["sends"] == 2 and db.audit()["states"] == {
                "SETTLED": 1,
                "RECONCILED": 1,
            }


def test_fence_and_grant():
    from concurrent.futures import ThreadPoolExecutor

    assert hasattr(l, "Ledger")
    now = [100]
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: now[0]) as db:
        db.freeze()

        def race(i):
            try:
                return db.claim(0, worker=str(i))
            except ValueError:
                return None

        with ThreadPoolExecutor(4) as pool:
            wins = [x for x in pool.map(race, range(8)) if x is not None]
        assert len(wins) == 1
        a = wins[0]
        for bad in [
            replace(a, worker="other"),
            replace(a, fence=55),
            replace(a, expires_ms=999999),
        ]:
            with pytest.raises(ValueError):
                db.reserve(bad, 40)
        db.reserve(a, 40)
        db.send(a, 40)
        response = db.response(a, 40)
        result = db.settle(a, response)
        assert db.settle(a, response) == result
        b = db.claim(1)
        db.reserve(b, 50)
        c = db.claim(2)
        with pytest.raises(ValueError):
            db.reserve(c, 11)
        assert db.audit()["balances"] == [100, 40, 50]
        for changed in [51, True, 0, -1]:
            with pytest.raises(ValueError):
                db.send(b, changed)
        for field in ["model", "endpoint", "tariff", "scope", "role", "request", "token_quota"]:
            with pytest.raises(ValueError):
                db.send(b, 50, **{field: "other"})
        assert db.audit()["sends"] == 1
        # A true conflicting response terminates the study. Exercise it last.
        with pytest.raises(ValueError):
            db.settle(a, db.response(a, 20))
        with pytest.raises(ValueError):
            db.claim(3)


def test_reserve_send_cut():
    assert hasattr(l, "Ledger")
    with TemporaryDirectory() as d:
        now = [100]
        with l.Ledger(Path(d), clock=lambda: now[0]) as db:
            db.freeze()
            a = db.claim(0)
            db.reserve(a, 50)
            now[0] += 45001
            with pytest.raises(ValueError):
                db.send(a, 50)
            b = db.claim(0)
            assert a.fence + 1 == b.fence and a.physical != b.physical and a.seed == b.seed
            db.reserve(b, 50)
            db.revoke()
            with pytest.raises(ValueError):
                db.send(b, 50)
            assert db.audit()["balances"] == [100, 0, 0]
        with l.Ledger(Path(d), clock=lambda: now[0]) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(1)
            assert db.audit()["sends"] == 0


def test_crash_dispositions():
    assert hasattr(l, "fixture_check")
    evidence = l.fixture_check()
    assert evidence["balances"] == [[100, 40, 50], [100, 60, 0]]
    assert len(evidence["crash_cuts"]) >= 6
    for cut, observations in evidence["crash_cuts"].items():
        assert len(observations) == 10 and len({r["tip"] for r in observations}) == 10
        for record in observations:
            assert record["exit"] == 77
            assert record["sends"] == int(cut not in {"claim", "reserve"})
            assert record["balances"][2] == (50 if cut in {"intent", "handoff", "flush"} else 0)


def test_renew_and_missing_usage():
    now = [0]
    authority = l.FixtureSigner(b"x" * 32)
    cfg = l.Config(rpm=1, tpm=50)
    with (
        TemporaryDirectory() as d,
        l.Ledger(Path(d), clock=lambda: now[0], adjudicator=authority.verify) as db,
    ):
        with pytest.raises(ValueError):
            db.claim(0)
        db.freeze(cfg)
        with pytest.raises(ValueError):
            db.freeze()
        with pytest.raises(l.sqlite3.OperationalError), l.Ledger(Path(d)):
            pass
        a = db.claim(1)
        db.reserve(a, 30)
        now[0] = 10000
        b = db.heartbeat(a)
        with pytest.raises(ValueError):
            db.send(a, 30)
        db.send(b, 30)
        c = db.claim(2)
        with pytest.raises(ValueError):
            db.reserve(c, 30)
        with pytest.raises(ValueError):
            db.settle(b, {})
        assert db.audit()["balances"] == [100, 0, 30]
        local = db.claim(1, action="control")
        rec = db.commit_local(local, {"test": True})
        assert db.commit_local(local, {"test": True}) == rec
        with pytest.raises(ValueError):
            db.commit_local(c, {"test": True})
        with pytest.raises(ValueError):
            db.reconcile(b, None, authority.sign(a, None))
        loss = db.reconcile(b, None, authority.sign(b, None))
        assert loss.state == "REJECT" and db.audit()["balances"] == [100, 30, 0]
        now[0] -= 1
        with pytest.raises(ValueError):
            db.claim(3)
        path = Path(d) / "objects" / rec.artifacts[0].sha
        path.write_bytes(b"{}")
        with pytest.raises(ValueError):
            db.audit()


def test_ledger_corruption_and_stale_parent():
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: 100) as db:
        db.freeze()
        a = db.claim(0, action="tool")
        with pytest.raises(ValueError):
            db.commit_local(a, {"v": 4}, (l.IDLE,))
        db.commit_local(a, {"v": 4})
        with pytest.raises(ValueError):
            db.commit_local(a, {"v": 5})
        db.audit()
        db._db.execute("UPDATE attempts SET cost=1")
        with pytest.raises(ValueError):
            db.audit()


def test_offline_balance_forgery(monkeypatch):
    from copy import deepcopy

    # Exercise the reconciliation branch separately from the subprocess cuts.
    monkeypatch.setattr(l, "CUTS", ())
    data = l.fixture_check()
    for index in range(6):
        bad = deepcopy(data)
        if index == 0:
            bad["receipt_ids"] = [l.IDLE] * 2
        if index == 1:
            bad["snapshots"][0]["audit"]["sends"] = 9
        if index == 2:
            bad["snapshots"][1]["audit"]["objects"] = 41
        if index == 3:
            bad["winners"] = True
        if index == 4:
            bad["snapshots"][1]["unexpected"] = "release"
        if index == 5:
            bad["snapshots"][1]["commits_ns"] = [-90]
        with pytest.raises(ValueError):
            l.validate_fixture(bad)


def test_frozen_grant_drift():
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: 100) as db:
        db.freeze()
        a = db.claim(0)
        db.config = l.Config(rpm=1111)
        with pytest.raises(ValueError):
            db.reserve(a, 1)


def test_rolling_spend_and_episode_ceiling():
    now = [100]
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: now[0]) as db:
        db.freeze(l.Config(cap=30000, tpm=30000))
        a = db.claim(0)
        with pytest.raises(ValueError):
            db.reserve(a, 8193)
        db.reserve(a, 8192)
        db.send(a, 8192)
        db.settle(a, db.response(a, 8192))
        b = db.claim(0, turn=1)
        with pytest.raises(ValueError):
            db.reserve(b, 1)
        now[0] += 600001
        with pytest.raises(ValueError):
            db.claim(0, turn=2)


def test_intent_gap_signed_recovery():
    authority = l.FixtureSigner(b"r" * 32)
    with TemporaryDirectory() as folder:
        with l.Ledger(Path(folder), clock=lambda: 100) as db:
            db.freeze()
            a = db.claim(0)
            db.reserve(a, 50)
            times = iter([100, 45100])
            db.clock = lambda: next(times)
            with pytest.raises(ValueError):
                db.send(a, 50)
            stats = db.audit()
            assert stats["sends"] == 1 and stats["handoffs"] == 0
            assert stats["states"] == {"UNKNOWN": 1}
        with l.Ledger(Path(folder), clock=lambda: 45200, adjudicator=authority.verify) as db:
            db.freeze()
            result = db.response(a, 23)
            db.queue_late(a, result)
            with pytest.raises(ValueError):
                db.reconcile(a, result, "unverified")
            assert db.audit()["balances"] == [100, 0, 50]
            try:
                receipt = db.reconcile(a, result, authority.sign(a, result))
            except ValueError:
                receipt = None
            assert receipt is not None, "receipt by the original request ID must resolve ambiguity"
            assert db.audit()["balances"] == [100, 23, 0]
            assert db.audit()["sends"] == 1


@pytest.mark.parametrize(
    ("first", "second", "status"),
    [(35000, 44999, "UNKNOWN"), (10, 9, "UNKNOWN"), (35000, 35000, "SEND_INTENT")],
)
def test_recheck_handoff(first, second, status):
    authority = l.FixtureSigner(b"a" * 32)
    with (
        TemporaryDirectory() as folder,
        l.Ledger(Path(folder), clock=lambda: 0, adjudicator=authority.verify) as db,
    ):
        db.freeze()
        lease = db.claim(1)
        db.reserve(lease, 35)
        times = iter((first, second))
        db.clock = lambda: next(times)
        try:
            db.send(lease, 35)
        except ValueError:
            pass
        stats = db.audit()
        assert stats["states"] == {status: 1}
        assert stats["handoffs"] == int(status == "SEND_INTENT")
        if status == "UNKNOWN":
            db.clock = lambda: max(first, second) + 1
            with pytest.raises(ValueError):
                db.claim(2)
            late = db.response(lease, 30)
            db.queue_late(lease, late)
            db.reconcile(lease, late, authority.sign(lease, late))
            assert db.audit()["balances"] == [100, 30, 0]


def test_grade_independent_deadline():
    now = [0]
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: now[0]) as db:
        db.freeze()
        receipt = db.commit_local(db.claim(2, action="tool"), {"stage": "interactive"})
        now[0] = 600000
        with pytest.raises(ValueError):
            db.claim(2, action="tool", turn=1)
        try:
            grade = db.claim(2, action="grade")
        except ValueError:
            grade = None
        assert grade is not None
        for _ in range(17):
            now[0] += 10000
            grade = db.heartbeat(grade)
        assert grade.expires_ms == 780000
        now[0] += 9999
        db.commit_local(grade, {"grade": 0}, (receipt.id,))
        assert db.audit()["states"] == {"LOCAL": 2}


def test_ambiguous_history():
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: 100) as db:
        db.freeze()
        a, b = db.claim(1), db.claim(1, turn=1)
        with pytest.raises(ValueError):
            db.historical(1)
        assert db.historical(1, job=a.job) == a
        assert db.historical(1, job=b.job) == b


@pytest.mark.parametrize("transitive", [False, True])
@pytest.mark.parametrize("missing", [False, True])
def test_descendants_refused(transitive, missing):
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: 100) as db:
        db.freeze()
        a = db.commit_local(db.claim(0, action="tool"), {"a": 1})
        b = db.commit_local(db.claim(0, turn=1, action="tool"), {"b": 1}, (a.id,))
        grade = db.claim(0, action="grade")
        path = Path(d) / "objects" / (a if transitive else b).artifacts[0].sha
        if missing:
            path.unlink()
        else:
            path.write_bytes(b"{}")
        with pytest.raises((ValueError, FileNotFoundError)):
            db.commit_local(grade, {"r": 1}, (b.id,))
        assert (
            db._db.execute("SELECT COUNT(*) FROM attempts WHERE result IS NOT NULL").fetchone()[0]
            == 2
        )


@pytest.mark.parametrize("broken_clock", [99, None])
def test_revoke_uses_durable_watermark(broken_clock):
    with TemporaryDirectory() as d:
        root = Path(d)
        with l.Ledger(root, clock=lambda: 100) as db:
            db.freeze()
            a = db.claim(0)
            db.reserve(a, 50)
            db.clock = lambda: broken_clock
            try:
                db.revoke()
            except ValueError:
                pass
            db.clock = lambda: 101
            with pytest.raises(ValueError):
                db.send(a, 50)
            assert db.audit()["sends"] == 0
            assert db.audit()["balances"] == [100, 0, 0]
        with l.Ledger(root, clock=lambda: 105) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(1)
            assert db.audit()["sends"] == 0


@pytest.mark.parametrize(("rpm", "tpm"), [(1, 100), (2, 50)])
@pytest.mark.parametrize("delay", [1000, 34000])
def test_window_tracks_observed_handoff(rpm, tpm, delay):
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: 0) as db:
        db.freeze(l.Config(rpm=rpm, tpm=tpm))
        a = db.claim(0)
        db.reserve(a, 50)
        times = iter((0, delay))
        db.clock = lambda: next(times)
        db.send(a, 50)
        db.clock = lambda: delay
        db.settle(a, db.response(a, 50))
        db.clock = lambda: 60001
        b = db.claim(1)
        with pytest.raises(ValueError):
            db.reserve(b, 50)
        db.clock = lambda: 60000 + delay
        db.reserve(b, 50)
        db.send(b, 50)
        assert db.audit()["handoffs"] == 2


@pytest.mark.parametrize("field", ["extra", "key", "role", "request", "used", "physical"])
def test_malformed_provider_holds_all(field):
    signer = l.FixtureSigner(b"q" * 32)
    with (
        TemporaryDirectory() as d,
        l.Ledger(Path(d), clock=lambda: 100, adjudicator=signer.verify) as db,
    ):
        db.freeze()
        a = db.claim(0)
        db.reserve(a, 50)
        db.send(a, 50)
        reply = db.response(a, 25)
        nested = []
        for _ in range(1050):
            nested = [nested]
        try:
            db.settle(a, {**reply, field: nested})
        except (ValueError, RecursionError):
            pass
        assert db.audit()["states"] == {"UNKNOWN": 1}
        assert db.audit()["balances"] == [100, 0, 50]
        with pytest.raises(ValueError):
            db.claim(1)
        db.queue_late(a, reply)
        db.reconcile(a, reply, signer.sign(a, reply))
        assert db.audit()["balances"] == [100, 25, 0]


@pytest.mark.parametrize("remote", [False, True])
def test_flush_expiry_persists(remote):
    with TemporaryDirectory() as d:
        root = Path(d)
        with l.Ledger(root, clock=lambda: 100) as db:
            db.freeze()
            a = db.claim(0, action="inference" if remote else "tool")
            if remote:
                db.reserve(a, 50)
                db.send(a, 50)
            record = db.response(a, 25) if remote else {"op": "tool"}
            fn = db.settle if remote else db.commit_local
            db.clock = iter([101, a.expires_ms]).__next__
            with pytest.raises(ValueError):
                fn(a, record)
            db.clock = lambda: 102
            with pytest.raises(ValueError):
                fn(a, record)
            state = "UNKNOWN" if remote else "UNSENT"
            assert db.audit()["states"] == {state: 1}
        with l.Ledger(root, clock=lambda: a.expires_ms + 1) as db:
            db.freeze()
            assert db.audit()["states"] == {state: 1}
            assert db.audit()["balances"] == [100, 0, 50 if remote else 0]


def test_clock_hold_survives_recovery():
    signer = l.FixtureSigner(b"c" * 32)
    with TemporaryDirectory() as d:
        root = Path(d)
        with l.Ledger(root, clock=lambda: 100, adjudicator=signer.verify) as db:
            db.freeze()
            a = db.claim(0)
            db.reserve(a, 50)
            db.clock = lambda: 50
            with pytest.raises(ValueError):
                db.send(a, 50)
            db.clock = lambda: 101
            with pytest.raises(ValueError):
                db.send(a, 50)
            assert db.audit()["sends"] == 0
        with l.Ledger(root, clock=lambda: 103, adjudicator=signer.verify) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(1)
            incident = db.clock_hold()
            proof = signer.sign(db.study, incident)
            with pytest.raises(ValueError):
                db.restore_clock("0" * 64)
            db.restore_clock(proof)
            b = db.claim(1)
            db.reserve(b, 10)
            db.clock = lambda: 102
            with pytest.raises(ValueError):
                db.send(b, 10)
            db.clock = lambda: 104
            with pytest.raises(ValueError):
                db.restore_clock(proof)
            with pytest.raises(ValueError):
                db.send(b, 10)
            assert db.audit()["sends"] == 0


def test_cold_clock_and_unconfirmed_window():
    signer = l.FixtureSigner(b"x" * 32)
    with TemporaryDirectory() as d:
        root = Path(d)
        cfg = l.Config(rpm=1, tpm=50)
        with l.Ledger(root, clock=lambda: 100, adjudicator=signer.verify) as db:
            db.freeze(cfg)
            a = db.claim(0)
            db.reserve(a, 50)
        with l.Ledger(root, clock=lambda: 99, adjudicator=signer.verify) as db:
            with pytest.raises(ValueError):
                db.freeze(cfg)
        with l.Ledger(root, clock=lambda: 101, adjudicator=signer.verify) as db:
            db.freeze(cfg)
            with pytest.raises(ValueError):
                db.claim(1)
            db.restore_clock(signer.sign(db.study, db.clock_hold()))
            a = db.claim(1)
            db.reserve(a, 50)
            db.clock = iter([101, 45000]).__next__
            with pytest.raises(ValueError):
                db.send(a, 50)
        with l.Ledger(root, clock=lambda: 60200, adjudicator=signer.verify) as db:
            db.freeze(cfg)
            db.reconcile(a, None, signer.sign(a, None))
            b = db.claim(2)
            with pytest.raises(ValueError):
                db.reserve(b, 50)
            assert db.audit()["balances"] == [100, 50, 0]


@pytest.mark.parametrize("action", ["tool", "control", "grade", "replay"])
def test_no_claim_during_clock_hold(action):
    signer = l.FixtureSigner(b"z" * 32)
    with TemporaryDirectory() as folder:
        with l.Ledger(Path(folder), clock=lambda: 100, adjudicator=signer.verify) as db:
            db.freeze()
            old = db.claim(0, action=action)
            db.clock = lambda: 99
            with pytest.raises(ValueError):
                db.commit_local(old, {"pass": True})
            db.clock = lambda: 101
            with pytest.raises(ValueError):
                db.claim(0, action=action)
        with l.Ledger(Path(folder), clock=lambda: 102, adjudicator=signer.verify) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(0, action=action)
            db.restore_clock(signer.sign(db.study, db.clock_hold()))
            fresh = db.claim(0, action=action)
            assert fresh.fence == 2
            db.commit_local(fresh, {"ok": True})
            assert db.audit()["states"] == {"UNSENT": 1, "LOCAL": 1}


@pytest.mark.parametrize("case", ["audit", "missing", "store", "sync", "parent"])
def test_durable_integrity_stop(monkeypatch, case):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with l.Ledger(root, clock=lambda: 100) as db:
            db.freeze()
            record = {"body": 1}
            author = db.claim(1, action="tool")
            signed = db.commit_local(author, record)
            obj = root / "objects" / signed.artifacts[0].sha
            original = obj.read_bytes()
            sent = db.claim(0)
            db.reserve(sent, 50)
            db.send(sent, 50)
            if case == "sync":

                def fail(*_args):
                    raise OSError("simulated sync loss")

                with monkeypatch.context() as patch:
                    patch.setattr(l.os, "fsync", fail)
                    with pytest.raises(OSError):
                        db.settle(sent, db.response(sent, 40))
            else:
                if case == "missing":
                    obj.unlink()
                else:
                    obj.write_bytes(b"{}")
                with pytest.raises((OSError, ValueError)):
                    if case == "parent":
                        db.commit_local(db.claim(2, action="grade"), {}, (signed.id,))
                    elif case == "store":
                        db.commit_local(author, record)
                    else:
                        db.audit()
                obj.write_bytes(original)
            with pytest.raises(ValueError):
                db.claim(3)
            with pytest.raises(ValueError):
                db.claim(3, action="tool")
            assert db.audit()["states"].get("UNKNOWN") == 1
            assert db.audit()["balances"] == [100, 0, 50]
        with l.Ledger(root, clock=lambda: 101) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(4)
            assert db.audit()["sends"] == 1


@pytest.mark.parametrize("mode", ["response", "flush", "tool", "boot", "local_flush"])
def test_operation_deadlines(mode):
    now = [100]
    with TemporaryDirectory() as d, l.Ledger(Path(d), clock=lambda: now[0]) as db:
        db.freeze()
        remote = mode in ("response", "flush")
        action = "inference" if remote else "control" if mode == "boot" else "tool"
        a = db.claim(1, action=action)
        if remote:
            db.reserve(a, 50)
            db.send(a, 50)
        budget = {
            "response": 180000,
            "tool": 60000,
            "boot": 30000,
            "flush": 30000,
            "local_flush": 30000,
        }[mode]
        if mode.endswith("flush"):
            db.clock = iter([100, 100 + budget]).__next__
        else:
            for dt in range(10000, budget, 10000):
                now[0] = 100 + dt
                a = db.heartbeat(a)
            now[0] = 100 + budget
        payload = db.response(a, 20) if remote else {"v": 1}
        with pytest.raises(ValueError):
            (db.settle if remote else db.commit_local)(a, payload)
        assert db.audit()["states"] == {"UNKNOWN" if remote else "UNSENT": 1}
        assert db.audit()["balances"] == [100, 0, 50 if remote else 0]


def test_cold_integrity_stop_survives_byte_restoration():
    with TemporaryDirectory() as d:
        root = Path(d)
        with l.Ledger(root, clock=lambda: 100) as db:
            db.freeze()
            receipt = db.commit_local(db.claim(0, action="tool"), {"x": 1})
        with l.Ledger(root, clock=lambda: 101) as db:
            with pytest.raises(ValueError):
                db.freeze(l.Config(cap=99))
        with l.Ledger(root, clock=lambda: 102) as db:
            db.freeze()
            db.commit_local(db.claim(1, action="tool"), {"x": 2})
        path = root / "objects" / receipt.artifacts[0].sha
        expected = path.read_bytes()
        path.write_bytes(b"{}")
        with l.Ledger(root, clock=lambda: 103) as db:
            with pytest.raises(ValueError):
                db.freeze()
        path.write_bytes(expected)
        with l.Ledger(root, clock=lambda: 104) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(2)
            assert db.audit()["sends"] == 0


@pytest.mark.parametrize("remote", [False, True])
def test_quarantine_disputed_receipts(remote):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with l.Ledger(root, clock=lambda: 100) as db:
            db.freeze()
            job = db.claim(0, action="inference" if remote else "grade")
            if remote:
                db.reserve(job, 50)
                db.send(job, 50)
                first = db.response(job, 20)
                second = db.response(job, 35)
                submit = db.settle
            else:
                first, second = {"v": 1}, {"v": 0}
                submit = db.commit_local
            receipt = submit(job, first)
            assert submit(job, first) == receipt
            child = db.claim(1, action="grade")
            downstream = db.commit_local(child, {"verified": True}, (receipt.id,))
            with pytest.raises(ValueError):
                submit(job, second)
            with pytest.raises(ValueError):
                submit(job, first)
            with pytest.raises(ValueError):
                db.commit_local(child, {"verified": True}, (receipt.id,))
        with l.Ledger(root, clock=lambda: 101) as db:
            db.freeze()
            for p in [receipt.id, downstream.id]:
                with pytest.raises(ValueError):
                    db.commit_local(db.claim(2, action="grade"), {}, (p,))
            with pytest.raises(ValueError):
                db.claim(3)
            stats = db.audit()
            assert stats["states"] == {"QUARANTINE": 2}
            assert stats["balances"] == [100, 0, 50 if remote else 0]
            assert stats["objects"] == 3
            assert stats["sends"] == int(remote)


def test_conflicting_late_receipt():
    signer = l.FixtureSigner(b"f" * 32)
    with TemporaryDirectory() as d:
        root = Path(d)
        with l.Ledger(root, clock=lambda: 100, adjudicator=signer.verify) as db:
            db.freeze()
            job = db.claim(4)
            db.reserve(job, 50)
            db.send(job, 50)
            first = db.response(job, 20)
            second = db.response(job, 35)
        with l.Ledger(root, clock=lambda: 101, adjudicator=signer.verify) as db:
            db.freeze()
            db.queue_late(job, first)
            initial = db.reconcile(job, first, signer.sign(job, first))
            with pytest.raises(ValueError):
                db.reconcile(job, second, "invalid")
            assert initial == db.reconcile(job, first, signer.sign(job, first))
            with pytest.raises(ValueError):
                db.reconcile(job, second, signer.sign(job, second))
            assert db.audit()["balances"] == [100, 0, 50]
        with l.Ledger(root, clock=lambda: 102, adjudicator=signer.verify) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(5)
            assert db.audit()["states"] == {"QUARANTINE": 1}


def test_clock_starts_at_first_observation():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with l.Ledger(root, clock=lambda: 0) as db:
            db.freeze()
            boot = db.claim(1, action="control")
            db.clock = lambda: 29000
            db.commit_local(boot, {"observation": "ready"})
        with l.Ledger(root, clock=lambda: 600000) as db:
            db.freeze()
            action = db.claim(1, action="tool")
            assert action.until_ms == 629000
            db.commit_local(action, {"r": 1})
            db.clock = lambda: 628999
            assert db.claim(1, turn=1, action="tool").until_ms == 629000
            db.clock = lambda: 629000
            with pytest.raises(ValueError):
                db.claim(1, turn=2, action="tool")
            assert db.claim(1, action="grade").until_ms == 809000


def test_accounting_rejects_mixed_authority():
    with TemporaryDirectory() as folder, l.Ledger(Path(folder), clock=lambda: 100) as db:
        db.freeze()
        job = db.claim(0, action="grade")
        for foreign in [
            {"scope": "live", "role": "sealed", "terminal": 1},
            {"role": "test"},
            {"scope": "production"},
            {"terminal": 1},
            {"workspace": 0},
            {"details": [{"scope": "live"}]},
            {"details": {"role": "train"}},
        ]:
            with pytest.raises(ValueError):
                db.commit_local(job, foreign)
        assert db.audit()["objects"] == 0
        value = {"scope": "fixture", "role": "fixture", "cost": 1}
        receipt = db.commit_local(job, value)
        assert receipt.scope == "fixture" and receipt.state == "ACCEPT"
        assert db.audit()["states"] == {"LOCAL": 1}


@pytest.mark.parametrize("effect", ["deposit", "loss", "settlement"])
@pytest.mark.parametrize("elapsed", [-1, 29999, 30000, 31000])
def test_late_flush_watchdog(effect, elapsed, monkeypatch):
    signer = l.FixtureSigner(b"t" * 32)
    now = [100]
    with TemporaryDirectory() as folder:
        with l.Ledger(Path(folder), clock=lambda: now[0], adjudicator=signer.verify) as db:
            db.freeze()
            job = db.claim(0)
            db.reserve(job, 50)
            db.send(job, 50)
            now[0] = job.expires_ms
            late = db.response(job, 20)
            if effect == "settlement":
                db.queue_late(job, late)
            original = db._store

            def delayed(value):
                stored = original(value)
                now[0] += elapsed
                return stored

            with monkeypatch.context() as m:
                m.setattr(db, "_store", delayed)

                def act():
                    if effect == "deposit":
                        return db.queue_late(job, late)
                    value = late if effect == "settlement" else None
                    return db.reconcile(job, value, signer.sign(job, value))

                if elapsed == 29999:
                    act()
                    assert l.trace(db)["events"][-1][1] == job.expires_ms + elapsed
                else:
                    with pytest.raises(ValueError):
                        act()
        now[0] = job.expires_ms + 70000
        with l.Ledger(Path(folder), clock=lambda: now[0], adjudicator=signer.verify) as db:
            db.freeze()
            if elapsed == 29999 and effect != "deposit":
                assert db.audit()["balances"] == [100, 20 if effect == "settlement" else 50, 0]
            else:
                assert db.audit()["states"] == {"UNKNOWN": 1}
                assert db.audit()["balances"] == [100, 0, 50]
                with pytest.raises(ValueError):
                    db.claim(1)
                assert bool(db.clock_hold()) == (elapsed < 0)
                if db.clock_hold():
                    db.restore_clock(signer.sign(db.study, db.clock_hold()))
                if effect != "loss":
                    db.queue_late(job, late)
                record = None if effect == "loss" else late
                db.reconcile(job, record, signer.sign(job, record))
                assert db.audit()["balances"] == [100, 50 if effect == "loss" else 20, 0]


def test_dispatch_requires_canonical_ticket():
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    with TemporaryDirectory() as tmp, l.Ledger(Path(tmp), clock=lambda: 0) as db:
        study = db.freeze(p._config(ep, l.IDLE))
        job = db.claim(0, action="control", task=ep["task"])
        valid = p.operations.Job(job.physical, "boot", episode_until=job.until_ms)
        before = db.audit()
        for change in [
            {"study": "foreign-study"},
            {"repo": "other-family"},
            {"study": "foreign-study", "repo": "other-family"},
            {"workflow": "another-job"},
            {"tool_until": 1},
            {"episode_until": 500},
            {"id": "other-job"},
            {"operation": "link"},
        ]:
            with pytest.raises(ValueError, match="dispatch binding"):
                db.dispatch_local(job, 0, queue, replace(valid, **change), sample)
            assert queue.states() == {} and not queue.occupied
            assert db.audit() == before
        handle = db.dispatch_local(job, 0, queue, valid, sample)
        assert queue.complete(handle, 0)
        data = p.sessions.project_episode(ep, p.public_execution(study, job.boot, job.physical))
        assert db.commit_local(job, data["baseline"]).state == "ACCEPT"
        assert db.audit()["states"] == {"LOCAL": 1}


@pytest.mark.parametrize("bad", ["stale", "wrong-clock", "expired", "changed"])
def test_stale_job_cannot_install_supervisor(bad):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, l.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    now = [0]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with l.Ledger(root, clock=lambda: now[0]) as db:
            db.freeze(cfg)
            old = db.claim(0, action="control", task=ep["task"])
        now[0] = 1
        with l.Ledger(root, clock=lambda: now[0]) as db:
            study = db.freeze(cfg)
            job = db.claim(0, action="control", task=ep["task"])
            wrong = (
                old if bad == "stale" else replace(job, worker="wrong") if bad == "changed" else job
            )
            if bad == "expired":
                now[0] = job.expires_ms
            outsider = p.operations.Scheduler(host, quota)
            with pytest.raises(ValueError):
                p.schedule_job(
                    outsider, sample, wrong, "boot", now[0] + int(bad == "wrong-clock"), db=db
                )
            outsider.host_lost(now[0] + 1)
            assert not db._host_hold() and db._scheduler is None
            if bad == "expired":
                job = db.claim(1, action="control", task=ep["task"])
            queue = p.operations.Scheduler(host, quota)
            ticket = p.schedule_job(queue, sample, job, "boot", now[0], db=db)
            assert queue.complete(ticket, now[0])
            baseline = p.sessions.project_episode(
                ep, p.public_execution(study, job.boot, job.physical)
            )["baseline"]
            assert db.commit_local(job, baseline).state == "ACCEPT"
        with l.Ledger(root, clock=lambda: now[0] + 2) as db:
            db.freeze(cfg)
            assert db.claim(2, action="control", task=ep["task"])
            assert db.audit()["states"]["LOCAL"] == 1


@pytest.mark.parametrize("outcome", ["first", "second", "loss", "sole-loss"])
def test_signed_late_conflict_resolution(outcome):
    signer = l.FixtureSigner(b"r" * 32)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with l.Ledger(root, clock=lambda: 100, adjudicator=signer.verify) as db:
            db.freeze()
            job = db.claim(4)
            db.reserve(job, 50)
            db.send(job, 50)
            first = db.response(job, 10)
            second = db.response(job, 20)
        with l.Ledger(root, clock=lambda: 101, adjudicator=signer.verify) as db:
            db.freeze()
            a = db.queue_late(job, first)
            assert callable(getattr(db, "disposition", None)), (
                "must support an explicit bound disposition"
            )
            previous = signer.sign(job, db.disposition(job, None))
            hashes = [a]
            if outcome != "sole-loss":
                hashes.append(db.queue_late(job, second))
                assert db.queue_late(job, second) == hashes[-1]
                with pytest.raises(ValueError):
                    db.reconcile(job, None, previous)
            assert db.queue_late(job, first) == a
            winner = {"first": first, "second": second}.get(outcome)
            with pytest.raises(ValueError):
                db.reconcile(job, winner, signer.sign(job, winner))
            assert db.audit()["balances"] == [100, 0, 50]
            assert [e[4] for e in l.trace(db)["events"] if e[3] == "LATE"] == hashes
            with pytest.raises(ValueError):
                db.claim(5)
            proof = signer.sign(job, db.disposition(job, winner))
        with l.Ledger(root, clock=lambda: 102, adjudicator=signer.verify) as db:
            db.freeze()
            receipt = db.reconcile(job, winner, proof)
            assert db.reconcile(job, winner, proof) == receipt
            assert receipt.state == ("REJECT" if winner is None else "ACCEPT")
        with l.Ledger(root, clock=lambda: 103, adjudicator=signer.verify) as db:
            db.freeze()
            assert db.reconcile(job, winner, proof) == receipt
            assert db.audit()["balances"] == [100, winner["used"] if winner else 50, 0]
            assert db.audit()["sends"] == 1
            assert [e[4] for e in l.trace(db)["events"] if e[3] == "LATE"] == hashes
            assert db.claim(5)


@pytest.mark.parametrize("lag", [1, 17, 44999])
def test_advancing_broker_time(lag):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, l.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    tick = [100]

    def clock():
        tick[0] += 1
        return tick[0]

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with l.Ledger(root, clock=clock) as db:
            study = db.freeze(cfg)
            queue = p.operations.Scheduler(host, quota)
            boot = db.claim(0, action="control", task=ep["task"])
            issued = tick[0]
            tick[0] += lag - 1
            ticket = p.schedule_job(queue, sample, boot, "boot", issued, db=db)
            assert db._admitted_at(boot) == issued + lag
            assert ticket.deadline == issued + lag + 30000
            assert queue.complete(ticket, tick[0])
            if lag == 44999:
                with pytest.raises(ValueError):
                    db.commit_local(boot, {})
                assert db.audit()["states"] == {"RECLAIM_PENDING": 1}
                return
            public = p.sessions.project_episode(
                ep, p.public_execution(study, boot.boot, boot.physical)
            )
            parent = db.commit_local(boot, public["baseline"])
            tool = db.claim(0, action="tool", task=ep["task"])
            issued = db.clock()
            slot = p.schedule_job(queue, sample, tool, "tool", issued, db=db)
            assert db._admitted_at(tool) == issued + 1
            assert slot.deadline == issued + 1 + 60000
            assert queue.complete(slot, db.clock())
            db.commit_local(tool, public["events"][0], (parent.id,))
        with l.Ledger(root, clock=clock) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == {"LOCAL": 2}


@pytest.mark.parametrize(
    "bad", ["changed", "expired", "replayed", "active", "future", "past", "no-parent"]
)
def test_bound_scheduler_rejects_untrusted_signal(bad):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, l.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    host = p.operations.Host(8, 16384, 51200, 2)
    clean = p.operations.Sample(quota, 51200, 0, 0, 0)
    fault = replace(clean, incident="stale_backup")
    now = [100]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with l.Ledger(root, clock=lambda: now[0]) as db:
            study = db.freeze(cfg)
            q = p.operations.Scheduler(host, quota)
            boot = db.claim(0, action="control", task=ep["task"])
            ticket = p.schedule_job(q, clean, boot, "boot", now[0], db=db)
            if bad == "active":
                with pytest.raises(ValueError):
                    p.schedule_job(q, fault, boot, "boot", now[0], db=db)
                assert not db._host_hold()
            assert q.complete(ticket, now[0])
            public = p.sessions.project_episode(
                ep, p.public_execution(study, boot.boot, boot.physical)
            )
            parent = db.commit_local(boot, public["baseline"])
            now[0] += 5
            if bad == "no-parent":
                early = db.claim(1, action="grade", task=ep["task"])
                with pytest.raises(ValueError):
                    p.schedule_job(q, fault, early, "grade", now[0], db=db)
                assert not db._host_hold()
            tool = db.claim(0, action="tool", task=ep["task"])
            if bad not in ("active", "no-parent"):
                if bad == "expired":
                    now[0] = tool.expires_ms
                current = boot if bad == "replayed" else tool
                if bad == "changed":
                    current = replace(tool, worker="other")
                requested = now[0] + {"past": -1, "future": 1}.get(bad, 0)
                with pytest.raises(ValueError):
                    p.schedule_job(
                        q, fault, current, "boot" if current is boot else "tool", requested, db=db
                    )
                assert not db._host_hold()
                if bad == "expired":
                    tool = db.claim(0, action="tool", task=ep["task"])
            handle = p.schedule_job(q, clean, tool, "tool", now[0], db=db)
            assert q.complete(handle, now[0])
            db.commit_local(tool, public["events"][0], (parent.id,))
            assert not any(e[3] == "HOST_HOLD" for e in l.trace(db)["events"])
        with l.Ledger(root, clock=lambda: now[0]) as db:
            db.freeze(cfg)
            assert db.claim(2, action="control", task=ep["task"])
            assert db.audit()["states"]["LOCAL"] == 2


def test_fixture_accounting_producer_matches_runtime(monkeypatch):
    from experiments.full_application_rl.v13 import pipeline as p

    data = l.fixture_check()
    expected = p.content_id("producer", p._inputs())
    runs = [data["snapshots"][-1], *data["crash_cuts"]["settle"]]
    receipts = [e[4] for run in runs for e in run["events"] if e[3] in ("SETTLED", "RECONCILED")]
    assert len(receipts) == 12
    assert {receipt["producer"] for receipt in receipts} == {expected}
    with monkeypatch.context() as m:
        m.setattr(p.sqlite3, "sqlite_version", "different")
        with pytest.raises(ValueError):
            l.validate_fixture(data)
    l.validate_fixture(data)


@pytest.mark.parametrize("descendant", [False, True])
def test_disputed_tool_replay_is_auditable(descendant):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.content_id("producer", p._inputs()))
    quota = p.operations.Quota(0, 0, 1)
    clean = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with l.Ledger(root, clock=lambda: 100) as db:
            study = db.freeze(cfg)

            def start(action, draw=0, turn=0):
                lease = db.claim(draw, action=action, turn=turn, task=ep["task"])
                op = "boot" if action == "control" else action
                slot = p.schedule_job(queue, clean, lease, op, 100, db=db)
                assert queue.complete(slot, 100)
                return lease

            def boot(draw):
                claim = start("control", draw)
                physical = p.public_execution(study, db.boot, claim.physical)
                data = p.sessions.project_episode(ep, physical)
                return physical, data, db.commit_local(claim, data["baseline"])

            _, _, unrelated = boot(1)
            physical, public, baseline = boot(0)
            original = public["events"][0]
            job = start("tool")
            first = db.commit_local(job, original, (baseline.id,))
            affected = [first.id]
            if descendant:
                child = start("tool", turn=1)
                affected.append(db.commit_local(child, public["events"][1], (first.id,)).id)
            probe = p.sessions.Probe("p0", "-2.345", -235, p.sessions._billing_actual)
            other = p.sessions.Controller(
                ep["initial"], name="billing", physical=physical, probe=probe
            )
            other.reset("fixture-policy")
            alternate = other.act("fixture-policy", "list", path=".")
            assert original["request_id"] == alternate["request_id"]
            assert original["tool"] != alternate["tool"]
            with pytest.raises(ValueError):
                db.commit_local(job, dict(alternate, tree="0" * 64), (baseline.id,))
            assert db.commit_local(job, original, (baseline.id,)) == first
            with pytest.raises(ValueError, match="quarantined conflicting receipts"):
                db.commit_local(job, alternate, (baseline.id,))
            expected = {"LOCAL": 2, "QUARANTINE": len(affected)}
            assert db.audit()["states"] == expected
            (conflict,) = [e[4] for e in l.trace(db)["events"] if e[3] == "CONFLICT"]
            assert conflict[1] == sorted(affected)
            assert r.Receipt.read(conflict[0]).id != first.id
        with l.Ledger(root, clock=lambda: 101) as db:
            assert db.freeze(cfg) == study
            assert db.audit()["states"] == expected
            assert unrelated.id in db._parents((unrelated.id,))
            with pytest.raises(ValueError):
                db._parents((first.id,))
            with pytest.raises(ValueError):
                db.commit_local(job, original, (baseline.id,))
            with pytest.raises(ValueError):
                db.claim(2, action="control", task=ep["task"])
            assert db.audit()["states"] == expected
