"""In-memory synthetic transcripts test H8 accounting, never benchmark capability."""

import json
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, encode, key
from experiments.full_application_rl.v13.local_generation_v3 import h8_select as selection
from experiments.full_application_rl.v13.local_generation_v3 import h8_trials as trials
from experiments.full_application_rl.v13.local_generation_v3.h5_study import POLICY

from . import test_h8_cost as costs
from .test_h8_select import pool, task


def token(value):
    return key("fixture", value)


def pilot():
    result = []
    for i in range(10):
        arm = "B" if i < 8 else "D"
        high = task(i, arm, "pilot") | dict(source_bytes=100 + i)
        low = task(i + 10, arm, "pilot") | dict(source_bytes=101 + i)
        low["proof"].update(transitions=[], boundaries=[], protected=[], edges=[])
        low["score"] = selection.rank(low["proof"])["score"]
        result.extend([high, low])
    return result


def test_pilot_fresh_matched_rank_and_size():
    items = pilot()
    near = deepcopy(items[0]) | dict(id="tie", lineage="tie", source_bytes=101)
    data = [*items, near]
    result = trials.match_pilot(data, {"seed": 12})
    assert result["status"] == "selected"
    assert result == trials.match_pilot(data[::-1], {"seed": 12})
    assert len(result["tasks"]) == 20 and "tie" in {r["id"] for r in result["tasks"]}
    for change in (dict(family="mismatch"), dict(exposed=True), dict(phase="calibration")):
        short = trials.match_pilot([items[0] | change, *items[1:]], {"seed": 12})
        assert short["status"] == "infeasible" and short["tasks"] == []
    with pytest.raises(Reject, match="lineage"):
        trials.match_pilot([items[0] | dict(lineage="l10"), *items[1:]], {"seed": 12})


def test_matching_optimizes_whole_set_instead_of_first_pair():
    items = pilot()
    # Locally closest 10:11 strands 1:12. Optimal matching uses 1:10 and 11:12.
    for i, size in enumerate([1, 10, 11, 12]):
        items[i]["source_bytes"] = size
        items[i].update(
            family="f0", mechanism=items[0]["mechanism"], witnesses=items[0]["witnesses"]
        )
    tasks = trials.match_pilot(items, {"seed": 0})["tasks"]
    pairs = {
        tuple(sorted(t["source_bytes"] for t in tasks if t["pair"] == p))
        for p in (1, 2, 3, 4, 5, 6, 7, 8)
    }
    assert {(1, 10), (11, 12)} <= pairs


def timed_task(t):
    # Rebuild separate synthetic timing proofs, including control and health jobs.
    history, w = costs.inputs()
    history["case"] = token(t["id"])
    history["slow"] = token(["slow", t["id"]])
    controls = dict(alternative=costs.token("independent"), wrong=token("wrong"))
    if t["arm"] == "E":
        req, base = costs.fixture()
        base.update(
            case=history["case"],
            environment=key("h8/v1/environment", history["environment"]),
            starter=token(["cut", t["id"]]),
        )
        witnesses = costs.complete(req, base)
        stages = costs.ms.schedule(req, witnesses)["stages"]
        for step, stage in zip(t["steps"], stages, strict=True):
            step["checks"] = sorted(stage["checks"])
        w["invariants"] = stages[-1]["checks"]
        controls["staged"] = dict(requirements=req, witnesses=witnesses)
        t["starter"] = base["starter"]
        t["proof"]["requirements"] = sorted(req)
    else:
        w["invariants"] = {k: token(k) for k in t["steps"][-1]["checks"]}
        t["starter"] = history["slow"]
    samples = costs.profiled(history, w)
    jobs = costs.cost.admission_requests(history, w, samples, controls)
    samples.update(controls=controls, admission=costs.execute(jobs, w))
    t.update(cost=dict(history=history, workloads=w, samples=samples), reference=history["expert"])
    t["proof"]["speed"] = [180, 90]


def manifest(phase="pilot"):
    if phase == "pilot":
        tasks = trials.match_pilot(pilot(), {"seed": 12})["tasks"]
    else:
        tasks = selection.select(pool(phase), phase, {"seed": 12})["tasks"]
    for t in tasks:
        if phase != "pilot":
            t["id"] = phase + t["id"]
        t["lineage"] = phase + t["lineage"]
        t["proof"]["controls"] = token(["controls", t["id"]])
        if phase == "confirmation":
            t["family"] = phase + t["family"]
        timed = t["arm"] in ("D", "E")
        t.update(
            starter=token(["starter", t["id"]]),
            reference=token(["reference", t["id"]]),
            steps=[
                dict(request=token([t["id"], i]), checks=list("abcd"[: i + 1]))
                for i in range(t["stages"])
            ],
        )
        t["steps"][-1]["checks"] = list("abcd")
        if timed:
            timed_task(t)
    return dict(
        phase=phase,
        tasks=tasks,
        seed=12,
        policy=deepcopy(POLICY),
        bindings={k: token(k) for k in trials.BINDINGS} | dict(hardware=costs.token("host")),
    )


