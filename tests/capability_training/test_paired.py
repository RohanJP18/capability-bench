"""Small, fabricated attempt tables. No experiment data or model access."""

import json

import pytest

from experiments.capability_training.evaluation.paired import report

SEEDS = (11, 17, 23)


def table(tasks=("a1", "a2", "b1")):
    rows = []
    for task in tasks:
        for arm in ("base", "public", "ours", "uniform", "adaptive"):
            for seed in (0,) if arm == "base" else SEEDS:
                for draw in range(5):
                    wins = (arm == "ours" and task == "a1") or (
                        task == "b1"
                        and (
                            (arm == "ours" and (seed == 17 or (seed == 11 and draw == 0)))
                            or (arm == "public" and draw == 0)
                        )
                    )
                    rows.append(
                        dict(
                            id=task,
                            repo=task[0],
                            arm=arm,
                            seed=seed,
                            draw=draw,
                            reward=int(wins),
                            trace_id=str(len(rows)),
                        )
                    )
    return rows


def test_equal_repository_weight_and_training_seed_pairing():
    rows = table()
    result = report(rows)
    assert result == report(rows[::-1]) == json.loads(json.dumps(result, allow_nan=False))
    assert result["tasks"] == result["complete_tasks"] == 3
    assert result["repos"] == result["complete_repos"] == 2
    assert result["training_seeds"] == list(SEEDS)
    arms = result["arms"]
    assert arms["base"]["attempts"] == 15  # one fixed baseline
    assert arms["ours"]["attempts"] == arms["ours"]["valid"] == 45
    assert arms["ours"]["pass_at_1"] == 0.45
    assert arms["ours"]["pass_at_5"] == pytest.approx((1 / 2 + 2 / 3) / 2)
    assert arms["public"]["pass_at_1"] == 0.1
    assert arms["public"]["pass_at_5"] == 0.5
    assert result["primary"] == "ours-public"
    contrasts = result["contrasts"]
    primary = contrasts["ours-public"]
    assert primary["delta"] == 0.35
    assert primary["bounds"] == [0.35, 0.35]
    assert primary["by_repo"] == {"a": 0.5, "b": 0.2}
    assert primary["by_seed"] == {"11": 0.25, "17": 0.65, "23": 0.15}
    assert primary["p_two_sided"] == 0.5
    assert primary["ci95"] == [0.2, 0.5]
    assert contrasts["ours-base"]["by_seed"] == {"11": 0.35, "17": 0.75, "23": 0.25}
    assert contrasts["public-base"]["delta"] == 0.1
    assert contrasts["uniform-ours"]["delta"] == -0.45
    assert contrasts["adaptive-uniform"]["delta"] == 0
    assert contrasts["adaptive-base"]["delta"] == 0
    assert "p_two_sided" not in contrasts["ours-base"]


def test_any_null_drops_whole_task_from_all_arms_but_bounds_use_all_draws():
    rows = table()
    next(row for row in rows if row["arm"] == "adaptive")["reward"] = None
    result = report(rows)
    assert result["coverage"]["a"] == {"tasks": 2, "complete_tasks": 1}
    assert result["complete_tasks"] == 2
    assert result["arms"]["ours"]["pass_at_1"] == 0.2
    assert result["arms"]["ours"]["pass_at_1_bounds"] == [0.45, 0.45]
    arm = result["arms"]["adaptive"]
    assert arm["valid"] == 44
    assert arm["invalid"] == 1
    assert arm["valid_rate"] == 44 / 45
    assert arm["invalid_rate"] == 1 / 45
    assert arm["pass_at_1_bounds"] == [0, 1 / 60]
    assert result["contrasts"]["ours-public"]["delta"] == 0.1
    assert result["contrasts"]["ours-public"]["bounds"] == [0.35, 0.35]
    assert result["contrasts"]["adaptive-uniform"]["bounds"] == [0, 1 / 60]


def test_empty_repository_and_empty_sample():
    rows = table()
    next(row for row in rows if row["id"] == "b1" and row["arm"] == "public")["reward"] = None
    result = report(rows)
    assert result["complete_repos"] == 1
    primary = result["contrasts"]["ours-public"]
    assert primary["by_repo"] == {"a": 0.5}
    assert primary["ci95"] is None
    assert primary["p_two_sided"] == 1
    assert primary["bounds"] == pytest.approx([0.35, 0.35 + 1 / 30])
    for row in rows:
        row["reward"] = None
    result = report(rows)
    assert result["complete_tasks"] == result["complete_repos"] == 0
    assert result["arms"]["base"]["pass_at_5"] is None
    primary = result["contrasts"]["ours-public"]
    assert primary["delta"] is primary["ci95"] is primary["p_two_sided"] is None
    assert primary["bounds"] == [-1, 1]
    assert primary["by_seed"] == {"11": None, "17": None, "23": None}


def test_exact_sign_test_ties_and_limit():
    rows = table(tuple("abcdefghijklmnopq"))
    for row in rows:
        row["reward"] = int(row["arm"] == "ours")
    assert report(rows)["contrasts"]["ours-public"]["p_two_sided"] is None
    eight = [row for row in rows if row["repo"] <= "h"]
    assert report(eight)["contrasts"]["ours-public"]["p_two_sided"] == 2 / 256
    assert report(table(("x", "y")))["contrasts"]["ours-public"]["p_two_sided"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"id": " "},
        {"repo": "other"},
        {"trace_id": "1"},
        {"trace_id": ""},
        {"arm": "unexpected"},
        {"seed": 1},
        {"seed": False},
        {"reward": True},
        {"reward": 1.0},
        {"reward": 2},
        {"draw": False},
        {"draw": -1},
        {"draw": 5},
        {"draw": 1, "trace_id": "fresh"},
    ],
)
def test_invalid_field_or_duplicate(change):
    rows = table()
    rows[0].update(change)
    with pytest.raises(ValueError):
        report(rows)


def test_missing_reward_key_is_not_an_explicit_null():
    rows = table()
    del rows[0]["reward"]
    with pytest.raises(ValueError):
        report(rows)


def test_incomplete_or_unmatched_grid():
    rows = table()
    for partial in ([], rows[1:], rows[5:], rows[:-15], [r for r in rows if r["seed"] != 11]):
        with pytest.raises(ValueError):
            report(partial)
    for row in rows:
        if row["arm"] == "ours" and row["seed"] == 11:
            row["seed"] = 13
    with pytest.raises(ValueError):
        report(rows)
