"""ADR-023 uses the offline interrupted fixture only, never a real transport."""

import asyncio
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace
from functools import cache

import pytest

from capability_bench import readiness as cli
from capability_bench.evaluation import recovery as r
from capability_bench.evaluation.adapters import Failure, Responses
from capability_bench.evaluation.campaign import Authorization, Campaign
from capability_bench.evaluation.rate_limiter import Window
from capability_bench.oracles.planning import solve

BASE = cli.RECOVERY_ROOT / "validation" / "original"
FROZEN = cli.RECOVERY_ROOT / "before" / "results" / "m7a-v1" / "private"


@cache
def inputs():
    from unittest.mock import patch

    pricing = cli.Pricing.model_validate_json((FROZEN / "pricing-b2.json").read_bytes())
    with patch.object(cli, "HOME", FROZEN):
        b, plan = cli.continuation_plan(cli.D3_NAME, pricing, "simulation")
    return b, plan, pricing


def fixture(root):
    b, plan, rates = inputs()
    folder = root / "copy"
    shutil.copytree(BASE, folder, ignore=shutil.ignore_patterns("*-wal", "*-shm", "*.lease"))
    p = folder / "campaign.copy.sqlite3"
    exp = folder / "live.sqlite3"
    return p, exp, b, plan, rates


def inspect(data):
    p, path, _, plan, _ = data
    return cli.review_incident(p, path, plan)


def resolve(data, backup="backup"):
    p, path, _, plan, _ = data
    return r.acknowledge(p, path, plan, inspect(data)["recovery_approval"], p.parent / backup)


def history(p, exp):
    with closing(r.readonly(p)) as db, closing(r.readonly(exp)) as run:
        return [
            [*db.execute("SELECT * FROM calls ORDER BY rowid LIMIT 85")],
            [*db.execute("SELECT * FROM resolutions")],
            r.registrations(db),
            [*db.execute("SELECT * FROM stages WHERE name!=?", (cli.CALIBRATION,))],
            *[
                run.execute(f"SELECT * FROM {t} ORDER BY rowid LIMIT 4").fetchall()
                for t in ("jobs", "attempts", "results")
            ],
            [
                hashlib.sha256(
                    (exp.with_name(exp.name + ".artifacts") / (k + ".json")).read_bytes()
                ).hexdigest()
                for (k,) in run.execute("SELECT id FROM jobs ORDER BY rowid LIMIT 4")
            ],
        ]


def execute(data, decision, sent, *, fail=None, maximum=False, mixed=False):
    p, path, b, plan, rates = data
    start = len(sent) + 4
    clock = [0.0]

    async def sleep(seconds):
        clock[0] += seconds

    async def post(url, body):
        job = plan.jobs[4 + len(sent)]
        raw = json.loads(body)
        assert url == Responses.endpoint
        assert hashlib.sha256(body).hexdigest() == job[2] and raw["model"] == job[3]
        assert job[0] not in sent
        sent.append(job[0])
        if len(sent) == fail:
            raise Failure(diagnostic="request_timeout")
        problem = json.loads(raw["input"].splitlines()[-1])
        answer = solve(problem)["optimal"]
        if mixed and len(sent) == 1:
            answer = []
        return 200, dict(
            id="offline",
            model=raw["model"],
            status="completed",
            usage=dict(
                input_tokens=job[4] - 4096 if maximum else 100,
                output_tokens=4096 if maximum else 50,
            ),
            output=[
                dict(
                    type="message",
                    role="assistant",
                    content=[dict(type="output_text", text=json.dumps(answer))],
                )
            ],
        )

    # Exercise permit consumption just as AuthorizedPost does, without HTTP.
    from unittest.mock import patch

    original = Campaign.authorize_continuation

    def link(c, *args):
        original(c, *args)
        active.append(c)

    active = []

    async def permit(url, body):
        assert active[0].consume(body, rates)
        assert not active[0].consume(body, rates)
        return await post(url, body)

    with patch.object(Campaign, "authorize_continuation", link):
        out = asyncio.run(
            cli.continue_stage(
                p,
                path,
                b,
                plan,
                rates,
                decision,
                mock=Responses(permit),
                window=Window(1, 10000, clock=lambda: clock[0], sleep=sleep),
            )
        )
    assert out["stats"]["skipped"] == start
    return out


