"""Offline D.5 rehearsals. Only disposable SQLite copies and simulated exchanges."""

import asyncio
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from capability_bench.evaluation import campaign, scheduler, transport
from capability_bench.evaluation.rate_limiter import Window
from discovery_d5 import cli
from discovery_d5 import policy as p
from discovery_d5.reporting import progress, report
from discovery_d5.tasks import LAB, NAME, grade


@pytest.fixture
def setup(tmp_path, monkeypatch):
    ledger = tmp_path / "campaign.sqlite3"
    shutil.copyfile(LAB / "baseline.sqlite3", ledger)
    Path(str(ledger) + ".lease").touch()
    (tmp_path / "access.json").write_text(json.dumps(dict(models=p.r.IDS, binding=p.POLICY)))
    prepared = p.prepare()
    reg, paid = p.approvals(prepared[-1])
    path = tmp_path / NAME / "live.sqlite3"
    monkeypatch.setattr(
        transport.http.client, "HTTPSConnection", lambda *a, **kw: pytest.fail("network")
    )
    monkeypatch.setattr(cli, "authorization", p.authorization_v2)
    monkeypatch.setattr(campaign, "authorization", p.authorization_v2)
    seen = []

    def exchange(method, route, body=None):
        seen.append((method, route, body))
        if method == "GET":
            return 200, dict(id=route.split("/")[-1])
        assert route == "/v1/responses" and method == "POST"
        return reply(json.loads(body))

    monkeypatch.setattr(transport, "exchange", exchange)
    cert = json.loads((LAB / "inventory/certificates.json").read_bytes())
    answers = {t.text: cert[t.code]["answer"] for t in prepared[0].tasks}
    clock = [0.0]

    async def advance(n):
        clock[0] += n

    monkeypatch.setattr(
        scheduler, "Window", lambda a, b: Window(a, b, clock=lambda: clock[0], sleep=advance)
    )

    class Mode:
        maximum = False
        bad = False
        uncertain = False

    def reply(req):
        if Mode.uncertain:
            raise TimeoutError
        answer = answers[req["input"]]
        if Mode.bad:
            if len(seen) == 3:
                answer = dict.fromkeys(answer, "R1")
            if len(seen) == 4:
                answer = {}
        return 200, dict(
            id="mock",
            model=req["model"],
            status="completed",
            usage=dict(
                input_tokens=len(req["input"].encode()) + 1024 if Mode.maximum else 100,
                output_tokens=4096 if Mode.maximum else 50,
            ),
            output=[
                dict(
                    type="message",
                    role="assistant",
                    content=[dict(type="output_text", text=json.dumps(answer))],
                )
            ],
        )

    assert not cli.readiness(ledger, path, prepared)["registered"]
    assert p.register(ledger, prepared[-1], reg, tmp_path / "backup.sqlite3")["registered"]
    return ledger, path, prepared, paid, seen, Mode


@pytest.mark.parametrize("maximum", [False, True])
def test_full(setup, maximum):
    ledger, path, prepared, paid, seen, mode = setup
    mode.maximum = maximum
    mode.bad = maximum
    if maximum:
        with pytest.raises(SystemExit):
            asyncio.run(cli.launch(ledger, path, prepared, paid, False))
    else:
        stats = asyncio.run(cli.launch(ledger, path, prepared, paid, False))
        print(stats)
        assert stats["stats"]["finalized"] == p.N
    count = 982 if maximum else p.N
    assert [s[0] for s in seen] == ["GET"] * 2 + ["POST"] * count
    batch, prices, protocol, spec = prepared
    for (_, _, raw), (task, model, _) in zip(
        seen[2:], list(batch.jobs(prices.models, protocol))[:count], strict=True
    ):
        payload = json.loads(raw)
        assert payload["input"].encode() == task.prompt_bytes() and payload["model"] == model.name
        assert (
            payload["store"] is False
            and "tools" not in payload
            and payload["max_output_tokens"] == 4096
        )
    with closing(sqlite3.connect(ledger)) as db:
        rows = p.validate(db, spec, not maximum)
    assert len(rows) == count
    summary = progress(path, protocol)
    print(summary)
    assert summary["completed"] == count and summary["stage_nano"] <= p.STAGE_CAP
    result = report(path, prepared, rows)
    print(result["totals"])
    assert result["totals"]["categories"]["success"] == (count - 2 if maximum else count)
    assert len(result["adjudication_queue"]) == int(maximum)
    assert result["verified_f1"] == 0
    if not maximum:
        assert result["totals"]["roots"] == 250 and result["paired_semantic"] == 631
        assert result["totals"]["accounted_nano"] == count * 750000
        with pytest.raises(ValueError):
            asyncio.run(cli.launch(ledger, path, prepared, paid, True))
        Path(result["observations"][0]["artifact"]).write_bytes(b"[]")
        with pytest.raises(ValueError):
            report(path, prepared, rows)
    assert len(seen) == count + 2