@pytest.mark.parametrize(
    ("phase", "draws", "processes"),
    [("pilot", 60, 60), ("calibration", 400, 740), ("confirmation", 100, 180)],
)
def test_frozen_plans_jobs_and_resource_admission(phase, draws, processes):
    m = manifest(phase)
    slots = trials.plan_draws(m)
    assert len(slots) == len({slot["id"] for slot in slots}) == draws
    assert sum(slot["stages"] for slot in slots) == processes
    assert slots == trials.plan_draws(json.loads(json.dumps(m)))
    work = trials.workload(m)
    assert work["processes"] == processes and work["grades"] == processes * 2
    assert work["active_ns"] == draws * 1800 * 10**9
    original = slots[0]["id"]
    m["bindings"]["analysis"] = token("different")
    assert original != trials.plan_draws(m)[0]["id"]
    m["policy"]["effort"] = "high"
    with pytest.raises(Reject, match="policy"):
        trials.plan_draws(m)


def test_freeze_rejects_wrong_quotas_lost_checks_and_unmatched_pairs():
    m = manifest("confirmation")
    m["tasks"][0]["steps"][-1]["checks"].remove("a")
    with pytest.raises(Reject):
        trials.plan_draws(m)
    m = manifest("pilot")
    m["tasks"][0]["pair"] = 2
    with pytest.raises(Reject):
        trials.plan_draws(m)
    m = manifest("calibration")
    m["tasks"].pop()
    with pytest.raises(Reject):
        trials.plan_draws(m)


def test_unknown_or_insufficient_preflight_blocks():
    m = manifest()
    assert not trials.admit(m, {})["admitted"]
    resources = dict(
        available=dict(
            bytes=1000,
            free_bytes=1000,
            active_ns=108000 * 10**9,
            wall_ns=109000 * 10**9,
            tokens=600,
            cost_micros=0,
            workers=1,
            processes=60,
            grades=120,
        ),
        required=dict(bytes=1000, wall_ns=109000 * 10**9, tokens=600, cost_micros=0, workers=1),
        dependencies=[token("deps")],
        authorization=token("scope"),
        isolated_timing=True,
    )
    assert trials.admit(m, resources)["admitted"]
    for k in (
        "bytes",
        "free_bytes",
        "active_ns",
        "tokens",
        "wall_ns",
        "processes",
        "grades",
        "workers",
    ):
        short = deepcopy(resources)
        short["available"][k] -= 1
        assert k in trials.admit(m, short)["deficits"]
    assert not trials.admit(m, resources | dict(isolated_timing=False))["admitted"]
    assert not trials.admit(manifest("confirmation"), resources)["admitted"]


def receipt(request, verdict):
    def physical(req, bad=False):
        outcomes = dict.fromkeys(req["checks"], "pass")
        if bad and verdict == "semantic":
            outcomes["a"] = "assertion"
        samples = {}
        if req["workload"] and "assertion" not in outcomes.values():
            samples = {
                k: [111 if bad and verdict == "efficiency" else 90] * 5
                for k in ("a1", "a2", "b1", "b2")
            }
        return dict(
            request=req,
            nonce=token(["grade", req]),
            outcomes=outcomes,
            samples=samples,
            elapsed_ns=100,
        )

    r = physical(request, True)
    if verdict != "success" or request["workload"]:
        r["reference"] = physical(trials.reference_request(request))
    return r


