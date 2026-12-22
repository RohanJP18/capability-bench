"""Quota policy fixtures, episode repairs and optional isolated control checks."""

import json
import os
from pathlib import Path

import pytest

from experiments.full_application_rl import core, sandbox
from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.v10 import quota


def test_atomic_debits_rollover_and_snapshot():
    request = {
        "accounts": [["east", 7], ["west", 3]],
        "days": [
            [5, [["c", "west", "cpu", 2], ["b", "west", "gpu", 2], ["a", "east", "gpu", 3]]],
            [3, [["d", "east", "cpu", 4], ["e", "east", "gpu", 3]]],
            [0, []],
        ],
    }
    # b exceeds west's credits. d exceeds shared capacity. Both leave room for a later job.
    assert quota._reference(request, {"order": "id", "gpu": 2, "rollover": 2}) == [
        {"run": ["a", "c"], "idle": 0, "credits": {"east": 1, "west": 1}},
        {"run": ["e"], "idle": 0, "credits": {"east": 2, "west": 4}},
        {"run": [], "idle": 0, "credits": {"east": 9, "west": 5}},
    ]


@pytest.mark.parametrize(("order", "admitted"), [("smallest", ["a", "z"]), ("largest", ["b"])])
def test_scheduling_breaks_equal_sizes_by_id(order, admitted):
    request = {
        "accounts": [["team", 5]],
        "days": [[2, [["z", "team", "cpu", 1], ["a", "team", "cpu", 1], ["b", "team", "cpu", 2]]]],
    }
    rules = {"order": order, "gpu": 3, "rollover": 5}
    assert quota._reference(request, rules) == [
        {"run": admitted, "idle": 0, "credits": {"team": 3}}
    ]


@pytest.mark.parametrize("bad", [-1, 12, True, 0.0])
def test_reject_unknown_policy(bad):
    with pytest.raises(ValueError):
        quota.build(bad)


def test_shared_requests_distinguish_all_policies():
    tasks = [quota.build(i) for i in range(12)]
    assert all(t["cases"] == tasks[0]["cases"] for t in tasks)
    assert len({core.digest(t["expected"]) for t in tasks}) == 12
    assert len({core.digest(t["edits"]) for t in tasks}) == 12
    assert len({core.digest(factory.expose(t).files) for t in tasks}) == 12


@pytest.mark.parametrize("index", range(12))
def test_seed_changes_private_cases_only_and_order_is_irrelevant(index):
    task = quota.build(index)
    fresh = quota.build(index, seed=17239)
    assert task == quota.build(index, seed=8191)
    assert task["cases"] != fresh["cases"]
    assert factory.expose(task) == factory.expose(fresh)
    assert len(factory.expose(task).inputs) == 1
    for t in (task, fresh):
        rules = t["semantic"]
        assert 12 <= len(t["cases"]) == len(set(map(core.digest, t["cases"]))) <= 32
        for request, expected in zip(t["cases"], t["expected"], strict=True):
            altered = quota.equivalent(request, rules)
            assert quota._reference(altered, rules) == expected
        assert quota.equivalent(t["cases"][0], rules) != t["cases"][0]


@pytest.mark.parametrize("seed", [8191, 17239])
def test_conserve_slots_and_team_credits(seed):
    for index in range(12):
        t = quota.build(index, seed=seed)
        rules = t["semantic"]
        prices = {"cpu": 1, "gpu": rules["gpu"]}
        for request, result in zip(t["cases"], t["expected"], strict=True):
            grants = dict(request["accounts"])
            balances = grants.copy()
            for (slots, jobs), day in zip(request["days"], result, strict=True):
                waiting = {key: fields for key, *fields in jobs}
                for key in day["run"]:
                    team, kind, size = waiting.pop(key)
                    balances[team] -= prices[kind] * size
                    slots -= size
                assert day["idle"] == slots >= 0
                assert day["credits"] == balances and all(v >= 0 for v in balances.values())
                # Available resources only decrease within the day. No skipped job still fits.
                assert all(
                    size > slots or size * prices[kind] > balances[team]
                    for team, kind, size in waiting.values()
                )
                for team, grant in grants.items():
                    balances[team] = min(balances[team], rules["rollover"]) + grant


@pytest.mark.parametrize("index", range(12))
def test_repairs_reachable_with_three_episode_edits(index):
    t = quota.build(index)
    assert len({name for name, *_ in t["edits"]}) == len(t["edits"]) == 3
    for mask in (0, 8):
        episode = core.reset(factory.expose(t), 17)
        for name, good, bad, alt in t["edits"]:
            lines = episode.files[name].splitlines()
            assert lines.count(bad) == 1
            code = good if mask == 0 else alt
            command = f"edit {name} {lines.index(bad) + 1} {code.strip()}"
            assert len(command.encode()) < 140
            assert episode.step(command)["status"] == "edited"
        episode.step("submit")
        assert episode.submit() == factory.apply(t, mask)


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="Docker opt-in")
@pytest.mark.parametrize("seed", [8191, 17239])
@pytest.mark.parametrize("start", [0, 6])
def test_docker_controls_and_joint_admission(seed, start, monkeypatch):
    monkeypatch.setattr(sandbox, "ROOT", Path("results/full-application-rl/v10"))
    tasks = [quota.build(i, seed=seed) for i in range(start, start + 6)]
    panel = [
        {
            "programs": [factory.apply(t, mask) for mask in range(9)],
            "stdin": "".join(core.raw(q) + "\n" for q in t["cases"]),
        }
        for t in tasks
    ]
    result = sandbox.launch(factory.CONTROLS, panel, timeout=110)
    assert result.returncode == 0, result.stderr[-512:]
    wire = result.stdout.splitlines()
    assert len(wire) == 9 * len(tasks)
    for i, t in enumerate(tasks):
        outputs = [
            [json.loads(line) for line in json.loads(buf).splitlines()]
            for buf in wire[9 * i : 9 * i + 9]
        ]
        evaluation = factory.evaluate(t["expected"], outputs)
        assert evaluation["ok"], (start + i, evaluation)
        # At least one combined fault changes the actual job sequence on a single day.
        assert any(
            all(day["run"] != outputs[m][j][d]["run"] for m in (0, 1, 2, 4))
            for mask, j in evaluation["interactions"]
            for d, day in enumerate(outputs[mask][j])
        ), start + i
