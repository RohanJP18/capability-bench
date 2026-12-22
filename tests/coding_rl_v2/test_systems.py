"""End-to-end contracts for the gateway incident generator and its private grader."""

import json
import subprocess
import sys

import pytest


def family():
    from experiments.coding_rl_v2 import systems

    return systems


def run_worker(tmp_path, files, batch):
    for name, source in files.items():
        (tmp_path / name).write_text(source, encoding="utf-8")
    lines = "".join(json.dumps(x) + "\n" for x in batch)
    proc = subprocess.run(
        [sys.executable, "-B", "worker.py"],
        input=lines,
        cwd=tmp_path,
        timeout=45,
        capture_output=True,
        check=True,
        text=True,
    )
    return [json.loads(line) for line in proc.stdout.splitlines()]


def validator(task):
    namespace = {}
    exec(task["judge"], namespace)
    return namespace


def incident():
    # Two independent primaries share a failure domain. Their joint takeover
    # would overflow node 2, even though either alone fits.
    return {
        "zone": [1, 1, 2, 3],
        "limit": [[9, 9], [9, 9], [6, 6], [9, 10]],
        "events": [
            [0, [[1, 0, 2, 2, 4, 2]]],
            [0, [[2, 1, 2, 2, 3, 1], [3, 3, 0, 2, 9, 1]]],
            [1, [[2, 1, 2, 2, 3, 1], [1, 3, 2, 2, 4, 1]]],
            [2, [[4, 0, 3, 1, 6, 0]]],
            [3, [[4, 0, 3, 1, 6, 0]]],
        ],
    }


def test_public_examples_reproduce(tmp_path):
    task = family().make(0, 3, 0)
    examples = task["instruction"].split("```jsonl\n")
    inputs, outputs = (
        [json.loads(line) for line in block.split("```")[0].splitlines()] for block in examples[1:]
    )
    assert inputs
    assert run_worker(tmp_path, task["reference"], inputs) == outputs


@pytest.mark.parametrize("variant", range(8))
def test_reroute_is_atomic_and_expiration_inclusive(tmp_path, variant):
    task = family().make(0, 3, variant)
    assert json.loads(json.dumps(task)) == family().make(0, 3, variant)
    requests = [incident()] * 2
    judge = validator(task)
    for role in ("reference", "alternative"):
        path = tmp_path / role
        path.mkdir()
        replies = run_worker(path, task[role], requests)
        assert len(replies) == 2
        for reply in replies:
            assert [v is None for v in reply] == [True, False, True, False, True]
            assert judge["check"](incident(), reply) is None


def test_reject_any_invalid_proof_but_accept_each_valid_one():
    check = validator(family().make(0, 3, 0))["check"]
    for proof in ([2, 1], [0, 3]):
        assert check(incident(), [None, proof, None, [0, -1], None]) is None
    for bad in (None, False, [], [0, 1], [2, True], [2.0, 1], [2, 2], [2, 1, 0], [-1, 1]):
        with pytest.raises(AssertionError):
            check(incident(), [None, bad, None, [0, -1], None])
    for bad in (None, [None] * 5, [], {}, [None, [2, 1], None, [0, -1], None, None]):
        with pytest.raises(AssertionError):
            check(incident(), bad)


@pytest.mark.parametrize("args", [(True, 2, 0), (3, 4, 0), (0, 0, 0), (3, 2, 8), (4, 2, -1)])
def test_invalid_combinations_are_rejected(args):
    with pytest.raises(ValueError):
        family().make(*args)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_no_partial_repair_passes_and_coupling_is_observable(level):
    for variant in range(8):
        task = family().make(variant, level, variant)
        evidence = family().audit(variant, level, variant)
        assert evidence["ok"], evidence
        assert evidence["compared"] > 10
        assert set(evidence["witnesses"]) == set(task["defects"])
        assert len(evidence["witnesses"]) == level
        masks = evidence["masks"]
        assert masks["0"] == []
        assert all(masks[str(i)] for i in range(1, 2**level))
        for j, defect in enumerate(task["defects"]):
            witness = evidence["witnesses"][defect]
            assert witness in masks[str(1 << j)]
            assert all(witness not in masks[str(1 << k)] for k in range(level) if k != j)
        # A repair in any single module must leave all other stages testable.
        changed = [f for f, src in task["starter"].items() if task["reference"][f] != src]
        assert len(changed) == level
        if level > 1:
            assert evidence["interaction"]
            full = 2**level - 1
            assert set(masks[str(full)]).difference(*(masks[str(i)] for i in range(full)))


def test_validator_mutations_have_separating_fixtures():
    report = family().mutation_report()
    assert len(report) >= 6
    assert all(report.values()), report
    selected = family().mutation_report(seed=172106467968617484)
    assert all(selected.values()), selected


def test_stress_replay_fits_transport_and_has_skewed_load(tmp_path):
    task = family().make(577, 3, 0)
    judge = validator(task)
    batch = judge["cases"](True)
    assert max(len(request["events"]) for request in batch) >= 30000
    assert sum(len(json.dumps(r)) + 1 for r in batch) < 16 * 1024**2
    for role in ("reference", "alternative"):
        path = tmp_path / role
        path.mkdir()
        answers = run_worker(path, task[role], batch)
        assert sum(len(json.dumps(a)) + 1 for a in answers) < 8 * 1024**2
        for request, answer in zip(batch, answers, strict=True):
            judge["check"](request, answer)
