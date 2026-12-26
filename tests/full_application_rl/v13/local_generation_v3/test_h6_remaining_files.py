"""Whole-file tail selection and receipt integrity."""

import sqlite3
from contextlib import closing

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, digest, encode, key
from tools import lg3_h_remaining_files as survey


def row(i):
    return dict(
        candidate_index=i,
        task_id=key("task", i),
        origin=f"org/{i}",
        production_file_count=2,
        production_paths=["a", "b"],
        test_paths=["test_a"],
    )


def test_ordered_difference_does_not_subtract_overlapping_surveys_twice():
    a, b, c, d, e = map(row, range(5))
    assert survey.remaining([d, c, b, a], [[c], [c, b], [e]]) == [a, d]
    with pytest.raises(Reject, match="duplicate nomination"):
        survey.remaining([d, c, b, c], [])


@pytest.mark.parametrize("grouped", [True, False])
def test_missing_corrupt_or_duplicate_prior_evidence(tmp_path, grouped):
    r = row(1)
    prior = [r] if grouped else r
    label = r["origin"] if grouped else r["task_id"]
    raw = encode(prior)
    policy = key("plan", 1)
    with closing(sqlite3.connect(tmp_path / "jobs.sqlite")) as db:
        db.execute("create table config(id integer, policy text)")
        db.execute("insert into config values(1,?)", (policy,))
        db.execute("create table probes(id text, body blob, checksum text)")
        db.execute("insert into probes values(?,?,?)", (label, raw, digest(raw)))
        db.commit()
        assert survey.read_prior(tmp_path, [r], grouped) == policy
        with pytest.raises(Reject, match="incomplete"):
            survey.read_prior(tmp_path, [r, row(2)], grouped)
        db.execute("insert into probes select * from probes")
        db.commit()
        with pytest.raises(Reject, match="duplicated"):
            survey.read_prior(tmp_path, [r], grouped)
        db.execute("update probes set checksum=''")
        db.commit()
        with pytest.raises(Reject, match="damaged"):
            survey.read_prior(tmp_path, [r], grouped)


def sample():
    r = row(1)
    nodes = ["test_a::" + x for x in ["one", "two", "both", "prior"]]
    runs = {}
    for mask, indices in enumerate(((0, 1, 2), (1, 2), (0, 2), ())):
        failed = [nodes[i] for i in indices]
        runs[str(mask)] = dict(
            task_id=r["task_id"],
            run_id=key("run", mask),
            collected=nodes,
            passed=[x for x in nodes if x not in failed],
            failed=failed,
            call_failures=failed,
            state="failed" if failed else "passed",
            exit_code=int(bool(failed)),
        )
    return dict(r, runs=runs, state="joint_and_isolated")


def test_full_candidate_requires_real_joint_and_separate_failures():
    item = sample()

    def verify():
        raw = encode(item)
        return survey.verify(row(1), raw, digest(raw), set())

    assert verify() == item
    run = item["runs"]["1"]
    run["passed"].append(run["failed"].pop())
    with pytest.raises(Reject, match="unverified"):
        verify()
    del item["runs"]["1"]
    with pytest.raises(Reject, match="missing control"):
        verify()


def test_changed_nomination_and_receipt_reuse_are_rejected():
    raw = encode(sample())
    seen = set()
    survey.verify(row(1), raw, digest(raw), seen)
    with pytest.raises(Reject, match="reused"):
        survey.verify(row(1), raw, digest(raw), seen)
    with pytest.raises(Reject, match="changed nomination"):
        survey.verify(row(2), raw, digest(raw), set())
    with pytest.raises(Reject, match="damaged"):
        survey.verify(row(1), raw, digest(b"other"), set())


def test_resume_schedules_only_missing_rows_and_checks_policy(tmp_path, monkeypatch):
    from contextlib import nullcontext

    jobs = [dict(row(i), origin="example/project") for i in [3, 5, 9]]
    monkeypatch.setattr(survey, "_pool", lambda pool: (jobs, {"stream": "stream"}))
    monkeypatch.setattr(survey, "select", lambda rows, root: (rows, len(rows), []))
    monkeypatch.setattr(survey.environment, "prepare", lambda *args: None)
    monkeypatch.setattr(survey.sources, "H_SOURCE_POOL", [{"origin": "example/project"}])
    monkeypatch.setattr(survey.sandbox, "image_id", lambda: "image")
    monkeypatch.setattr(survey, "project_history", lambda *args: nullcontext())
    calls = []

    def probe(r, cache):
        calls.append(r["candidate_index"])
        return dict(r, runs={}, state="reference_collection_or_execution")

    monkeypatch.setattr(survey, "probe", probe)

    def run(n):
        return survey.run(tmp_path, tmp_path, tmp_path / "survey", n)

    first = run(3)
    assert sorted(calls) == [3, 5, 9]
    with closing(sqlite3.connect(tmp_path / "survey" / "jobs.sqlite")) as db:
        db.execute("delete from probes where id=?", (jobs[1]["task_id"],))
        db.commit()
    calls.clear()
    second = run(1)
    assert calls == [5] and second["resumed"] == 2
    assert second["decisions"] == first["decisions"]
    monkeypatch.setattr(survey.sandbox, "image_id", lambda: "different")
    with pytest.raises(Reject, match="changed policy"):
        run(1)
