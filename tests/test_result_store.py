import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from capability_bench.config import load_config
from capability_bench.evaluation.clients import MockModelClient
from capability_bench.evaluation.result_store import SQLiteResultStore
from capability_bench.evaluation.runner import StaticRunner, make_job
from capability_bench.evaluation.validation import validate
from capability_bench.families.constraints import AllocationFamily
from capability_bench.oracles.matching import MatchingOracle
from capability_bench.schemas import ModelConfig, Protocol

cfg = load_config(Path("configs/m1_mock.yaml"))
family = AllocationFamily()
task = family.generate(cfg, 2**64 - 1)
oracle = MatchingOracle().solve(task)
report = validate(task, oracle, family)
protocol = Protocol(config=cfg, manifest_hash="test")


def job(name="mock-valid"):
    return make_job(task, family.render(task), ModelConfig(model_id=name), protocol)


@pytest.fixture
def store(tmp_path):
    with closing(SQLiteResultStore(tmp_path / "test.sqlite3")) as s:
        s.put_task(task, oracle, report, protocol, {})
        yield s


def test_immutability(store):
    assert store.db.execute("SELECT seed FROM tasks").fetchone() == (str(2**64 - 1),)
    for setting, value in [
        ("foreign_keys", 1),
        ("synchronous", 2),
        ("journal_mode", "wal"),
        ("busy_timeout", 5000),
    ]:
        assert store.db.execute("PRAGMA " + setting).fetchone() == (value,)
    store.put_task(task, oracle.model_copy(update={"elapsed_s": 123.0}), report, protocol, {})
    with pytest.raises(ValueError, match="experiment"):
        store.put_task(task, oracle, report, protocol, {"different": True})
    with pytest.raises(ValueError, match="task"):
        store.put_task(task, oracle.model_copy(update={"reason": "changed"}), report, protocol, {})
    assert store.reserve_job(job())
    with pytest.raises(RuntimeError, match="Unfinished"):
        store.reserve_job(job())
    with pytest.raises(ValueError, match="Conflicting"):
        store.reserve_job(job().model_copy(update={"attempt_index": 2}))


def test_atomic_failure(store):
    store.db.execute("""CREATE TRIGGER fail BEFORE UPDATE ON jobs
                         BEGIN SELECT RAISE(ABORT,'injected'); END""")
    runner = StaticRunner(family, MockModelClient(), store)
    with pytest.raises(sqlite3.IntegrityError, match="injected"):
        asyncio.run(runner.run(job(), task, protocol))
    assert store.db.execute("SELECT status FROM jobs").fetchall() == [("running",)]
    for table in ("results", "request_attempts"):
        assert not store.db.execute("SELECT * FROM " + table).fetchall()


def test_rejected_task(store):
    store.db.execute("UPDATE tasks SET validation_status='rejected'")
    store.db.commit()
    with pytest.raises(ValueError, match="not accepted"):
        store.reserve_job(job())
    assert not store.db.execute("SELECT * FROM jobs").fetchall()


def test_score_integrity(store):
    runner = StaticRunner(family, MockModelClient(), store)
    for name in ("mock-valid", "mock-infra-error"):
        asyncio.run(runner.run(job(name), task, protocol))
    assert store.db.execute("SELECT reward FROM results ORDER BY reward").fetchall() == [
        (None,),
        (1,),
    ]
    for status, score, flag in [
        ("completed", None, None),
        ("completed", 0, None),
        ("completed", None, 1),
        ("completed", 2, 2),
        ("completed", 1, 0),
        ("failed_infra", 0, None),
        ("failed_infra", None, 0),
        ("failed_infra", 1, 1),
    ]:
        with pytest.raises(sqlite3.IntegrityError), store.db:
            store.db.execute(
                "UPDATE results SET reward=?,success=? WHERE status=?", (score, flag, status)
            )
    with pytest.raises(sqlite3.IntegrityError), store.db:
        store.db.execute("UPDATE jobs SET status='running'")
    assert not store.db.execute("PRAGMA foreign_key_check").fetchall()
