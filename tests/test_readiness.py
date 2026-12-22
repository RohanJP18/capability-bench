import asyncio
import json
from types import SimpleNamespace

import pytest

from capability_bench import readiness as cli
from capability_bench.analysis.readiness import analyze, planned, summarize_plan
from capability_bench.design import IDS, Recipe, compile_batch
from capability_bench.evaluation import transport
from capability_bench.evaluation.adapters import Model, Reply
from capability_bench.evaluation.campaign import Pricing
from capability_bench.randomness import digest

pricing = Pricing(
    models=tuple(Model(name=m, input_price=1, output_price=2) for m in IDS),
    verified=True,
    source="simulated",
    rpm=100,
    tpm=1000000,
)


@pytest.fixture(autouse=True)
def sandbox(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "HOME", tmp_path / "local")

    def denied(*args, **kwargs):
        raise AssertionError("Unexpected HTTP")

    monkeypatch.setattr(transport.http.client, "HTTPSConnection", denied)
    monkeypatch.delenv("CAPABILITY_BENCH_LIVE", raising=False)


def recipe(design, stage="development", master=70231):
    return Recipe(design=design, stage=stage, master=master)


@pytest.mark.parametrize(
    "design",
    ["screen", "INV", "MFT", "DIR", "connectivity", "horizon", "reversibility", "explicit"],
)
def test_execute_all(design):
    batch = cli.freeze("test", recipe(design))
    estimate = cli.estimate(batch, pricing)
    metrics = asyncio.run(cli.simulate("test", pricing))
    assert metrics["finalized"] == estimate["jobs"] == metrics["planned"]
    report = analyze(cli.directory("test") / "simulation.sqlite3")
    assert report["physical"] <= estimate["maximum_requests"]
    assert report["stage"] == "mock" and report["pass_at_k"] is None
    for row in report["models"].values():
        assert row["counts"]["attempted"] == estimate["jobs"] // 2
        assert row["planned_contrasts"] == row["pair_coverage"]
    if design == "screen":
        assert report["physical"] == 36
        assert asyncio.run(cli.simulate("test", pricing))["skipped"] == 36
    if design == "INV":
        assert len(report["models"][IDS[0]]["lineage_means"]) == 9


def test_interference_freeze_and_limits():
    spec = recipe("state_interference_v1", cli.INTERFERENCE, 0)
    rates = Pricing.model_validate_json(
        (cli.ROOT / "results/m7a-v1/private/pricing-b2.json").read_bytes()
    )
    with pytest.raises(ValueError):
        cli.freeze("wrong", spec)
    b = cli.freeze(cli.D4_NAME, spec)
    assert b == cli.restore(cli.D4_NAME)
    plan = cli.estimate(b, rates)
    assert [
        plan[k]
        for k in (
            "jobs",
            "maximum_requests",
            "structural_units",
            "input_bound",
            "output_bound",
            "max_tokens_per_request",
            "max_nanodollars",
        )
    ] == [8, 8, 4, 40972, 32768, 9234, 430110000]
    s = cli.successor(b, rates, cli.D4_NAME)
    assert s.predecessor == cli.CALIBRATION and s.approval != s.paid
    for bad in [dict(rpm=2), dict(tpm=9999)]:
        with pytest.raises(ValueError):
            cli.successor(b, rates.model_copy(update=bad), cli.D4_NAME)
    with pytest.raises(ValueError):
        cli.successor(b, rates, cli.D3_NAME)
    with pytest.raises(FileExistsError):
        cli.freeze(cli.D4_NAME, spec)
    (cli.directory(cli.D4_NAME) / "manifest.json").write_text("{}")
    with pytest.raises(ValueError):
        cli.restore(cli.D4_NAME)


def test_quiescent_evidence(tmp_path):
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    path = tmp_path / "copy.sqlite3"
    lease = Path(str(path) + ".lease")
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE a(k)")
    lease.touch()
    wal = Path(str(path) + "-wal")
    wal.touch()
    with cli._snapshot(path) as db:
        with pytest.raises(sqlite3.OperationalError):
            db.execute("INSERT INTO a VALUES(1)")
    with closing(sqlite3.connect(lease)) as db:
        db.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError), cli._snapshot(path):
            pytest.fail("Inspection raced writer")
    with pytest.raises(ValueError, match="changed"), cli._snapshot(path):
        wal.rename(tmp_path / "old")
        wal.touch()
    wal.write_bytes(b"not empty")
    with pytest.raises(ValueError), cli._snapshot(path):
        pytest.fail("Nonempty WAL")


