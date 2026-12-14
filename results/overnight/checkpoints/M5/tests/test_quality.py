import asyncio
import itertools
import random
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from capability_bench import generation as gen
from capability_bench import probes
from capability_bench.evaluation.validation import eligible, independent, quality
from capability_bench.families.commitments import Action, Episode, observe, step
from capability_bench.families.transforms import paired, simple
from capability_bench.oracles.cache import solve
from capability_bench.schemas import VerificationResult

plan = gen.load(Path("configs/screen.yaml"))
tasks = [t for _, _, t in gen.candidates(plan) if t]


def test_all():
    for t in tasks:
        for item in (t, *paired(t)):
            report = quality(item, solve(item.data))
            assert report.status == "accepted", report
        assert quality(t, None).status == "quarantined"


def test_impossible_and_loopholes(monkeypatch):
    t = tasks[0].model_copy(update={"data": simple(2, ["A", "A"])})
    assert quality(t, None).status == "quarantined"
    for task in tasks[::9]:
        monkeypatch.setattr(
            probes, "verify", lambda *_: VerificationResult(format_valid=True, violations=())
        )
        report = quality(task, solve(task.data))
        assert report.status == "quarantined" and "nop" in report.reason

    def broken(*args):
        raise RuntimeError("private")

    monkeypatch.setattr(probes, "verify", broken)
    report = quality(tasks[0], solve(tasks[0].data))
    assert report.status == "quarantined" and "private" not in report.reason


def test_quarantine(tmp_path, monkeypatch):
    path = tmp_path / "fault"
    monkeypatch.setattr(
        probes, "verify", lambda *_: VerificationResult(format_valid=True, violations=())
    )
    gen.build(plan, path)
    with closing(sqlite3.connect(path)) as db:
        assert list(eligible(db)) == []
        assert db.execute("SELECT DISTINCT status FROM validation").fetchall() == [("quarantined",)]
        db.execute("UPDATE validation SET status='accepted'")
        with pytest.raises(ValueError, match="evidence"):
            list(eligible(db))


def test_integrity(tmp_path):
    path = tmp_path / "catalog"
    gen.build(plan, path)
    with closing(sqlite3.connect(path)) as db:
        assert len(list(eligible(db))) == 15
        db.execute("UPDATE attempts SET public='{}' WHERE pos=1")
        with pytest.raises(ValueError, match="mismatch"):
            next(eligible(db))


def test_independent():
    rng = random.Random(27)
    for n in range(1, 7):
        for _ in range(25):
            rows = ["".join(k for k in "ABCDEF"[:n] if rng.randrange(2)) for _ in range(n)]
            g = simple(n, rows).graph
            feasible = any(
                all(r in row for r, row in zip(perm, rows, strict=True))
                for perm in itertools.permutations(g.resources)
            )
            assert (independent(g) is not None) == feasible


def test_isolation():
    t = tasks[9].data.model_copy(update={"reversible": True})
    start = Episode()
    actions = list(solve(t).values())

    async def episode(i):
        s = start
        if i % 2:
            s = step(t, s, Action(name="undo_last"))
            assert s.error and s.stack == ()
        for v in actions:
            await asyncio.sleep(0)
            s = step(t, s, Action(name="allocate", resource=v))
            assert len(s.stack) == len(set(s.stack))
        assert s.terminal == "success" and len(s.history) == len(actions) + i % 2
        with pytest.raises(ValueError):
            step(t, s, Action(name="undo_last"))

    async def main():
        await asyncio.gather(*(episode(i) for i in range(40)))

    asyncio.run(main())
    assert start == Episode()
    assert set(observe(t, start)) == {
        "graph",
        "undo_enabled",
        "allocated",
        "actions_left",
        "terminal",
        "error",
    }
