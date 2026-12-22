"""ADR-026 offline only. Both databases and all response files are disposable."""

import asyncio
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from capability_bench.evaluation import campaign, scheduler, transport
from capability_bench.evaluation.rate_limiter import Window
from discovery_d5 import cli
from discovery_d5 import continuation as ct
from discovery_d5 import policy as p


@pytest.fixture
def rig(tmp_path, monkeypatch):
    source = p.LAB.parent / "m7d5-recovery-v1/incident"
    for name in ["campaign.sqlite3", "live.sqlite3"]:
        assert (source / name).is_file()
    shutil.copyfile(p.r.HOME / "pricing-b2.json", tmp_path / "pricing-b2.json")
    monkeypatch.setattr(p.r, "HOME", tmp_path)
    c, e, t = ct.paths()
    assert c.is_relative_to(tmp_path) and e.is_relative_to(tmp_path)
    e.parent.mkdir()
    for f in [c, e]:
        shutil.copyfile(source / f.name, f)
        Path(str(f) + ".lease").touch()
    shutil.copytree(source / "live.sqlite3.artifacts", Path(str(e) + ".artifacts"))
    (tmp_path / "access.json").write_text(json.dumps(dict(models=p.r.IDS, binding=p.POLICY)))
    monkeypatch.setattr(
        transport.http.client, "HTTPSConnection", lambda *a, **kw: pytest.fail("network")
    )
    monkeypatch.setattr(cli, "authorization", p.authorization_v2)
    monkeypatch.setattr(campaign, "authorization", p.authorization_v2)
    plan = ct.prepare()
    gate, paid = ct.approvals(plan[-1])
    cert = json.loads((p.LAB / "inventory/certificates.json").read_bytes())
    ordered = json.loads((p.LAB / "jobs.json").read_bytes())["jobs"][4:]
    clock = [0.0]

    async def advance(n):
        clock[0] += n

    monkeypatch.setattr(
        scheduler, "Window", lambda a, b: Window(a, b, clock=lambda: clock[0], sleep=advance)
    )
    m = SimpleNamespace(
        c=c,
        e=e,
        t=t,
        seen=[],
        get=[],
        faults={},
        maximum=False,
        gate=gate,
        paid=paid,
        plan=plan,
        limit=None,
    )

    def exchange(method, route, body=None, *, extended=False):
        if method == "GET":
            assert not extended
            m.get.append(route)
            return 200, dict(id=route.split("/")[-1])
        assert method == "POST" and extended
        position = len(m.seen)
        sha = hashlib.sha256(body).hexdigest()
        assert sha == ordered[position]["body_sha256"] and sha not in m.seen
        m.seen.append(sha)
        action = m.faults.get(position)
        if action == "timeout":
            raise ct.WorkerDeadline("headers")
        if action == "outer":
            raise TimeoutError
        if action == "auth":
            return 401, {}
        if action == "rate":
            return 429, {}
        req = json.loads(body)
        answer = cert[ordered[position]["cell"]]["answer"]
        return 200, dict(
            id="mock",
            model="wrong" if action == "identity" else req["model"],
            status="completed",
            usage=dict(
                input_tokens=len(req["input"].encode()) + 1024 if m.maximum else 100,
                output_tokens=4097 if action == "overrun" else 4096 if m.maximum else 50,
            ),
            output=[
                dict(
                    type="message",
                    role="assistant",
                    content=[dict(type="output_text", text=json.dumps(answer))],
                )
            ],
        )

    monkeypatch.setattr(transport, "exchange", exchange)
    monkeypatch.setattr(
        ct, "post_bytes", lambda body: exchange("POST", "/v1/responses", body, extended=True)
    )
    real = ct.TailCampaign.can_schedule

    def controlled(self, index):
        return (m.limit is None or index < m.limit) and real(self, index)

    monkeypatch.setattr(ct.TailCampaign, "can_schedule", controlled)

    def run(resume=False):
        return asyncio.run(cli.launch_tail(plan, paid, resume))

    m.run = run
    return m


def register(m):
    before = ct.review()
    assert (
        before["attempts"] == 97
        and before["exposure"] == 744630000
        and before["halt"] == "uncertain"
    )
    assert not before["registered"]
    result = ct.register(m.gate)
    assert result["registered"] and result["remaining"] == 1258 and result["halt"] is None
    assert result["exposure"] == 744630000 and result["attempts"] == 97
    with p.r._snapshot(m.c) as db:
        ct.historical(db, True)
        assert len(ct.resolution_rows(db, p.STAGE)) == 1
    assert (m.c.parent / "adr026-backup/campaign.sqlite3").exists()
    assert not m.seen and not m.get
    return result


def stop(m, resume=False):
    with pytest.raises(SystemExit) as exc:
        m.run(resume)
    assert exc.value.code == 2