def test_manifest_integrity():
    cli.freeze("screen", recipe("screen", "screening"))
    with pytest.raises(ValueError, match="overlap"):
        cli.freeze("bad", recipe("held-state", "confirmation"), "screen")
    held = cli.freeze("held", recipe("held-state", "confirmation", 70232), "screen")
    assert len(held.tasks) == 4 and {t.config.id for t in held.tasks} == {"S2", "S3"}
    (cli.directory("screen") / "manifest.json").write_text("{}")
    with pytest.raises(ValueError):
        cli.restore("screen")
    with pytest.raises(ValueError):
        cli.directory("../results")


def test_exclusions():
    b = compile_batch(recipe("INV"))
    protocol = dict(
        plan=b.manifest,
        manifest=b.fingerprint,
        stage="mock",
        target="development",
        models=[m.model_dump() for m in pricing.models],
    )
    jobs = list(planned(protocol))
    rows = {k: dict(attempted=True, reward=1, reason="success") for k, d in jobs[:4]}
    rows[jobs[0][0]] = dict(attempted=True, reward=None, reason="uncertain")
    rows[jobs[2][0]] = dict(attempted=True, reward=0, reason="truncated")
    summary = summarize_plan(protocol, rows)
    first = summary["models"][IDS[0]]
    assert first["counts"] == dict(
        planned=18, attempted=2, scored=1, successful=0, excluded=1, unexecuted=16
    )
    assert first["pair_coverage"] == 0 and first["planned_contrasts"] == 9
    assert summary["models"][IDS[1]]["pair_coverage"] == 1


def test_simulated_live(tmp_path, monkeypatch):
    smoke = cli.freeze("smoke", recipe("smoke", "smoke"))
    screen = cli.freeze("screen", recipe("screen", "screening"))
    config = tmp_path / "prices.json"
    config.write_text(pricing.model_dump_json())

    def op(operation, name, approval=None):
        return cli.dispatch(
            SimpleNamespace(
                operation=operation, name=name, pricing=config, execute=True, approve=approval
            )
        )

    with pytest.raises(ValueError):
        op("init", "smoke", digest(pricing))
    for k, v in dict(
        LIVE="1", BUDGET_USD="1", MAX_REQUESTS="38", OPENAI_API_KEY="simulated-token"
    ).items():
        monkeypatch.setenv("CAPABILITY_BENCH_" + k, v)
    calls = []

    def exchange(method, path, body=None):
        if method == "GET":
            return 200, {"id": path.rsplit("/", 1)[-1]}
        payload = json.loads(body)
        public = json.loads(payload["input"])
        assert not {"seed", "lineage", "answer", "solution", "oracle", "task_hash"} & public.keys()
        assert payload["model"] in IDS and not payload["store"]
        calls.append(path)
        return 200, dict(
            model=payload["model"],
            id="r",
            status="completed",
            usage=dict(input_tokens=20, output_tokens=7),
            output=[
                dict(
                    type="message",
                    role="assistant",
                    content=[dict(type="output_text", text='{"P1":"A","P2":"B"}')],
                )
            ],
        )

    monkeypatch.setattr(transport, "exchange", exchange)
    op("init", "smoke", digest(pricing))
    with pytest.raises(ValueError):
        op("smoke", "smoke", "wrong")
    op("access", "smoke", digest(pricing))
    a = op("dry-run", "smoke")["approval"]
    b = op("dry-run", "screen")["approval"]
    with pytest.raises(ValueError):
        op("screening", "screen", b)
    assert calls == []
    assert op("smoke", "smoke", a)["campaign"] == (2, 68, None)
    assert op("screening", "screen", b)["campaign"] == (38, 1292, None)
    assert op("resume", "screen", b)["stats"]["skipped"] == 36
    assert len(calls) == 38
    for file in cli.HOME.rglob("*"):
        if file.is_file():
            assert b"simulated-token" not in file.read_bytes()
    for task in (smoke, screen):
        assert cli.estimate(task, pricing)["max_nanodollars"] > 0


