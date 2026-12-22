import pytest

from experiments.full_application_rl.v10 import evaluate as v
from experiments.full_application_rl.v10 import sampler


def test_batch_order_and_seeds():
    batches = sampler.schedule()
    assert v.group_jobs(batches) == [batches[i : i + 12] for i in range(0, 72, 12)]
    batches[3]["policy"] = "foreign"
    with pytest.raises(ValueError):
        v.group_jobs(batches)


def test_changed_task_rejected_even_on_resume():
    job = sampler.schedule()[0]
    refs = {task["id"]: v.digest(task) for task in sampler.tasks(job)}
    assert len(v.checked_tasks(job, refs)) == 4
    refs[job["ids"][0]] = "stale"
    with pytest.raises(ValueError):
        v.checked_tasks(job, refs)


def test_evidence_key_collision():
    cfg = sampler.schedule()[0]
    assert len({v.tick_id(cfg, j, k) for j in range(24) for k in range(4)}) == 96
    assert v.tick_id(cfg, 1, 0) != v.tick_id(sampler.schedule()[1], 1, 0)


def test_refuses_late_seal(tmp_path):
    from experiments.full_application_rl.store import Ledger

    with Ledger(tmp_path) as db:
        with pytest.raises(TimeoutError):
            v.seal(db, {}, {"batches": 1}, deadline=0)
        assert db.get("evaluation-complete") is None


def test_evaluation_lock_covers_grade_reconstruction():
    files = v.source()
    for suffix in ("v9/regrade.py", "v10/reconstruct.py", "v10/audit.py", "v10/metrics.py"):
        assert "experiments/full_application_rl/" + suffix in files


def test_resume_requires_contiguous_sealed_jobs(tmp_path):
    from experiments.full_application_rl.store import Ledger

    lock = {"jobs": sampler.schedule()}
    with Ledger(tmp_path) as db:
        db.start("eval-lock", dict(lock=v.digest(lock)))
        db.finish("eval-lock", lock)
        assert v.resume(db, lock) == 0
        job = lock["jobs"][1]
        db.start(job["job"], dict(lock=v.digest(lock), job=job))
        db.finish(job["job"], dict(config=job))
        with pytest.raises(ValueError, match="gap"):
            v.resume(db, lock)


def test_orphan_tick_and_partial_claim_stop_resume(tmp_path):
    from experiments.full_application_rl.store import Ledger

    lock = {"jobs": sampler.schedule()}
    with Ledger(tmp_path) as db:
        db.start("eval-lock", dict(lock=v.digest(lock)))
        db.finish("eval-lock", lock)
        db.start("tick-eval-000-0-0", {})
        db.finish("tick-eval-000-0-0", {})
        with pytest.raises(ValueError, match="orphan"):
            v.resume(db, lock)
        db.start("eval-000", {})
        with pytest.raises(ValueError, match="partial"):
            v.resume(db, lock)