def record(slot, verdict="success", elapsed=600 * 10**9, intermediate=None, cost=None):
    n = slot["stages"]
    stages = []
    before = slot["starter"]
    for i, step in enumerate(slot["steps"], 1):
        state = verdict if i == n else (intermediate or {}).get(i, "success")
        after = token(["submission", slot["id"], i])
        start = (i - 1) * (elapsed // n)
        end = i * (elapsed // n) if i != n else elapsed
        submission = dict(slot=slot, stage=i, after=after)
        jobs = trials.grade_requests(submission | {"cost": cost})
        if cost and i == n:
            receipts = costs.execute(jobs, cost["workloads"])
            for r in receipts:
                r["elapsed_ns"] = 100
                if r["request"]["role"] == "submission":
                    if state == "semantic":
                        r["outcomes"]["a"] = "assertion"
                    if state == "efficiency":
                        for cell in r["cells"].values():
                            cell["samples_ns"] = [111] * 5
        else:
            receipts = [receipt(req, state) for req in jobs]
        row = dict(
            stage=i,
            before=before,
            after=after,
            request=step["request"],
            run_id=token(["run", slot["id"], i]),
            workspace=token(["workspace", slot["id"], i]),
            thread=token(["thread", slot["id"], i]),
            events=token(["events", slot["id"], i]),
            state="returned",
            exit_code=0,
            observed=deepcopy(POLICY),
            permissions=slot["bindings"]["permissions"],
            usage={"tokens": 10},
            clock=token(["clock", slot["id"]]),
            start_ns=start,
            end_ns=end,
            receipts=receipts,
        )
        stages.append(row)
        before = after
    return dict(slot=slot["id"], stages=stages)


def one(arm):
    return next(s for s in trials.plan_draws(manifest("confirmation")) if s["arm"] == arm)


def test_grade_bindings_reference_and_repeated_receipts():
    slot = one("B")
    draw = record(slot, "semantic")
    assert trials.validate_draw(slot, draw)["outcome"] == "semantic"
    for field in (
        "phase",
        "split",
        "task",
        "arm",
        "draw",
        "stage",
        "submitted",
        "environment",
        "rule",
        "workload",
        "purpose",
        "ordinal",
        "slot",
    ):
        stale = deepcopy(draw)
        stale["stages"][0]["receipts"][0]["request"][field] = "wrong"
        with pytest.raises(Reject):
            trials.validate_draw(slot, stale)
    pair = draw["stages"][0]["receipts"]
    pair[1]["nonce"] = pair[0]["nonce"]
    with pytest.raises(Reject, match="reused"):
        trials.validate_draw(slot, draw)
    draw = record(slot, "semantic")
    del draw["stages"][0]["receipts"][0]["reference"]
    with pytest.raises(Reject, match="reference"):
        trials.validate_draw(slot, draw)


def test_stages_recovery_deadline_and_leakage():
    slot = one("C")
    draw = record(slot, intermediate={2: "semantic"})
    result = trials.validate_draw(slot, draw)
    assert result["outcome"] == "success" and not result["whole_chain"]
    assert result["regressions"] == ["a"] and result["recovered"] == ["a"]
    assert result["first_failure"] == dict(stage=2, checks=["a"])
    for field in ("before", "request", "permissions", "observed", "clock", "thread", "workspace"):
        stale = deepcopy(draw)
        stale["stages"][1][field] = (
            stale["stages"][0][field] if field in ("workspace", "thread") else token("bad")
        )
        with pytest.raises(Reject):
            trials.validate_draw(slot, stale)
    for delta, expected in ((-1, "success"), (0, "timeout"), (1, "timeout")):
        row = record(slot, elapsed=trials.BUDGET_NS + delta)
        assert trials.validate_draw(slot, row)["outcome"] == expected


def test_grade_disagreement_changed_suite_and_interrupted():
    slot = one("B")
    draw = record(slot, "semantic")
    draw["stages"][0]["receipts"][0]["outcomes"]["a"] = "pass"
    assert trials.validate_draw(slot, draw)["outcome"] == "disagreement"
    draw["stages"][0]["receipts"][1]["outcomes"].pop("b")
    assert trials.validate_draw(slot, draw)["outcome"] == "changed_suite"
    stop = dict(
        slot=slot["id"], stages=[dict(stage=1, state="interrupted", interruption=token("dispatch"))]
    )
    assert trials.validate_draw(slot, stop)["outcome"] == "interrupted"
    with pytest.raises(Reject):
        trials.validate_draw(slot, stop | dict(outcome="semantic"))


def test_timing_is_recomputed_for_both_guests():
    m = manifest("confirmation")
    slot = trials.plan_draws(m)[0]
    cost = m["tasks"][0]["cost"]
    draw = record(slot, "efficiency", cost=cost)

    def replay():
        return trials.validate_draw(slot, draw, cost=cost)

    result = replay()
    assert result["outcome"] == "efficiency" and result["speed"][0]["minimum"] == [30, 37]
    health, a, _, b = draw["stages"][-1]["receipts"]
    for row in (a, b):
        for cell in row["cells"].values():
            cell["samples_ns"] = [100, 100, 100, 100, 111]
    assert replay()["outcome"] == "success"
    a["cells"]["dense100"]["samples_ns"] = [111] * 4 + [90]
    assert replay()["outcome"] == "disagreement"
    for row in (a, b):
        row["cells"]["dense100"]["samples_ns"] = [110] * 5
    assert replay()["outcome"] == "unstable"
    health["cells"]["dense100"]["samples_ns"] = [111] * 5
    assert replay()["outcome"] == "reference"
    draw = record(slot, "semantic", cost=cost)
    assert replay()["speed"] == []
    draw = record(slot, "success", cost=cost)
    for row in draw["stages"][-1]["receipts"][1::2]:
        cell = row["cells"]["dense100"]
        cell.update(warmup=token("wrong"), outputs=[token("wrong")] * 5)
    assert replay()["outcome"] == "semantic"
    assert not replay()["speed"]
    cost["history"]["case"] = token("stale")
    with pytest.raises(Reject):
        replay()


def test_require_actual_admission_and_consistent_rank_for_cost():
    m = manifest("confirmation")
    m["tasks"][0]["proof"]["speed"] = [250, 90]
    with pytest.raises(Reject):
        trials.plan_draws(m)
    m = manifest("confirmation")
    del m["tasks"][0]["cost"]["samples"]["admission"]
    with pytest.raises(Reject):
        trials.plan_draws(m)


def ledger(phase="pilot", *, wins=None, elapsed=600 * 10**9):
    m = manifest(phase)
    slots = trials.plan_draws(m)
    draws = []
    for s in slots:
        t = m["tasks"][s["position"] - 1]
        count = 1 if t.get("group") == "high" else 2
        if phase != "pilot":
            count = 1 + s["position"] % 2
        if wins is not None:
            count = wins[s["position"] - 1]
        verdict = (
            "success"
            if s["draw"] <= count
            else ("efficiency" if s["arm"] in ("D", "E") else "semantic")
        )
        draws.append(record(s, verdict, elapsed, cost=t.get("cost")))
    return dict(manifest=m, slots=slots, draws=draws)


def interrupt(data, i):
    data["draws"][i]["stages"] = [
        dict(stage=1, state="interrupted", interruption=token(["dispatch", i]))
    ]


def test_decision_replay_and_assignment_integrity():
    data = ledger()
    result = trials.decide(data)
    assert result["passed"] and len(result["pairs"]) == 10
    assert result["high"]["solves"] == 10 and result["ordinary"]["solves"] == 20
    assert all(p["difference"] == -1 for p in result["pairs"])
    data["draws"].reverse()
    assert encode(result) == encode(trials.decide(json.loads(json.dumps(data))))
    with pytest.raises(Reject):
        trials.decide(data | dict(slots=data["slots"][1:]))
    with pytest.raises(Reject):
        trials.decide(data | dict(draws=data["draws"][1:]))
    with pytest.raises(Reject):
        trials.decide(data | dict(draws=[data["draws"][1], *data["draws"][1:]]))
    with pytest.raises(Reject):
        trials.decide(data | dict(decision=result | {"passed": False}))
    data["manifest"]["bindings"]["analysis"] = token("different")
    with pytest.raises(Reject):
        trials.decide(data)


def test_pilot_interruption_and_physical_reuse():
    data = ledger()
    interrupt(data, 0)
    result = trials.decide(data)
    assert not result["passed"] and result["U"] == 1
    second, third = [d["stages"][0] for d in data["draws"][1:3]]
    third["receipts"][0]["nonce"] = second["receipts"][0]["nonce"]
    with pytest.raises(Reject, match="reused"):
        trials.decide(data)


@pytest.mark.parametrize(
    ("high", "delta", "elapsed", "passes"),
    [
        (2, 6, 300 * 10**9, False),
        (3, 6, 300 * 10**9, True),
        (18, 6, 300 * 10**9, True),
        (19, 6, 300 * 10**9, False),
        (10, 5, 300 * 10**9, False),
        (10, 6, 300 * 10**9 - 1, False),
    ],
)
def test_pilot_thresholds(high, delta, elapsed, passes):
    m = manifest()
    counts = {"high": high, "ordinary": high + delta}
    wins = [
        counts[t["group"]] // 10 + int(t["pair"] <= counts[t["group"]] % 10) for t in m["tasks"]
    ]
    assert trials.decide(ledger(wins=wins, elapsed=elapsed))["passed"] is passes


def test_primary_exact_metrics_family_intervals_and_progression():
    pilot_data, calibration, confirmation = (ledger(p) for p in trials.PHASES)
    c = trials.decide(calibration)
    assert c["passed"] and (c["S"], c["F"], c["U"], c["N"]) == (120, 280, 0, 400)
    assert c["qualifying"] == 80 and c["rate"] == c["equal_family_rate"] == [3, 10]
    assert c["bootstrap"]["samples"] == 10000 and c["bootstrap"]["families"] == 10
    assert c["bootstrap"]["draw_weighted"] == c["bootstrap"]["equal_family"]
    assert c["median_success_ns"] == 600 * 10**9
    assert len(c["tasks"]) == 80 and c["distribution"] == {"1": 40, "2": 40}
    assert trials.replay([pilot_data, calibration, confirmation])["passed"]
    confirmation["manifest"]["bindings"]["generator"] = token("drift")
    with pytest.raises(Reject):
        trials.replay([pilot_data, calibration, confirmation])
    bad = ledger("calibration", wins=[5] * 80)
    with pytest.raises(Reject):
        trials.replay([pilot_data, bad, ledger("confirmation")])


@pytest.mark.parametrize(
    ("wins", "passes"),
    [
        ([1] * 20, True),
        ([1] * 19 + [0], False),
        ([2] * 20, True),
        ([2] * 19 + [3], False),
        ([1] * 12 + [0] * 4 + [3] * 4, True),
        ([1] * 11 + [0] * 4 + [3] * 5, False),
        ([2] * 15 + [0] * 5, False),
        ([5] * 6 + [0] * 14, False),
    ],
)
def test_primary_rate_individual_and_zero_boundaries(wins, passes):
    result = trials.decide(ledger("confirmation", wins=wins))
    assert result["passed"] is passes


def test_missing_data_and_upper_bound_exact():
    data = ledger("confirmation")
    interrupt(data, 4)
    interrupt(data, 9)
    result = trials.decide(data)
    assert result["passed"] and result["lower"] == [3, 10] and result["upper"] == [8, 25]
    assert result["qualifying"] == 18
    interrupt(data, 14)
    assert not trials.decide(data)["passed"]
    data = ledger("confirmation")
    interrupt(data, 3)
    interrupt(data, 4)
    assert not trials.decide(data)["passed"]
    data = ledger("confirmation", wins=[2] * 20)
    interrupt(data, 4)
    assert not trials.decide(data)["passed"]


@pytest.mark.parametrize(
    ("ns", "passes"),
    [(480 * 10**9, True), (480 * 10**9 - 1, False), (900 * 10**9, True), (900 * 10**9 + 1, False)],
)
def test_exact_success_median(ns, passes):
    data = ledger("confirmation", elapsed=ns)
    assert trials.decide(data)["passed"] is passes


def test_half_ns_does_not_round_to_pass_and_invalid_task_veto():
    data = ledger("confirmation", elapsed=900 * 10**9)
    wins = 0
    for i, slot in enumerate(data["slots"]):
        if slot["draw"] <= 1 + slot["position"] % 2 and wins < 15:
            data["draws"][i] = record(
                slot,
                elapsed=900 * 10**9 + 1,
                cost=data["manifest"]["tasks"][slot["position"] - 1].get("cost"),
            )
            wins += 1
    result = trials.decide(data)
    assert not result["passed"] and result["median_success_ns"] == [1800000000001, 2]
    data = ledger("confirmation")
    next(d for d in data["draws"] if len(d["stages"][-1]["receipts"]) == 2)["stages"][-1][
        "receipts"
    ][0]["outcomes"]["a"] = "invalid"
    result = trials.decide(data)
    assert not result["passed"] and not result["gates"]["valid_tasks"]


def test_replay_binds_raw_transcripts_and_forbids_dropped_process_fields():
    data = ledger()
    report = trials.decide(data)
    data["draws"][0]["stages"][0]["events"] = token("substituted")
    with pytest.raises(Reject):
        trials.decide(data | dict(decision=report))
    data["draws"][0]["stages"][0]["leaked"] = True
    with pytest.raises(Reject):
        trials.decide(data)


def test_timing_and_control_nonces_cannot_support_other_draws():
    data = ledger()
    timed = next(t for t in data["manifest"]["tasks"] if "cost" in t)
    old = timed["cost"]["samples"]["profile"][0]["nonce"]
    data["draws"][0]["stages"][0]["receipts"][0]["nonce"] = old
    with pytest.raises(Reject):
        trials.decide(data)


def test_replay_rejects_split_origin_or_duplicate_control_proof():
    m = manifest("confirmation")
    m["tasks"][0]["origin"] = m["tasks"][1]["origin"] = "fork"
    with pytest.raises(Reject):
        trials.plan_draws(m)
    m = manifest("pilot")
    m["tasks"][0]["proof"]["controls"] = m["tasks"][1]["proof"]["controls"]
    with pytest.raises(Reject):
        trials.plan_draws(m)
