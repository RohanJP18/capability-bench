"""P1 fixture admission. All times below are injected monotone milliseconds."""

from dataclasses import replace

import pytest

from experiments.full_application_rl.v13 import operations as op
from experiments.full_application_rl.v13.records import canonical


def _host():
    return op.Host(cpu=8, ram=16384, disk=51200, cap=8)


def _sample():
    return op.Sample(op.Quota(requests=2, tokens=100, concurrency=4), 51200, 0, 0, 0)


def test_resource_admission():
    host = _host()
    sample = _sample()
    limits = op.capacity(host, sample.quota, sample)
    assert limits.workers == 4
    assert limits.bytes == 40 * 1024**3
    for change in ({"cpu": 3}, {"ram": 9215}, {"disk": 12287}, {"cap": 1}):
        assert op.capacity(replace(host, **change), sample.quota, sample).workers == 0
    with pytest.raises(ValueError):
        op.capacity(replace(host, ram=True), sample.quota, sample)
    queue = op.Scheduler(host, sample.quota)
    for i in range(8):
        assert queue.prepare(op.Job(str(i), "response", tokens=100, episode_until=600000))
    assert not queue.prepare(op.Job("overflow"))
    for change in (
        {"writer_events": 100},
        {"writer_lag": 5001},
        {"heartbeat_age": 45000},
        {"disk": 10240},
        {"disk": 11263},
    ):
        assert queue.dispatch(0, replace(sample, **change)) is None
    lease = queue.dispatch(0, replace(sample, writer_lag=5000))
    assert lease.id == "0" and queue.complete(lease, 1000)
    assert queue.dispatch(59999, sample) is None  # one request left, no tokens
    assert queue.dispatch(60000, replace(sample, quota=op.Quota(2, 101, 4))) is None
    assert queue.dispatch(60000, sample) is None  # drift latches even after restoration
    queue.resume(60000, sample, {"quota"})
    active = queue.dispatch(60000, sample)
    assert active.id == "1"
    queue.host_lost(60001)
    assert not queue.complete(active, 60001)
    assert queue.dispatch(120000, sample) is None
    assert queue.cordoned and queue.occupied == 1
    assert queue.states() == {"0": "DONE", "1": "UNKNOWN", **dict.fromkeys("234567", "QUEUED")}

    rows = tuple(op.Result(str(i), "ACCEPT" if i < 50 else "REJECT", 10) for i in range(150))
    totals = op.reconcile(rows, tuple(str(i) for i in range(151)))
    assert totals["attempted"] == 150 and totals["admitted"] == 50
    assert totals["input"] == 151 and totals["missing"] == ["150"]
    assert totals["cost"] == 1500 and totals["per_admitted"] == "30"
    held = op.reconcile((op.Result("x", "UNKNOWN", 0, 11),), ("x",))
    assert held["upper"] == held["liability"] == 11
    assert held["per_admitted"] is None and held["unresolved"] == ["x"]
    with pytest.raises(ValueError):
        op.reconcile(rows + rows, tuple(str(i) for i in range(150)))


