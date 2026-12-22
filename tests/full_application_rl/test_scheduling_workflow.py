"""Host checks restricted to these two authored fixtures and their own controls."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from experiments.full_application_rl.generation import scheduling, workflow


def _trusted_worker(domain, index, tmp_path, requests, mask=0):
    """No episode, patch input, or student workspace may enter this helper."""
    assert domain in (scheduling, workflow)
    task = domain.build(index)
    files = task["files"]
    for bit, (name, good, bad, alt) in enumerate(task["edits"]):
        if mask == "alternative" or mask & (1 << bit):
            files[name] = files[name].replace(good, alt if mask == "alternative" else bad)
    for name, source in files.items():
        assert Path(name).name == name
        (tmp_path / name).write_text(source, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "worker.py"],
        cwd=tmp_path,
        input="".join(json.dumps(row) + "\n" for row in requests),
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    return [json.loads(line) for line in result.stdout.splitlines()]


@pytest.mark.parametrize("domain", [scheduling, workflow])
def test_catalog_has_168_distinct_policies(domain):
    outputs = set()
    policies = set()
    for index in range(168):
        task = domain.build(index)
        cases = task["cases"]
        assert 12 <= len(cases) == len(task["expected"]) <= 32
        assert len({json.dumps(row, sort_keys=True) for row in cases}) == len(cases)
        assert len(task["files"]) >= 10
        edits = task["edits"]
        assert len({name for name, *_ in edits}) == len(edits) == 3
        for name, good, bad, alt in edits:
            assert task["files"][name].splitlines().count(good) == 1
            assert len({good, bad, alt}) == 3 and max(map(len, (good, bad, alt))) <= 100
        policies.add(json.dumps(task["semantic"], sort_keys=True))
        # A fixed panel shared by all policies distinguishes actual behavior.
        if index == 0:
            panel = cases[:8]
        assert panel == cases[:8]
        outputs.add(json.dumps(task["expected"][:8], sort_keys=True))
    assert len(outputs) == len(policies) == 168
    for invalid in (-1, 168, True, 3.5):
        with pytest.raises(ValueError):
            domain.build(invalid)


@pytest.mark.parametrize("domain", [scheduling, workflow])
def test_private_reseed_and_repeatability(domain):
    first = domain.build(40)
    second = domain.build(40, seed=4242)
    assert first == domain.build(40, seed=8191)
    for key in ("files", "ticket", "semantic", "edits"):
        assert first[key] == second[key]
    assert first["cases"][0] == second["cases"][0]
    assert first["expected"][0] == second["expected"][0]
    assert first["cases"] != second["cases"]


@pytest.mark.parametrize("domain", [scheduling, workflow])
@pytest.mark.parametrize("index", [0, 22, 43, 167])
def test_jsonl_replay_and_fault_witnesses(domain, index, tmp_path):
    task = domain.build(index)
    cases = task["cases"]
    expected = task["expected"]
    assert _trusted_worker(domain, index, tmp_path, cases * 2) == expected * 2
    assert _trusted_worker(domain, index, tmp_path, cases, "alternative") == expected
    runs = {mask: _trusted_worker(domain, index, tmp_path, cases, mask) for mask in range(1, 8)}
    assert runs[7][0] != expected[0]
    assert all(len(run) == len(cases) and run != expected for run in runs.values())
    for mask in (1, 2, 4):
        assert any(
            all((runs[m][i] != value) == (mask == m) for m in (1, 2, 4))
            for i, value in enumerate(expected)
        )
    assert any(
        runs[7][i] != value and all(runs[7][i] != runs[m][i] for m in (1, 2, 4))
        for i, value in enumerate(expected)
    )


def test_backfill_deadline_and_rejection_cascade(tmp_path):
    request = {
        "closed": [["x", 4, 6]],
        "jobs": [
            ["b", 0, 2, 10, 1, ["x", "y"], "press", ["a"]],
            ["a", 0, 3, 3, 0, ["x"], "press", []],
            ["c", 0, 3, 4, 0, ["x"], "press", []],
            ["d", 0, 1, 14, 1, ["y"], "press", ["c"]],
        ],
    }
    assert _trusted_worker(scheduling, 0, tmp_path, [request]) == [
        {"plan": [["a", "x", 0, 3], ["b", "y", 3, 5]], "missed": ["c"], "blocked": ["d"]}
    ]


def test_rollback_funds_next_order_and_replay_is_scoped(tmp_path):
    request = {
        "stock": {"ink": 3, "paper": 2},
        "orders": {"a": [["ink", 3], ["paper", 3]], "b": [["ink", 3]]},
        "events": [
            [1, "a", "x", "ok"],
            [2, "a", "x", "ok"],
            [3, "a", "y", "retry"],
            [4, "a", "z", "ok"],
            [4, "b", "x", "ok"],
        ],
    }
    assert _trusted_worker(workflow, 0, tmp_path, [request]) == [
        {
            "stock": {"ink": 0, "paper": 2},
            "orders": {"a": ["void", 1, 0, 0], "b": ["done", 1, 0, 0]},
            "returns": [["a", "ink", 3]],
        }
    ]
