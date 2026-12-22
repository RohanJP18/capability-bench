import asyncio
import hashlib
import json
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

from capability_bench import readiness as cli
from capability_bench.design import IDS, Recipe, compile_batch
from capability_bench.evaluation import recovery, transport
from capability_bench.evaluation.adapters import Failure, Model, Responses
from capability_bench.evaluation.campaign import Authorization, Campaign, Pricing
from capability_bench.evaluation.rate_limiter import Window
from capability_bench.oracles.planning import solve
from capability_bench.randomness import digest

RECIPE = Recipe(design="planning_v1", stage="planning_pilot", master=0)
NAME = "planning-pilot-d2-v1"
RATES = Pricing(
    models=tuple(Model(name=n, input_price=2500, output_price=10000) for n in IDS),
    verified=True,
    source="simulation",
    rpm=1,
    tpm=10000,
)


def test_freeze(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "HOME", tmp_path)
    b = cli.freeze(NAME, RECIPE)
    assert cli.restore(NAME) == b
    with pytest.raises(ValueError):
        compile_batch(RECIPE.model_copy(update={"master": 1}))
    e = cli.estimate(b, RATES)
    assert (e["jobs"], e["structural_units"], e["input_bound"], e["max_nanodollars"]) == (
        12,
        6,
        25944,
        556380000,
    )
    p = tmp_path / "campaign.sqlite3"
    auth = Authorization(162, 8000000000, digest(RATES))
    with closing(Campaign(p, auth, create=True)) as c, c.db:
        c.db.execute("UPDATE policy SET halt='uncertain'")
    before = p.read_bytes()
    monkeypatch.setattr(cli, "access", lambda: pytest.fail("network"))
    monkeypatch.setattr(cli, "authorization", lambda _: auth)
    args = SimpleNamespace(
        operation="planning_pilot", name=NAME, execute=True, approve=cli.approval(b, auth)
    )
    with pytest.raises(ValueError, match="resolution"):
        asyncio.run(cli.launch(args, RATES))
    assert not cli.pilot_ready(b, RATES)
    assert p.read_bytes() == before
    with pytest.raises(ValueError):
        asyncio.run(cli.launch(SimpleNamespace(**(vars(args) | dict(approve="bad"))), RATES))
    assert not (tmp_path / NAME / "live.sqlite3").exists()
    (tmp_path / NAME / "manifest.json").write_text("{}")
    with pytest.raises(ValueError):
        cli.restore(NAME)


