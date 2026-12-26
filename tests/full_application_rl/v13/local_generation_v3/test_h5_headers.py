"""Exercise private h11 controls through the networkless V12 runner only."""

from copy import deepcopy
from pathlib import Path

import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import Hold
from experiments.full_application_rl.v13.local_generation_v3.h5_discovery import hydrate
from experiments.full_application_rl.v13.local_generation_v3.h5_headers import design
from experiments.full_application_rl.v13.local_generation_v3.h5_validation import (
    STAGE,
    catalog,
    mask_files,
    overlay,
)
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _tree_root,
    run_source_project_tests,
)


@pytest.fixture(scope="module")
def task():
    row = next(row for row in catalog() if row["origin"] == "python-hyper/h11")
    if not sources.repo(row["origin"]).exists():
        pytest.skip("h11 mirror unavailable")
    return hydrate(row)


def test_private_design_is_stable_and_limited_to_the_repair(task):
    original = deepcopy(task)
    plan = design(task)
    assert plan == design(task) and task == original
    producer, consumer = plan["stages"]
    assert (
        producer["function"] == "h11._connection.Connection._clean_up_response_headers_for_sending"
    )
    assert consumer["function"] == "h11._writers.write_headers"
    assert producer["effect"] != consumer["effect"]
    assert plan["effect_witness"] == "test_both"
    for stage, unit, edits in zip(plan["stages"], plan["units"], plan["partials"], strict=True):
        assert stage["path"] in unit
        assert set(unit) == edits.keys()
    variants = [*mask_files(task, plan), overlay(task, plan["shortcut"])]
    assert len({_tree_root(files, task["starter_modes"]) for files in variants}) == 5
    assert "raw_items" not in plan["checks"] and "h11._" not in plan["checks"]


@pytest.mark.parametrize("tree", ["starter_files", "reference_files"])
def test_refuse_drift_before_constructing_partials(task, tree):
    altered = {**task[tree], "h11/_writers.py": b""}
    with pytest.raises(Hold):
        design({**task, tree: altered})


def _run(task, plan, files):
    paths = [*task["source"]["acceptance_test_paths"], STAGE]
    augmented = dict(task, source=dict(task["source"], acceptance_test_paths=paths))
    result = run_source_project_tests(augmented, files={**files, STAGE: plan["checks"].encode()})
    assert result["exit_code"] in (0, 1), result.get("reason", result["output"])
    assert result["exit_code"] == int(bool(result["failed"]))
    assert len(set(result["collected"])) == len(result["collected"]) == 66 + 3
    assert result["failed"] == result["call_failures"], result["output"]
    assert sorted(result["passed"] + result["failed"]) == result["collected"]
    return result


def test_v12_only_the_complete_repair_passes_the_forwarded_response(task):
    plan = design(task)
    first, second = (f"{STAGE}::{s['test']}" for s in plan["stages"])
    both = f"{STAGE}::{plan['effect_witness']}"
    framing_failures = {
        "h11/tests/test_connection.py::test_" + name
        for name in (
            "HEAD_framing_headers",
            "automatic_transfer_encoding_in_response",
            "errors",
            "server_talking_to_http10_client",
        )
    } | {first}
    writing_failures = {
        "h11/tests/test_connection.py::test_Connection_basics_and_content_length",
        "h11/tests/test_io.py::test_ChunkedWriter",
        "h11/tests/test_io.py::test_host_comes_first",
        "h11/tests/test_io.py::test_writers_simple",
        second,
    }
    starter, framing, writing, reference = mask_files(task, plan)
    inventory = _run(task, plan, reference)
    assert inventory["failed"] == [], inventory["output"]
    original = [(b"Set-Cookie", b"id=A"), (b"sET-cOOKIE", b"zone=B")]
    normalized = [(k.lower(), v) for k, v in original]
    for files, failures, cookies, encoding in (
        (starter, framing_failures | writing_failures, normalized, b"transfer-encoding"),
        (framing, writing_failures, normalized, b"Transfer-Encoding"),
        (writing, framing_failures, original, b"transfer-encoding"),
        (overlay(task, plan["shortcut"]), set(), normalized, b"Transfer-Encoding"),
    ):
        result = _run(task, plan, files)
        assert result["collected"] == inventory["collected"]
        assert set(result["failed"]) == failures | {both}, result["output"]
        observed = [*cookies, (encoding, b"chunked")]
        assert f"forwarded {observed!r}" in result["output"], result["output"]


def test_v12_independent_alternative_passes_native_and_stage_checks(task):
    folder = (
        Path("results/full-application-rl/v13/local-generation-v3/source-tasks")
        / "h-v4-public-agent-02"
        / "submissions"
        / task["task_id"]
    )
    if not folder.is_dir():
        pytest.skip("independent h11 submission unavailable")
    edits = {p: (folder / p).read_bytes() for p in task["source"]["production_paths"]}
    alternative = overlay(task, edits)
    expected = "42920f26c4c8f3762707f0ffaac2c3ae0dde8beac0705b87089b22f2206cab76"
    assert _tree_root(alternative, task["starter_modes"]) == expected
    result = _run(task, design(task), alternative)
    assert result["exit_code"] == 0 and not result["failed"], result["output"]