def test_isolated(rig):
    m = rig
    register(m)
    m.faults = {0: "timeout"}
    m.limit = 3
    stop(m)
    assert len(m.seen) == 3
    assert ct.review()["exposure"] == 744630000 + 53762500 + 1500000
    out = cli.successor(SimpleNamespace(op="progress-v2", watch=False))
    assert out["acknowledged"] == 1 and out["completed"] == 3 and out["halt"] is None
    m.limit = 6
    stop(m, True)
    assert len(m.seen) == 6 and len(m.get) == 4
    report = cli.successor(SimpleNamespace(op="analyze-v2"))
    assert (
        report["combined_descriptive"]["excluded"] == 2
        and report["combined_descriptive"]["scored"] == 8
    )
    assert report["v2"]["totals"]["categories"]["transport_request_timeout"] == 1
    assert report["v1"]["protocol"] != report["v2"]["protocol"]
    assert len(set(m.seen)) == 6


@pytest.mark.parametrize("scenario", ["clean", "maximum", "isolated"])
def test_entire(rig, scenario):
    m = rig
    register(m)
    m.maximum = scenario == "maximum"
    isolated = scenario == "isolated"
    if isolated:
        m.faults = {2: "timeout"}
    if m.maximum:
        stop(m)
        assert len(m.seen) == 978
        assert ct.review()["exposure"] == 48551775000
        assert (
            cli.successor(SimpleNamespace(op="progress-v2", watch=False))["halt"] == "paired_budget"
        )
    else:
        outcome = m.run()
        print("full", outcome)
        assert len(m.seen) == 1258 and outcome["stats"]["finalized"] == 1258
        assert ct.review()["completed"] == 1 + isolated
        with pytest.raises(ValueError):
            m.run(True)
    assert len(m.get) == 2
    report = cli.successor(SimpleNamespace(op="analyze-v2"))
    print("combined", report["combined_descriptive"])
    assert report["combined_descriptive"]["scored"] == len(m.seen) + 3 - isolated
    assert report["combined_descriptive"]["excluded"] == 1 + isolated
    with p.r._snapshot(m.c) as db:
        ct.historical(db, True)
        assert len(ct.calls(db)) == len(m.seen)
        assert (
            db.execute("select sum(accounted) from calls").fetchone()[0]
            <= p.BUDGET - p.CONFIRM * p.MAX_UNIT
        )


@pytest.mark.parametrize("faults,stop_at", [([0, 1], 2), ([1, 5, 10, 15], 16)])
def test_breaker(rig, faults, stop_at):
    m = rig
    register(m)
    m.faults = {i: "timeout" for i in faults}
    m.limit = 1 if stop_at == 2 else 12
    stop(m)
    assert ct.review()["halt"] is None
    m.limit = 25
    stop(m, True)
    assert len(m.seen) == stop_at and ct.review()["halt"] == "breaker"
    with pytest.raises(ValueError):
        m.run(True)
    assert len(m.get) == 4
    with p.r._snapshot(m.c) as db:
        assert len(ct.resolution_rows(db, ct.STAGE)) == len(faults)
        assert all(x[3] == x[4] and x[8] is None for x in ct.calls(db) if x[2] == "uncertain")


@pytest.mark.parametrize("action", ["auth", "outer", "identity", "overrun", "rate"])
def test_hard(rig, action):
    m = rig
    register(m)
    m.faults = {0: action}
    m.limit = 3
    stop(m)
    assert len(m.seen) == 1
    with p.r._snapshot(m.c) as db:
        assert db.execute("select halt from policy").fetchone()[0]
        assert not ct.resolution_rows(db, ct.STAGE)
    with pytest.raises(ValueError):
        m.run(True)
    assert len(m.get) == 2


def test_owner_guards(rig, monkeypatch):
    from dataclasses import replace

    m = rig
    with pytest.raises(ValueError):
        ct.register("wrong")
    for path in (m.c, m.e):
        with closing(sqlite3.connect(str(path) + ".lease")) as lock:
            lock.execute("begin exclusive")
            with pytest.raises(sqlite3.OperationalError):
                ct.register(m.gate)
    register(m)
    with pytest.raises(ValueError):
        ct.register(m.gate)
    with pytest.raises(ValueError):
        asyncio.run(cli.launch_tail(m.plan, "wrong"))
    with pytest.raises(ValueError):
        forged = (*m.plan[:3], replace(m.plan[-1], source="wrong"))
        asyncio.run(cli.launch_tail(forged, ct.approvals(forged[-1])[1]))
    with monkeypatch.context() as local:
        local.setattr(p, "source", lambda *args: "changed")
        with pytest.raises(ValueError):
            ct.prepare()
    assert not m.seen and not m.get
    with closing(sqlite3.connect(m.c)) as db, db:
        db.execute("UPDATE calls SET accounted=accounted+1 WHERE rowid=1")
    with pytest.raises(ValueError):
        m.run()
    assert not m.get


