import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from capability_bench.evaluation import recovery as r
from capability_bench.evaluation.campaign import Authorization, Campaign

P = "a" * 64
AUTH = Authorization(162, 8000000000, "mock")


@pytest.fixture
def fixture(tmp_path):
    return synthetic(tmp_path)


def synthetic(tmp_path):
    p = tmp_path / "campaign.copy.sqlite3"
    with closing(Campaign(p, AUTH, create=True)) as c:
        with c.db as db:
            db.executemany(
                "INSERT INTO stages VALUES(?,?,?)",
                [("smoke", "s", 1), ("screening", "c", 1), ("followup", "d", 0)],
            )
            for i in range(69):
                stage = "smoke" if i < 2 else "screening" if i < 38 else "followup"
                status = "ok" if i < 68 else "uncertain"
                cost = 4860000 if i < 67 else 5620000 if i == 67 else r.RETAINED
                db.execute(
                    "INSERT INTO calls VALUES(?,?,?,?,?,1,'0','1',?)",
                    (f'["job{i}",0,0]', stage, status, cost, cost, None if i == 68 else cost),
                )
            db.execute("UPDATE policy SET halt='uncertain'")
        return p, r.decision(db, P)


def test_seal_restart(fixture):
    p, a = fixture
    with closing(Campaign(p, AUTH)) as c:
        with pytest.raises(sqlite3.OperationalError):
            r.rehearse(p, P, a)
        assert not r.has_resolution(c.db)
        before = r.evidence(c.db)
    r.rehearse(p, P, a)
    with pytest.raises(ValueError):
        r.rehearse(p, P, a)
    with closing(Campaign(p, AUTH)) as c:
        assert c.state() == (69, 385000000, None)
        assert r.evidence(c.db) == before
        assert c.db.execute("SELECT done FROM stages WHERE name='followup'").fetchone() == (0,)
        with pytest.raises(ValueError):
            r.check(c.db, "owner", P)
        with pytest.raises(ValueError):
            c.start("followup", "d")
        with pytest.raises(ValueError):
            c.start(r.PILOT, "fresh", manifest="b" * 64)
        c.start(r.PILOT, "fresh", manifest=P)
        with pytest.raises(ValueError):
            c.complete()
        for key in [("job68", 0, 0), ("job68", 1, 0), ("new", 0, 1)]:
            with pytest.raises(ValueError):
                c.reserve(key, 1, 1)
        assert c.reserve(("new", 0, 0), 1, 5)
    with closing(Campaign(p, AUTH)) as c:
        assert c.state() == (70, 385000005, "uncertain")
        c.start(r.PILOT, "fresh", manifest=P)
        assert not c.reserve(("next", 0, 0), 1, 1)
        with pytest.raises(ValueError):
            c.complete()


def test_concurrent(fixture):
    p, a = fixture

    def run(_):
        try:
            r.rehearse(p, P, a)
        except (ValueError, sqlite3.OperationalError):
            return False
        return True

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(run, range(4))) == 1
    with closing(Campaign(p, AUTH)) as c:
        c.start(r.PILOT, "fresh", manifest=P)
        with ThreadPoolExecutor(4) as pool:
            assert sum(pool.map(lambda i: c.reserve((str(i), 0, 0), 1, 278190000), range(4))) == 2
        assert c.state() == (71, 941380000, "pilot_exhausted")


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE stages SET fingerprint='x'",
        "UPDATE calls SET reserved=0 WHERE status='uncertain'",
        "UPDATE calls SET status='uncertain'",
        "UPDATE calls SET id='[\"other\",0,0]' WHERE status='uncertain'",
        "UPDATE policy SET halt='overrun'",
        "UPDATE policy SET cap=1",
    ],
)
def test_drift(fixture, sql):
    p, a = fixture
    with closing(sqlite3.connect(p)) as db, db:
        db.execute(sql)
    with pytest.raises(ValueError):
        r.rehearse(p, P, a)


def test_rollback(fixture, monkeypatch):
    p, a = fixture
    with pytest.raises(ValueError):
        r.rehearse(p, P, "wrong")
    with pytest.raises(ValueError):
        r.rehearse(p.with_name("campaign.sqlite3"), P, a)

    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(r, "check", fail)
    with pytest.raises(RuntimeError):
        r.rehearse(p, P, a)
    with closing(Campaign(p, AUTH)) as c:
        assert c.state() == (69, 385000000, "uncertain")
        assert not r.has_resolution(c.db)


