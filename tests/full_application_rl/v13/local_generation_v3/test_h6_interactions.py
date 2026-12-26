"""A multi-file historical change is a proposal until the contracts are proven."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from tools import lg3_h_interactions as scan


def row(i, origin="a"):
    return dict(
        candidate_index=i,
        task_id=str(i),
        origin=origin,
        starter_root=str(i),
        shape=str(i),
        exact_edit=str(i),
        production_file_count=2,
        analysis=dict(function_count=4, signals=["iteration"]),
        changed_test_case_count=4,
    )


def test_nomination_keeps_all_exclusions_and_never_refills():
    rows = [
        row(1),
        row(2),
        dict(row(3, "b"), shape="1"),
        row(4, "c"),
        dict(rejection="old"),
        dict(row(5), production_file_count=1),
        dict(row(6), changed_test_case_count=0),
    ]
    queue, reasons = scan.nominate(rows, 1)
    assert queue == {"a": [row(1)], "c": [row(4, "c")]}
    assert reasons == dict(
        excluded_at_reconstruction=1,
        duplicate=1,
        over_project_cap=1,
        outside_file_window=1,
        insufficient_static_signals=1,
    )
    with pytest.raises(Reject):
        scan.nominate(rows, 0)


def _inputs(n):
    task = dict(source=dict(test_paths=["t"], production_paths=list(range(n))))
    nodes = [f"t::p{i}" for i in range(n)] + ["t::joint", "t::unchanged"]
    runs = {}
    full = (1 << n) - 1
    for mask in range(full + 1):
        failed = [f"t::p{i}" for i in range(n) if not mask & (1 << i)]
        if mask != full:
            failed.append("t::joint")
        runs[mask] = dict(
            state="failed" if failed else "passed",
            exit_code=int(bool(failed)),
            collected=nodes,
            passed=[x for x in nodes if x not in failed],
            failed=failed,
            call_failures=failed,
        )
    return task, runs


@pytest.mark.parametrize("n", [2, 3])
def test_all_masks_must_support_the_claim(n):
    task, runs = _inputs(n)
    result = scan.classify(task, runs)
    assert result == dict(
        state="joint_and_isolated", shared=["t::joint"], isolated=[[f"t::p{i}"] for i in range(n)]
    )
    runs[1]["failed"].remove("t::joint")
    runs[1]["passed"].append("t::joint")
    assert scan.classify(task, runs)["state"] == "isolated_only"
    runs[1] = runs[(1 << n) - 1]
    assert scan.classify(task, runs)["state"] == "unnecessary_change"
    del runs[1]
    with pytest.raises(Reject):
        scan.classify(task, runs)


def test_no_credit_for_missing_coverage_or_infrastructure(monkeypatch):
    task, runs = _inputs(2)
    runs[1]["passed"] = []
    assert scan.classify(task, runs)["state"] == "partial_coverage_loss"
    monkeypatch.setattr(scan.h5_discovery, "hydrate", lambda r: task)
    task["reference_files"] = {0: b"x", 1: b"y"}
    monkeypatch.setattr(scan.h5_validation, "overlay", lambda *args: {})

    def unavailable(*args):
        raise Hold("test collection or execution failed")

    monkeypatch.setattr(scan.h5_validation, "execute", unavailable)
    assert scan.probe(row(1))["state"] == "reference_collection_or_execution"


def test_resume_preserves_order_and_rejects_policy_change(tmp_path, monkeypatch):
    rows = [row(1, "b"), row(2, "a")]
    monkeypatch.setattr(scan, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(scan, "_pool", lambda p: (rows, dict(stream="same")))
    monkeypatch.setattr(scan.sources, "H_SOURCE_POOL", [{"origin": o} for o in ("a", "b")])
    monkeypatch.setattr(scan.sandbox, "image_id", lambda: "sandbox")
    monkeypatch.setattr(
        scan, "_project", lambda s, rs, f: [dict(r, runs={}, state="held") for r in rs]
    )
    first = scan.run(None, tmp_path, 2, 1, False)
    resumed = scan.run(None, tmp_path, 1, 1, False)
    assert first["decisions"] == resumed["decisions"]
    assert first["admitted"] == 0 and first["resumed"] == 0 and resumed["resumed"] == 2
    assert json.loads(json.dumps(first))["nominated"] == 2
    with pytest.raises(Reject, match="policy"):
        scan.run(None, tmp_path, 1, 2, False)