def test_watchdog_phases():
    sample = _sample()
    queue = op.Scheduler(_host(), sample.quota)
    assert queue.prepare(op.Job("stall"))
    lease = queue.dispatch(100, sample)
    assert lease.deadline == 30100
    for elapsed in (10000, 20000, 29999):
        assert queue.heartbeat(lease, 100 + elapsed)
    assert not queue.complete(lease, 30100)
    assert queue.states()["stall"] == "INFRA" and queue.occupied == 1
    assert not queue.heartbeat(lease, 30100)
    assert queue.reclaim(lease, 45099, verified=True)
    assert queue.occupied == 0 and queue.retry("stall")
    again = queue.dispatch(45100, sample)
    assert again.fence != lease.fence and not queue.complete(lease, 45101)
    queue.poll(75100)
    assert queue.reclaim(again, 75101, verified=True)
    assert not queue.retry("stall") and queue.states()["stall"] == "INFRA"

    # At two slots, a controller must never occupy one while waiting for the second.
    host = replace(_host(), cap=2)
    gang = op.Scheduler(host, sample.quota)
    assert gang.prepare(op.Job("agent", workflow="one"))
    agent = gang.dispatch(0, sample)
    assert gang.prepare(op.Job("proxy", "proxy", workflow="one"))
    assert gang.prepare(op.Job("grade", "grade", workflow="one"))
    assert gang.dispatch(1, sample) is None and gang.occupied == 1
    assert gang.complete(agent, 2)
    grade = gang.dispatch(3, sample)
    assert grade.id == "proxy" and grade.slots == gang.occupied == 2
    assert gang.dispatch(4, sample) is None
    gang.poll(45003)  # controller lost, before the native operation deadline
    assert gang.states()["proxy"] == "INFRA" and not gang.complete(grade, 45004)
    gang.poll(60003)
    assert gang.cordoned and gang.occupied == 2
    assert not gang.reclaim(grade, 60004, verified=True)
    assert gang.dispatch(60005, sample) is None

    # Reclamation runs from the original cutoff, even if the supervisor polls late.
    for kind in ("teardown", "link"):
        lost = op.Scheduler(host, sample.quota)
        assert lost.prepare(op.Job("a", kind)) and lost.prepare(op.Job("b"))
        first = lost.dispatch(0, sample)
        second = lost.dispatch(0, sample)
        lost.poll(15000 if kind == "teardown" else 25001)
        assert lost.cordoned and lost.occupied == 2
        assert not lost.complete(second, 25002)
        assert not lost.reclaim(first, 25002, verified=True)

    for kind, limit in (
        ("boot", 30000),
        ("link", 10000),
        ("connect", 10000),
        ("transfer", 30000),
        ("flush", 30000),
        ("teardown", 15000),
        ("writer", 5000),
        ("build", 900000),
        ("tool", 60000),
        ("probe", 60000),
        ("grade", 180000),
        ("native", 180000),
        ("proxy", 180000),
        ("response", 180000),
    ):
        job = op.Job("x", kind, episode_until=1000000, tokens=int(kind == "response"))
        assert op.deadline(job, 1) == limit + 1
    response = op.Job("llm", "response", tokens=1, episode_until=4010)
    assert queue.prepare(response)
    assert queue.dispatch(80000, sample) is None
    assert queue.states()["llm"] == "EXPIRED" and queue.occupied == 0
    assert queue.prepare(replace(response, id="llm2", episode_until=90000))
    send = queue.dispatch(80000, sample)
    assert send.deadline == 90000 and not queue.complete(send, 90000)
    assert queue.states()["llm2"] == "UNKNOWN"
    assert queue.reclaim(send, 90001, verified=True) and not queue.retry("llm2")
    assert op.deadline(op.Job("x", "transfer", tool_until=9, episode_until=100), 1) == 9
    assert op.deadline(op.Job("x", "probe", episode_until=8), 1) == 8


