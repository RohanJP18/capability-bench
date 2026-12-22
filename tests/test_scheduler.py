import asyncio
import json
import sqlite3
from contextlib import closing

import pytest

from capability_bench.evaluation.adapters import Failure, Model, Reply, Responses
from capability_bench.evaluation.rate_limiter import Window
from capability_bench.evaluation.scheduler import Limits, evaluate
from capability_bench.generation import build
from capability_bench.probes import Horizon, Plan

model = Model(name="gpt-6.1-sol", input_price=2, output_price=3)
mock = Model(name="mock-empty")


@pytest.fixture
def paths(tmp_path):
    cat = tmp_path / "catalog"
    build(
        Plan(master=2, replicates=1, cells=tuple(Horizon(id=str(i), n=i) for i in range(3, 8))), cat
    )
    return cat, tmp_path / "results"


def test_http(paths):
    async def post(url, raw):
        assert url == "https://api.openai.com/v1/responses"
        body = json.loads(raw)
        assert body["model"] == model.name and body["store"] is False
        assert body["reasoning"] == {"effort": "medium"} and body["max_output_tokens"] == 4096
        assert set(json.loads(body["input"])) == {"instructions", "data", "output_schema"}
        return 200, {
            "id": "r",
            "status": "completed",
            "model": model.name,
            "usage": {"input_tokens": 11, "output_tokens": 7},
            "output": [
                {"type": "reasoning"},
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "{}"}],
                },
            ],
        }

    stats = asyncio.run(
        evaluate(
            *paths,
            (model,),
            Limits(workers=4, concurrency=2, queue=1, requests=5, budget=100000),
            client=Responses(post),
        )
    )
    assert stats["state"] == (5, 215, None)
    assert stats["active_peak"] <= 2 and stats["writer_peak"] == stats["pending_peak"] == 1
    with closing(sqlite3.connect(paths[1])) as db:
        assert db.execute("SELECT DISTINCT reward FROM results").fetchall() == [(0,)]
        assert "reasoning" not in db.execute("SELECT response FROM attempts").fetchone()[0]


@pytest.mark.parametrize(
    "code,reason",
    [
        (401, "auth"),
        (400, "unsupported"),
        (500, "uncertain"),
        (200, "identity"),
        (429, "uncertain"),
    ],
)
def test_stop(paths, code, reason):
    calls = []

    async def post(*args):
        calls.append(1)
        return code, {"model": "wrong"}

    def run():
        return asyncio.run(
            evaluate(
                *paths,
                (model,),
                Limits(concurrency=1, requests=5, budget=100000, retries=2),
                client=Responses(post),
            )
        )

    stats = run()
    assert stats["state"][2] == reason and stats["state"][1] >= 4096 * 3
    assert run()["finalized"] == 0 and len(calls) == 1
    with closing(sqlite3.connect(paths[1])) as db:
        assert db.execute("SELECT DISTINCT reward FROM results").fetchall() == [(None,)]


def test_budget(paths):
    class Slow:
        async def generate(self, p, m):
            await asyncio.sleep(0.05)
            return Reply(text="", model=m.name, inputs=1, outputs=1)

    stats = asyncio.run(
        evaluate(*paths, (model,), Limits(concurrency=5, requests=5, budget=20000), client=Slow())
    )
    assert stats["state"] == (1, 5, "budget")


def test_retry(paths):
    delays = []

    async def pause(t):
        delays.append(t)

    class Safe:
        async def generate(self, *args):
            raise Failure("safe_retry")

    stats = asyncio.run(
        evaluate(
            *paths,
            (mock,),
            Limits(workers=1, requests=3, retries=2),
            client=Safe(),
            jitter=lambda: 0.5,
            sleep=pause,
        )
    )
    assert delays == [1.5, 2.5] and stats["state"] == (3, 0, "budget")
    with closing(sqlite3.connect(paths[1])) as db:
        assert db.execute("SELECT physical FROM attempts ORDER BY physical").fetchall() == [
            (0,),
            (1,),
            (2,),
        ]


def test_timeout_and_cancel(paths):
    class Slow:
        async def generate(self, *args):
            started.set()
            await asyncio.sleep(10)

    async def run(cancel, db):
        job = asyncio.create_task(
            evaluate(paths[0], db, (mock,), Limits(timeout=0.03, concurrency=1), client=Slow())
        )
        await started.wait()
        if cancel:
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
        else:
            assert (await job)["state"] == (1, 0, "uncertain")
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("SELECT status FROM attempts").fetchall() == [("uncertain",)]

    for cancel in [True, False]:
        started = asyncio.Event()
        asyncio.run(run(cancel, paths[1].with_suffix("." + str(cancel))))


