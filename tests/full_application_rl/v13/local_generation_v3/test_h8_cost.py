"""Synthetic physical receipts for the H8 timing policy, never measured tasks."""

import json
import os
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, key
from experiments.full_application_rl.v13.local_generation_v3 import h8_cost as cost
from experiments.full_application_rl.v13.local_generation_v3 import h8_milestones as ms

from .test_h8_milestones import complete, fixture, token


def inputs():
    history = dict(
        case=token("feature"),
        parent="1" * 40,
        revision="2" * 40,
        slow=token("parent"),
        expert=token("full"),
        seed=123,
        changes={"table.lookup": [token("old body"), token("new body")]},
        environment=dict(
            image=token("image"),
            hardware=token("host"),
            cpu=token("allocation"),
            harness=token("harness"),
            clock="process_time_ns",
        ),
    )
    workloads = dict(
        source="upstream",
        evidence=token("benchmark"),
        operation="lookup",
        generator=token("public generator"),
        count=300,
        invariants={"contents": token("existing"), "default": token("missing")},
        cells={
            f"{shape}{size}": dict(
                shape=shape,
                size=size,
                input=token([shape, size]),
                output=token(["expected", shape, size]),
            )
            for shape in ("dense", "sparse")
            for size in (100, 1000)
        },
    )
    return history, workloads


def execute(jobs, workloads):
    runs = []
    for job in jobs:
        wrong = job["role"] == "wrong"
        time = {"slow": 180, "wrong": 10, "alternative": 95}.get(job["role"], 90)
        cells = {}
        for name, cell in workloads["cells"].items():
            value = token("incorrect") if wrong else cell["output"]
            cells[name] = dict(
                input=cell["input"],
                path=["lookup", "table.lookup"],
                warmup=value,
                outputs=[value] * 5,
                samples_ns=[time] * 5,
                operations=workloads["count"],
            )
        runs.append(
            dict(
                request=job,
                nonce=token(job),
                cells=cells,
                outcomes=dict.fromkeys(workloads["invariants"], "pass"),
            )
        )
    return runs


def profiled(history, workloads):
    return {"profile": execute(cost.requests(history, workloads), workloads)}


def admitted(combined=False):
    history, workloads = inputs()
    controls = {"alternative": token("independent"), "wrong": token("fast wrong")}
    if combined:
        req, base = fixture()
        base["environment"] = key("h8/v1/environment", history["environment"])
        evidence = complete(req, base)
        workloads["invariants"] = ms.schedule(req, evidence)["stages"][-1]["checks"]
        controls["staged"] = dict(requirements=req, witnesses=evidence)
    samples = profiled(history, workloads)
    jobs = cost.admission_requests(history, workloads, samples, controls)
    samples.update(controls=controls, admission=execute(jobs, workloads))
    return history, workloads, samples


def grading(combined=False):
    history, workloads, samples = admitted(combined)
    result = cost.profile(history, workloads, samples)
    submission = dict(
        phase="calibration",
        slot=token("trial draw"),
        split="calibration",
        task=token("task"),
        presentation=result["presentation"],
        draw=1,
        stage=3 if combined else 1,
        tree=token("submitted"),
        rule=result["rule"],
    )
    jobs = cost.grade_requests(history, workloads, samples, submission)
    return history, workloads, samples, submission, execute(jobs, workloads)


def get_run(runs, role, ordinal=1):
    return next(
        r for r in runs if r["request"]["role"] == role and r["request"]["round"] == ordinal
    )