def scenario(batch, pricing, dbpath, path, case):
    """Exercise the real serialized scheduler and permit with an in-memory provider."""
    auth = Authorization(162, 8000000000, digest(pricing))
    expected = list(batch.jobs(pricing.models, {}))
    sent = []
    clock = [0.0]

    async def sleep(dt):
        clock[0] += dt

    window = Window(pricing.rpm, pricing.tpm, clock=lambda: clock[0], sleep=sleep)

    async def post(url, body):
        i = len(sent)
        t, m, _ = expected[i]
        assert url == Responses.endpoint
        assert shared.consume(body, pricing)
        assert not shared.consume(body, pricing)
        request = json.loads(body)
        assert request["input"].encode() == t.prompt_bytes()
        assert request["model"] == m.name
        sent.append((hashlib.sha256(body).hexdigest(), clock[0]))
        if case == "interrupted" and i == 2:
            raise Failure(diagnostic="connection_lost")
        solution = solve(t.data.public())["sample"][-1]
        text = json.dumps(solution)
        part = dict(type="output_text", text=text)
        status = "completed"
        if case == "mixed":
            if i == 0:
                part["text"] = '["r01"]'
            if i == 1:
                part["text"] = '["r08"]'
            if i == 2:
                part["text"] = "[]"
            if i == 3:
                part["text"] = "["
            if i == 4:
                part = dict(type="refusal", refusal="declined")
            if i == 5:
                status = "incomplete"
        return 200, dict(
            model=m.name,
            id=f"sim-{i}",
            status=status,
            incomplete_details=dict(reason="max_output_tokens"),
            usage=dict(input_tokens=100, output_tokens=50),
            output=[dict(type="message", role="assistant", content=[part])],
        )

    with closing(Campaign(dbpath, auth)) as shared:
        assert shared.scope == "simulation"
        stats = asyncio.run(
            cli.evaluate(
                None,
                path,
                pricing.models,
                cli.Limits(
                    workers=1,
                    concurrency=1,
                    queue=1,
                    requests=162,
                    budget=8000000000,
                    rpm=pricing.rpm,
                    tpm=pricing.tpm,
                ),
                client=Responses(post),
                window=window,
                source=cli.source(),
                experiment="offline-" + case,
                batch=batch,
                campaign=shared,
            )
        )
        report = cli.analyze(path)
        assert report["stage"] == "mock" and report["target"] == "planning_pilot"
        assert report["physical"] == len(sent) == stats["finalized"]
        assert [v for _, v in sent] == [60 * i for i in range(len(sent))]
        events = [
            json.loads(f.read_bytes())[0]
            for f in path.with_name(path.name + ".artifacts").glob("*.json")
        ]
        assert sorted(e["body_sha256"] for e in events) == sorted(h for h, _ in sent)
        assert (
            sum(m["counts"]["successful"] for m in report["models"].values())
            == {"valid": 12, "mixed": 6, "interrupted": 2}[case]
        )
        if case == "interrupted":
            assert len(sent) == 3 and shared.state()[2] == "uncertain"
            summary = cli.Incomplete(report).summary
            assert summary["diagnostics"] == ["connection_lost"]
            assert summary["unexecuted"] == 9 and summary["excluded"] == 1
            with pytest.raises(ValueError):
                shared.complete()
        else:
            assert cli.check_stage(report, False)
            shared.complete()
            assert shared.state() == (81, 394000000, None)
        with closing(sqlite3.connect(path)) as db:
            reasons = [v[0] for v in db.execute("SELECT reason FROM results ORDER BY rowid")]
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        if case == "mixed":
            assert reasons[:6] == [
                "stock",
                "goal_guard",
                "unfinished",
                "format",
                "refusal",
                "truncated",
            ]
        return dict(
            stats=stats, report=report, requests=sent, campaign=shared.state(), reasons=reasons
        )


@pytest.mark.parametrize("case", ["valid", "mixed", "interrupted"])
def test_simulation(tmp_path, case):
    from test_recovery import synthetic

    batch = compile_batch(RECIPE)
    p, _ = synthetic(tmp_path)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE policy SET binding=?", (digest(RATES),))
        approval = recovery.decision(db, batch.fingerprint)
    recovery.rehearse(p, batch.fingerprint, approval)
    scenario(batch, RATES, p, tmp_path / "simulation.sqlite3", case)


def test_diagnostics(monkeypatch, capsys):
    def reject(args):
        raise Failure(diagnostic="untrusted-secret")

    monkeypatch.setattr(cli, "dispatch", reject)
    with pytest.raises(SystemExit):
        cli.main(["planning_pilot", NAME])
    err = capsys.readouterr().err
    assert "untrusted" not in err and "unknown_transport_failure" in err

    async def post(url, body):
        return 429, {"reason": "unsafe"}

    with pytest.raises(Failure) as exc:
        asyncio.run(Responses(post).generate("hello", RATES.models[0]))
    assert exc.value.kind == "uncertain" and exc.value.diagnostic == "provider_rate_limit"
    with pytest.raises(Failure):
        asyncio.run(
            transport.AuthorizedPost(SimpleNamespace(scope="simulation"), RATES)(
                Responses.endpoint, b""
            )
        )


def test_cli_incomplete(monkeypatch, capsys):
    def reject(_):
        raise cli.Incomplete(
            dict(
                physical=1,
                halt="unknown",
                diagnostics={"connection_lost": 1, "untrusted-secret": 1},
                models={
                    "a": {
                        "counts": dict(
                            planned=12, scored=0, successful=0, excluded=1, unexecuted=11
                        )
                    }
                },
            )
        )

    monkeypatch.setattr(cli, "dispatch", reject)
    with pytest.raises(SystemExit) as exc:
        cli.main(["planning_pilot", NAME])
    assert exc.value.code == 2
    data = json.loads(capsys.readouterr().err)
    assert data["diagnostics"] == ["connection_lost"] and data["unexecuted"] == 11
    assert not data["automatic_retry_allowed"]
