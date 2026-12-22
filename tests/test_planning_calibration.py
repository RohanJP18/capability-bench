"""No network. Exercise production accounting against synthetic or copied predecessors."""

import asyncio
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from capability_bench import readiness as cli
from capability_bench.design import CALIBRATION, D3_DESIGN, Recipe, compile_batch
from capability_bench.evaluation import recovery as r
from capability_bench.evaluation.adapters import Failure, Responses
from capability_bench.evaluation.campaign import Authorization, Campaign
from capability_bench.evaluation.rate_limiter import Window
from capability_bench.oracles.planning import solve
from capability_bench.randomness import digest

RECIPE = Recipe(stage=CALIBRATION, design=D3_DESIGN, master=0)


def copy_fixture(tmp_path):
    from test_planning_pilot import RATES
    from test_recovery import synthetic

    p, _ = synthetic(tmp_path)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE policy SET binding=?", (digest(RATES),))
        approval = r.decision(db, "a" * 64)
    r.rehearse(p, "a" * 64, approval)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("INSERT INTO stages VALUES('planning_pilot','pilot',1)")
        for i in range(12):
            cost = 4000000 if i < 11 else 5955000
            db.execute(
                """INSERT INTO calls VALUES(?,'planning_pilot','ok',?,?,1,'0','1',?)""",
                (json.dumps([f"pilot{i}", 0, 0]), cost, cost, cost),
            )
        history = digest(
            [
                db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
                for t in ("policy", "resolutions", "stages", "calls")
            ]
        )
    return p, history, RATES


def prepare(tmp_path):
    p, history, rates = copy_fixture(tmp_path)
    b = compile_batch(RECIPE)
    spec = replace(cli.successor(b, rates, cli.D3_NAME, "simulation"), history=history)
    return p, b, rates, spec


def open_stage(c, b, rates, spec):
    c.authorize_successor(spec, spec.paid)
    protocol = cli.run_protocol(
        cli.D3_NAME, b.fingerprint, rates.models, cli.stage_limits(rates), spec.source, b, False
    )
    c.start(
        spec.stage,
        spec.protocol,
        manifest=b.fingerprint,
        protocol=protocol,
        planned=list(b.jobs(rates.models, protocol)),
    )


def scenario(p, b, rates, spec, path, case):
    r.register(p, spec, spec.approval)
    auth = Authorization(162, 8000000000, digest(rates))
    sent = []
    clock = [0.0]

    async def sleep(dt):
        clock[0] += dt

    window = Window(1, 10000, clock=lambda: clock[0], sleep=sleep)
    expected = list(b.jobs(rates.models, {}))
    solutions = {t.config.id: solve(t.data.public(), None)["sample"] for t in b.tasks}

    async def post(url, body):
        i = len(sent)
        t, m, _ = expected[i]
        assert c.consume(body, rates) and not c.consume(body, rates)
        assert url == Responses.endpoint and json.loads(body)["input"].encode() == t.prompt_bytes()
        assert json.loads(body)["model"] == m.name
        sent.append((hashlib.sha256(body).hexdigest(), clock[0]))
        if case == "interrupted" and i == 2:
            raise Failure(diagnostic="connection_lost")
        plans = solutions[t.config.id]
        plan = (min if i % 2 == 0 else max)(plans, key=len)
        part = dict(type="output_text", text=json.dumps(plan))
        status = "completed"
        if case == "mixed":
            if i < 4:
                part["text"] = ['["r17"]', '["r01"]', "[]", "["][i]
            elif i == 4:
                part = dict(type="refusal", refusal="declined")
            elif i == 5:
                status = "incomplete"
        return 200, dict(
            model=m.name,
            id=f"offline-{i}",
            status=status,
            incomplete_details=dict(reason="max_output_tokens"),
            usage=dict(input_tokens=100, output_tokens=50),
            output=[dict(type="message", role="assistant", content=[part])],
        )

    def run():
        c.authorize_successor(spec, spec.paid)
        return asyncio.run(
            cli.evaluate(
                None,
                path,
                rates.models,
                cli.stage_limits(rates),
                client=Responses(post),
                window=window,
                source=cli.source(),
                experiment=cli.D3_NAME,
                batch=b,
                campaign=c,
            )
        )

    with closing(Campaign(p, auth)) as c:
        assert c.scope == "simulation"
        stats = run()
        report = cli.analyze(path)
        assert report["stage"] == "mock" and report["target"] == CALIBRATION
        assert report["planned"] == 12 and report["physical"] == len(sent) == stats["finalized"]
        assert [v for _, v in sent] == [60 * i for i in range(len(sent))]
        assert (
            sum(x["counts"]["successful"] for x in report["models"].values())
            == dict(valid=12, mixed=6, interrupted=2)[case]
        )
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            reasons = [v[0] for v in db.execute("SELECT reason FROM results ORDER BY rowid")]
        events = [
            json.loads(f.read_bytes())[0]
            for f in path.with_name(path.name + ".artifacts").glob("*.json")
        ]
        assert sorted(e["body_sha256"] for e in events) == sorted(k for k, _ in sent)
        if case == "interrupted":
            summary = cli.Incomplete(report).summary
            assert len(sent) == 3 and summary["excluded"] == 1 and summary["unexecuted"] == 9
            assert c.state() == (84, 434955000 + 1500000 + 47592500, "uncertain")
            with pytest.raises(ValueError):
                c.complete()
        else:
            assert cli.check_stage(report, False)
            if case == "mixed":
                assert reasons[:6] == [
                    "stock",
                    "goal_guard",
                    "unfinished",
                    "format",
                    "refusal",
                    "truncated",
                ]
            else:
                assert any(
                    row["excess"] > 0 for v in report["efficiency"].values() for row in v["rows"]
                )
            assert c.state() == (93, 443955000, None)
        state = c.state()
    with closing(Campaign(p, auth)) as c:
        if case == "interrupted":
            with pytest.raises(ValueError):
                run()
        else:
            replay = run()
            assert replay["skipped"] == 12 and replay["finalized"] == 0
            c.complete()
            with pytest.raises(ValueError):
                run()
        assert c.state() == state and len(sent) == stats["finalized"]
        assert c.db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    return dict(stats=stats, report=report, requests=sent, campaign=state, reasons=reasons)