def test_measured_candidate_uses_each_round_and_weakest_cell():
    history, workloads = inputs()
    samples = profiled(history, workloads)
    jobs = [r["request"] for r in samples["profile"]]
    assert [j["role"] for j in jobs[:2]] == [j["role"] for j in reversed(jobs[2:])]
    assert jobs[0]["role"] != jobs[1]["role"]
    assert all(j["instrumented"] is False for j in jobs)
    get_run(samples["profile"], "expert", 2)["cells"]["dense100"]["samples_ns"] = [91] * 5
    get_run(samples["profile"], "slow", 2)["cells"]["dense100"]["samples_ns"] = [170] * 5
    result = cost.nominate(history, workloads, samples)
    assert result["speed"] == [170, 91]
    assert result["cells"]["dense100"] == dict(expert_ns=91, limit_ns=102)
    assert result["cells"]["sparse1000"] == dict(expert_ns=90, limit_ns=100)
    assert result["medians"]["dense100"] == {"slow": [180, 170], "expert": [90, 91]}
    with pytest.raises(Reject):
        cost.profile(history, workloads, samples)


@pytest.mark.parametrize(
    "fault",
    [
        "lineage",
        "unchanged",
        "same_tree",
        "shape",
        "size",
        "invariant",
        "workload",
        "input_alias",
        "clock",
        "bool",
        "count",
        "fabricated",
        "empty",
        "changed",
    ],
)
def test_invalid_workload_or_history(fault):
    history, w = inputs()
    if fault == "lineage":
        history["revision"] = history["parent"]
    elif fault == "unchanged":
        history["changes"]["table.lookup"] = [token("same")] * 2
    elif fault == "same_tree":
        history["slow"] = history["expert"]
    elif fault == "shape":
        for cell in w["cells"].values():
            cell["shape"] = "normal"
    elif fault == "size":
        del w["cells"]["dense1000"]
    elif fault == "invariant":
        w["invariants"]["default"] = w["invariants"]["contents"]
    elif fault == "workload":
        w["source"] = "padding"
    elif fault == "input_alias":
        w["cells"]["dense100"]["input"] = w["cells"]["sparse100"]["input"]
    elif fault == "clock":
        history["environment"]["clock"] = "time_ns"
    elif fault == "bool":
        w["cells"]["dense100"]["size"] = True
    elif fault == "count":
        w["count"] = 0
    elif fault == "fabricated":
        w["speedup"] = 4
    elif fault == "empty":
        w["cells"] = {}
    elif fault == "changed":
        history["changes"] = {}
    with pytest.raises(Reject):
        cost.requests(history, w)


@pytest.mark.parametrize(
    "fault",
    [
        "wrong",
        "warmup",
        "different_input",
        "wrong_path",
        "no_entry",
        "operations",
        "absent",
        "missing",
        "clock",
        "nonce",
        "bool",
        "noise",
        "drift",
        "too_little",
        "stale",
        "order",
        "status",
        "negative",
        "instrument",
        "float",
        "impostor",
        "incomplete",
    ],
)
def test_profile_rejects_unsubstantiated_speed(fault):
    history, w = inputs()
    samples = profiled(history, w)
    runs = samples["profile"]
    run = get_run(runs, "slow")
    cell = run["cells"]["dense100"]
    if fault == "wrong":
        cell["outputs"][4] = token("other")
    elif fault == "warmup":
        cell["warmup"] = token("other")
    elif fault == "different_input":
        cell["input"] = token("other")
    elif fault == "wrong_path":
        cell["path"] = ["lookup", "other"]
    elif fault == "no_entry":
        cell["path"] = ["table.lookup"]
    elif fault == "operations":
        cell["operations"] -= 1
    elif fault == "absent":
        del run["cells"]["sparse100"]
    elif fault == "missing":
        cell["samples_ns"].pop()
    elif fault == "clock":
        run["request"]["environment"]["clock"] = "time_ns"
    elif fault == "nonce":
        runs[0]["nonce"] = runs[1]["nonce"]
    elif fault == "bool":
        cell["samples_ns"][0] = True
    elif fault == "noise":
        cell["samples_ns"] = [161, 161, 180, 199, 199]
    elif fault == "drift":
        cell["samples_ns"] = [199] * 5
    elif fault == "too_little":
        for i in (1, 2):
            get_run(runs, "slow", i)["cells"]["dense100"]["samples_ns"] = [134] * 5
    elif fault == "stale":
        history["revision"] = "3" * 40
    elif fault == "order":
        runs.reverse()
    elif fault == "status":
        run["outcomes"]["default"] = "assertion"
    elif fault == "negative":
        cell["samples_ns"][4] = -1
    elif fault == "instrument":
        run["request"]["instrumented"] = True
    elif fault == "float":
        run["request"]["round"] = 1.0
    elif fault == "impostor":
        run["request"]["tree"] = history["expert"]
    elif fault == "incomplete":
        runs.pop()
    with pytest.raises(Reject):
        cost.nominate(history, w, samples)


