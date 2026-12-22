"""Cross-check the capacity worker contract using independently priced intervals."""

import json
import subprocess
import sys
from time import perf_counter

import pytest

from experiments.coding_rl_v2 import data

SELECTED_SEED = 751563553879043609


def replay_request():
    return {
        "bookings": [
            [1, 1, 1, 7, 10, 0, 12, 6],
            [1, 1, 1, 8, 10, 12, 16, 6],
            [1, 1, 2, 7, 10, 17, 33, 6],
            [2, 3, 1, 7, 20, 0, 12, 4],
            [5, 4, 1, 7, 20, 0, 12, 9],
            [2, 2, 1, 7, 10, 0, 12, 2],
            [2, 3, 1, 7, 20, 0, 12, 5],
            [3, 5, 1, 7, 20, 0, 12, 0],
        ],
        "quotes": [[2, 20, 0, 12, 4], [1, 10, 0, 33, 4], [5, 20, 0, 12, 4]],
    }


def run_worker(path, files, requests):
    path.mkdir()
    for name, source in files.items():
        (path / name).write_text(source, encoding="utf-8")
    payload = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in requests)
    started = perf_counter()
    output = subprocess.run(
        [sys.executable, "-B", "worker.py"],
        input=payload,
        text=True,
        cwd=path,
        check=True,
        capture_output=True,
        timeout=45,
    )
    print(
        f"{path.name} {perf_counter() - started:.3f}s, {len(payload)} in, "
        f"{len(output.stdout)} out (ASCII, LF)"
    )
    return [json.loads(row) for row in output.stdout.splitlines()]


def verifier(task):
    scope = {}
    exec(task["judge"], scope)
    return scope


@pytest.mark.parametrize("variant", range(8))
def test_visible_winners_transfer_tombstone_and_quantized_runs(tmp_path, variant):
    task = data.make(12, 3, variant)
    request = replay_request()
    if variant & 2:
        expected = [[60, 5, 12, 0, 12, 0], [192, 0, 1, 16, 17, 4], [0, 0, 12, 0, 12, 4]]
    else:
        start = 17 if variant & 1 else 0
        expected = [
            [60, 5, 12, 0, 12, 1],
            [192, 6, 32, start, start + 16, 8],
            [0, 0, 12, 0, 12, 0],
        ]
    fresh = {"bookings": [], "quotes": [[9, 10, 0, 20, 0]]}
    for system in ("reference", "alternative"):
        answers = run_worker(tmp_path / system, task[system], [request, fresh, request])
        assert answers == [expected, [[0, 0, 20, 0, 20, 0]], expected]
    check = verifier(task)["check"]
    assert check(request, expected) is None
    for pos in range(6):
        wrong = [row.copy() for row in expected]
        wrong[1][pos] += 1
        with pytest.raises(AssertionError):
            check(request, wrong)


@pytest.mark.parametrize("variant", range(8))
def test_audit_requires_each_fault_and_detects_interaction(variant):
    for level in (1, 2, 3):
        for seed in range(4):
            task = data.make(seed, level, variant)
            assert json.loads(json.dumps(task)) == data.make(seed, level, variant)
            details = data.audit(seed, level, variant)
            assert details["ok"], details
            assert details["compared"] >= 8
            assert len(task["defects"]) == level
            assert details["masks"]["0"] == []
            assert len(details["masks"]) == 2**level
            for mask in range(1, 2**level):
                assert details["masks"][str(mask)]
            for bit, fault in enumerate(task["defects"]):
                assert details["witnesses"][fault] in details["masks"][str(1 << bit)]
            if level >= 2:
                assert details["interaction"]


def test_rejects_mutants_and_invalid_descriptors():
    for args in [(True, 1, 0), (1, True, 1), (1, 0, 0), (1, 4, 0), (0, 3, 8), (1, 1, -1)]:
        with pytest.raises(ValueError):
            data.make(*args)
    killed = data.mutation_report(seed=SELECTED_SEED)
    assert len(killed) >= 8
    assert all(killed.values()), killed


@pytest.mark.parametrize("variant", range(8))
def test_written_example_and_grader_sensitivity(tmp_path, variant):
    task = data.make(999, 2, variant)
    samples = task["instruction"].split("\x60\x60\x60json\n")[1:]
    query, expected = [json.loads(x.splitlines()[0]) for x in samples]
    assert run_worker(tmp_path / "sample", task["reference"], [query]) == [expected]
    assert verifier(task)["check"](query, expected) is None
    kills = data.mutation_report(seed=999, level=2, variant=variant)
    assert kills and all(kills.values()), kills


def test_stress_geometry_and_precision(tmp_path):
    task = data.make(SELECTED_SEED, 3, 0)
    grader = verifier(task)
    stress = grader["cases"](True)
    assert len(json.dumps(stress)) < 16 * 1024**2
    assert sum(len(q["quotes"]) for q in stress) > 20000
    answers = run_worker(tmp_path / "reference", task["reference"], stress)
    assert run_worker(tmp_path / "alternative", task["alternative"], stress) == answers
    assert len(json.dumps(answers)) < 8 * 1024**2
    assert any(row[0] > 2**53 for ans in answers for row in ans)
    for request, answer in zip(stress, answers, strict=True):
        assert grader["check"](request, answer) is None


def test_real_workers_reproduce_isolated_and_combined_failures(tmp_path):
    task = data.make(SELECTED_SEED, 3, 0)
    grader = verifier(task)
    cases = grader["cases"]()
    audit = data.audit(SELECTED_SEED, 3, 0)
    for mask in range(8):
        program = task["reference"].copy()
        for bit, module in enumerate(("intake.py", "posting.py", "usage.py")):
            if mask & (1 << bit):
                program[module] = task["starter"][module]
        answers = run_worker(tmp_path / f"mask-{mask}", program, cases)
        failed = []
        for i, (request, answer) in enumerate(zip(cases, answers, strict=True)):
            try:
                grader["check"](request, answer)
            except AssertionError:
                failed.append(i)
        assert failed == audit["masks"][str(mask)]
    assert audit["coupling"] == {
        "case": 6,
        "quote": 1,
        "field": 0,
        "clean": 448,
        "singles": [0, 496, 48],
        "joint": 48,
    }


def test_shape_checks_precede_numeric_equality():
    check = verifier(data.make(12, 3, 0))["check"]
    request = {"bookings": [], "quotes": [[0, 0, 0, 1, 0]]}
    assert check(request, [[0, 0, 1, 0, 1, 0]]) is None
    for bad in [
        None,
        {},
        [],
        [[0, 0, 1, 0, 1]],
        [[0, 0, True, 0, 1, 0]],
        [[0, 0, 1, 0, 1, 0.0]],
        [[0, 0, 1, 0, 1, 0, 0]],
    ]:
        with pytest.raises(AssertionError):
            check(request, bad)