def test_rollback(rig, monkeypatch):
    m = rig
    real = ct.release

    def failure(db):
        real(db)
        raise OSError("simulate power loss before commit")

    monkeypatch.setattr(ct, "release", failure)
    with pytest.raises(OSError):
        ct.register(m.gate)
    assert not ct.review()["registered"]
    with p.r._snapshot(m.c) as db:
        ct.historical(db)
    assert (m.c.parent / "adr026-backup/live.sqlite3").exists()
    with pytest.raises(ValueError):
        ct.register(m.gate)


def test_duplicate_and_pending(rig):
    m = rig
    register(m)
    with closing(ct.TailCampaign(p.authorization_v2(m.plan[1]), m.plan, m.paid)) as shared:
        shared.verify_start(False)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            ct.review()
        identity = next(iter(shared.allowed))
        args = shared.allowed[identity]
        with pytest.raises(ValueError):
            shared.reserve((ct.INCIDENT, 0, 0), *args)
        with pytest.raises(ValueError):
            shared.reserve(list(shared.allowed)[1], *args)
        assert shared.reserve(identity, *args)
        with pytest.raises(ValueError):
            shared.reserve(identity, *args)
        with pytest.raises(ValueError, match="Require quiescent evidence"):
            ct.review()
    # No local experiment attempt. The reservation cannot be silently retried.
    with pytest.raises(ValueError):
        m.run()
    with p.r._snapshot(m.c) as db:
        (row,) = ct.calls(db)
        assert row[2] == "pending" and row[3] == row[4]
    assert not m.get


def test_evidence_loss_and_stale_job(rig):
    m = rig
    register(m)
    m.limit = 2
    stop(m)
    file = next(Path(str(m.t) + ".artifacts").glob("*.json"))
    file.write_bytes(b"[]")
    with pytest.raises(ValueError):
        m.run(True)
    assert len(m.get) == 2 and len(m.seen) == 2


def test_exclusion_rollback(rig, monkeypatch):
    m = rig
    register(m)
    m.faults = {0: "timeout"}
    m.limit = 2
    real = ct.release

    def interrupt(db, halt):
        real(db, halt)
        raise OSError("interrupted policy transaction")

    monkeypatch.setattr(ct, "release", interrupt)
    with pytest.raises(ExceptionGroup):
        m.run()
    with p.r._snapshot(m.c) as db:
        assert not ct.resolution_rows(db, ct.STAGE)
        assert db.execute("select halt from policy").fetchone() == ("uncertain",)
    with pytest.raises(ValueError):
        m.run(True)
    assert len(m.seen) == 1


@pytest.mark.parametrize("layer", ["wrapper", "scheduler"])
def test_live_worker_blocks_continuation(rig, monkeypatch, layer):
    import threading

    m = rig
    register(m)
    entered = threading.Event()
    release = threading.Event()
    closed = threading.Event()

    def blocked(body):
        m.seen.append(body)
        entered.set()
        try:
            release.wait(5)
            raise ct.WorkerDeadline("headers")
        finally:
            closed.set()

    monkeypatch.setattr(ct, "post_bytes", blocked)
    real = asyncio.wait_for
    deadline = asyncio.timeout

    async def wait(work, seconds):
        if seconds != 120:
            assert seconds == 315
        return await real(work, 0.2 if seconds == 315 and layer == "wrapper" else seconds)

    monkeypatch.setattr(asyncio, "wait_for", wait)
    if layer == "scheduler":
        monkeypatch.setattr(
            asyncio, "timeout", lambda seconds: deadline(0.2 if seconds == 330 else seconds)
        )

    async def go():
        try:
            with pytest.raises(SystemExit):
                await cli.launch_tail(m.plan, m.paid)
            assert entered.is_set() and not closed.is_set()
            with pytest.raises(ValueError):
                await cli.launch_tail(m.plan, m.paid, True)
            assert len(m.seen) == 1 and len(m.get) == 2
        finally:
            release.set()

    asyncio.run(go())
    assert closed.is_set()
    event = json.loads(next(Path(str(m.t) + ".artifacts").glob("*.json")).read_bytes())[0]
    assert event["failure_code"] == (
        "scheduler_timeout" if layer == "scheduler" else "transport_wrapper_timeout"
    )
    with p.r._snapshot(m.c) as db:
        assert not ct.resolution_rows(db, ct.STAGE)


def test_funding_boundaries(rig):
    m = rig
    register(m)
    with closing(ct.TailCampaign(p.authorization_v2(m.plan[1]), m.plan, m.paid)) as shared:
        for i, j in [(0, 714), (714, 718), (1254, 1258)]:
            ceiling = p.BUDGET - p.MAX_UNIT * p.CONFIRM - sum(x[-1] for x in shared.jobs[i:j])
            assert shared._group_fits(i, ceiling)
            assert not shared._group_fits(i, ceiling + 1)
