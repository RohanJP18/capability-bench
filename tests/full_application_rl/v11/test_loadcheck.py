import json
import sqlite3
from contextlib import closing

import pytest

from experiments.full_application_rl.v11.loadcheck import FencedJournal, faults, measure, run


def test_expiry_fences_failure_before_reap(tmp_path):
    with FencedJournal(tmp_path / "q.sqlite") as q:
        q.queue("x", {}, limit=2)
        old = q.take("x", now=1, ttl=1)
        with pytest.raises(ValueError, match="expired"):
            q.fail(old, "late")
        assert q.recover("x", {}, limit=2) == "retryable"
        current = q.take("x")
        q.start(current)
        with pytest.raises(ValueError):
            q.fail(old, "duplicate")
        assert q.recover("x", {}, limit=2) == "executing"
        q.fail(current, "unavailable")
        assert q.recover("x", {}, limit=2) == "dead"
        errors = q.db.execute("SELECT error FROM attempts ORDER BY leased")
        assert [r[0] for r in errors] == ["lease_expired", "unavailable"]


def test_recovery_rejects_drift_and_corrupt_grade_before_commit(tmp_path):
    path = tmp_path / "q.sqlite"
    cfg = {"seed": 42}
    with FencedJournal(path) as q:
        q.queue("x", cfg)
        aid = q.take("x")
        q.start(aid)
        q.grade(aid, {"result": "ok"})
    with FencedJournal(path) as q:
        for name, config, limit in [("y", cfg, 1), ("x", {}, 1), ("x", cfg, 2)]:
            with pytest.raises(ValueError):
                q.recover(name, config, limit)
        q.db.execute("UPDATE jobs SET count=0")
        with pytest.raises(ValueError):
            q.recover("x", cfg)
        q.db.execute("UPDATE jobs SET count=1")
        q.db.execute("UPDATE attempts SET result='{}'")
        with pytest.raises(ValueError):
            q.recover("x", cfg)
        assert q.state("x") == "graded"


@pytest.mark.parametrize("workers", [1, 2, 4])
def test_bounded_load_with_real_commit_samples(tmp_path, workers):
    r = measure(tmp_path, workers, 17)
    assert r["committed"] == r["attempts"] == 17
    assert r["peak_active"] == workers
    assert r["peak_pending"] == 2 * workers
    assert r["backpressure"] > 0
    assert r["jobs_per_second"] > 0
    assert r["synthetic_committed_by_seed"] == {"17": 6, "29": 6, "43": 5}
    rows = (tmp_path / f"w{workers}.jsonl").read_text().splitlines()
    assert len(rows) == 17
    timings = sorted(json.loads(s)["commit_ms"] for s in rows)
    assert timings[0] > 0
    assert r["ms"]["commit"] == {"p50": timings[8], "p95": timings[16], "p99": timings[16]}
    with closing(sqlite3.connect(tmp_path / f"w{workers}.sqlite")) as db:
        current = dict(db.execute("SELECT current,config FROM jobs WHERE state='committed'"))
        assert len(current) == 17
        samples = {s["attempt"]: s["job"] for s in map(json.loads, rows)}
        assert samples == {aid: json.loads(cfg) for aid, cfg in current.items()}
        assert db.execute("SELECT count(DISTINCT name) FROM attempts").fetchone() == (17,)
    with pytest.raises(FileExistsError):
        measure(tmp_path, workers, 17)


@pytest.mark.parametrize(("workers", "count"), [(0, 10), (8, 10), (1, 0), (1, 100_000)])
def test_bounds_before_io(tmp_path, workers, count):
    with pytest.raises(ValueError):
        measure(tmp_path, workers, count)
    assert not list(tmp_path.iterdir())


def test_restart_fences_duplicates_and_resumes_only_safe_work(tmp_path):
    r = faults(tmp_path)
    assert r["on_restart"] == {
        "queue": "queued",
        "take": "retryable",
        "start": "retryable",
        "beat": "retryable",
        "grade": "committed",
        "commit": "committed",
        "fail": "retryable",
        "reap": "dead",
        "partial": "retryable",
    }
    assert r["claim_winners"] == 1
    assert r["storage_error"] == "SQLITE_FULL"
    assert r["outages"]["hang"]["error"] == "TimeoutError"
    assert r["outages"]["drop"]["error"] == "EOFError"
    for case in r["outages"].values():
        assert not case["alive_after"] and case["elapsed_ms"] > 0
    with closing(sqlite3.connect(tmp_path / "faults.sqlite")) as db:
        for name in ["grade", "commit", "disk", "race"]:
            row = db.execute("SELECT state,count FROM jobs WHERE name=?", (name,)).fetchone()
            assert row == ("committed", 1)
        for name in ["take", "start", "beat", "partial", "fail"]:
            row = db.execute("SELECT state,count FROM jobs WHERE name=?", (name,)).fetchone()
            assert row == ("committed", 2)
        assert db.execute("SELECT count(*) FROM jobs WHERE state='dead'").fetchone() == (3,)
        assert db.execute(
            "SELECT count(*) FROM attempts WHERE error IS NOT NULL AND result IS NOT NULL"
        ).fetchone() == (0,)


def test_run_records_synthetic_scope_raw_samples_and_fault_evidence(tmp_path):
    out = run(tmp_path, count=12)
    report = json.loads((out / "report.json").read_bytes())
    assert report["synthetic_service"] and report["paid_calls"] == 0
    assert [row["workers"] for row in report["load"]] == [1, 2, 4]
    assert sum(row["committed"] for row in report["load"]) == 36
    assert report["faults"]["attempts"] == 18
    assert report["python_traced_peak_bytes"] > 0
    assert len(report["sha256"]["w4.jsonl"]) == 64
    assert report["slo"]["zero_lost_or_duplicate"]
