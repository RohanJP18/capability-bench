"""Exercise the full candidate-to-grade path with a scripted driver, using no model weights."""

import os
import sys
from types import SimpleNamespace

import pytest

from experiments.full_application_rl import dataset, demos, sandbox
from experiments.full_application_rl.generation import factory as f
from experiments.full_application_rl.v9 import audit, prepare, trial


def drive(monkeypatch, execute):
    monkeypatch.setitem(
        sys.modules,
        "torch",
        SimpleNamespace(
            cuda=SimpleNamespace(
                max_memory_allocated=lambda: 0, reset_peak_memory_stats=lambda: None
            )
        ),
    )
    tasks = [f.get("scheduling", 123), f.get("scheduling", 30)]
    scripts = [["submit"], demos.plan(tasks[1])]

    def sample(model, tok, eps, rng, limit, mask):
        decisions = []
        for i, e in enumerate(eps):
            which = [f.expose(t).ticket for t in tasks].index(e.start.ticket)
            action = scripts[which][len(e.log)]
            decisions.append(
                dict(
                    action=action,
                    generated=2,
                    label=[1, 2],
                    prefix=[1],
                    slot=i,
                    complete=True,
                    response=action,
                    rng=rng,
                )
            )
        return decisions

    monkeypatch.setattr(trial, "sample", sample)
    monkeypatch.setattr(sandbox, "ROOT", prepare.ROOT)
    if not execute:
        monkeypatch.setattr(sandbox, "execute", lambda *a: dict(status="executed", output="[]"))

        def stub(files, x, y):
            good = files == tasks[1]["files"]
            return dict(
                reward=int(good),
                exit=0,
                cases=[int(good)] * len(x),
                reason="pass" if good else "mismatch",
                key=dataset.key(dict(cases=x, expected=y), files),
            )

        monkeypatch.setattr(trial.runtime, "grade", stub)
    checkpoints = {}
    cfg = dict(job="dry", rng=1, turns=24, grammar=False, seconds=300)

    def checkpoint(s, rows):
        checkpoints[f"tick-dry-{s['turn']}-{s['pack']}"] = dict(timing=s, events=rows)

    record = trial.play(None, None, tasks, cfg, checkpoint)
    eps = audit.rebuild(checkpoints, cfg, dict(record, config=cfg), tasks, None)
    assert [r["verdict"]["reward"] for r in record["rows"]] == [0, 1]
    assert [len(e.log) for e in eps] == [1, 10]
    for e, t, row in zip(eps, tasks, record["rows"], strict=True):
        audit.outcome(t, e, row["verdict"], None)
    checkpoints["tick-dry-3-0"] = None
    with pytest.raises(ValueError):
        audit.rebuild(checkpoints, cfg, dict(record, config=cfg), tasks, None)


def test_script(monkeypatch):
    drive(monkeypatch, False)


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="requires Docker")
def test_docker(monkeypatch):
    drive(monkeypatch, True)
