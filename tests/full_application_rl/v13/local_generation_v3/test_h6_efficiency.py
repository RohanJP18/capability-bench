"""H6 LFU workload and replay. Candidate Python only executes inside offline V12."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    h5_discovery,
)
from experiments.full_application_rl.v13.local_generation_v3 import h5_workloads as base
from experiments.full_application_rl.v13.local_generation_v3 import h6_efficiency as h
from tools.lg3_h_report import _pool


@pytest.fixture(scope="module")
def task():
    pool = Path("results/full-application-rl/v13/local-generation-v3/h-v5/pool1")
    if not pool.is_dir() or not sources.repo("tkem/cachetools").exists():
        pytest.skip("local history pool or cachetools mirror unavailable")
    row = _pool(pool)[0][748 - 1]
    assert row["candidate_index"] == 748 and row["fix"] == base.FIX
    return h5_discovery.hydrate(row)


@pytest.mark.parametrize("size,start,step", [(16, 0, 3), (16, 2**24 - 1, 999), (256, 401, 57)])
def test_burst_digest_matches_independent_state_model(size, start, step):
    # Derive all values and victims through the existing scan oracle instead
    # of the closed form used on the large calibration instances.
    keys = [start + i * step for i in range(size + 8)]
    ops = [["put", k, -k] for k in keys[:size]]
    for k in keys[3:size:4]:
        ops += [["get", k], ["get", k]]
    for k in keys[7:size:8]:
        ops += [["del", k], ["put", k, -k]]
    for i, k in reversed(list(enumerate(keys[:size]))):
        ops.append(["put", k, k + 1] if i % 2 else ["get", k])
    ops.extend([["pop"]] * 8)
    ops.extend(["put", k, -k] for k in keys[size:])
    steps = base._oracle(size, ops)
    reads = [s[0] for op, s in zip(ops, steps, strict=True) if op[0] == "get"]
    removed = [s[0] for s in steps[-16:-8]]
    assert removed[0] == [keys[size - 1], keys[size - 1] + 1]
    assert keys[size - 5] not in dict(removed)
    state = json.dumps([reads, removed, *steps[-1][1:]]).encode()
    assert h._expected([size, start, step]) == hashlib.sha256(state * 32).hexdigest()


@pytest.mark.parametrize(
    "values,expected",
    [
        ([1, 80, 81, 89, 500], "pass"),
        ([1, 111, 112, 113, 500], "slow"),
        ([90] * 5, "hold"),
        ([110] * 5, "hold"),
        ([20, 24, 25, 37, 38], "hold"),
        ([1, 2, 3, 150, 152], "hold"),
        ([0, 1, 2, 3, 4], "hold"),
        ([1] * 4, "hold"),
    ],
)
def test_relative_budget_margin_and_dispersion(values, expected):
    for scale in (1, 1000):
        samples = [v * h._PAIRS * scale for v in values]
        assert h._decision(samples, 100 * scale) == expected


def test_steady_blocks_preserve_each_timing_and_require_stable_outputs():
    rows = [
        dict(capacity=4096, samples_ns=[100 * i + j for j in range(5)], checks=["abc"] * 6)
        for i in range(1, 6)
    ]
    raw = dict(steady=dict(native=dict(code=0), timings=rows[:1]), repeats=rows[1:])
    original = deepcopy(raw)
    assert h._steady(raw)["timings"][-1]["samples_ns"] == [300, 301, 302, 303, 304]
    assert raw == original
    with pytest.raises(Hold):
        h._steady(dict(raw, repeats=rows[2:]))
    rows[3]["checks"][1] = "changed"
    with pytest.raises(Hold):
        h._steady(raw)


def test_preview_is_public_and_reproducible_without_private_control(task, monkeypatch):
    original = deepcopy(task)
    profile = h.profile(task)
    assert profile["edition_id"] != base.profile(task, h._SEED)["edition_id"]
    missing = Mock()
    missing.read_bytes.side_effect = AssertionError("preview accessed a private file")
    monkeypatch.setattr(h, "_FAST", missing)
    assert h.profile(task) == json.loads(json.dumps(profile)) and task == original
    prompt = profile["public_prompt"]
    for word in ("4096", "2048", "32", "24 times", "CPU", "10%", "1.5", "popitem", "LFUCache"):
        assert word in prompt
    for private in ("heap", "OrderedDict", base.FIX, h._FAST_SHA, "test_lfu", task["prompt"]):
        assert private not in prompt
    with pytest.raises(Hold):
        h.profile({**task, "task_id": "f" * 64})


def test_control_file_and_class_boundary(task, monkeypatch):
    assert h.control(task, "slow") == base._control(task, "slow")
    with pytest.raises(Hold):
        h.control(task, "undeclared")
    if h._FAST.is_file():
        fast = h.control(task, "alternative")
        base._submission(task, fast)
        assert fast not in [task["reference_files"], base._control(task, "heap")]
    altered = Mock()
    altered.read_bytes.return_value = task["reference_files"][base._MODULE]
    monkeypatch.setattr(h, "_FAST", altered)
    with pytest.raises(Hold, match="changed efficient"):
        h.control(task, "alternative")


def test_no_implicit_live_calibration_or_buildkit_fallback(task, monkeypatch):
    for name in ("run", "batch"):
        monkeypatch.setattr(sandbox, name, Mock(side_effect=AssertionError("unexpected worker")))
    monkeypatch.setattr(sandbox, "image_id", Mock(side_effect=FileNotFoundError))
    for bad in (None, {"passed": True, "evidence": None}, {"passed": True, "evidence": {}}):
        with pytest.raises(Hold):
            h.verify(task, bad)
        assert h.grade(task, task["starter_files"], bad)["state"] == "held"
    assert h.validate(task)["state"] == "held"


@pytest.fixture(scope="module")
def timing(task):
    if not h._FAST.is_file() or not (sandbox.ROOT / "image.txt").is_file():
        pytest.skip("offline V12 image and private indexed heap required")
    report = h.validate(task)
    assert report["passed"], report["reason"]
    return json.loads(json.dumps(report))


def test_v12_burst_separates_both_slow_controls_and_replays(task, timing):
    assert h.verify(task, timing)
    evidence = timing["evidence"]
    rows = evidence["controls"]
    assert len({r["run_id"] for r in rows.values()}) == len(rows)
    assert rows["starter"]["native"]["code"] == 1 and rows["starter"]["mismatches"]
    assert rows["stale"]["wrong_outputs"] == [16, 256, 4096]
    assert rows["heap"]["steady_performance"] == "pass"
    baseline = sorted(rows["reference"]["steady"][-1]["samples_ns"])[2]
    assert evidence["limit_ns_per_pair"] == 24 * baseline // 2048
    cutoff = evidence["limit_ns_per_pair"] * evidence["pairs"]
    for role in ("reference", "alternative", "heap", "slow"):
        row = rows[role]
        assert len(row["native"]["passed"]) == 257 and not row["mismatches"]
        assert not row["wrong_outputs"]
        assert [t["capacity"] for t in row["timings"]] == [16, 256, 4096]
        samples = row["timings"][-1]["samples_ns"]
        if role in ("reference", "alternative"):
            assert max(samples) < cutoff and row["performance"] == "pass"
        else:
            assert min(samples) > cutoff and row["performance"] == "slow"


def test_replay_rebuilds_raw_observations_and_costs(task, timing, monkeypatch):
    monkeypatch.setattr(sandbox, "run", Mock(side_effect=AssertionError("live replay")))
    assert h.verify(task, timing)
    for field in ("budget", "raw", "decision", "nonce", "coverage", "digest", "tree", "missing"):
        evidence = deepcopy(timing["evidence"])
        row = evidence["controls"]["alternative"]
        if field == "budget":
            evidence["limit_ns_per_pair"] += 1
        elif field == "raw":
            row["raw"]["burst"][-1]["samples_ns"][0] += 1
        elif field == "decision":
            row["performance"] = "slow"
        elif field == "nonce":
            row["run_id"] = evidence["controls"]["reference"]["run_id"]
        elif field == "coverage":
            row["raw"]["steady"]["native"]["passed"].pop()
        elif field == "digest":
            row["raw"]["burst"][-1]["checks"][0] = "a" * 64
        elif field == "tree":
            row["tree_root"] = task["source"]["reference_root"]
        else:
            del row["raw"]
        changed = base._report("passed", evidence)
        with pytest.raises(Hold):
            h.verify(task, changed)
        assert h.grade(task, task["reference_files"], changed)["state"] == "held"


def test_fresh_v12_submission_grades(task, timing):
    assert h.grade(task, task["reference_files"], timing)["passed"]
    assert h.grade(task, h.control(task, "heap"), timing)["reason"] == "performance"
    assert h.grade(task, h.control(task, "stale"), timing)["reason"] == "semantic"
    outside = {**task["reference_files"], "tests/test_lfu.py": b""}
    assert h.grade(task, outside, timing)["state"] == "held"
