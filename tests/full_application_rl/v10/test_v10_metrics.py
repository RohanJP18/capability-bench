import pytest

from experiments.full_application_rl.v10 import metrics as m
from experiments.full_application_rl.v10.sampler import schedule


def example(panel="challenge", log=(), submitted=False):
    def step(i, s):
        return dict(
            status=s,
            output={"edited": "Updated worker.py.", "invalid": "no change"}.get(s, ""),
            action="edit worker.py 1 import json" if s in ("edited", "invalid") else "test",
            turn=i,
        )

    task = dict(id="parcel-000", family="parcel", edits=[["capacity.py"]])
    events = [step(i + 1, s) for i, s in enumerate(log)]
    r = dict(
        id="e1",
        reason="submitted" if submitted else "turn_limit",
        tokens=len(events),
        changed=["worker.py"],
        snapshot="corrupt",
        log=[dict(s, complete=True) for s in events],
        submitted=submitted,
    )
    vote = dict(reason="candidate_exit" if submitted else "turn_limit", reward=0)
    cfg = dict(panel=panel, policy="clean-17", job="example")
    return m.project(cfg, task, r, vote, "corrupt", None)


def test_recovery_needs_execution_after_error():
    assert example(log=["executed"])["restored"]
    assert not example("fresh", ["executed"])["restored"]
    assert not example("fresh", ["executed", "candidate_exit"])["restored"]
    assert example("fresh", ["candidate_exit", "edited", "executed"])["restored"]
    assert not example(log=["candidate_exit", "edited"])["restored"]


def test_noop_and_repetition_different():
    r = example(log=["invalid", "invalid", "edited", "invalid"])
    assert r["noops"] == 3 and r["consecutive_invalid_repeats"] == 1
    assert r["edited"] and not r["targeted"]


def test_handoff_excludes_untouched_corruption():
    r = example(submitted=True)
    assert r["submitted"] and not r["submitted_changed"] and r["diff_starter"]


def paired_cases():
    out = []
    for j in schedule():
        for task in j["ids"]:
            if j["panel"] != "fresh":
                continue
            arm, seed = j["policy"].split("-")
            success = task == "quota-004" and arm == "recovery"
            out.append(
                dict(
                    family=task.split("-")[0],
                    task=task,
                    seed=int(seed),
                    arm=arm,
                    reward=int(success),
                )
            )
    return out


def test_paired_unit_is_issue_not_trajectory():
    data = paired_cases()
    a = m.cluster(data, "reward")
    assert a["mean"] == pytest.approx(1 / 24)
    assert a["n_tasks"] == 24 and a["interval"][0] == 0
    assert a == m.cluster(list(reversed(data)), "reward")
    with pytest.raises(ValueError):
        m.cluster(data[:-1], "reward")
    with pytest.raises(ValueError):
        m.cluster(data + [data[0]], "reward")


def test_missing_or_constant_no_artificial_precision():
    data = paired_cases()
    for r in data:
        r["reward"] = 0
    assert m.cluster(data, "reward")["interval"] is None
    data[0]["reward"] = None
    assert m.cluster(data, "reward")["mean"] is None


def test_complete_pairs_survive_one_missing_grade(monkeypatch):
    data = paired_cases()
    monkeypatch.setattr(m, "FIELDS", ("reward",))
    data[0]["reward"] = None
    estimate = m.paired(data)["estimates"]["reward"]
    assert estimate["mean"] == pytest.approx(1 / 24)
    assert estimate["bootstrap"]["interval"] is None
    for row in data:
        if row["arm"] == "clean" and row["seed"] == 17 and row["family"] == "parcel":
            row["reward"] = None
    assert m.paired(data)["estimates"]["reward"]["mean"] is None


def test_null_bounds_in_crossed_cells():
    rows = []
    for job in schedule():
        for task in job["ids"]:
            arm, seed = job["policy"].split("-")
            row = example()
            row.update(
                id=job["job"] + task,
                panel=job["panel"],
                task=task,
                family=task.split("-")[0],
                seed=int(seed),
                arm=arm,
            )
            rows.append(row)
    rows[0]["reward"] = None
    study = m.panel(rows)
    cell = study["fresh"]["arms"]["clean"]["by_seed_family"]["17"]["parcel"]
    assert cell["issued"] == 12 and cell["nulls"] == 1 and cell["bounds"] == [0, 1 / 12]