def verify_copy(data, sent, n):
    p, exp, _, plan, _ = data
    assert history(p, exp) == history(BASE / "campaign.copy.sqlite3", BASE / "live.sqlite3")
    assert sent == [j[0] for j in plan.jobs[4 : 4 + n]]
    with closing(r.readonly(p)) as db, closing(r.readonly(exp)) as run:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert run.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("SELECT count(*) FROM calls").fetchone() == (85 + n,)
        assert run.execute("SELECT count(*) FROM attempts").fetchone() == (4 + n,)
        assert run.execute(
            "SELECT reward FROM results WHERE job=?", (plan.jobs[3][0],)
        ).fetchone() == (None,)
        assert [
            json.loads(k)[0]
            for (k,) in db.execute(
                "SELECT id FROM calls WHERE stage=? ORDER BY rowid", (plan.spec.stage,)
            )
        ] == [j[0] for j in plan.jobs[: 4 + n]]
        assert [x[0] for x in run.execute("SELECT job FROM attempts ORDER BY rowid")] == [
            j[0] for j in plan.jobs[: 4 + n]
        ]
        for key, sha in run.execute("SELECT job,artifact FROM results"):
            assert (
                hashlib.sha256(
                    (exp.with_name(exp.name + ".artifacts") / (key + ".json")).read_bytes()
                ).hexdigest()
                == sha
            )


@pytest.mark.parametrize("maximum,mixed", [(True, False), (False, True)])
def test_full_eight(tmp_path, maximum, mixed):
    data = fixture(tmp_path)
    p, path, _, plan, _ = data
    before = history(p, path)
    review = inspect(data)
    assert (review["exposure"], review["remaining_count"], review["remaining_cap"]) == (
        506322500,
        8,
        381825000,
    )
    event = resolve(data)
    assert event.retained == 47592500
    assert history(p, path) == before
    assert inspect(data)["exposure"] == 506322500
    sent = []
    out = execute(data, event.paid, sent, maximum=maximum, mixed=mixed)
    assert out["campaign"] == (93, 888147500 if maximum else 512322500, None)
    assert out["scored"] == 11 and len(out["excluded"]) == 1
    verify_copy(data, sent, 8)
    report = cli.analyze(path, acknowledged=out["excluded"], sealed=True)
    assert report["finished_with_exclusions"] and report["recorded_halt"] == "uncertain"
    assert sum(m["counts"]["successful"] for m in report["models"].values()) == 11 - int(mixed)
    with pytest.raises(ValueError):
        execute(data, event.paid, sent)
    assert len(sent) == 8


def test_repeat_incident(tmp_path):
    data = fixture(tmp_path)
    first = resolve(data)
    sent = []
    with pytest.raises(cli.Incomplete):
        execute(data, first.paid, sent, fail=3)
    verify_copy(data, sent, 3)
    report = inspect(data)
    assert report["pending"] and report["remaining_count"] == 5
    assert report["exposure"] == 506322500 + 1500000 + 47082500
    with pytest.raises(ValueError):
        execute(data, first.paid, sent)
    second = resolve(data, "second")
    assert second.paid != first.paid
    with pytest.raises(ValueError):
        execute(data, first.paid, sent)
    out = execute(data, second.paid, sent)
    assert len(out["excluded"]) == 2 and out["scored"] == 10
    verify_copy(data, sent, 8)


