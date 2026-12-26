"""Check the LFU proof on the pinned history. Only V12 runs the project."""

from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import Hold, h5_workloads
from experiments.full_application_rl.v13.local_generation_v3.h5_discovery import hydrate
from experiments.full_application_rl.v13.local_generation_v3.h5_lfu import design
from experiments.full_application_rl.v13.local_generation_v3.h5_validation import (
    STAGE,
    catalog,
    mask_files,
    overlay,
)
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    run_source_project_tests,
)


@pytest.fixture(scope="module")
def task():
    row = next(row for row in catalog() if row["origin"] == "tkem/cachetools")
    if not sources.repo(row["origin"]).exists():
        pytest.skip("cachetools mirror unavailable")
    return hydrate(row)


def test_private_design_is_repeatable_and_limited_to_lfu(task):
    original = deepcopy(task)
    plan = design(task)
    assert plan == design(task) and task == original
    path = "src/cachetools/__init__.py"
    assert plan["units"] == [[path], [path]]
    producer, consumer = plan["stages"]
    assert producer["function"] == "cachetools.LFUCache.__setitem__"
    assert consumer["function"] == "cachetools.LFUCache.__touch"
    assert producer["path"] == consumer["path"] == path
    assert producer["effect"] != consumer["effect"]
    assert plan["effect_witness"] == "test_both"
    for edits in [*plan["partials"], plan["shortcut"]]:
        assert set(edits) == {path}
        h5_workloads._submission(task, overlay(task, edits))
    variants = [*mask_files(task, plan), overlay(task, plan["shortcut"])]
    assert len({files[path] for files in variants}) == 5


@pytest.mark.parametrize("tree", ["starter_files", "reference_files"])
def test_drift_is_rejected_before_building_controls(task, tree):
    changed = dict(task[tree], **{"tests/test_lfu.py": b""})
    with pytest.raises(Hold):
        design({**task, tree: changed})


def test_v12_only_the_restored_units_pass_and_the_same_victim_requires_both(task):
    plan = design(task)
    producer, consumer = (f"{STAGE}::{s['test']}" for s in plan["stages"])
    endpoint = f"{STAGE}::{plan['effect_witness']}"
    native = "tests/test_lfu.py::LFUCacheTest::test_lfu_tie"
    fresh = {producer, native + "_insert_only"}
    promoted = {consumer, native}
    starter, inserts, touches, reference = mask_files(task, plan)
    suite = [*task["source"]["acceptance_test_paths"], STAGE]
    augmented = dict(task, source=dict(task["source"], acceptance_test_paths=suite))
    inventory = None
    for files, failures, victim in (
        (reference, set(), None),
        (starter, fresh | promoted | {endpoint}, (1, "last")),
        (inserts, promoted | {endpoint}, (1, "last")),
        (touches, fresh | {endpoint}, (3, "first")),
        (h5_workloads._control(task, "heap"), set(), None),
        (h5_workloads._control(task, "slow"), set(), None),
        (overlay(task, plan["shortcut"]), {endpoint}, (5, "updated")),
    ):
        result = run_source_project_tests(
            augmented, files={**files, STAGE: plan["checks"].encode()}
        )
        assert result["exit_code"] == int(bool(failures)), result.get("reason", result["output"])
        if inventory is None:
            inventory = result["collected"]
            assert len(inventory) == len(set(inventory)) == 257 + 3
            assert {producer, consumer, endpoint} <= set(inventory)
        assert result["collected"] == inventory
        assert result["failed"] == result["call_failures"] == sorted(failures), result["output"]
        assert sorted(result["passed"] + result["failed"]) == inventory
        if victim is not None:
            survivors = [1, 3, 5] if producer in failures else [1, 2, 5]
            assert f"survivors {survivors}, evicted {victim!r}" in result["output"]
