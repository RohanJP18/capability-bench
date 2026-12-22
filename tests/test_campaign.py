import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from capability_bench.design import IDS
from capability_bench.evaluation.adapters import Model
from capability_bench.evaluation.campaign import Authorization, Campaign, Pricing, authorization

policy = Authorization(3, 10, "policy")
rates = Pricing(
    models=tuple(Model(name=n, input_price=2, output_price=3) for n in IDS),
    verified=True,
    source="synthetic",
    rpm=120,
    tpm=1000000,
)


def test_concurrent(tmp_path):
    db = tmp_path / "campaign"
    with closing(Campaign(db, policy, create=True)) as c:
        c.start("smoke", "x")
        with ThreadPoolExecutor(8) as pool:
            got = list(pool.map(lambda i: c.reserve((str(i), 0, 0), 3, 6), range(20)))
        assert sum(got) == 1 and c.state() == (1, 6, "exhausted")
        with pytest.raises(sqlite3.OperationalError):
            Campaign(db, policy)
    with closing(Campaign(db, policy)) as c:
        assert c.state() == (1, 6, "uncertain")
        c.start("smoke", "x")
        assert not c.reserve(("new", 0, 0), 1, 1)


def test_stages(tmp_path):
    db = tmp_path / "campaign"
    with closing(Campaign(db, policy, create=True)) as c:
        with pytest.raises(ValueError):
            c.start("screening", "y")
        c.start("smoke", "x")
        assert c.reserve(("a", 0, 0), 1, 7)
        with pytest.raises(ValueError):
            c.reserve(("a", 0, 0), 1, 7)
        c.settle(("a", 0, 0), "ok", 2)
        with pytest.raises(ValueError):
            c.settle(("a", 0, 0), "ok", 2)
        c.complete()
    with pytest.raises(FileExistsError):
        Campaign(db, policy, create=True)
    with pytest.raises(ValueError):
        Campaign(db, Authorization(4, 10, "policy"))
    with closing(Campaign(db, policy)) as c:
        c.start("screening", "y")
        assert c.reserve(("b", 0, 0), 3, 8)
        c.settle(("b", 0, 0), "ok", 4)
        c.complete()
        c.start("confirmation", "z")
        assert c.reserve(("c", 0, 0), 3, 4)
        c.settle(("c", 0, 0), "ok", 2)
        assert not c.reserve(("d", 0, 0), 3, 1)
        assert c.state() == (3, 8, "exhausted")


def test_interrupted_process(tmp_path):
    p = tmp_path / "fresh"
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            """
import os,sys
sys.path.insert(0,'src')
from pathlib import Path
from capability_bench.evaluation.campaign import Campaign,Authorization
c=Campaign(Path(sys.argv[1]),Authorization(3,10,'policy'),create=True)
c.start("smoke","x")
assert c.reserve(("a",0,0),2,9)
os._exit(0)
""",
            str(p),
        ],
        check=True,
    )
    with closing(Campaign(p, policy)) as c:
        assert c.state() == (1, 9, "uncertain")


@pytest.mark.parametrize(
    "kind,cost,expected",
    [
        ("ok", 12, (1, 12, "overrun")),
        ("uncertain", None, (1, 6, "uncertain")),
        ("auth", None, (1, 6, "auth")),
    ],
)
def test_halts(tmp_path, kind, cost, expected):
    with closing(Campaign(tmp_path / "c", policy, create=True)) as c:
        c.start("smoke", "s")
        c.reserve(("id", 0, 0), 2, 6)
        c.settle(("id", 0, 0), kind, cost)
        assert c.state() == expected and not c.reserve(("new", 0, 0), 1, 1)


def test_auth(monkeypatch):
    env = dict(LIVE="1", OPENAI_API_KEY="test-only", BUDGET_USD="10", MAX_REQUESTS="190")
    for k, v in env.items():
        monkeypatch.setenv("CAPABILITY_BENCH_" + k, v)
    a = authorization(rates)
    assert a.requests == 162 and a.budget == 8000000000
    for k in env:
        with monkeypatch.context() as m:
            m.delenv("CAPABILITY_BENCH_" + k)
            with pytest.raises(ValueError):
                authorization(rates)
    for v in ("-5", "NaN", "0", "0.0000000001", "1e6"):
        monkeypatch.setenv("CAPABILITY_BENCH_BUDGET_USD", v)
        with pytest.raises(ValueError):
            authorization(rates)
    with pytest.raises(ValueError):
        authorization(rates.model_copy(update={"verified": False}))


