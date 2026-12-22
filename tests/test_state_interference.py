"""D.4 rehearsals. All writes go to isolated copies. Owner-format data is simulated."""

import asyncio
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from capability_bench import readiness as cli
from capability_bench.design import D4_DESIGN, INTERFERENCE, Recipe, compile_batch
from capability_bench.evaluation import recovery as r
from capability_bench.evaluation import scheduler, transport
from capability_bench.evaluation.adapters import Responses
from capability_bench.evaluation.campaign import Authorization, Campaign
from capability_bench.evaluation.rate_limiter import Window
from capability_bench.probes import verify
from capability_bench.randomness import digest

ORIGINAL = cli.ROOT / "results/m7a-v1/private"
DEV = cli.ROOT / "results/m7d4-v1/proposed_discovery"
RECIPE = Recipe(stage=INTERFERENCE, design=D4_DESIGN, master=0)
RATES = cli.Pricing.model_validate_json((ORIGINAL / "pricing-b2.json").read_bytes())
AUTH = Authorization(162, 8_000_000_000, digest(RATES))


def independent(raw):
    state = dict(raw["initial"])
    for o in raw["operations"]:
        x, y = o["target"], o["operand"]
        operand = state[y] if type(y) is str else y
        state[x] = operand if o["op"][:3] == "SET" else state[x] + operand
    return state


def test_public_grading():
    for t in compile_batch(RECIPE).tasks:
        data = json.loads(t.prompt_bytes())
        assert set(data) == {"instructions", "initial", "operations"}
        expected = independent(data)
        private = json.loads((DEV / "private" / (t.config.id + ".json")).read_bytes())
        assert expected == private["certificate"]["witness"]
        assert verify(t.data, json.dumps(dict(reversed(expected.items())), indent=2)).reward == 1
        for k, v in expected.items():
            for x in (v + 1, True, str(v), float(v)):
                result = verify(t.data, json.dumps(expected | {k: x}))
                assert not result.reward and result.format_valid == (type(x) is int)
        for bad in (
            "",
            "{",
            "null",
            "[]",
            "{}",
            json.dumps(expected | {"extra": 0}),
            json.dumps(expected)[:-1] + ',"E1.1":0}',
            json.dumps(dict(t.data.initial)),
        ):
            assert not verify(t.data, bad).reward


def immutable(path):
    assert all(
        not q.exists() or q.stat().st_size == 0
        for q in (Path(str(path) + "-journal"), Path(str(path) + "-wal"))
    )
    return sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)


def history(c):
    return [
        c.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
        for table in (
            "policy",
            "stages",
            "calls",
            "resolutions",
            "stage_authorizations",
            "uncertainty_resolutions",
        )
    ]