def test_order():
    class Reverse:
        async def generate(self, prompt, m):
            from capability_bench.oracles.matching import maximum_matching
            from capability_bench.schemas import AllocationPayload

            obj = json.loads(prompt)
            if "data" not in obj:
                return Reply(text="{}", model=m.name, inputs=1, outputs=1)
            g = AllocationPayload.model_validate_json(json.dumps(obj["data"]))
            a = maximum_matching(g)
            return Reply(
                text=json.dumps({p: a[p] for p in reversed(g.projects)}),
                model=m.name,
                inputs=1,
                outputs=1,
            )

    cli.freeze("test", recipe("screen"))
    asyncio.run(cli.simulate("test", pricing, Reverse()))
    row = analyze(cli.directory("test") / "simulation.sqlite3")["models"][IDS[0]]
    assert row["reasons"]["json_order"] == 6 and row["reasons"]["success"] == 6


def test_recovery_diagnostics():
    class Player(cli.Empty):
        async def generate(self, prompt, m):
            observation = json.loads(prompt)["observation"]
            g = observation["graph"]
            p = g["projects"]
            rows = dict(g["eligibility"])
            used = observation["allocated"]
            first = rows[p[0]]
            critical = next(v for v in first if any(v in rows[k] for k in p[1:]))
            spare = next(v for v in first if v != critical)
            if not used:
                v = critical if observation["actions_left"] == 26 else spare
            else:
                v = rows[p[len(used)]][0]
            action = {"name": "allocate", "resource": v}
            if used and used[0] == critical and observation["undo_enabled"]:
                action = {"name": "undo_last"}
            return Reply(text=json.dumps(action), model=m.name, inputs=1, outputs=1)

    cli.freeze("undo", recipe("reversibility"))
    asyncio.run(cli.simulate("undo", pricing, Player()))
    report = analyze(cli.directory("undo") / "simulation.sqlite3")
    for m in IDS:
        assert report["models"][m]["reasons"] == {"blocked": 3, "success": 3}
        diag = report["model_diagnostics"][m]
        assert diag["first_feasible=False"] == 6 and diag["first_recovery=2"] == 3
        assert diag["visible_dead_end_turns"] == 4


def test_state_outcomes():
    from capability_bench.oracles.state_interpreter import execute
    from capability_bench.probes import State

    class OffByOne:
        async def generate(self, prompt, m):
            obj = json.loads(prompt)
            del obj["instructions"]
            answer = execute(State.model_validate_json(json.dumps(obj)))
            answer[next(iter(answer))] += 1
            return Reply(text=json.dumps(answer), model=m.name, inputs=1, outputs=1)

    cli.freeze("numeric", recipe("explicit"))
    asyncio.run(cli.simulate("numeric", pricing, OffByOne()))
    report = analyze(cli.directory("numeric") / "simulation.sqlite3")
    assert report["models"][IDS[0]]["reasons"] == {"state_mismatch": 6}