full = Authorization(162, 8_000_000_000, "full")


@pytest.mark.parametrize("extra", [0, 1])
def test_nested_money_restart(tmp_path, extra):
    path = tmp_path / "campaign"
    with closing(Campaign(path, full, create=True)) as c:
        c.start("smoke", "s")
        assert c.reserve(("a", 0, 0), 1, 150_000_000)
        c.settle(("a", 0, 0), "ok", 100_000_000)
    with closing(Campaign(path, full)) as c:
        c.start("smoke", "s")
        ok = c.reserve(("b", 0, 0), 1, 150_000_000 + extra)
        if extra:
            assert not ok and c.state() == (1, 100_000_000, "smoke_exhausted")
        else:
            assert ok and c.state() == (2, 250_000_000, None)
            c.settle(("b", 0, 0), "ok", 150_000_000)
            c.complete()
            c.start("screening", "screen")
            assert c.reserve(("c", 0, 0), 1, 7_750_000_000)
            assert c.state() == (3, 8_000_000_000, None)
            assert not c.reserve(("d", 0, 0), 1, 1)


@pytest.mark.parametrize("cost,accepted", [(1, 2), (125_000_001, 1)])
def test_nested_race(tmp_path, cost, accepted):
    path = tmp_path / "campaign"
    with closing(Campaign(path, full, create=True)) as c:
        c.start("smoke", "s")
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda i: c.reserve((str(i), 0, 0), 1, cost), range(20)))
        assert sum(results) == accepted
        assert c.state() == (accepted, accepted * cost, "smoke_exhausted")
    with closing(Campaign(path, full)) as c:
        assert c.state() == (accepted, accepted * cost, "uncertain")
        assert not c.reserve(("retry", 0, 0), 1, 1)


def test_smoke_count_survives_credits_and_reopen(tmp_path):
    path = tmp_path / "campaign"
    with closing(Campaign(path, full, create=True)) as c:
        c.start("smoke", "s")
        for name in ("first", "second"):
            assert c.reserve((name, 0, 0), 1, 6)
            c.settle((name, 0, 0), "ok", 1)
    with closing(Campaign(path, full)) as c:
        c.start("smoke", "s")
        assert not c.reserve(("third", 0, 0), 1, 1)
        assert c.state() == (2, 2, "smoke_exhausted")


def test_smoke_overrun_records_actual(tmp_path):
    with closing(Campaign(tmp_path / "c", full, create=True)) as c:
        c.start("smoke", "s")
        assert c.reserve(("first", 0, 0), 1, 250_000_000)
        assert c.settle(("first", 0, 0), "ok", 250_000_001) == "overrun"
        assert c.state() == (1, 250_000_001, "overrun")
        assert not c.reserve(("second", 0, 0), 1, 1)


def test_followup_separate_stage_and_recovery(tmp_path):
    path = tmp_path / "campaign"
    with closing(Campaign(path, policy, create=True)) as c:
        for i, stage in enumerate(("smoke", "screening")):
            with pytest.raises(ValueError, match="Prior stage"):
                c.start("followup", "h3")
            c.start(stage, stage)
            key = (str(i), 0, 0)
            assert c.reserve(key, 1, 3)
            c.settle(key, "ok", 2)
            c.complete()
        with pytest.raises(ValueError, match="Stage changed"):
            c.start("screening", "changed")
        c.start("followup", "h3")
        assert c.state() == (2, 4, None)
        with pytest.raises(ValueError, match="Duplicate"):
            c.reserve(("0", 0, 0), 1, 1)
        assert c.reserve(("new", 0, 0), 1, 6)
    with closing(Campaign(path, policy)) as c:
        assert c.state() == (3, 10, "uncertain")
        c.start("followup", "h3")
        assert not c.reserve(("another", 0, 0), 1, 1)
        with pytest.raises(ValueError, match="Stage changed"):
            c.start("followup", "other")
        assert c.db.execute("SELECT * FROM stages ORDER BY name").fetchall() == [
            ("followup", "h3", 0),
            ("screening", "screening", 1),
            ("smoke", "smoke", 1),
        ]


