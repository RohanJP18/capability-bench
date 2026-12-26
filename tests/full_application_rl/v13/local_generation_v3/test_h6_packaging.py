"""Verify the Packaging prerelease dependency against real history in offline V12."""

from copy import deepcopy
from pathlib import Path

import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    h5_discovery,
    h5_evaluation,
    h5_proof,
    h5_study,
    h5_validation,
)
from experiments.full_application_rl.v13.local_generation_v3.h5_validation import BLIND, STAGE
from experiments.full_application_rl.v13.local_generation_v3.h6_packaging import design
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import _tree_root
from tools.lg3_h_report import _pool

_V5 = Path("results/full-application-rl/v13/local-generation-v3/h-v5")
_RANGES = "src/packaging/ranges.py"


@pytest.fixture(scope="module")
def spec():
    return next(s for s in h5_validation.catalog() if s["candidate_index"] == 3330)


@pytest.fixture(scope="module")
def task(spec):
    pool = _V5 / "pool1"
    if not pool.is_dir() or not sources.repo(spec["origin"]).exists():
        pytest.skip("local discovery pool or Packaging mirror unavailable")
    row = _pool(pool)[0][spec["candidate_index"] - 1]
    assert row["candidate_index"] == 3330 and row["task_id"] == spec["task_id"]
    return h5_discovery.hydrate(row)


def test_refuse_other_history_before_reading_files(spec):
    with pytest.raises(Hold, match="unsupported Packaging history"):
        design({"task_id": "0" * 64, "source": spec})


@pytest.mark.parametrize("tree", ["starter_files", "reference_files"])
def test_refuse_tree_drift(task, tree):
    changed = {**task[tree], _RANGES: b""}
    with pytest.raises(Hold, match="unverified Packaging"):
        design({**task, tree: changed})


def test_distinct_partial_repairs_share_one_file(task):
    original = deepcopy(task)
    plan = design(task)
    assert plan == design(task) and task == original
    assert [s["function"] for s in plan["stages"]] == [
        "packaging.ranges.VersionRange._build",
        "packaging.ranges.VersionRange.union",
    ]
    assert all(s["path"] == _RANGES for s in plan["stages"])
    assert "_pre_region" not in plan["checks"] and "_bounds" not in plan["checks"]
    for unit, edits in zip(plan["units"], plan["partials"], strict=True):
        assert set(unit) == edits.keys() == set(task["source"]["production_paths"])
    starter, clipped, merged, reference = h5_validation.mask_files(task, plan)
    shortcut = h5_validation.overlay(task, plan["shortcut"])
    assert starter == task["starter_files"] and reference == task["reference_files"]
    for variant in (clipped, merged, shortcut):
        assert {p for p in reference if variant[p] != reference[p]} == {_RANGES}
    trees = [starter, clipped, merged, reference, shortcut]
    assert len({_tree_root(files, task["starter_modes"]) for files in trees}) == 5


def test_v12_only_both_repairs_keep_previews_inside_the_cap(spec, task):
    private = _V5 / "private"
    if not (private / task["task_id"]).is_dir():
        pytest.skip("private Packaging controls unavailable")
    prepared, _, prior_checks, prior_variants = h5_study.prepare(spec, private)
    assert prepared == task
    plan = design(task)
    checks = h5_validation.suite(task, prior_checks[BLIND], plan["checks"])
    masks = h5_validation.mask_files(task, plan)
    variants = {f"mask{i}": files for i, files in enumerate(masks)}
    variants["shortcut"] = h5_validation.overlay(task, plan["shortcut"])
    variants["alternative"] = prior_variants["alternative"]
    runs = {name: h5_validation.execute(task, files, checks) for name, files in variants.items()}

    clip, merge = (f"{STAGE}::{s['test']}" for s in plan["stages"])
    both = f"{STAGE}::{plan['effect_witness']}"
    inventory = runs["mask3"]["collected"]
    assert len(set(inventory)) == len(inventory) == 5622 + 3
    prior = set(runs["mask0"]["passed"])
    assert len(prior) == 5584
    for name, expected, failures in (
        ("mask0", {clip, merge, both}, 41),
        ("mask1", {merge, both}, 17),
        ("mask2", {clip, both}, 12),
        ("mask3", set(), 0),
        ("shortcut", set(), 2),
        ("alternative", set(), 0),
    ):
        run = runs[name]
        assert run["collected"] == sorted(run["passed"] + run["failed"]) == inventory
        assert run["failed"] == run["call_failures"]
        assert prior <= set(run["passed"])
        assert len(run["failed"]) == failures, run["output"]
        assert set(run["failed"]) & {clip, merge, both} == expected, run["output"]

    # The independent panel also isolates each omission and catches both on
    # two shared cases, even without the three stage checks.
    blind = {node for node in inventory if node.startswith(BLIND + "::")}
    clipped = blind.intersection(runs["mask1"]["failed"])
    merged = blind.intersection(runs["mask2"]["failed"])
    assert len(clipped - merged) == len(merged - clipped) == 1
    assert len(clipped & merged) == 2

    # Both omissions leak the same preview above the cap. Only the global
    # policy also leaks the earlier preview. Check the observed filter output.
    leaked = ["7.0rc1", "8.1b1", "8.1", "7.2.dev3", "7.0rc1"]
    for name in ("mask0", "mask1", "mask2"):
        observed = leaked if name == "mask2" else ["6.5b1", *leaked]
        assert f"selected {observed!r}" in runs[name]["output"]

    result = h5_evaluation.compile_proof(task, spec, plan, runs, h5_study._authors(spec), checks)
    proof = result["proof"]
    assert proof["isolates"] == [clip, merge] and proof["coupled"] == both
    assert proof["shortcuts"][0]["witness"].startswith(BLIND + "::")
    assert set(proof["prior"]) == prior
    decision = h5_proof.assess(task["task_id"], proof)
    assert decision == result["decision"] and decision["eligible"]
    assert decision["tier"] == "advanced" and decision["advanced_rule"] == "a"
    assert decision["kind"] == "semantic" and decision["diagnostic_only"]
