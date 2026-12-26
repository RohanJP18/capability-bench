"""Check the Pluggy hook interaction on pinned history inside offline V12."""

from copy import deepcopy
from pathlib import Path

import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    h5_discovery,
    h5_validation,
    h6_query,
)
from experiments.full_application_rl.v13.local_generation_v3.h5_validation import BLIND, STAGE
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _has_failure_witness,
    _tree_root,
)
from tools.lg3_h_report import _pool

_RESULTS = Path("results/full-application-rl/v13/local-generation-v3")


@pytest.fixture(scope="module")
def task():
    pool = _RESULTS / "h-v5/pool1"
    if not pool.is_dir() or not sources.repo("pytest-dev/pluggy").exists():
        pytest.skip("local discovery pool or Pluggy mirror unavailable")
    row = _pool(pool)[0][h6_query.INDEX - 1]
    assert row["candidate_index"] == h6_query.INDEX
    return h5_discovery.hydrate(row)


def test_unrelated_history_is_refused():
    with pytest.raises(Hold, match="unsupported Pluggy history"):
        h6_query.design({"task_id": "0" * 64, "source": {}})


def test_native_suite_cannot_be_dropped(task):
    source = {**task["source"], "acceptance_test_paths": []}
    with pytest.raises(Hold, match="unsupported Pluggy history"):
        h6_query.design({**task, "source": source})


def test_controls_are_distinct_historical_file_masks(task):
    original = deepcopy(task)
    plan = h6_query.design(task)
    assert plan == h6_query.design(task) and task == original
    manager, hooks = "src/pluggy/_manager.py", "src/pluggy/_hooks.py"
    assert plan["units"] == [[manager], [hooks]]
    assert [s["path"] for s in plan["stages"]] == [manager, hooks]
    masks = h5_validation.mask_files(task, plan)
    for mask, files in enumerate(masks):
        for bit, path in enumerate([manager, hooks]):
            tree = "reference_files" if mask & (1 << bit) else "starter_files"
            assert files[path] == task[tree][path]
    shortcut = h5_validation.overlay(task, plan["shortcut"])
    assert len({_tree_root(f, task["starter_modes"]) for f in [*masks, shortcut]}) == 5
    public = h5_validation.public_task(task, h6_query.REQUEST, "advanced")
    assert not set(task["source"]["test_paths"]) & public["starter_files"].keys()
    assert all(
        name in public["prompt"] for name in ("direct hook calls", "call_extra", "call_historic")
    )


@pytest.mark.parametrize("tree", ["starter_files", "reference_files"])
def test_changed_history_is_refused(task, tree):
    altered = {**task[tree], "src/pluggy/_hooks.py": b""}
    with pytest.raises(Hold, match="unverified Pluggy"):
        h6_query.design({**task, tree: altered})


def test_v12_only_both_repairs_deliver_the_registered_default(task):
    plan = h6_query.design(task)
    registration, delivery = (f"{STAGE}::{s['test']}" for s in plan["stages"])
    endpoint = f"{STAGE}::{plan['effect_witness']}"
    checks = {STAGE: plan["checks"].encode()}
    variants = h5_validation.mask_files(task, plan) + [
        h5_validation.overlay(task, plan["shortcut"])
    ]
    results = [h5_validation.execute(task, files, checks) for files in variants]
    starter, manager, hooks, reference, shortcut = results
    assert _has_failure_witness(task, reference, starter)
    assert len(set(reference["collected"])) == len(reference["collected"]) == 26 + 3
    assert reference["passed"] == reference["collected"]
    prior = set(starter["passed"])
    assert len(prior) == 18
    stages = {registration, delivery, endpoint}
    for run, expected, native_failures in (
        (starter, stages, 8),
        (manager, {delivery, endpoint}, 8),
        (hooks, {registration, endpoint}, 7),
        (reference, set(), 0),
        (shortcut, {endpoint}, 0),
    ):
        assert run["collected"] == reference["collected"]
        assert sorted(run["passed"] + run["failed"]) == reference["collected"]
        assert run["failed"] == run["call_failures"]
        assert prior <= set(run["passed"])
        assert set(run["failed"]) & stages == expected, run["output"]
        assert len(set(run["failed"]) - stages) == native_failures, run["output"]
    assert "PluginValidationError" in hooks["output"]
    for run in (manager, shortcut):
        assert "HookCallError: hook call must provide argument 'service'" in run["output"]


def test_v12_independent_cases_distinguish_alternative_and_shortcut(task):
    folder = _RESULTS / "h-v6/private" / task["task_id"]
    if not folder.is_dir():
        pytest.skip("private independent controls unavailable")
    plan = h6_query.design(task)
    checks = h5_validation.suite(task, (folder / "blind.py").read_bytes(), plan["checks"])
    edits = {
        p: (folder / "alternative" / p).read_bytes() for p in task["source"]["production_paths"]
    }
    alternative = h5_validation.overlay(task, edits)
    assert alternative != task["reference_files"]
    accepted = h5_validation.execute(task, alternative, checks)
    shortcut = h5_validation.overlay(task, plan["shortcut"])
    rejected = h5_validation.execute(task, shortcut, checks)
    assert accepted["exit_code"] == 0 and rejected["exit_code"] == 1, accepted["output"]
    assert accepted["passed"] == accepted["collected"] == rejected["collected"], accepted["output"]
    assert sorted(rejected["passed"] + rejected["failed"]) == rejected["collected"]
    assert rejected["failed"] == rejected["call_failures"]
    assert any(n.startswith(BLIND + "::") for n in rejected["failed"]), rejected["output"]