def test_exact_successor_limits_and_concurrency(tmp_path):
    from test_planning_calibration import open_stage, prepare

    from capability_bench.evaluation import recovery

    p, b, rates, spec = prepare(tmp_path)
    auth = Authorization(162, 8000000000, spec.policy)
    with closing(Campaign(p, auth)):
        with pytest.raises(sqlite3.OperationalError):
            recovery.register(p, spec, spec.approval)
    recovery.register(p, spec, spec.approval)
    with closing(Campaign(p, auth)) as c:
        with pytest.raises(ValueError):
            c.authorize_successor(spec, spec.approval)
        open_stage(c, b, rates, spec)
        first, *rest = c.allowed
        tokens, cost, binding = c.allowed[first]
        for bad in (rest[0], ("job68", 0, 0), (first[0], 0, 1)):
            with pytest.raises(ValueError):
                c.reserve(bad, tokens, cost, binding)
        with pytest.raises(ValueError):
            c.reserve(first, tokens, cost + 1, binding)
        with pytest.raises(ValueError):
            c.reserve(first, tokens, cost, ("wrong", b"wrong"))

        def admit(_):
            try:
                return c.reserve(first, tokens, cost, binding)
            except ValueError:
                return False

        with ThreadPoolExecutor(6) as pool:
            assert sum(pool.map(admit, range(10))) == 1
        c.settle(first, "ok", cost)
        for key in rest:
            assert c.reserve(key, *c.allowed[key])
            c.settle(key, "ok", c.allowed[key][1])
        assert c.state() == (93, 1006150000, None)
        assert not c.reserve(("extra", 0, 0), tokens, cost, binding)
        assert c.state()[2] == "stage_exhausted"


def test_continuation_exact_reservations(tmp_path):
    from test_uncertainty_continuation import fixture, inspect, resolve

    from capability_bench import readiness as cli

    data = fixture(tmp_path)
    p, path, b, plan, prices = data
    event = resolve(data)
    auth = Authorization(162, 8000000000, plan.spec.policy)
    with closing(Campaign(p, auth)) as c:
        c.authorize_continuation(plan, path, event.paid)
        with pytest.raises(sqlite3.OperationalError):
            Campaign(p, auth)
        protocol = cli.run_protocol(
            cli.D3_NAME,
            b.fingerprint,
            prices.models,
            cli.stage_limits(prices),
            plan.spec.source,
            b,
            True,
        )
        c.start(
            plan.spec.stage,
            plan.spec.protocol,
            manifest=b.fingerprint,
            planned=list(b.jobs(prices.models, protocol)),
            protocol=protocol,
        )
        keys = list(c.allowed)
        for index in (0, 1, 2, 3, 5, 11):
            with pytest.raises(ValueError):
                c.reserve(keys[index], *c.allowed[keys[index]])
        k = keys[4]
        tokens, cost, binding = c.allowed[k]
        for bad in [
            (tokens, cost + 1, binding),
            (tokens - 1, cost, binding),
            (tokens, cost, None),
            (tokens, cost, (binding[0], b"bad")),
        ]:
            with pytest.raises(ValueError):
                c.reserve(k, *bad)
        with pytest.raises(ValueError):
            c.reserve((k[0], 0, 1), tokens, cost, binding)

        def reserve(_):
            try:
                return c.reserve(k, tokens, cost, binding)
            except ValueError:
                return False

        with ThreadPoolExecutor(5) as pool:
            assert sum(pool.map(reserve, range(10))) == 1
        assert c.settle(k, "ok", cost + 1) == "overrun"
        assert c.state() == (86, 506322500 + cost + 1, "overrun")
        assert not c.reserve(keys[5], *c.allowed[keys[5]])
    with pytest.raises(ValueError):
        inspect(data)


def test_d5_breaker_history():
    from discovery_d5.continuation import breaker

    assert not breaker([True])
    assert breaker([True, True])
    assert not breaker([False, True, True])
    assert breaker([False, True, True, True])
    # Seed includes the original D.5 incident, but ages out.
    assert not breaker([True, False] * 1 + [False] * 10 + [True, False, True])
    assert breaker([False, True] * 3 + [False] * 10)
    assert not breaker([False] * 20 + [False, True] * 3)
