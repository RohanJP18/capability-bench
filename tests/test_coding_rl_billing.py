"""Hand-computed histories and executable checks for the service credit family."""

import json
import subprocess
import sys
from copy import deepcopy

import pytest


def _row(logged, seq, start, stop, cents, *, account="a", item="i", service="s"):
    return dict(
        account=account,
        item=item,
        service=service,
        logged=logged,
        seq=seq,
        start=start,
        stop=stop,
        cents=cents,
    )


def _query(at, lo, hi, account="a"):
    return dict(account=account, as_of=at, lo=lo, hi=hi)


def _history(**changes):
    rules = {
        "include_tick": True,
        "high_seq": True,
        "per_service": True,
        "include_stop": False,
        "include_hi": False,
        "early": True,
    }
    rules.update(changes)
    return {
        "rules": rules,
        "cases": [
            {
                "credits": [
                    _row(8, 1, 10, 13, 0),  # Void after two same-tick corrections.
                    _row(4, 1, 10, 13, 8),  # 3, 3, 2
                    _row(6, 3, 12, 14, 5),  # 3, 2
                    _row(5, 1, 10, 13, 99, account="b"),
                    _row(6, 2, 10, 13, 9),
                    _row(7, 1, 10, 13, 1, service="t"),
                ],
                "queries": [
                    _query(6, 10, 12),
                    _query(4, 10, 12),
                    _query(7, 10, 14),
                    _query(5, 10, 13, "b"),
                    _query(9, 10, 14),
                    _query(4, 10, 11),
                ],
            },
            {"credits": [], "queries": [_query(6, 10, 12)]},
        ],
    }


@pytest.mark.parametrize(
    "changes, cents",
    [
        ({}, [0, 6, 6, 99, 1, 3]),
        ({"include_tick": False}, [6, 0, 5, 0, 1, 0]),
        ({"high_seq": False}, [6, 6, 10, 99, 1, 3]),
        ({"per_service": False}, [0, 6, 1, 99, 0, 3]),
        ({"include_stop": True}, [0, 4, 5, 75, 1, 2]),
        ({"include_hi": True}, [3, 8, 6, 99, 1, 6]),
        ({"early": False}, [0, 5, 6, 99, 1, 2]),
    ],
)
def test_current_knowledge_replaces_old_coverage_before_proration(changes, cents):
    from experiments.coding_rl import billing

    task = _history(**changes)
    assert billing.verify(task, [cents, [0]])
    task["cases"][0]["credits"].reverse()
    assert billing.verify(task, [cents, [0]])


@pytest.mark.parametrize(
    "outputs",
    [
        None,
        {},
        [],
        [[0, 6, 6, 99, 1, 3]],
        [[0, 6, 6, 99, 1, 3], [0], []],
        [[0, 6, 6, 99, 1], [0]],
        [[0, 6, 6, 99, 1, 3], [0, 0]],
        [[0, 6, 6, 99, 1, 3], [1]],
        [[6, 0, 6, 99, 1, 3], [0]],
        [[0, 6, 6, 99, True, 3], [0]],
        [[0, 6.0, 6, 99, 1, 3], [0]],
        [[0, 6, 6, 99, 1, 3], ["0"]],
        [[0, 6, 6, 99, 1, 3], (0,)],
        [[0, 6, 6, 99, 1, 3], 0],
    ],
)
def test_grader_rejects_partial_wrong_and_malformed_batches(outputs):
    from experiments.coding_rl import billing

    assert billing.verify(_history(), outputs) is False


@pytest.mark.parametrize("level", [1, 2, 3])
def test_one_passing_mask_for_each_task_and_no_fixed_positions(level):
    from experiments.coding_rl import billing

    masks = set()
    for seed in range(16):
        task = billing.generate(seed, level)
        before = json.loads(json.dumps(task))
        report = billing.audit(task)
        assert report["ok"] and report["reasons"] == []
        assert report["compared"] == len(task["cases"]) > 1
        assert report["alternative"] > 0
        passing = []
        for mask in range(16):
            if billing.verify(task, billing.trusted(task, mask)):
                passing.append(mask)
        assert passing == [report["mask"]]
        assert passing[0].bit_count() == level
        masks.add(passing[0])
        assert task == before == billing.generate(seed, level)
    assert len(masks) > 2


def test_edits_commute_and_real_stdio_matches_trusted_and_public_example():
    from experiments.coding_rl import billing

    task = billing.generate(4619, 3)
    public = task["public"]
    assert set(public) == {"instruction", "starter", "example", "edits"}
    assert len(public["edits"]) == 4
    for mask in range(16):
        source = public["starter"]
        for index, edit in reversed(list(enumerate(public["edits"]))):
            assert set(edit) == {"old", "new"}
            assert source.count(edit["old"]) == 1
            if mask & (1 << index):
                source = source.replace(edit["old"], edit["new"])
        example = public["example"]
        requests = [*task["cases"], example["request"]]
        process = subprocess.run(
            [sys.executable, "-I", "-B", "-c", source],
            input="".join(json.dumps(item) + "\n" for item in requests),
            timeout=5,
            capture_output=True,
            check=True,
            text=True,
        )
        outputs = [json.loads(line) for line in process.stdout.splitlines()]
        assert outputs[:-1] == billing.trusted(task, mask)
        if billing.verify(task, outputs[:-1]):
            assert outputs[-1] == example["answer"]


def test_clones_keep_lineage_and_seed_changes_the_underlying_history():
    from experiments.coding_rl import billing

    one = billing.generate(42, 1)
    three = billing.generate(42, 3)
    other = billing.generate(43, 1)
    assert one["lineage"] == three["lineage"] != other["lineage"]
    assert one["cases"] == three["cases"] != other["cases"]
    assert one["public"]["example"] != other["public"]["example"]
    assert one["public"]["example"]["request"] not in one["cases"]


def test_untrusted_sources_are_rejected_and_bad_suite_fails_audit():
    from experiments.coding_rl import billing

    task = billing.generate(13, 2)
    for target in ("starter", "edits"):
        damaged = deepcopy(task)
        if target == "starter":
            damaged["public"]["starter"] = "raise AssertionError"
        else:
            damaged["public"]["edits"][0]["new"] = "raise AssertionError"
        with pytest.raises(ValueError):
            billing.trusted(damaged, 15)
        assert not billing.audit(damaged)["ok"]
    damaged = deepcopy(task)
    damaged["cases"] = [{"credits": [], "queries": [_query(5, 1, 4)]}]
    assert not billing.audit(damaged)["ok"]
    assert not billing.verify({"cases": [], "rules": task["rules"]}, [])


@pytest.mark.parametrize("invalid", [0, 4, -1, True, "2", 1.0])
def test_bad_level_rejected(invalid):
    from experiments.coding_rl import billing

    with pytest.raises(ValueError):
        billing.generate(1, invalid)


@pytest.mark.parametrize("invalid", [16, -1, True, "2", 1.0])
def test_bad_mask_rejected(invalid):
    from experiments.coding_rl import billing

    with pytest.raises(ValueError):
        billing.trusted(billing.generate(1, 1), invalid)


def test_mutations_catch_real_grading_defects():
    from experiments.coding_rl import billing

    report = billing.mutation_report()
    assert {"missing_case", "loose_integer", "one_cent_slack", "wrong_cutoff"} <= report.keys()
    assert all(killed is True for killed in report.values())