@pytest.mark.parametrize(
    "case",
    [
        "wrong",
        "format",
        "refusal",
        "truncated",
        "timeout",
        "usage",
        "access",
        "envelope",
        "success",
    ],
)
def test_supervised_smoke(tmp_path, monkeypatch, case):
    import sqlite3
    from contextlib import closing

    from capability_bench.evaluation.adapters import Failure

    cli.freeze("smoke", recipe("smoke", "smoke", 70230))
    for k, v in dict(
        LIVE="1", BUDGET_USD="8", MAX_REQUESTS="162", OPENAI_API_KEY="offline-test-only"
    ).items():
        monkeypatch.setenv("CAPABILITY_BENCH_" + k, v)
    rates = pricing.model_copy(
        update={
            "models": tuple(
                Model(name=m, input_price=2000, output_price=40000 if case == "envelope" else 10000)
                for m in IDS
            )
        }
    )
    config = tmp_path / "prices.json"
    config.write_text(rates.model_dump_json())

    def run(op, approval=None):
        return cli.dispatch(
            SimpleNamespace(
                operation=op, name="smoke", pricing=config, execute=True, approve=approval
            )
        )

    methods = []

    def exchange(method, path, body=None):
        methods.append(method)
        if method == "GET":
            if case == "access" and len(methods) == 4:
                return 403, {}
            return 200, {"id": path.rsplit("/", 1)[1]}
        assert methods[:4] == ["GET"] * 4
        if case == "timeout":
            raise Failure()
        text = {"wrong": '{"P1":"B","P2":"A"}', "format": "{"}.get(case, '{"P1":"A","P2":"B"}')
        part = {"type": "output_text", "text": text}
        if case == "refusal":
            part = {"type": "refusal", "refusal": "declined"}
        truncated = case == "truncated"
        return 200, dict(
            model=json.loads(body)["model"],
            id="example",
            status="incomplete" if truncated else "completed",
            incomplete_details={"reason": "max_output_tokens"} if truncated else None,
            usage=dict(input_tokens=1319 if case == "usage" else 100, output_tokens=40),
            output=[dict(type="message", role="assistant", content=[part])],
        )

    monkeypatch.setattr(transport, "exchange", exchange)
    run("init", digest(rates))
    run("access", digest(rates))
    plan = run("dry-run")
    if case == "envelope":
        with pytest.raises(ValueError, match="Smoke envelope"):
            run("smoke", plan["approval"])
        assert methods == ["GET"] * 2
        return
    assert plan["max_nanodollars"] == 87_192_000
    if case == "access":
        with pytest.raises(Failure):
            run("smoke", plan["approval"])
        assert methods == ["GET"] * 4
        assert not (cli.HOME / "smoke" / "live.sqlite3").exists()
        return
    if case == "success":
        assert run("smoke", plan["approval"])["campaign"] == (2, 1_200_000, None)
    else:
        with pytest.raises(ValueError, match="Stage incomplete"):
            run("smoke", plan["approval"])
    n = 2 if case == "success" else 1
    assert methods == ["GET"] * 4 + ["POST"] * n
    result = analyze(cli.HOME / "smoke" / "live.sqlite3")
    assert result["physical"] == n
    assert result["models"][IDS[1]]["counts"]["unexecuted"] == 2 - n
    excluded = case in ("usage", "timeout")
    first = result["models"][IDS[0]]["counts"]
    assert first["successful"] == int(case == "success")
    if case == "wrong":
        assert result["models"][IDS[0]]["reasons"] == {"ineligible": 1}
    assert first["scored"] == int(not excluded)
    assert first["excluded"] == int(excluded)
    with closing(sqlite3.connect(cli.HOME / "campaign.sqlite3")) as db:
        assert db.execute("SELECT count(*),sum(accounted) FROM calls").fetchone() == (
            n,
            43_596_000 if excluded else 600_000 * n,
        )
        assert db.execute("SELECT done FROM stages").fetchone() == (int(n == 2),)
    if n == 1:
        with pytest.raises(ValueError):
            run("resume", plan["approval"])
        assert methods.count("POST") == 1


def test_h3_simulation_and_order():
    b = cli.freeze("h3", recipe("h3", "followup", 70401))
    plan = cli.estimate(b, pricing)
    assert plan["jobs"] == plan["maximum_requests"] == 32
    assert plan["structural_units"] == 4 and plan["max_tokens_per_request"] <= 10000
    assert all(row["prompt_bytes"] <= 4880 for row in b.manifest["rows"])
    jobs = list(b.jobs(pricing.models, {"plan": b.manifest}))
    for i in range(4):
        block = jobs[8 * i : 8 * i + 8]
        assert block[0][2]["variant"] != block[4][2]["variant"]
        assert block[0][2]["variant"] == ("dependent" if i % 2 else "constant")
        assert len({(d["variant"], m.name, d["attempt"]) for _, m, d in block}) == 8
    stats = asyncio.run(cli.simulate("h3", pricing))
    assert stats["planned"] == stats["finalized"] == 32 and not stats["unexecuted"]
    assert asyncio.run(cli.simulate("h3", pricing))["skipped"] == 32
    a = analyze(cli.HOME / "h3" / "simulation.sqlite3")
    for row in a["models"].values():
        assert row["pair_coverage"] == 4 and row["counts"]["scored"] == 16
        assert all(item["n"] == 2 for item in row["contrasts"])


