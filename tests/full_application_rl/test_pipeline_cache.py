"""Exercise only the two generators' trusted fixtures, never submitted source."""

import json
import subprocess
import sys

import pytest

from experiments.full_application_rl.generation import cache, pipeline


@pytest.mark.parametrize("domain", [pipeline, cache])
def test_catalog_rules_change_observable_behavior(domain):
    signatures = set()
    all_rules = set()
    baseline = domain.build(0)
    for index in range(168):
        task = domain.build(index)
        assert task == domain.build(index)
        assert 12 <= len(task["cases"]) <= 32
        assert len({json.dumps(c) for c in task["cases"]}) == len(task["cases"])
        assert len(task["files"]) >= 10
        assert len({e[0] for e in task["edits"]}) == len(task["edits"]) == 3
        for filename, good, bad, other in task["edits"]:
            assert task["files"][filename].splitlines().count(good) == 1
            assert len({good, bad, other}) == 3
            assert max(map(len, [good, bad, other])) <= 100
        # Compare each policy on exactly the same fixed requests, never random traces.
        assert baseline["cases"][1:12] == task["cases"][1:12]
        signatures.add(json.dumps(task["expected"][1:12]))
        all_rules.add(json.dumps(task["semantic"], sort_keys=True))
        reroll = domain.build(index, seed=17)
        for field in ("files", "ticket", "edits", "semantic"):
            assert task[field] == reroll[field]
        assert task["cases"][0] == reroll["cases"][0]
        assert task["cases"] != reroll["cases"]
    assert len(signatures) == len(all_rules) == 168
    for invalid in (-1, 168, True, 1.5):
        with pytest.raises(ValueError):
            domain.build(invalid)


def _run_trusted_fixture(path, task, mask):
    files = task["files"].copy()
    for bit, (name, good, bad, other) in enumerate(task["edits"]):
        if mask == 8 or mask & (1 << bit):
            files[name] = files[name].replace(good, other if mask == 8 else bad)
    for name, source in files.items():
        (path / name).write_text(source, encoding="utf-8")
    lines = [json.dumps(case) for case in task["cases"]]
    result = subprocess.run(
        [sys.executable, "-B", "-E", "-s", "worker.py"],
        input="\n".join(lines + lines[:1]) + "\n",
        cwd=path,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    outputs = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(outputs) == len(lines) + 1
    assert outputs[0] == outputs[-1]
    return outputs[:-1]


@pytest.mark.parametrize("domain", [pipeline, cache])
@pytest.mark.parametrize("index", [0, 7, 74, 167])
def test_faults_alternatives_and_interactions(tmp_path, domain, index):
    task = domain.build(index)
    results = [_run_trusted_fixture(tmp_path, task, mask) for mask in range(9)]
    assert results[0] == results[8] == task["expected"]
    assert results[7][0] != results[0][0]
    assert all(outputs != results[0] for outputs in results[1:8])
    rows = list(zip(*results, strict=True))
    singles = (1, 2, 4)
    for bit in singles:
        assert any([i for i in singles if row[i] != row[0]] == [bit] for row in rows[1:])
    assert any(len({json.dumps(output) for output in row[:8]}) == 8 for row in rows[1:])


def test_meter_retry_checkpoint_and_replay(tmp_path):
    task = pipeline.build(0)
    task["cases"] = [
        [
            ["sample", "a", "x", 1, 7],
            ["sample", "a", "x", 6, 9],
            ["sample", "b", "x", 2, 4],
            ["sample", "a", "y", 2, 1],
            ["crash"],
            ["sample", "a", "x", 3, 10],
            ["sample", "a", "y", 2, 5],
            ["flush"],
            ["crash"],
        ]
    ]
    assert _run_trusted_fixture(tmp_path, task, 0) == [[[["a", 0, 2, 12], ["b", 0, 1, 4]], 2, 1]]


def test_cache_retag_capacity_and_deadline(tmp_path):
    task = cache.build(0)
    task["cases"] = [
        [
            ["put", "a", 7, 3, ["old"]],
            ["put", "a", 8, 1, ["new"]],
            ["purge", "old"],
            ["put", "b", 9, 3, ["new"]],
            ["get", "a"],
            ["wait", 1],
            ["put", "c", 5, 1, ["old"]],
            ["wait", 1],
            ["get", "b"],
        ]
    ]
    assert _run_trusted_fixture(tmp_path, task, 0) == [[[8, -1], ["a"], [["c", 5, 1]]]]