@pytest.mark.parametrize("case", ["valid", "mixed", "interrupted"])
def test_simulated_calibration(tmp_path, case):
    scenario(*prepare(tmp_path), tmp_path / "simulation.sqlite3", case)


@pytest.mark.parametrize("outcome", ["pending", "overrun", "clean"])
def test_restart_boundaries(tmp_path, outcome):
    p, b, rates, spec = prepare(tmp_path)
    auth = Authorization(162, 8000000000, spec.policy)
    r.register(p, spec, spec.approval)
    with closing(Campaign(p, auth)) as c:
        open_stage(c, b, rates, spec)
        first, second, *_ = c.allowed
        cost = c.allowed[first][1]
        assert c.reserve(first, *c.allowed[first])
        if outcome == "overrun":
            assert c.settle(first, "ok", cost + 1) == "overrun"
        elif outcome == "clean":
            c.settle(first, "ok", 1)
    with closing(Campaign(p, auth)) as c:
        if outcome == "clean":
            open_stage(c, b, rates, spec)
            with pytest.raises(ValueError):
                c.reserve(first, *c.allowed[first])
            assert c.reserve(second, *c.allowed[second])
            c.settle(second, "ok", 1)
            assert c.state() == (83, 434955002, None)
        else:
            with pytest.raises(ValueError):
                open_stage(c, b, rates, spec)
            assert c.state() == (
                82,
                434955000 + cost + int(outcome == "overrun"),
                "uncertain" if outcome == "pending" else "overrun",
            )


def test_chain_successor(tmp_path):
    p, b, rates, spec = prepare(tmp_path)
    r.register(p, spec, spec.approval)
    with closing(Campaign(p, Authorization(162, 8000000000, spec.policy))) as c:
        open_stage(c, b, rates, spec)
        for k, v in c.allowed.items():
            assert c.reserve(k, *v)
            c.settle(k, "ok", 1)
        c.complete()
        prefix = [
            c.db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
            for t in ("policy", "resolutions", "stages", "calls")
        ]
        nxt = replace(
            spec,
            stage="hypothetical",
            predecessor=spec.stage,
            manifest="b" * 64,
            protocol="c" * 64,
            history=digest([*prefix, r.registrations(c.db)]),
        )
    r.register(p, nxt, nxt.approval)
    with closing(sqlite3.connect(p)) as db:
        assert r.validate_chain(db, nxt) == []
        with pytest.raises(ValueError):
            r.validate_chain(db, spec)
        with pytest.raises(ValueError), db:
            db.execute("UPDATE calls SET started='changed' WHERE stage=?", (spec.stage,))
            r.validate_chain(db, nxt)


def test_continuation_reuses_frozen_job_order():
    from test_uncertainty_continuation import inputs

    b, plan, rates = inputs()
    protocol = cli.run_protocol(
        cli.D3_NAME,
        b.fingerprint,
        rates.models,
        cli.stage_limits(rates),
        cli.ORIGINAL_SOURCE,
        b,
        True,
    )
    keys = [digest(d) for _, _, d in b.jobs(rates.models, protocol)]
    assert keys == [j[0] for j in plan.jobs]
    assert [
        json.loads(j[1])["cell"] for j in plan.jobs[4:]
    ] == "Q3a Q3a Q1b Q1b Q2a Q2a Q3b Q3b".split()
    assert sum(j[-1] for j in plan.jobs[4:]) == 381825000
    assert sum(j[-1] for j in plan.jobs) == 571195000