def test_registration(setup):
    ledger, path, prepared, paid, seen, mode = setup
    batch, pricing, protocol, spec = prepared
    with pytest.raises(ValueError):
        asyncio.run(cli.launch(ledger, path, prepared, "wrong", False))
    with pytest.raises(ValueError):
        p.register(ledger, spec, p.approvals(spec)[0], ledger.parent / "repeat")
    with pytest.raises(ValueError):
        campaign.Campaign(ledger, campaign.Authorization(162, 8_000_000_000, p.POLICY))
    assert not seen
    with closing(p.DiscoveryCampaign(ledger, p.authorization_v2(pricing), spec, paid)) as c:
        c.start(
            p.STAGE,
            spec.protocol,
            manifest=p.MANIFEST,
            planned=list(batch.jobs(pricing.models, protocol)),
            protocol=protocol,
        )
        key = list(c.allowed)[0]
        tokens, cost, binding = c.allowed[key]
        with pytest.raises(ValueError):
            c.reserve(key, tokens, cost + 1, binding)
        assert c.reserve(key, tokens, cost, binding)
        with pytest.raises(ValueError):
            c.reserve(key, tokens, cost, binding)
        with pytest.raises(sqlite3.IntegrityError):
            c.db.execute("UPDATE policy_epochs SET budget=1")
    with pytest.raises(ValueError):
        p.inspect(ledger, spec)


def test_unknown(setup):
    ledger, path, prepared, paid, seen, mode = setup
    mode.uncertain = True
    with pytest.raises(SystemExit):
        asyncio.run(cli.launch(ledger, path, prepared, paid, False))
    assert len(seen) == 3
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute(
            "SELECT status,accounted=reserved FROM calls WHERE stage=?", (p.STAGE,)
        ).fetchall() == [("uncertain", 1)]
    with pytest.raises(ValueError):
        asyncio.run(cli.launch(ledger, path, prepared, paid, True))
    assert len(seen) == 3


def test_manual():
    batch = p.prepare()[0]
    cert = json.loads((LAB / "inventory/certificates.json").read_bytes())
    for t in batch.tasks:
        if not t.code.startswith("R"):
            continue
        for a in cert[t.code].values():
            if a is not None:
                assert grade(t, json.dumps(a)).reward
        for bad in ["{}", "null", '{"x":1,"x":1}', "[]", '{"x":false}']:
            assert not grade(t, bad).reward

        a = cert[t.code]["answer"]
        key = t.code
        if key == "RA1":
            a["J01"] = "Ga"
        elif key == "RA2":
            a["W"][0] = a["X"][0]
        elif key == "RA3":
            a["T01"] = "E"
        elif key == "RA4":
            a["A"] = 1
        elif key.startswith("RP"):
            a.reverse()
        elif key == "RS2":
            a["free"][0] += 1
        elif key == "RS4":
            a["reads"][0] += 1
        else:
            a["A"] += 1
        res = grade(t, json.dumps(a))
        assert res.format_valid and not res.reward
        if key.startswith("RS") or key == "RA4":
            if key == "RS2":
                a["free"][0] = False
            elif key == "RS4":
                a["reads"][1] = False
            else:
                a["A"] = 1.0
            assert not grade(t, json.dumps(a)).format_valid


def test_restart(setup, monkeypatch):
    ledger, path, prepared, paid, seen, mode = setup
    real = p.DiscoveryCampaign.can_schedule
    for i in (4, 8):
        monkeypatch.setattr(
            p.DiscoveryCampaign,
            "can_schedule",
            lambda self, index, end=i: index < end and real(self, index),
        )
        with pytest.raises(SystemExit):
            asyncio.run(cli.launch(ledger, path, prepared, paid, i > 4))
        summary = progress(path, prepared[2])
        assert summary["completed"] == i
    sent = [body for method, _, body in seen if method == "POST"]
    assert len(sent) == len(set(sent)) == 8
    assert len(seen) == 12


def test_wrong_metadata(setup, monkeypatch):
    ledger, path, prepared, paid, seen, mode = setup
    monkeypatch.setattr(transport, "exchange", lambda *args: (200, dict(id="wrong")))
    with pytest.raises(cli.Failure):
        asyncio.run(cli.launch(ledger, path, prepared, paid, False))
    assert p.inspect(ledger, prepared[-1])["attempted"] == 0 and not path.exists()


def test_d5_tail_order():
    from discovery_d5 import continuation as ct

    batch, rates, protocol, spec = ct.prepare()
    old = json.loads((LAB / "jobs.json").read_bytes())["jobs"]
    rows = batch.manifest["rows"]
    assert len(rows) == 629 and [x["cell"] for x in rows] == [x["cell"] for x in old[4::2]]
    assert [key for row in rows for key in row["original_jobs"]] == [j["job"] for j in old[4:]]
    assert batch.manifest["parent"] == p.MANIFEST and spec.cap == 61_418_515_000
    assert sum(x["inputs"] for x in old[4:]) == 3956334
    for j, row in zip(old[4:], p.r._jobs(batch, rates, protocol, spec), strict=True):
        assert row[0] != j["job"] and row[2] == j["body_sha256"] and row[-1] == j["bound"]
    with pytest.raises(ValueError):
        ct.compile_tail(batch.recipe, batch.tasks[::-1])