def test_request_ceiling(fixture):
    p, a = fixture
    r.rehearse(p, P, a)
    with closing(Campaign(p, AUTH)) as c:
        c.start(r.PILOT, "fresh", manifest=P)
        for i in range(12):
            identity = (str(i), 0, 0)
            assert c.reserve(identity, 1, 10)
            c.settle(identity, "ok", 1)
            with pytest.raises(ValueError):
                c.reserve(identity, 1, 10)
        assert not c.reserve(("extra", 0, 0), 1, 1)
        assert c.state() == (81, 385000012, "pilot_exhausted")


def test_successor_registration_and_drift(tmp_path):
    from dataclasses import replace

    from test_planning_calibration import prepare

    p, _, _, spec = prepare(tmp_path)
    for change in (
        dict(history="bad"),
        dict(predecessor="bad"),
        dict(cap=7565045001),
        dict(max_n=82),
        dict(scope="owner"),
    ):
        other = replace(spec, **change)
        with pytest.raises(ValueError):
            r.register(p, other, other.approval)
    with closing(sqlite3.connect(p)) as db, db:
        assert not r.registrations(db)
        db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON stages BEGIN SELECT RAISE(ABORT,'test'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        r.register(p, spec, spec.approval)
    with closing(sqlite3.connect(p)) as db, db:
        assert not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='stage_authorizations'"
        ).fetchone()
        db.execute("DROP TRIGGER fail")

    def register(_):
        try:
            r.register(p, spec, spec.approval)
            return True
        except (ValueError, sqlite3.OperationalError):
            return False

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(register, range(4))) == 1
    with closing(sqlite3.connect(p)) as db:
        assert r.validate_chain(db, spec) == []
        with pytest.raises(sqlite3.IntegrityError), db:
            db.execute("DELETE FROM stage_authorizations")
        for sql in [
            "UPDATE calls SET accounted=0 WHERE stage='planning_pilot'",
            "UPDATE stages SET fingerprint='drift' WHERE name='smoke'",
            "INSERT INTO stages VALUES('unknown','x',0)",
            "UPDATE calls SET stage='unknown' WHERE stage='smoke'",
            "UPDATE stages SET done=0 WHERE name='planning_pilot'",
            "UPDATE calls SET actual=0 WHERE status='uncertain'",
        ]:
            with pytest.raises(ValueError), db:
                db.execute(sql)
                r.validate_chain(db, spec)


def test_incident_transaction_rollback_and_exclusion(tmp_path):
    from test_uncertainty_continuation import fixture as setup
    from test_uncertainty_continuation import inspect, resolve

    data = setup(tmp_path)
    p, path, _, plan, _ = data
    approval = inspect(data)["recovery_approval"]
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("""CREATE TRIGGER abort_clear BEFORE UPDATE ON policy
                     BEGIN SELECT RAISE(ABORT,'forced rollback'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        resolve(data)
    with closing(sqlite3.connect(p)) as db, db:
        assert db.execute("SELECT halt FROM policy").fetchone() == ("uncertain",)
        assert (
            db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='uncertainty_resolutions'"
            ).fetchone()
            is None
        )
        db.execute("DROP TRIGGER abort_clear")

    def race(i):
        try:
            r.acknowledge(p, path, plan, approval, tmp_path / f"candidate{i}")
            return True
        except (sqlite3.OperationalError, ValueError):
            return False

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(race, range(4))) == 1
    assert not race(5)
    with closing(sqlite3.connect(p)) as db:
        assert len(r.acknowledgments(db, plan.spec.stage)) == 1
        for sql in (
            "DELETE FROM uncertainty_resolutions",
            "UPDATE uncertainty_resolutions SET retained=0",
        ):
            with pytest.raises(sqlite3.IntegrityError), db:
                db.execute(sql)
    assert not inspect(data)["pending"]


@pytest.mark.parametrize("which", ["campaign", "experiment"])
def test_both_leases_required(tmp_path, which):
    from test_uncertainty_continuation import fixture as setup
    from test_uncertainty_continuation import inspect, resolve

    data = setup(tmp_path)
    path = data[0 if which == "campaign" else 1]
    with closing(sqlite3.connect(str(path) + ".lease")) as db:
        db.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError):
            resolve(data)
    assert inspect(data)["pending"]