@pytest.fixture
def rehearsal(tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("No live access")

    monkeypatch.setattr(transport.http.client, "HTTPSConnection", deny)
    monkeypatch.setattr(cli, "authorization", deny)
    monkeypatch.setattr(cli, "access", deny)
    home = tmp_path / "offline-only"
    home.mkdir()
    monkeypatch.setattr(cli, "HOME", home)
    campaign = home / "campaign.sqlite3"
    assert campaign.resolve().is_relative_to(tmp_path) and not campaign.exists()
    with (
        closing(immutable(cli.ROOT / "results/m7d5-v1/baseline.sqlite3")) as src,
        closing(sqlite3.connect(campaign)) as dst,
    ):
        # Rebuild the exact unregistered D.4 fixture without operating on the owner DB.
        assert not src.execute("SELECT * FROM calls WHERE stage=?", (INTERFERENCE,)).fetchall()
        for name, sql in src.execute("SELECT name,sql FROM sqlite_master WHERE type='table'"):
            dst.execute(sql)
            for row in src.execute("SELECT * FROM " + name + " ORDER BY rowid"):
                if name in ("stages", "stage_authorizations") and row[0] == INTERFERENCE:
                    continue
                dst.execute(
                    "INSERT INTO " + name + " VALUES(" + ",".join("?" * len(row)) + ")", row
                )
        for (sql,) in src.execute("SELECT sql FROM sqlite_master WHERE type='trigger'"):
            dst.execute(sql)
        dst.commit()
        prior = history(src)
        for i in (1, 4):
            prior[i] = [row for row in prior[i] if row[0] != INTERFERENCE]
        assert history(dst) == prior and len(prior[2]) == 93
        assert sum(row[4] for row in prior[2]) == 660637500
        assert sorted(row[4] for row in prior[2] if row[2] == "uncertain") == [47592500, 53760000]
    Path(str(campaign) + ".lease").touch()
    b = cli.freeze(cli.D4_NAME, RECIPE)
    spec = cli.successor(b, RATES, cli.D4_NAME)
    assert not cli.inspect_successor(spec)["registered"]
    path = cli.directory(cli.D4_NAME) / "live.sqlite3"
    yield campaign, b, spec, path
    with closing(immutable(campaign)) as db:
        after = history(db)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert after[0][0][:3] == prior[0][0][:3]
        assert all(now[: len(old)] == old for now, old in zip(after[1:], prior[1:], strict=True))


def test_cli_offline_transport(rehearsal, monkeypatch, capsys):
    from capability_bench.evaluation import campaign as account

    campaign, b, spec, path = rehearsal
    # The only access receipt in this test is synthetic and written inside tmp_path.
    (campaign.parent / "access.json").write_text(
        json.dumps({"binding": AUTH.binding, "models": cli.IDS})
    )
    monkeypatch.setattr(cli, "authorization", lambda _: AUTH)
    monkeypatch.setattr(account, "authorization", lambda _: AUTH)
    seen = []

    def exchange(method, route, body=None):
        seen.append((method, route))
        if method == "GET":
            return 200, dict(id=route.split("/")[-1])
        assert method == "POST" and route == "/v1/responses"
        request = json.loads(body)
        answer = independent(json.loads(request["input"]))
        return 200, dict(
            id="mock",
            model=request["model"],
            status="completed",
            usage={"input_tokens": 100, "output_tokens": 50},
            output=[
                dict(
                    type="message",
                    role="assistant",
                    content=[dict(type="output_text", text=json.dumps(answer))],
                )
            ],
        )

    monkeypatch.setattr(transport, "exchange", exchange)
    monkeypatch.setattr(cli, "access", transport.access)
    clock = [0.0]

    async def advance(n):
        clock[0] += n

    monkeypatch.setattr(
        scheduler, "Window", lambda a, b: Window(a, b, clock=lambda: clock[0], sleep=advance)
    )

    def command(op, *args):
        cli.main([op, cli.D4_NAME, "--pricing", str(ORIGINAL / "pricing-b2.json"), *args])
        return json.loads(capsys.readouterr().out)

    report = command("readiness")
    assert not report["registered"] and report["successor_approval"] == spec.approval
    with pytest.raises(SystemExit):
        command(INTERFERENCE, "--execute", "--approve", spec.paid)
    assert not seen and not path.exists()
    assert command("register", "--execute", "--approve", spec.approval)["registered"]
    with pytest.raises(SystemExit):
        command(INTERFERENCE, "--execute", "--approve", spec.approval)
    assert not seen and not path.exists()
    assert command(INTERFERENCE, "--execute", "--approve", spec.paid)["campaign"] == [
        101,
        666637500,
        None,
    ]
    assert seen == [("GET", "/v1/models/" + m) for m in cli.IDS] + [("POST", "/v1/responses")] * 8
    assert command("analyze", "--live-results")["physical"] == 8
    with pytest.raises(SystemExit):
        command("resume", "--execute", "--approve", spec.paid)
    assert len(seen) == 10


def test_atomic_stage_limit(rehearsal):
    campaign, b, spec, _ = rehearsal
    short = replace(spec, cap=spec.cap - 1)
    # An underfunded registration cannot admit even the first job.
    r.register(campaign, short, short.approval)
    with closing(Campaign(campaign, AUTH)) as c:
        c.authorize_successor(short, short.paid)
        protocol = cli.run_protocol(
            cli.D4_NAME, b.fingerprint, RATES.models, cli.stage_limits(RATES), spec.source, b, True
        )
        with pytest.raises(ValueError, match="workload mismatch"):
            c.start(
                spec.stage,
                spec.protocol,
                manifest=spec.manifest,
                protocol=protocol,
                planned=list(b.jobs(RATES.models, protocol)),
            )
        assert c.state() == (93, 660637500, None)


def test_exact_admission_race(rehearsal):
    from concurrent.futures import ThreadPoolExecutor

    campaign, b, spec, _ = rehearsal
    r.register(campaign, spec, spec.approval)
    with closing(Campaign(campaign, AUTH)) as c:
        c.authorize_successor(spec, spec.paid)
        protocol = cli.run_protocol(
            cli.D4_NAME, b.fingerprint, RATES.models, cli.stage_limits(RATES), spec.source, b, True
        )
        c.start(
            spec.stage,
            spec.protocol,
            manifest=spec.manifest,
            protocol=protocol,
            planned=list(b.jobs(RATES.models, protocol)),
        )
        first, *rest = c.allowed

        def attempt(_):
            try:
                return c.reserve(first, *c.allowed[first])
            except ValueError:
                return False

        with ThreadPoolExecutor(4) as pool:
            assert sum(pool.map(attempt, range(8))) == 1
        c.settle(first, "ok", c.allowed[first][1])
        for key in rest:
            assert c.reserve(key, *c.allowed[key])
            c.settle(key, "ok", c.allowed[key][1])
        assert c.state() == (101, 660637500 + spec.cap, None)
        assert not c.reserve(("extra", 0, 0), *c.allowed[first])
        assert c.state()[2] == "stage_exhausted"


def test_windows_writer_and_corrupt_snapshot(rehearsal):
    import sys

    campaign, _, spec, _ = rehearsal
    if sys.platform == "win32":
        with closing(sqlite3.connect(campaign)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            with pytest.raises(ValueError):
                cli.inspect_successor(spec)
    with closing(sqlite3.connect(campaign)) as db, db:
        db.execute("UPDATE calls SET accounted=accounted+1 WHERE rowid=1")
        with pytest.raises(ValueError):
            # Direct logical validation on the copy, then roll back before teardown.
            r.validate_chain(db, spec, new=True)
        db.rollback()


def test_register_and_admission(rehearsal):
    campaign, b, spec, path = rehearsal
    with pytest.raises(ValueError):
        r.register(campaign, spec, spec.paid)
    wrong = replace(spec, history="0" * 64)
    with pytest.raises(ValueError):
        r.register(campaign, wrong, wrong.approval)
    with closing(Campaign(campaign, AUTH)) as c:
        with pytest.raises(sqlite3.OperationalError):
            r.register(campaign, spec, spec.approval)
    r.register(campaign, spec, spec.approval)
    assert cli.inspect_successor(spec)["registered"]
    with pytest.raises(ValueError):
        r.register(campaign, spec, spec.approval)
    with closing(Campaign(campaign, AUTH)) as c:
        with pytest.raises(ValueError):
            c.authorize_successor(spec, spec.approval)
        c.authorize_successor(spec, spec.paid)
        protocol = cli.run_protocol(
            cli.D4_NAME, b.fingerprint, RATES.models, cli.stage_limits(RATES), spec.source, b, True
        )
        jobs = list(b.jobs(RATES.models, protocol))

        def start(rows):
            c.start(
                spec.stage, spec.protocol, manifest=b.fingerprint, protocol=protocol, planned=rows
            )

        for invalid in (jobs[:-1], jobs[::-1], jobs + [jobs[0]], jobs[:-1] + jobs[:1]):
            with pytest.raises(ValueError):
                start(invalid)
        start(jobs)
        k = next(iter(c.allowed))
        tokens, cost, binding = c.allowed[k]
        with pytest.raises(ValueError):
            c.reserve(k, tokens, cost - 1, binding)
        assert c.reserve(k, tokens, cost, binding)
        with pytest.raises(ValueError):
            c.reserve(k, tokens, cost, binding)
        assert c.state() == (94, 660637500 + cost, None)


@pytest.mark.parametrize(
    "case",
    [
        "correct",
        "value",
        "format",
        "truncated",
        "refusal",
        "infrastructure",
        "restart",
        "uncertain",
    ],
)
def test_scenarios(rehearsal, case, monkeypatch):
    campaign, b, spec, path = rehearsal
    r.register(campaign, spec, spec.approval)
    protocol = cli.run_protocol(
        cli.D4_NAME, b.fingerprint, RATES.models, cli.stage_limits(RATES), spec.source, b, True
    )
    jobs = list(b.jobs(RATES.models, protocol))
    bound = cli._jobs(b, RATES, protocol, spec)
    assert [m.name for _, m, _ in jobs] == [RATES.models[i].name for i in (0, 1, 1, 0, 0, 1, 1, 0)]
    assert len({j[0] for j in bound}) == 8 and sum(j[-1] for j in bound) == 430110000
    sent = []
    clock = [0.0]

    async def wait(t):
        clock[0] += t

    async def post(url, body):
        i = len(sent)
        task, model, desc = jobs[i]
        assert desc["attempt"] == 0 and url == Responses.endpoint
        assert c.consume(body, RATES) and not c.consume(body, RATES)
        assert hashlib.sha256(body).hexdigest() == bound[i][2]
        request = json.loads(body)
        assert request == dict(
            model=model.name,
            input=task.prompt_bytes().decode(),
            store=False,
            reasoning={"effort": "medium"},
            max_output_tokens=4096,
            service_tier="default",
        )
        sent.append((bound[i][0], clock[0]))
        if case == "infrastructure" and i == 2:
            return 401, {}
        if case == "uncertain" and i in (2, 5):
            raise TimeoutError
        answer = independent(json.loads(request["input"]))
        if case == "value" and i == 2:
            answer["E3.1"] += 1
        text = "{" if case == "format" and i == 2 else json.dumps(answer)
        content = dict(type="output_text", text=text)
        if case == "refusal" and i == 2:
            content = dict(type="refusal", refusal="declined")
        status = "incomplete" if case == "truncated" and i == 2 else "completed"
        return 200, dict(
            id=f"mock-{i}",
            model=model.name,
            status=status,
            incomplete_details={"reason": "max_output_tokens"},
            usage=dict(input_tokens=100, output_tokens=50),
            output=[dict(type="message", role="assistant", content=[content])],
        )

    def run(cont=None):
        if cont is None:
            c.authorize_successor(spec, spec.paid)
        window = Window(1, 10000, clock=lambda: clock[0], sleep=wait)
        return asyncio.run(
            cli.evaluate(
                None,
                path,
                RATES.models,
                cli.stage_limits(RATES),
                client=Responses(post),
                window=window,
                source=cli.source(),
                experiment=cli.D4_NAME,
                batch=b,
                campaign=c,
            )
        )

    original = scheduler.Engine.run_one

    async def pause(engine, *args):
        await original(engine, *args)
        if len(sent) == 3:
            engine.stop = True

    if case == "restart":
        with monkeypatch.context() as patch, closing(Campaign(campaign, AUTH)) as c:
            patch.setattr(scheduler.Engine, "run_one", pause)
            assert run()["finalized"] == 3
    with closing(Campaign(campaign, AUTH)) as c:
        stats = run()
        if case not in ("infrastructure", "uncertain"):
            assert len(sent) == 8 and stats["unexecuted"] == 0
            assert stats["skipped"] == (3 if case == "restart" else 0)
            with pytest.raises(ValueError):
                c.reserve((bound[-1][0], 0, 0), bound[-1][-2], bound[-1][-1])
            c.complete()
            assert c.state() == (101, 666637500, None)
        else:
            assert len(sent) == 3 and c.state()[2] == (
                "auth" if case == "infrastructure" else "uncertain"
            )
    excluded = []
    if case == "uncertain":
        for n in (3, 6):
            proposal = cli.interference_incident(RATES)
            assert proposal["recorded_attempts"] == n and proposal["remaining"] == [
                j[0] for j in bound[n:]
            ]
            assert proposal["retained"] == bound[n - 1][-1]
            plan = r.Continuation(
                spec,
                spec.source,
                "owner",
                bound,
                3,
                proposal["original_history"],
                proposal["original_experiment"],
            )
            with closing(immutable(campaign)) as db, closing(immutable(path)) as exp:
                event, pending, _, _ = plan.inspect(db, exp, path)
                assert pending and event.job == bound[n - 1][0]
            excluded.append(event.job)
            backup = campaign.parent / f"backup-{n}"
            assert r.acknowledge(campaign, path, plan, event.approval, backup) == event
            with pytest.raises(ValueError):
                r.acknowledge(campaign, path, plan, event.approval, backup)
            with closing(Campaign(campaign, AUTH)) as c:
                c.authorize_continuation(plan, path, event.paid)
                stats = run(plan)
                assert stats["skipped"] == n
                if n == 6:
                    assert len(sent) == 8
                    c.complete()
                    assert c.state() == (
                        101,
                        660637500 + 6 * 750000 + bound[2][-1] + bound[5][-1],
                        None,
                    )
    assert len(set(j[0] for j in sent)) == len(sent)
    if case not in ("uncertain", "restart"):
        assert all(v[1] == 60 * i for i, v in enumerate(sent))
    with closing(immutable(path)) as db:
        results = db.execute("SELECT reward,reason FROM results ORDER BY rowid").fetchall()
        assert len(results) == len(sent)
        if case in ("value", "format", "truncated", "refusal"):
            assert results[2] == (0, "state_mismatch" if case == "value" else case)
        if case == "uncertain":
            assert results[2] == results[5] == (None, "uncertain")
        if case == "infrastructure":
            assert results[2][0] is None
    summary = cli.analyze(path, acknowledged=excluded, sealed=bool(excluded))
    assert summary["physical"] == len(sent)
    print("MOCK", case, len(sent), results, stats, flush=True)