def test_fair_dispatch():
    sample = _sample()
    scheduler = op.Scheduler(_host(), sample.quota)
    # Keep a backlog on the first repository while other producers arrive.
    for key, study, repo, operation in (
        ("a1", "a", "1", "boot"),
        ("a2", "a", "1", "grade"),
        ("a3", "a", "1", "boot"),
        ("a4", "a", "2", "boot"),
        ("b1", "b", "1", "boot"),
        ("b2", "b", "1", "boot"),
        ("urgent", "a", "2", "teardown"),
    ):
        assert scheduler.prepare(op.Job(key, operation, study, repo))
    selected = []
    for _ in range(7):
        lease = scheduler.dispatch(0, sample)
        selected.append(lease.id)
        assert scheduler.complete(lease, 0)
    assert selected == ["urgent", "a2", "b1", "a4", "b2", "a1", "a3"]
    with pytest.raises(ValueError):
        scheduler.prepare(op.Job("a1"))

    # A blocked head must not starve eligible work from the same or another repo.
    sample = replace(sample, quota=op.Quota(1, 100, 3))
    queue = op.Scheduler(replace(_host(), cap=2), sample.quota)
    for job in (
        op.Job("send", "response", tokens=10, episode_until=600000),
        op.Job("proxy", "proxy", repo="b"),
        op.Job("send2", "response", repo="b", tokens=10, episode_until=600000),
        op.Job("other", repo="c"),
    ):
        assert queue.prepare(job)
    first = queue.dispatch(1, sample)
    assert first.id == "send"
    next_one = queue.dispatch(1, sample)
    assert next_one.id == "other" and queue.occupied == 2
    assert queue.complete(first, 2) and queue.complete(next_one, 2)
    assert queue.dispatch(3, replace(sample, disk=12287)) is None
    both = queue.dispatch(3, sample)
    assert both.id == "proxy" and both.slots == 2 and queue.complete(both, 4)
    assert queue.dispatch(60000, sample) is None
    assert queue.dispatch(60001, sample).id == "send2"

    # A one-workflow study still has two physical slots for a proxy.
    single = replace(sample, quota=op.Quota(0, 0, 1))
    queue = op.Scheduler(_host(), single.quota)
    assert queue.prepare(op.Job("proxy", "proxy")) and queue.prepare(op.Job("other"))
    assert queue.dispatch(0, single).slots == 2
    assert queue.dispatch(0, single) is None
    assert op.fixture_dispatch(tuple(map(str, range(30)))) == list(map(str, range(30)))
    with pytest.raises(ValueError):
        op.fixture_dispatch(("job", "job"))


def test_crash_cutpoints():
    """P1 queue-side cuts. T01 owns the durable intent, receipt and restart proofs."""
    sample = _sample()
    for i in range(10):
        # A rebooted controller reusing the same ordinal cannot settle a previous lease.
        old = op.Scheduler(_host(), sample.quota)
        new = op.Scheduler(_host(), sample.quota)
        for queue in old, new:
            assert queue.prepare(op.Job("job"))
        before = old.dispatch(i, sample)
        after = new.dispatch(i, sample)
        old.host_lost(i)
        assert not new.complete(before, i + 1)
        assert new.complete(after, i + 2) and not new.complete(after, i + 3)

        for fault in ("corrupt_blob", "lost_dependency", "stale_backup"):
            queue = op.Scheduler(_host(), sample.quota)
            assert queue.prepare(op.Job("queued"))
            assert queue.dispatch(i, replace(sample, incident=fault)) is None
            assert queue.dispatch(i + 1, sample) is None
            assert queue.states() == {"queued": "QUEUED"}
            with pytest.raises(ValueError):
                queue.resume(i + 1, sample, {"quota"})
            if fault == "stale_backup":
                with pytest.raises(ValueError):
                    queue.resume(i + 1, sample, {fault})
            else:
                queue.resume(i + 1, sample, {fault})
                assert queue.dispatch(i + 1, sample).id == "queued"

        queue = op.Scheduler(_host(), sample.quota)
        assert queue.prepare(op.Job("queued"))
        assert queue.dispatch(i + 1, replace(sample, disk=0)) is None
        assert queue.dispatch(i + 1, replace(sample, writer_lag=5001)) is None
        with pytest.raises(ValueError):
            queue.dispatch(i, sample)
        assert queue.dispatch(i + 1, sample) is None
        queue.resume(i + 1, sample, {"clock"})
        assert queue.dispatch(i + 1, sample).id == "queued"

        queue = op.Scheduler(_host(), sample.quota)
        assert queue.prepare(op.Job("x", "response", tokens=1, episode_until=i + 1))
        assert queue.prepare(op.Job("y", "response", tokens=1, episode_until=500000))
        assert queue.prepare(op.Job("local"))
        held = queue.dispatch(i, sample)
        assert not queue.complete(held, i + 1) and queue.reclaim(held, i + 2, verified=True)
        assert queue.dispatch(i + 3, sample).id == "local"
        assert queue.dispatch(i + 4, sample) is None
        assert not queue.retry("x") and not queue.complete(held, i + 5)
        assert queue.states() == {"x": "UNKNOWN", "y": "QUEUED", "local": "ACTIVE"}


