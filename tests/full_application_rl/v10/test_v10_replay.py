import os
from copy import deepcopy

import pytest

from experiments.full_application_rl import core, sandbox
from experiments.full_application_rl.v9 import trial
from experiments.full_application_rl.v10 import evaluate, sampler
from experiments.full_application_rl.v10 import reconstruct as rc


def record(seeded=False, skill=False):
    cfg = next(j for j in sampler.schedule() if (j["panel"] == "challenge") == seeded).copy()
    cfg["ids"] = cfg["ids"][:2]
    records = {}
    ts = sampler.tasks(cfg)
    if seeded:
        for t in ts:
            records[t["id"]] = sampler.setup(t)
    checkpoints = {}

    def save(stats, events):
        checkpoints[evaluate.tick_id(cfg, stats["turn"], stats["pack"])] = dict(
            timing=stats, events=deepcopy(events)
        )

    scripts = {}
    for i, t in enumerate(ts):
        actions = []
        if skill and i == 1:
            e = sampler.begin(t, 3, records.get(t["id"]), None)
            for fn in sorted(t["files"]):
                for k, (a, b) in enumerate(
                    zip(t["files"][fn].splitlines(), e.files[fn].splitlines(), strict=True), 1
                ):
                    if a != b:
                        actions.append(f"edit {fn} {k} {a.strip()}")
            actions += ["test"]
        scripts[t["ticket"]] = actions + ["submit"]

    def sample(eps, rng, limit):
        result = []
        for slot, e in enumerate(eps):
            action = scripts[e.start.ticket].pop(0)
            result.append(
                dict(
                    action=action,
                    response=action,
                    prefix=[1],
                    label=[2],
                    complete=True,
                    generated=1,
                    slot=slot,
                    rng=rng,
                )
            )
        return result

    eps, stats, late, seconds = sampler.rollout(ts, cfg, records, sandbox.execute, sample, save)
    rows = []
    for t, e in zip(ts, eps, strict=True):
        r = sampler.student_record(e, cfg["job"] + "-" + t["id"], records.get(t["id"]))
        vote = trial.judge(t, e) if skill else {}
        rows.append(dict(task=t["id"], trial=r, verdict=vote, link=core.digest([r, vote])))
    return (
        cfg,
        ts,
        records,
        checkpoints,
        dict(config=cfg, rows=rows, stats=stats, seconds=seconds, late=late),
    )


def test_corruption_detected():
    cfg, ts, records, ticks, run = record()
    assert len(rc.rebuild(cfg, ts, records, ticks.get, run)) == 2
    key = next(iter(ticks))
    for mutate in ("limit", "slot", "output", "snapshot", "early", "extra"):
        copy = deepcopy(run)
        log = copy["rows"][0]["trial"]["log"]
        changed = deepcopy(ticks)
        if mutate == "limit":
            copy["stats"][0]["limit"] -= 1
        if mutate == "slot":
            log[0]["slot"] = 3
        if mutate == "output":
            log[0]["output"] = "other"
        if mutate == "snapshot":
            copy["rows"][0]["trial"]["snapshot"] = "other"
        if mutate == "early":
            copy["stats"] = []
        if mutate == "extra":
            log.append(deepcopy(log[0]))
        if log:
            changed[key]["events"][0] = log[0]
        with pytest.raises(ValueError):
            rc.rebuild(cfg, ts, records, changed.get, copy)


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="Docker")
@pytest.mark.parametrize("seeded", [True, False])
def test_real_handoff(monkeypatch, seeded):
    monkeypatch.setattr(sandbox, "ROOT", sampler.ROOT)
    cfg, ts, records, ticks, run = record(seeded, True)
    eps = rc.rebuild(cfg, ts, records, ticks.get, run)
    jobs = {}
    for t, e, row in zip(ts, eps, run["rows"], strict=True):
        rc.add_vote(t, e, row, jobs)
        assert e.submit() == (t["files"] if row["verdict"]["reward"] else e.files)
    assert [k["verdict"]["reward"] for k in run["rows"]] == [0, 1]
    assert len(jobs) == 2
    proof = rc.regrade.report(jobs, {key: rc.regrade.rescore(job) for key, job in jobs.items()})
    assert proof["matches"] == 2 and not proof["disagreements"]


def test_impossible_clock():
    cfg, ts, records, ticks, run = record()
    run["stats"][0]["generation"] = 400
    with pytest.raises(ValueError, match="clock"):
        rc.rebuild(cfg, ts, records, ticks.get, run)


def test_late_per_task():
    cfg = sampler.schedule()[0]
    a = dict(generated=170, complete=False)
    b = dict(generated=8, complete=True)
    late = [dict(indices=[1, 3], decisions=[a, b])]
    assert rc.late_by_task(cfg, late) == {cfg["ids"][1]: a, cfg["ids"][3]: b}