def test_thresholds_are_inclusive_and_exact():
    history, w = inputs()
    samples = profiled(history, w)
    runs = samples["profile"]
    get_run(runs, "slow")["cells"]["dense100"]["samples_ns"] = [162, 162, 180, 198, 198]
    get_run(runs, "slow", 2)["cells"]["dense100"]["samples_ns"] = [198] * 5
    for i in (1, 2):
        get_run(runs, "slow", i)["cells"]["sparse100"]["samples_ns"] = [135] * 5
    assert cost.nominate(history, w, samples)["speed"] == [135, 90]


@pytest.mark.parametrize("combined", [False, True])
def test_two_fresh_admission_and_grade_rounds(combined):
    args = grading(combined)
    saved = deepcopy(args)
    result = cost.profile(*args[:3])
    assert result["presentation"] == ("E" if combined else "D")
    assert result["starter"] == (token("cut") if combined else token("parent"))
    assert result["decisions"] == dict(
        expert="pass", alternative="pass", slow="slow", wrong="wrong"
    )
    assert result == json.loads(json.dumps(result))
    verdict = cost.verdict(*json.loads(json.dumps(args)))
    assert verdict["decision"] == "pass" and verdict["minimum_ppm"] == 1_000_000
    assert args == saved


@pytest.mark.parametrize(
    "fault",
    [
        "slow",
        "wrong_correct",
        "wrong_slow",
        "alternative",
        "duplicate",
        "stale",
        "health",
        "missing",
        "claim",
        "substitution",
        "copied",
        "bad_reference",
        "different_failures",
    ],
)
def test_admission_cannot_be_replaced_by_summary_or_wrong_controls(fault):
    history, w, samples = admitted()
    runs = samples["admission"]
    wrong = get_run(runs, "wrong")
    if fault == "slow":
        for cell in get_run(runs, "slow")["cells"].values():
            cell["samples_ns"] = [90] * 5
    elif fault == "wrong_correct":
        for name, cell in wrong["cells"].items():
            cell["warmup"] = w["cells"][name]["output"]
            cell["outputs"] = [cell["warmup"]] * 5
    elif fault == "wrong_slow":
        wrong["cells"]["dense100"]["samples_ns"] = [150] * 5
    elif fault == "alternative":
        get_run(runs, "alternative")["cells"]["dense100"]["samples_ns"] = [200] * 5
    elif fault == "duplicate":
        runs[0]["nonce"] = samples["profile"][0]["nonce"]
    elif fault == "stale":
        for i in (1, 2):
            get_run(samples["profile"], "expert", i)["cells"]["dense100"]["samples_ns"] = [91] * 5
    elif fault == "health":
        get_run(runs, "health")["cells"]["dense100"]["samples_ns"] = [100] * 5
    elif fault == "missing":
        runs.pop()
    elif fault == "claim":
        samples["verified"] = True
    elif fault == "substitution":
        samples["controls"]["wrong"] = token("other")
    elif fault == "copied":
        samples["controls"]["alternative"] = history["expert"]
    elif fault == "bad_reference":
        get_run(runs, "expert")["outcomes"]["default"] = "error"
    else:
        wrong["outcomes"]["default"] = "assertion"
    with pytest.raises(Reject):
        cost.profile(history, w, samples)