@pytest.mark.parametrize(
    "case",
    ["campaign", "reward", "missing", "response", "orphan", "descriptor", "binding", "price"],
)
def test_drift_rejected(tmp_path, case):
    data = fixture(tmp_path)
    p, path, _, plan, _ = data
    root = path.with_name(path.name + ".artifacts")
    if case == "response":
        next(root.glob("*.json")).write_text("[]")
    elif case == "orphan":
        (root / (plan.jobs[4][0] + ".json")).write_text("[]")
    else:
        sql = {
            "campaign": "UPDATE calls SET accounted=1 WHERE status='uncertain'",
            "reward": "UPDATE results SET reward=0 WHERE reward=1",
            "missing": "DELETE FROM attempts WHERE status='uncertain'",
            "descriptor": "UPDATE jobs SET descriptor='{}'",
            "binding": "UPDATE stages SET fingerprint='wrong' WHERE name='planning_pilot'",
            "price": "UPDATE policy SET binding='changed'",
        }
        with (
            closing(sqlite3.connect(p if case in ("campaign", "binding", "price") else path)) as db,
            db,
        ):
            db.execute(sql[case])
    with pytest.raises(ValueError):
        inspect(data)


def test_scope_and_restart(tmp_path):
    data = fixture(tmp_path)
    p, path, b, plan, rates = data
    first = inspect(data)
    with pytest.raises(ValueError):
        r.acknowledge(p, path, plan, first["continuation_approval"], tmp_path / "bad")
    with pytest.raises(ValueError):
        r.acknowledge(
            p, path, replace(plan, scope="owner"), first["recovery_approval"], tmp_path / "bad"
        )
    event = resolve(data)
    with pytest.raises(ValueError):
        execute(data, event.approval, [])
    with pytest.raises(ValueError):
        execute((p, path, b, replace(plan, revision="stale"), rates), event.paid, [])
    with closing(Campaign(p, Authorization(162, 8000000000, plan.spec.policy))) as c:
        c.authorize_continuation(plan, path, event.paid)
        assert c.resumed_at == 4
    assert inspect(data)["remaining_count"] == 8
    assert inspect(data)["continuation_approval"] == event.paid


def test_clean_partial_restart(tmp_path):
    from unittest.mock import patch

    from capability_bench.evaluation import scheduler

    data = fixture(tmp_path)
    decision = resolve(data)
    sent = []
    original = scheduler.Engine.run_one

    async def partial(self, *args):
        await original(self, *args)
        if len(sent) == 2:
            self.stop = True

    with patch.object(scheduler.Engine, "run_one", partial), pytest.raises(cli.Incomplete):
        execute(data, decision.paid, sent)
    review = inspect(data)
    assert review["remaining_count"] == 6 and not review["pending"]
    assert review["continuation_approval"] == decision.paid
    out = execute(data, decision.paid, sent)
    assert out["stats"]["skipped"] == 6 and out["stats"]["finalized"] == 6
    verify_copy(data, sent, 8)


def test_crash_before_physical_reservation(tmp_path):
    data = fixture(tmp_path)
    p, path, _, plan, _ = data
    event = resolve(data)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("INSERT INTO jobs VALUES(?,?,'running','fixture','fixture')", plan.jobs[4][:2])
    sent = []
    execute(data, event.paid, sent)
    verify_copy(data, sent, 8)


def test_partial_physical_write_stops(tmp_path):
    data = fixture(tmp_path)
    p, path, _, plan, _ = data
    event = resolve(data)
    with closing(sqlite3.connect(p)) as db, db:
        key, _, _, _, tokens, cost = plan.jobs[4]
        db.execute(
            """INSERT INTO calls VALUES(?,?,'pending',?,?,?,'fixture',NULL,NULL)""",
            (r.encode((key, 0, 0)), plan.spec.stage, cost, cost, tokens),
        )
    with pytest.raises(ValueError):
        inspect(data)
    sent = []
    with pytest.raises(ValueError):
        execute(data, event.paid, sent)
    assert sent == []
    with closing(r.readonly(p)) as db:
        assert db.execute("SELECT status,accounted FROM calls ORDER BY rowid DESC").fetchone() == (
            "uncertain",
            cost,
        )
