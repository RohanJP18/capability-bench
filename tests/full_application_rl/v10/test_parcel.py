"""Check independent route decisions and the generated programs at their JSONL boundary."""

import json
import os

import pytest

from experiments.full_application_rl import core, sandbox
from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.v10 import parcel


def test_connections_use_arrival_and_rejections_leave_capacity_for_later_orders():
    request = {
        "parcels": [
            ["fragile", "A", "C", 1, 9, 3, 1],
            ["urgent", "A", "C", 0, 8, 2, 9],
            ["local", "B", "C", 5, 10, 1, 0],
        ],
        "legs": [
            ["in", "A", "B", 1, 5, 3, 1, 2],
            ["tooSoon", "B", "C", 5, 7, 6, 0, 0],
            ["out", "B", "C", 6, 9, 3, 2, 1],
        ],
    }
    rules = {"order": "due", "route": "fast", "transfer": 1}
    assert parcel._reference(request, rules) == {
        "booked": [["fragile", ["in", "out"], 9, 12], ["local", ["tooSoon"], 7, 0]],
        "held": ["urgent"],
    }
    assert parcel._reference(request, {**rules, "transfer": 3}) == {
        "booked": [["local", ["tooSoon"], 7, 0]],
        "held": ["fragile", "urgent"],
    }


@pytest.mark.parametrize(
    ("route", "winner"),
    [
        ("fast", [["a", "b"], 5, 4]),
        ("cheap", [["a", "c", "d"], 7, 3]),
        ("direct", [["x"], 9, 8]),
    ],
)
def test_three_legs_allowed_four_rejected_and_last_tie_by_route_ids(route, winner):
    request = {
        "parcels": [["p", "A", "E", 0, 9, 1, 1]],
        "legs": [
            ["y", "A", "E", 1, 9, 1, 8, 0],
            ["x", "A", "E", 1, 9, 1, 8, 0],
            ["a", "A", "B", 0, 1, 1, 0, 0],
            ["b", "B", "E", 2, 5, 1, 4, 0],
            ["c", "B", "C", 2, 3, 1, 0, 0],
            ["d", "C", "E", 4, 7, 1, 3, 0],
            ["e", "C", "D", 4, 5, 1, 0, 0],
            ["f", "D", "E", 6, 7, 1, 0, 0],
        ],
    }
    rules = {"order": "priority", "route": route, "transfer": 1}
    assert parcel._reference(request, rules) == {"booked": [["p", *winner]], "held": []}


@pytest.mark.parametrize("invalid", [-1, 12, True, 1.0])
def test_index_outside_catalog(invalid):
    with pytest.raises(ValueError):
        parcel.build(invalid)


def test_policy_effects_on_shared_inputs_and_private_only_reseeding():
    tasks = [parcel.build(i) for i in range(12)]
    assert len({core.digest(t["semantic"]) for t in tasks}) == 12
    assert len({core.digest(t["edits"]) for t in tasks}) == 12
    assert len({core.digest(t["expected"]) for t in tasks}) == 12
    for i, task in enumerate(tasks):
        assert task == parcel.build(i, seed=8191)
        assert task["cases"] == tasks[0]["cases"]
        assert 12 <= len(task["cases"]) == len({core.digest(q) for q in task["cases"]}) <= 32
        other = parcel.build(i, seed=17239)
        assert factory.expose(other) == factory.expose(task)
        assert task["cases"] != other["cases"]
        assert task["files"] == other["files"]
        assert task["edits"] == other["edits"]


def test_each_solution_reachable_through_single_line_edits():
    for i in range(12):
        task = parcel.build(i)
        assert len(task["files"]) >= 10
        assert len({edit[0] for edit in task["edits"]}) == len(task["edits"]) == 3
        for mask in (0, 8):
            episode = core.reset(factory.expose(task), seed=1)
            for file, good, bad, alt in task["edits"]:
                lines = episode.files[file].splitlines()
                assert lines.count(bad) == 1
                assert max(map(len, (good, bad, alt))) <= 100
                replacement = alt if mask == 8 else good
                command = f"edit {file} {lines.index(bad) + 1} {replacement.strip()}"
                assert episode.step(command)["status"] == "edited"
            episode.step("submit")
            assert episode.submit() == factory.apply(task, mask)


def _reschedule(request):
    # Neither input ordering nor moving the entire timetable should affect allocations.
    return {
        key: [[*row[:3], row[3] + 60, row[4] + 60, *row[5:]] for row in reversed(rows)]
        for key, rows in request.items()
    }


def _shifted(output):
    return {
        "booked": [
            [name, legs, arrival + 60, cost] for name, legs, arrival, cost in output["booked"]
        ],
        "held": output["held"],
    }


def test_route_and_price_are_invariant_to_reordering_and_a_clock_shift():
    for i in range(12):
        task = parcel.build(i)
        for case, expected in zip(task["cases"], task["expected"], strict=True):
            actual = parcel._reference(_reschedule(case), task["semantic"])
            assert actual == _shifted(expected)


@pytest.mark.skipif(os.getenv("CODING_RL_TEST_DOCKER") != "1", reason="requires Docker")
@pytest.mark.parametrize("seed", [8191, 17239])
@pytest.mark.parametrize("start", [0, 6])
def test_every_fault_mask_in_docker(monkeypatch, seed, start):
    monkeypatch.setattr(sandbox, "ROOT", core.ROOT / "v10")
    tasks = [parcel.build(i, seed=seed) for i in range(start, start + 6)]
    panel = []
    for task in tasks:
        cases = task["cases"]
        replay = cases + [_reschedule(q) for q in cases] + cases[:1]
        panel.append(
            dict(
                programs=[factory.apply(task, mask) for mask in range(9)],
                stdin="".join(core.raw(q) + "\n" for q in replay),
            )
        )
    result = sandbox.launch(factory.CONTROLS, panel, timeout=110)
    assert result.returncode == 0, result.stderr[-512:]
    lines = result.stdout.splitlines()
    assert len(lines) == 9 * len(tasks)
    for j, task in enumerate(tasks):
        expected = task["expected"]
        outputs = []
        for wire in lines[j * 9 : j * 9 + 9]:
            rows = [json.loads(line) for line in json.loads(wire).splitlines()]
            original = rows[: len(expected)]
            assert rows == original + [_shifted(out) for out in original] + original[:1]
            outputs.append(original)
        assessment = factory.evaluate(expected, outputs)
        assert assessment["ok"], (start + j, assessment)
        # Timing and capacity must jointly cause a different route for one consignment.
        assert any(
            mask == 3
            and all(
                any(row[0] == key and row[1] != path for row in outputs[k][q]["booked"])
                for k in (0, 1, 2, 4)
            )
            for mask, q in assessment["interactions"]
            for key, path, *_ in outputs[3][q]["booked"]
        )