def test_h3_mocked_authorization(tmp_path, monkeypatch):
    from contextlib import closing

    from capability_bench.evaluation.campaign import Campaign, authorization
    from capability_bench.oracles.cache import solve
    from capability_bench.randomness import canonical_json

    b = cli.freeze("h3", recipe("h3", "followup", 70401))
    config = tmp_path / "pricing.json"
    config.write_text(pricing.model_dump_json())

    def op(action, approval=None, execute=True):
        return cli.dispatch(
            SimpleNamespace(
                operation=action, name="h3", pricing=config, execute=execute, approve=approval
            )
        )

    with pytest.raises(ValueError, match="authorization"):
        op("followup")
    for k, v in dict(
        LIVE="1", BUDGET_USD="8", MAX_REQUESTS="162", OPENAI_API_KEY="mock-only"
    ).items():
        monkeypatch.setenv("CAPABILITY_BENCH_" + k, v)
    auth = authorization(pricing)
    path = cli.HOME / "campaign.sqlite3"
    calls = []
    answers = {canonical_json(t.render()).decode(): json.dumps(solve(t.data)) for t in b.tasks}

    def exchange(method, path, body=None):
        calls.append(method)
        if method == "GET":
            return 200, dict(id=path.rsplit("/", 1)[-1])
        req = json.loads(body)
        assert set(json.loads(req["input"])) == {"initial", "operations", "instructions"}
        return 200, dict(
            id="mock",
            model=req["model"],
            status="completed",
            usage=dict(input_tokens=10, output_tokens=5),
            output=[
                dict(
                    type="message",
                    role="assistant",
                    content=[dict(type="output_text", text=answers[req["input"]])],
                )
            ],
        )

    monkeypatch.setattr(transport, "exchange", exchange)
    with closing(Campaign(path, auth, create=True)) as shared:
        shared.start("smoke", "a")
        shared.complete()
    (cli.HOME / "access.json").write_text(json.dumps(dict(binding=auth.binding, models=IDS)))
    approved = op("dry-run")["approval"]
    with pytest.raises(ValueError, match="Prior stage"):
        op("followup", approved)
    with closing(Campaign(path, auth)) as shared:
        shared.start("screening", "b")
        assert shared.reserve(("previous", 0, 0), 1, 7)
        shared.settle(("previous", 0, 0), "ok", 5)
        shared.complete()
    for args in [("screening", approved), ("followup", "wrong"), ("followup", approved, False)]:
        with pytest.raises(ValueError):
            op(*args)
    assert calls == []
    assert op("followup", approved)["campaign"] == (33, 645, None)
    assert calls == ["GET"] * 2 + ["POST"] * 32
    assert op("resume", approved)["stats"]["skipped"] == 32
    assert calls.count("POST") == 32
    summary = analyze(cli.HOME / "h3" / "live.sqlite3")
    assert summary["physical"] == 32 and summary["accounted_nanodollars"] == 640
    assert all(row["counts"]["successful"] == 16 for row in summary["models"].values())
    with closing(Campaign(path, auth)) as shared:
        assert shared.db.execute("SELECT done FROM stages WHERE name='followup'").fetchone() == (1,)