@pytest.mark.parametrize("fault", ["case", "checks", "reference", "stage", "replay", "starter"])
def test_joint_requires_same_feature_and_actual_cumulative_proof(fault):
    history, w, samples = admitted(True)
    staged = samples["controls"]["staged"]
    witnesses = staged["witnesses"]
    if fault == "case":
        history["case"] = token("another")
    elif fault == "checks":
        del w["invariants"]["a"]
    elif fault == "reference":
        history["expert"] = token("another")
    elif fault == "stage":
        witnesses["endpoints"][0]["outcomes"]["a"] = "assertion"
    elif fault == "starter":
        witnesses["starter"] = history["expert"]
    else:
        samples["profile"][0]["nonce"] = witnesses["runs"][0]["nonce"]
        with pytest.raises(Reject):
            cost.profile(history, w, samples)
        return
    with pytest.raises(Reject):
        cost.admission_requests(history, w, profiled(history, w), samples["controls"])


@pytest.mark.parametrize(
    ("times", "expected"),
    [
        ([100, 100, 100, 100, 150], "pass"),
        ([99, 99, 99, 110, 110], "unstable"),
        ([110, 110, 110, 110, 110], "unstable"),
        ([101, 111, 111, 111, 111], "slow"),
    ],
)
def test_independent_verdict_exact_margin_and_ratio(times, expected):
    args = grading()
    for i in (1, 2):
        get_run(args[-1], "submission", i)["cells"]["dense100"]["samples_ns"] = times
    result = cost.verdict(*args)
    assert result["decision"] == expected
    assert result["minimum_ppm"] == 90_000_000 // sorted(times)[2]
    assert result["rounds"][0]["relative_ppm"]["sparse100"] == 1_000_000


def test_function_precedes_efficiency():
    args = grading()
    for i in (1, 2):
        run = get_run(args[-1], "submission", i)
        run["outcomes"]["contents"] = "assertion"
        run["cells"]["dense100"]["samples_ns"] = [200] * 5
    result = cost.verdict(*args)
    assert result["decision"] == "wrong" and result["minimum_ppm"] is None
    assert result["rounds"][0]["relative_ppm"] == {}


@pytest.mark.parametrize(
    "fault",
    [
        "identity",
        "coverage",
        "replay",
        "disagree",
        "mixed",
        "drift",
        "rule",
        "nonce",
        "stale",
        "copy",
        "tampered",
        "gate",
        "bool",
        "inventory",
        "workload",
    ],
)
def test_grading_rebinds_frozen_profile_and_identity(fault):
    args = grading()
    history, w, samples, submission, runs = args
    run = get_run(runs, "submission")
    if fault == "identity":
        submission["draw"] += 1
    elif fault == "coverage":
        runs.pop()
    elif fault == "replay":
        run["nonce"] = samples["admission"][0]["nonce"]
    elif fault == "disagree":
        run["cells"]["dense100"]["samples_ns"] = [200] * 5
    elif fault == "mixed":
        run["outcomes"]["default"] = "assertion"
    elif fault == "drift":
        get_run(runs, "health")["cells"]["dense100"]["samples_ns"] = [100] * 5
    elif fault == "rule":
        submission["rule"] = token("fake rule")
    elif fault == "nonce":
        runs[0]["nonce"] = runs[1]["nonce"]
    elif fault == "stale":
        history["environment"]["hardware"] = token("stale")
    elif fault == "copy":
        runs[0] = runs[1]
    elif fault == "tampered":
        get_run(samples["admission"], "alternative")["outcomes"]["default"] = "assertion"
    elif fault == "gate":
        submission["presentation"] = "E"
    elif fault == "bool":
        submission["draw"] = True
    elif fault == "inventory":
        del run["outcomes"]["default"]
    elif fault == "workload":
        w["generator"] = token("other generator")
    with pytest.raises(Reject):
        cost.verdict(*args)