def test_capacity_evidence():
    proof = op.fixture_check()
    assert proof.get("live") == "BLOCKED"
    assert proof["scope"] == "fixture" and proof["phase"] == "P1"
    assert proof["restore"] == "BLOCKED"
    assert proof["admission"]["workers"] == 4
    assert proof["queue"]["prepared"] == 8 and proof["queue"]["overflow"] is False
    assert proof["queue"]["dispatch"] == list(map(str, range(8)))
    assert proof["cost"]["admitted"] == 50 and proof["cost"]["per_admitted"] == "30"
    assert proof["cost"]["input"] == 150 and proof["cost"]["missing"] == []
    assert proof["latency"]["source"] == "fixture-clock"
    assert proof["latency"]["live_speedup"] is None
    assert set(proof["blockers"]) >= {"P2", "P5", "P6"}
    matrix = proof["chaos"]
    assert set(matrix) >= {
        "disk_full",
        "writer_busy",
        "writer_full",
        "heartbeat",
        "stale_backup",
        "corrupt_blob",
        "lost_dependency",
        "quota",
        "host_loss",
        "watchdog",
        "clock",
    }
    for fault, rows in matrix.items():
        assert [r["trial"] for r in rows] == list(range(10))
        expected = "INFRA" if fault in {"host_loss", "watchdog"} else "QUEUED"
        assert all(r["state"] == expected and not r["accepted"] for r in rows)
    assert canonical(proof) == canonical(op.fixture_check())
    # Timing simulations must never be promoted, even with plausible numeric ratios.
    op.audit_fixture(proof)
    for mutation in (
        {"phase": "P2"},
        {"live": "ACCEPT"},
        {"chaos": {}},
        {"scope": "live"},
        {"latency": {**proof["latency"], "live_speedup": 1500000}},
        {"cost": {**proof["cost"], "admitted": 150}},
    ):
        with pytest.raises(ValueError):
            op.audit_fixture({**proof, **mutation})


def test_headroom_and_rolling_limits():
    # Consecutive decisions may observe the same disk and writer counters while
    # admitted guests have not yet consumed their reservations.
    for change in ({"disk": 11264}, {"writer_events": 99}):
        sample = replace(_sample(), **change)
        queue = op.Scheduler(_host(), sample.quota)
        assert queue.prepare(op.Job("a")) and queue.prepare(op.Job("b"))
        first = queue.dispatch(0, sample)
        assert first.id == "a"
        assert queue.dispatch(0, sample) is None
        assert queue.complete(first, 1)
        assert queue.dispatch(1, sample).id == "b"

    # An anomaly while waiting for a result must not allow a stale commit.
    sample = _sample()
    queue = op.Scheduler(_host(), sample.quota)
    assert queue.prepare(op.Job("x"))
    lease = queue.dispatch(0, sample)
    assert queue.dispatch(1, replace(sample, incident="stale_backup")) is None
    assert not queue.complete(lease, 2)
    assert queue.states()["x"] != "DONE"

    # Usage is exact over (now-60s, now], independently of releases.
    queue = op.Scheduler(_host(), sample.quota)
    for i, tokens in enumerate((40, 60, 41)):
        assert queue.prepare(op.Job(str(i), "response", tokens=tokens, episode_until=120000))
    assert queue.complete(queue.dispatch(0, sample), 1)
    assert queue.complete(queue.dispatch(500, sample), 501)
    assert queue.dispatch(60000, sample) is None  # first charge expired, 40 tokens available
    assert queue.dispatch(60499, sample) is None
    assert queue.dispatch(60500, sample).id == "2"

    for invalid in (True, 0.5, -1):
        with pytest.raises(ValueError):
            replace(sample, heartbeat_age=invalid)
        with pytest.raises(ValueError):
            op.Job("x", "response", tokens=invalid, episode_until=10)
        with pytest.raises(ValueError):
            op.Result("x", "ACCEPT", invalid)
    with pytest.raises(ValueError):
        op.Result("x", "UNKNOWN", 1)
    with pytest.raises(ValueError):
        op.reconcile((op.Result("x", "ACCEPT", 1),), "x")
    with pytest.raises(ValueError):
        op.reconcile((op.Result("x", "ACCEPT", 1),), ("y",))