def test_d3_frozen_restoration(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    from test_planning_calibration import RECIPE
    from test_planning_pilot import RATES

    monkeypatch.setattr(cli, "HOME", tmp_path)
    b = cli.freeze(cli.D3_NAME, RECIPE)
    assert cli.restore(cli.D3_NAME) == b
    e = cli.estimate(b, RATES)
    assert [
        e[k]
        for k in ("maximum_requests", "max_nanodollars", "input_bound", "max_tokens_per_request")
    ] == [12, 571195000, 31870, 6959]
    spec = cli.successor(b, RATES, cli.D3_NAME)
    assert spec.paid != spec.approval
    with pytest.raises(ValueError):
        cli.successor(b, RATES, "planning-pilot-d2-v1")
    with closing(sqlite3.connect(cli.directory(cli.D3_NAME) / "inventory.sqlite3")) as db, db:
        db.execute(
            "UPDATE tasks SET task=(SELECT task FROM tasks WHERE position=1) WHERE position=0"
        )
    with pytest.raises(ValueError):
        cli.restore(cli.D3_NAME)


def test_efficiency_denominators():
    from capability_bench.analysis.readiness import efficiency

    descriptors = {
        i: dict(
            model=dict(name="model"),
            features=dict(optimal_length=14, budget=17),
            cell="Q2a",
            variant="comparison",
            lineage="u",
        )
        for i in range(5)
    }
    records = {
        i: dict(reward=r, length=n)
        for i, (r, n) in enumerate([(1, 14), (1, 16), (0, 2), (None, None)])
    }
    m = efficiency(descriptors, records)["model"]
    assert m["overall"]["optimal_rate"] == 1 / 3
    assert m["overall"]["conditional_optimality"] == 1 / 2
    assert m["rows"][1]["ratio"] == 8 / 7 and m["rows"][1]["excess"] == 2
    assert all(row["ratio"] is None for row in m["rows"][2:])
    records[0]["length"] = 13
    with pytest.raises(ValueError):
        efficiency(descriptors, records)


def test_review_preserves_normal_revision_check(tmp_path, monkeypatch):
    from dataclasses import replace

    from test_uncertainty_continuation import FROZEN, fixture, inspect

    data = fixture(tmp_path)
    monkeypatch.setattr(cli, "HOME", FROZEN)
    with pytest.raises(ValueError, match="Frozen evidence mismatch"):
        cli.restore(cli.D3_NAME)
    b, plan = cli.continuation_plan(cli.D3_NAME, data[-1], "owner")
    assert plan.spec.source == cli.ORIGINAL_SOURCE != plan.revision
    assert plan.spec.protocol == cli.ORIGINAL_PROTOCOL and b.fingerprint == data[2].fingerprint
    assert (
        inspect(data)["recovery_approval"]
        != cli.review_incident(data[0], data[1], plan)["recovery_approval"]
    )
    with pytest.raises(ValueError):
        cli.continuation_plan("wrong", data[-1])
    with pytest.raises(ValueError):
        cli.continuation_plan(cli.D3_NAME, data[-1].model_copy(update={"rpm": 2}))
    with pytest.raises(ValueError):
        cli.review_incident(data[0], data[1], replace(plan, original_experiment="changed"))


def test_no_credentials_for_recovery_review(tmp_path, monkeypatch):
    import shutil

    from test_uncertainty_continuation import FROZEN, fixture

    p, path, *_ = fixture(tmp_path)
    monkeypatch.setattr(cli, "HOME", tmp_path)
    monkeypatch.setattr(cli, "authorization", lambda *_: pytest.fail("credential path"))
    monkeypatch.setattr(cli, "access", lambda: pytest.fail("network"))
    root = tmp_path / cli.D3_NAME
    shutil.copytree(FROZEN / cli.D3_NAME, root)
    shutil.copyfile(p, tmp_path / "campaign.sqlite3")
    shutil.copyfile(path, root / "live.sqlite3")
    shutil.copytree(str(path) + ".artifacts", root / "live.sqlite3.artifacts")
    args = SimpleNamespace(
        operation="recovery-review",
        name=cli.D3_NAME,
        pricing=FROZEN / "pricing-b2.json",
        execute=False,
        approve=None,
    )
    state = cli.dispatch(args)
    assert state["pending"] and state["remaining_count"] == 8
    monkeypatch.setattr(cli, "RECOVERY_ROOT", tmp_path / "local")
    (tmp_path / "local").mkdir()
    shutil.copytree(FROZEN.parents[2] / "src", tmp_path / "local" / "before" / "src")
    args.operation = "resolve-uncertainty"
    args.approve = state["recovery_approval"]
    with pytest.raises(ValueError):
        cli.dispatch(args)
    args.execute = True
    assert not cli.dispatch(args)["pending"]
    args.operation = "continue-remaining"
    with pytest.raises(ValueError):
        cli.dispatch(args)