@pytest.mark.parametrize(
    "fault", ["drop_stages", "switch_starter", "stray_health", "expert_drift", "slow_drift"]
)
def test_stale_admission_replay(fault):
    history, w, samples = admitted(True)
    if fault == "drop_stages":
        del samples["controls"]["staged"]
    elif fault == "switch_starter":
        samples["controls"]["staged"]["witnesses"]["starter"] = token("other starter")
    elif fault == "stray_health":
        get_run(samples["admission"], "health")["cells"]["dense100"]["path"] = ["lookup", "other"]
    else:
        for i in (1, 2):
            run = get_run(samples["admission"], fault.split("_")[0], i)
            run["cells"]["dense100"]["samples_ns"] = [55 if fault == "expert_drift" else 300] * 5
    with pytest.raises(Reject):
        cost.profile(history, w, samples)


def test_freezes_trial_slot_and_phase():
    args = grading()
    submission = args[3]
    pilot = submission | dict(slot=token("pilot"), phase="pilot", split="development")
    jobs = cost.grade_requests(*args[:3], pilot)
    assert jobs[0]["submission"] == pilot
    with pytest.raises(Reject):
        cost.verdict(*args[:3], submission | {"slot": token("other roster")}, args[-1])
    with pytest.raises(Reject):
        cost.grade_requests(*args[:3], pilot | {"draw": 4})


def test_wrong_control_cannot_replace_measured_admission_with_relabelled_profile():
    history, w, samples, submission, runs = grading()
    controls = samples["controls"] | {"wrong": token("another control")}
    jobs = cost.admission_requests(history, w, {"profile": samples["profile"]}, controls)
    samples.update(controls=controls, admission=execute(jobs, w))
    with pytest.raises(Reject):
        cost.verdict(history, w, samples, submission, runs)


@pytest.mark.parametrize("phase", ["profile", "admission"])
def test_cannot_substitute_timings_that_preserve_every_median(phase):
    args = grading()
    args[2][phase][0]["cells"]["dense100"]["samples_ns"][0] += 1
    with pytest.raises(Reject):
        cost.verdict(*args)


@pytest.mark.skipif(
    os.getenv("H8_GUEST_TESTS") != "1", reason="pinned H5/H7 + offline V12 required"
)
def test_offline_runtime_discovery_and_replay(monkeypatch):
    # Real artifacts remain under the ignored diagnostic root. Never require a
    # favorable ratio, a quiet host or a particular candidate to make this green.
    from experiments.full_application_rl.v12 import sandbox
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store

    report = cost.discover_runtime(limit=1)
    assert report["admitted"] == 0 and report["exclusive"] is False
    assert report["pool"] == sum(report["losses"].values()) + len(report["pairs"])
    assert len(report["pairs"]) == 1
    pair = report["pairs"][0]
    assert pair["parent"] != pair["fix"] and pair["covered"]
    assert set(pair["medians_ns"]) == {"slow", "expert"}
    for side, rows in pair["medians_ns"].items():
        assert len(rows) == 2 and all(len(r) >= 4 and min(r.values()) > 0 for r in rows)
        assert len(pair["correctness_ns"][side]) == 2
        assert min(pair["correctness_ns"][side]) > 0
    assert pair["state"] in ("rejected", "nominated")
    assert (cost.COST_DEV / report["run_id"] / "study.sqlite3").is_file()
    monkeypatch.setattr(sandbox, "run", lambda *a, **kw: pytest.fail("replay dispatched"))
    monkeypatch.setattr(sandbox, "call", lambda *a, **kw: pytest.fail("replay invoked Docker"))
    assert cost.discover_runtime(replay=report["run_id"]) == report

    original = Store.get

    def changed_profile(db, address):
        raw = original(db, address)
        record = json.loads(raw)
        if "workloads" in record:
            record["history"]["case"] = token("other case")
            return cost.encode(record)
        return raw

    monkeypatch.setattr(Store, "get", changed_profile)
    with pytest.raises(Reject):
        cost.discover_runtime(replay=report["run_id"])