def test_dispatch_holds_survive_clock_regression():
    sample = _sample()
    for quota in (sample.quota, op.Quota(3, 100, 4)):
        queue = op.Scheduler(_host(), sample.quota)
        assert queue.prepare(op.Job("next", "response", tokens=1, episode_until=90000))
        queue.poll(100)
        stale = replace(sample, quota=quota, incident="stale_backup")
        with pytest.raises(ValueError, match="clock"):
            queue.dispatch(99, stale)
        with pytest.raises(ValueError):
            queue.resume(100, sample, {"clock"})
        all_faults = {"clock", "stale_backup"}
        if quota != sample.quota:
            all_faults.add("quota")
        with pytest.raises(ValueError):
            queue.resume(100, sample, all_faults)
        assert queue.dispatch(60001, sample) is None
        assert queue.states() == {"next": "QUEUED"}


def test_resume_latches_new_incidents():
    sample = _sample()
    for now in (100, 99):
        queue = op.Scheduler(_host(), sample.quota)
        assert queue.prepare(op.Job("first")) and queue.prepare(op.Job("second"))
        active = queue.dispatch(90, sample)
        drift = replace(sample, quota=op.Quota(2, 101, 4))
        assert queue.dispatch(100, drift) is None
        with pytest.raises(ValueError):
            queue.resume(now, replace(sample, incident="stale_backup"), {"quota"})
        with pytest.raises(ValueError):
            queue.resume(100, sample, {"quota"})
        with pytest.raises(ValueError):
            queue.resume(100, sample, {"quota", "stale_backup"})
        assert not queue.complete(active, 101)
        assert queue.dispatch(102, sample) is None
        assert not queue.prepare(op.Job("third"))


def test_combined_holds_require_exact_reconciliation():
    clean = _sample()
    fault = replace(clean, quota=op.Quota(5, 100, 4), incident="corrupt_blob", disk=0)
    for path in ("dispatch", "resume"):
        queue = op.Scheduler(_host(), clean.quota)
        assert queue.prepare(op.Job("work"))
        queue.poll(100)
        with pytest.raises(ValueError, match="clock"):
            if path == "dispatch":
                queue.dispatch(99, fault)
            else:
                queue.resume(99, fault, set())
        seen = {"clock", "quota", "corrupt_blob"}
        for omit in ("quota", "clock", "corrupt_blob"):
            with pytest.raises(ValueError):
                queue.resume(100, clean, seen - {omit})
        with pytest.raises(ValueError):
            queue.resume(100, clean, {"clock"})
        with pytest.raises(ValueError):
            queue.resume(100, replace(clean, writer_events=100), seen)
        assert queue.dispatch(100, clean) is None
        queue.resume(100, clean, seen)
        assert queue.dispatch(100, clean).id == "work"


def test_invalid_clock_requires_explicit_reconciliation():
    clean = _sample()
    for now in (-1, False, 0.5):
        queue = op.Scheduler(_host(), clean.quota)
        assert queue.prepare(op.Job("work"))
        with pytest.raises(ValueError):
            queue.dispatch(now, clean)
        assert queue.dispatch(1, clean) is None
        queue.resume(1, clean, {"clock"})
        assert queue.dispatch(1, clean).id == "work"


