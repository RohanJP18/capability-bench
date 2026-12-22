"""Behavioral checks for the mirror rack coding assignment."""

import json
import subprocess
import sys
from itertools import product

import pytest


def test_replay_accepts_distinct_plans_and_requires_proof_of_impossibility():
    from experiments.coding_rl import rack

    task = {
        "cases": [
            {"slots": 3, "jobs": [[1, 2, 2, 0], [1, 1, 1, 0], [2, 2, 1, 2]]},
            {"slots": 3, "jobs": [[0, 1, 2, 1], [1, 1, 1, 1]]},
            {"slots": 1, "jobs": []},
        ]
    }
    assert rack.verify(task, [[[1, 0], [1, 2], [2, 2]], None, []])
    assert rack.verify(task, [[[1, 2], [1, 0], [2, 0]], None, []])
    assert not rack.verify(task, [None, None, []])
    assert not rack.verify(task, [[[1, 0], [1, 2], [2, 2]], [], []])
    assert not rack.verify(task, [[[1, 0], [1, 2], [2, 2]], None, None])
    assert not rack.verify(task, [])


@pytest.mark.parametrize(
    "plan",
    [
        [[0, 0], [3, 0]],  # early
        [[2, 2], [3, 0]],  # second occupied tick is late
        [[1, 0], [2, 0]],  # overlaps on last tick
        [[1, 1], [3, 0]],  # wrong mirror
        [[1, 0], [3, -1]],
        [[True, 0], [3, 0]],
        [[1, 0.0], [3, 0]],
        [[1, 0, 0], [3, 0]],
        [[1, 0]],
        [[1, 0], None],
        "impossible",
        {"result": []},
        None,
    ],
)
def test_replay_rejects_invalid_or_malformed_plans(plan):
    from experiments.coding_rl import rack

    task = {"cases": [{"slots": 3, "jobs": [[1, 2, 2, 2], [2, 3, 1, 0]]}]}
    assert rack.verify(task, [[[1, 0], [3, 0]]])
    assert not rack.verify(task, [plan])
    assert not rack.verify(task, [[[1, 0], [3, 0]], plan])


def test_generated_suites_and_lineages_survive_roundtrip_and_level_changes():
    from experiments.coding_rl import rack

    tasks = [rack.generate(853432, level) for level in (1, 2, 3)]
    assert len({task["lineage"] for task in tasks}) == 1
    assert tasks[0]["cases"] == tasks[-1]["cases"]
    for level, task in enumerate(tasks, 1):
        assert json.loads(json.dumps(task)) == rack.generate(853432, level)
        assert set(task["public"]) == {"instruction", "starter", "example", "edits"}
        assert len(task["public"]["edits"]) == 4
        assert task["level"] == level
        assert task["seed"] == 853432
    others = [rack.generate(seed, 2) for seed in range(32)]
    for field in ("cases", "lineage"):
        assert len({json.dumps(task[field], sort_keys=True) for task in others}) == len(others)
    for field in ("starter", "example"):
        assert len({json.dumps(task["public"][field]) for task in others}) == len(others)
    for level in (0, 4, True):
        with pytest.raises(ValueError):
            rack.generate(42, level)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_only_one_subset_passes_and_each_level_changes_that_many_lines(level):
    from experiments.coding_rl import rack

    masks = set()
    for seed in range(10):
        task = rack.generate(seed, level)
        result = rack.audit(task)
        assert result["ok"], result
        assert not result["reasons"]
        assert result["compared"] >= 3
        assert result["alternative"] > 0
        mask = result["mask"]
        assert mask.bit_count() == level
        masks.add(mask)
        assert [m for m in range(16) if rack.verify(task, rack.trusted(task, m))] == [mask]
    assert len(masks) >= 3


def test_actual_worker_stdio_matches_trusted_execution_for_every_subset():
    from experiments.coding_rl import rack

    task = rack.generate(67291, 2)
    data = "".join(json.dumps(case) + "\n" for case in task["cases"])
    for mask in range(16):
        source = task["public"]["starter"]
        for i, edit in enumerate(task["public"]["edits"]):
            assert source.count(edit["old"]) == 1
            if mask & (1 << i):
                source = source.replace(edit["old"], edit["new"])
        run = subprocess.run(
            [sys.executable, "-B", "-I", "-S", "-c", source],
            input=data,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        assert not run.stderr
        assert [json.loads(line) for line in run.stdout.splitlines()] == rack.trusted(task, mask)


def test_trusted_rejects_non_generator_source_even_after_a_successful_call():
    from experiments.coding_rl import rack

    task = rack.generate(777, 1)
    assert rack.trusted(task, 1)
    for invalid in (-1, 16, 1.0, True):
        with pytest.raises(ValueError):
            rack.trusted(task, invalid)
    task["public"]["edits"][0]["new"] = "raise RuntimeError('untrusted')"
    with pytest.raises(ValueError):
        rack.trusted(task, 1)
    assert not rack.audit(task)["ok"]
    assert rack.audit(rack.generate(777, 1))["ok"]


def test_mutations_cover_acceptance_and_rejection_rules():
    from experiments.coding_rl import rack

    report = rack.mutation_report()
    assert {"release", "deadline", "mirror", "overlap", "false_null", "oracle_only"} <= set(report)
    assert all(killed is True for killed in report.values())


def test_all_two_tick_two_job_requests_agree_on_feasibility_and_every_schedule():
    from experiments.coding_rl.rack import verify
    from experiments.coding_rl.rack.checks import _enumerate
    from experiments.coding_rl.rack.grader import oracle

    problems = schedules = 0
    for width in (1, 2, 3):
        jobs = [
            (release, last, duration, home)
            for release in range(2)
            for last in range(release, 2)
            for duration in (1, 2)
            for home in range(width)
        ]
        for pair in product(jobs, repeat=2):
            case = {"slots": width, "jobs": [list(job) for job in pair]}
            task = {"cases": [case]}
            truth = _enumerate(case)
            assert oracle(case) in (truth or {None}), case
            assert verify(task, [None]) == (not truth), case
            problems += 1
            for plan in product(product(range(2), range(width)), repeat=2):
                answer = [list(move) for move in plan]
                assert verify(task, [answer]) == (plan in truth), (case, plan)
                schedules += 1
    assert (problems, schedules) == (504, 14112)