def test_history_filter_uses_each_operation_path_and_only_the_matching_origin():
    def row(i, names, origin="demo/lib"):
        return dict(candidate_index=i, origin=origin, fix=str(i), analysis=dict(functions=names))

    rows = [
        row(99, ["drop", "insert"]),
        row(3, ["drop"]),
        row(8, ["drop", "insert", "update"]),
        row(4, ["drop", "insert"], "other/lib"),
        row(6, ["update", "insert"]),
        row(1, ["drop", "insert"]),
        dict(origin="demo/lib", rejection="bad checkout"),
    ]
    coverage = {"left": ["drop", "update"], "right": ["insert"]}
    order, losses = cost._coverage_scan(rows, "demo/lib", coverage, 2)
    assert [r["candidate_index"] for r in order] == [8, 1]
    assert losses == {"no_workload": 1, "unreconstructed": 1, "not_covered": 1, "limit": 2}
    assert cost._coverage_scan(rows[::-1], "demo/lib", coverage, 2) == (order, losses)
    with pytest.raises(Reject):
        cost._coverage_scan(rows, "demo/lib", {}, 2)


@pytest.mark.parametrize(
    "args",
    [
        dict(limit=0),
        dict(limit=True),
        dict(limit=-1),
        dict(replay="../h-v7"),
        dict(replay=token("missing")),
    ],
)
def test_diagnostic_rejects_invalid_scope_before_dispatch(monkeypatch, args):
    from experiments.full_application_rl.v12 import sandbox

    monkeypatch.setattr(sandbox, "run", lambda *a, **kw: pytest.fail("unexpected execution"))
    with pytest.raises(Reject):
        cost.discover_runtime(**args)


def test_real_body_discovery_ignores_comments_and_one_sided_changes():
    before = {"example.py": b"class Obj:\n def f(self): return 0\n def g(self): return 2\n"}
    after = {
        "example.py": b"class Obj:\n def f(self): return 1\n"
        b" def g(self): return 2 # same\n def added(self): pass\n"
    }
    changes = cost._changed_symbols(before, after)
    assert list(changes) == ["example.py:Obj.f"]
    assert len(set(changes["example.py:Obj.f"])) == 2


def test_native_correctness_requires_every_frozen_check():
    raw = dict(
        exit_code=0,
        collected=["a::1", "b::2"],
        passed=["a::1", "b::2"],
        failed=[],
        call_failures=[],
    )
    assert cost._native_checks(raw, ["a", "b"]) == raw["collected"]
    for fault in (
        dict(exit_code=True),
        dict(passed=["a::1"]),
        dict(failed=["a::1"]),
        dict(collected=["a::1"] * 2, passed=["a::1"] * 2),
    ):
        with pytest.raises(Reject):
            cost._native_checks(raw | fault, ["a", "b"])
    with pytest.raises(Reject):
        cost._native_checks(raw, ["a", "c"])


@pytest.mark.parametrize("fault", ["setup", "no_calls", "count", "wrong", "seed", "extra", "clock"])
def test_guest_observation_requires_attributed_operation_and_measured_valid_output(fault):
    sample = dict(valid=True, seed=1, operation_ns=15, total_ns=22)
    cell = dict(
        path=["sample", "mod.py:work"], calls={"mod.py:work": 3}, clocks=2, samples=[sample]
    )
    native = dict(
        exit_code=0,
        collected=["a::1", "a::2"],
        passed=["a::1", "a::2"],
        failed=[],
        call_failures=[],
    )
    raw = dict(
        nonce=token("run"),
        native=native,
        cpu=[1, 1],
        hardware=["guest"],
        cells={"c": cell},
        correctness_ns=13,
    )
    assert cost._observation(raw, ["a"], ["c"], 1, True) == native["collected"]
    if fault == "setup":
        cell["path"] = ["sample", "setup"]
    elif fault == "no_calls":
        cell.update(path=["sample"], calls={})
    elif fault == "count":
        cell["calls"]["mod.py:work"] = True
    elif fault == "seed":
        sample["seed"] = True
    elif fault == "wrong":
        sample["valid"] = False
    elif fault == "extra":
        sample["error"] = "failed"
    elif fault == "clock":
        sample["total_ns"] = 14
    with pytest.raises(cost._Loss):
        cost._observation(raw, ["a"], ["c"], 1, True)