def test_loss_fences_before_clock_validation():
    clean = _sample()
    for bad_time in (9, -1, True, 10.5, None):
        queue = op.Scheduler(_host(), clean.quota)
        assert queue.prepare(op.Job("pair", "proxy"))
        assert queue.prepare(op.Job("model", "response", tokens=20, episode_until=50000))
        assert queue.prepare(op.Job("waiting"))
        pair = queue.dispatch(10, clean)
        model = queue.dispatch(10, clean)
        with pytest.raises(ValueError, match="clock"):
            queue.host_lost(bad_time)
        assert queue.cordoned and queue.occupied == 3
        assert queue.states() == {"pair": "INFRA", "model": "UNKNOWN", "waiting": "QUEUED"}
        with pytest.raises(ValueError):
            queue.resume(11, clean, {"clock"})
        for lease in pair, model:
            assert not queue.heartbeat(lease, 11)
            assert not queue.complete(lease, 11)
            assert not queue.reclaim(lease, 11, verified=True)
            assert not queue.retry(lease.id)
        assert queue.dispatch(14, clean) is None
        assert not queue.prepare(op.Job("new"))


def test_failed_reclamation_fences_before_clock_validation():
    clean = _sample()
    for bad_time in (30009, False, None, 30010.5):
        for unverified in (False, None, 1):
            queue = op.Scheduler(_host(), clean.quota)
            assert queue.prepare(op.Job("expired"))
            assert queue.prepare(op.Job("model", "response", tokens=20, episode_until=50000))
            assert queue.prepare(op.Job("waiting"))
            expired = queue.dispatch(10, clean)
            model = queue.dispatch(10, clean)
            queue.poll(expired.deadline)
            assert not queue.cordoned and queue.occupied == 2
            # A copied handle cannot report a failure on another worker's behalf.
            assert not queue.reclaim(replace(expired), expired.deadline, verified=False)
            assert not queue.cordoned
            with pytest.raises(ValueError, match="clock"):
                queue.reclaim(expired, bad_time, verified=unverified)
            assert queue.cordoned and queue.occupied == 2
            assert queue.states() == {"expired": "INFRA", "model": "UNKNOWN", "waiting": "QUEUED"}
            with pytest.raises(ValueError):
                queue.resume(expired.deadline, clean, {"clock"})
            with pytest.raises(ValueError):
                queue.resume(expired.deadline, clean, set())
            assert not queue.reclaim(expired, expired.deadline, verified=True)
            assert not queue.retry("expired")
            assert not queue.complete(model, expired.deadline)
            assert queue.dispatch(expired.deadline, clean) is None
            assert queue.occupied == 2


@pytest.mark.parametrize("kind", ["probe", "tool", "build"])
@pytest.mark.parametrize("limit", [None, 51000])
def test_recovered_job_preserves_original_watchdog(kind, limit):
    sample = _sample()
    job = op.Job("public", kind, episode_until=1000000, tool_until=limit)
    cutoff = limit or (900000 if kind == "build" else 60000)
    for stage in ("retry", "dispatch", "complete", "timely"):
        queue = op.Scheduler(_host(), sample.quota)
        assert queue.prepare(job)
        first = queue.dispatch(0, sample)
        assert first.deadline == cutoff
        if stage == "retry":
            for now in range(40000, cutoff, 40000):
                assert queue.heartbeat(first, now)
            assert not queue.complete(first, cutoff)
            assert queue.reclaim(first, cutoff + 1, verified=True)
            assert not queue.retry(job.id)
            assert queue.dispatch(cutoff + 2, sample) is None
            continue
        assert queue.cancel_local(first, 1000)
        assert queue.reclaim(first, 1001, verified=True)
        assert queue.retry(job.id)
        if stage == "dispatch":
            assert queue.dispatch(cutoff, sample) is None
            assert queue.states()[job.id] == "EXPIRED"
            continue
        second = queue.dispatch(1002, sample)
        assert second.deadline == first.deadline and second.fence != first.fence
        for now in range(40000, cutoff, 40000):
            assert queue.heartbeat(second, now)
        assert queue.complete(second, cutoff - int(stage == "timely")) == (stage == "timely")
