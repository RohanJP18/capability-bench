"""Trusted author fixtures only. Never load or execute a submission here."""

import json
import os
import subprocess
import sys

import pytest

from experiments.full_application_rl.generation import inventory, reconciliation


def _authored_worker(tmp_path, family, index, mask, requests):
    # Take only the locally authored sources and exact predefined control lines.
    task = family.build(index)
    files = task["files"]
    for bit, (name, good, bad, alt) in enumerate(task["edits"]):
        assert files[name].splitlines().count(good) == 1
        if mask == "alternate" or mask & (1 << bit):
            files[name] = files[name].replace(good, alt if mask == "alternate" else bad)
    for name, source in files.items():
        (tmp_path / name).write_text(source, encoding="utf8")
    run = subprocess.run(
        [sys.executable, "-B", "-E", "-s", "worker.py"],
        cwd=tmp_path,
        check=True,
        text=True,
        capture_output=True,
        timeout=10,
        input="".join(json.dumps(request) + "\n" for request in requests),
    )
    return [json.loads(row) for row in run.stdout.splitlines()]


@pytest.mark.parametrize("family", [inventory, reconciliation])
@pytest.mark.parametrize(
    "index", range(168) if os.environ.get("V8_LEDGER_SWEEP") == "1" else [0, 167]
)
def test_authored_controls(tmp_path, family, index):
    task = family.build(index)
    requests = [*task["cases"], task["cases"][0]]
    answers = [*task["expected"], task["expected"][0]]
    for mask in (0, "alternate"):
        assert _authored_worker(tmp_path, family, index, mask, requests) == answers
    faulty = {
        mask: _authored_worker(tmp_path, family, index, mask, requests) for mask in range(1, 8)
    }
    assert all(len(values) == len(answers) and values != answers for values in faulty.values())
    assert faulty[7][0] != answers[0]
    singles = (1, 2, 4)
    for target in singles:
        assert any(
            [m for m in singles if faulty[m][case] != answer] == [target]
            for case, answer in enumerate(answers)
        )
    assert any(
        faulty[7][case] not in [answer, *(faulty[m][case] for m in singles)]
        for case, answer in enumerate(answers)
    )


@pytest.mark.parametrize("family", [inventory, reconciliation])
def test_rules_change_fixed_outcomes(family):
    # Shared inputs prove distinct behavior without relying on rule names or random cases.
    tasks = [family.build(index) for index in range(168)]
    signatures = []
    for task in tasks:
        fixed = dict(zip(map(json.dumps, task["cases"]), task["expected"], strict=True))
        assert len(fixed) == len(task["cases"])
        assert len({edit[0] for edit in task["edits"]}) == 3
        signatures.append(fixed)
    fresh = family.build(83, seed=2027)
    common = sorted(
        set(map(json.dumps, fresh["cases"])).intersection(*(set(s) for s in signatures))
    )
    assert len({json.dumps([s[key] for key in common]) for s in signatures}) == 168
    assert len({json.dumps(task["semantic"], sort_keys=True) for task in tasks}) == 168
    assert len({tuple(task["edits"]) for task in tasks}) >= 8
    assert family.build(83) == tasks[83]
    assert fresh["cases"] != tasks[83]["cases"]
    for key in ("files", "edits", "ticket", "semantic"):
        assert fresh[key] == tasks[83][key]
    for key in ("cases", "expected"):
        assert fresh[key][0] == tasks[83][key][0]
    for invalid in (-1, 168):
        with pytest.raises(ValueError):
            family.build(invalid)


def test_refund_correction_caps_and_signed_bank_postings(tmp_path):
    # Friday clears on Monday. The fully refunded sale still costs five cents.
    batch = {
        "charges": [[3, 8, 4, 1250], [1, 8, 4, 500]],
        "credits": [[3, 1, 900], [3, 1, 250], [1, 1, 600]],
        "deposits": [[8, 7, 1000], [8, 7, -10], [8, 5, 9]],
    }
    assert _authored_worker(tmp_path, reconciliation, 0, 0, [batch]) == [
        [[8, 5, 0, 9, 9], [8, 7, 983, 990, 7]]
    ]


def test_timeout_precedes_ship_and_retries_even_without_a_tick_event(tmp_path):
    # One tick after grant stock is released. Two subsequent awards expire during a gap.
    batch = {
        "stock": [[7, 4]],
        "events": [
            [0, "hold", 1, 7, 4],
            [0, "hold", 2, 7, 3],
            [0, "hold", 3, 7, 2],
            [1, "ship", 1],
            [4, "cancel", 2],
        ],
        "until": 5,
    }
    assert _authored_worker(tmp_path, inventory, 0, 0, [batch]) == [
        {
            "stock": [[7, 4, 0]],
            "orders": [[1, "expired", 0, 1], [2, "expired", 1, 2], [3, "expired", 2, 3]],
        }
    ]