def test_interactive(paths):
    class Player:
        async def generate(self, prompt, m):
            o = json.loads(prompt)["observation"]
            rows = dict(o["graph"]["eligibility"])
            first, *others = o["graph"]["projects"]
            if not o["allocated"]:
                r = (set(rows[first]) - {rows[k][0] for k in others}).pop()
            else:
                r = rows[others[len(o["allocated"]) - 1]][0]
            return Reply(
                model=m.name,
                text=json.dumps({"name": "allocate", "resource": r}),
                inputs=0,
                outputs=0,
            )

    def run():
        return asyncio.run(evaluate(*paths, (mock,), Limits(mode="interactive"), client=Player()))

    assert run()["state"] == (25, 0, None)
    assert run()["skipped"] == 5
    with closing(sqlite3.connect(paths[1])) as db:
        assert db.execute("SELECT sum(reward) FROM results").fetchone() == (5,)


def test_rate(paths):
    clock = [0]

    async def advance(t):
        clock[0] += t

    for rpm, tpm in [(2, 100000), (100, 13000)]:
        clock[0] = 0
        window = Window(rpm, tpm, lambda: clock[0], advance)
        asyncio.run(
            evaluate(
                paths[0],
                paths[1].with_suffix("." + str(rpm)),
                (mock,),
                Limits(rpm=rpm, tpm=tpm),
                window=window,
            )
        )
        assert clock[0] == 120


def test_restart_rate(paths):
    clock = [0]

    async def advance(t):
        clock[0] += t

    def run():
        return asyncio.run(
            evaluate(
                *paths,
                (mock,),
                Limits(rpm=2),
                window=Window(2, 1000000000, lambda: clock[0], advance),
            )
        )

    assert run()["finalized"] == 5
    with closing(sqlite3.connect(paths[1])) as db:
        # A completed replay consumes no new quota.
        assert db.execute("SELECT count(*) FROM attempts").fetchone() == (5,)
    assert run()["skipped"] == 5 and clock[0] == 120


def test_partial_restart(paths, monkeypatch):
    from capability_bench.evaluation import scheduler

    original = scheduler.stream

    def partial(path):
        from itertools import islice

        yield from islice(original(path), 2)

    clock = [0]

    async def advance(t):
        clock[0] += t

    def run():
        return asyncio.run(
            evaluate(
                *paths,
                (mock,),
                Limits(rpm=2),
                window=Window(2, 1000000000, lambda: clock[0], advance),
            )
        )

    with monkeypatch.context() as m:
        m.setattr(scheduler, "stream", partial)
        assert run()["finalized"] == 1
    result = run()
    assert result["skipped"] == 1 and result["finalized"] == 4 and clock[0] == 120


@pytest.mark.parametrize("usage,reason", [(True, "truncated"), (False, "uncertain")])
def test_envelope(paths, usage, reason):
    async def post(url, body):
        return 200, {
            "id": "r",
            "status": "incomplete",
            "model": model.name,
            "incomplete_details": {"reason": "max_output_tokens"},
            "usage": {"input_tokens": 10 if usage else False, "output_tokens": 4096},
            "output": [],
        }

    asyncio.run(
        evaluate(
            *paths, (model,), Limits(workers=1, requests=5, budget=100000), client=Responses(post)
        )
    )
    with closing(sqlite3.connect(paths[1])) as db:
        assert db.execute("SELECT DISTINCT reason FROM results").fetchall() == [(reason,)]
        assert db.execute("SELECT DISTINCT reward FROM results").fetchall() == [
            (0 if usage else None,)
        ]


def test_scoped_deadlines():
    from capability_bench.evaluation.scheduler import ScopedDeadline
    from discovery_d5.continuation import tail_limits

    with pytest.raises(ValueError):
        Limits(timeout=330)
    limits = tail_limits()
    assert (limits.timeout, limits.workers, limits.retries, limits.tpm, limits.rpm) == (
        330,
        1,
        0,
        10000,
        1,
    )
    assert ScopedDeadline("scheduler_timeout").diagnostic == "scheduler_timeout"
    assert ScopedDeadline("untrusted").diagnostic == "unknown_transport_failure"
