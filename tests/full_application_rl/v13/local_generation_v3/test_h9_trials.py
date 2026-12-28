"""No dispatch. Build private synthetic records, including physical grades, for each example."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, digest
from experiments.full_application_rl.v13.local_generation_v3 import h9_trials as trials
from experiments.full_application_rl.v13.local_generation_v3.h5_study import POLICY
from experiments.full_application_rl.v13.local_generation_v3.h9_history import identity, seed

NS = 10**9
SPEC = Path(__file__).resolve().parents[4] / "specs/013-h-feature-pilot/contracts"
EXAMPLES = json.loads((SPEC / "decision-examples.json").read_text(encoding="utf-8"))
PRIMARY = (
    "Graph traversal and resolution",
    "Parsing and grammar",
    "Incremental protocols",
    "Compatibility and dispatch",
)


def token(*parts):
    return identity("fixture", list(parts))


def inputs():
    config = dict(
        edition=token("edition"),
        policy=token("policy"),
        selection=token("selection"),
        exclusions=token("exclusions"),
        grader=token("grader"),
        clock=token("clock"),
        mode="synthetic",
        profile=deepcopy(POLICY),
    )
    roster = []
    for i in range(10):
        roster.append(
            dict(
                id=token("task", i),
                family=f"family{i // 2}",
                repository=f"repo{i // 2}",
                lineage=token("lineage", i),
                primary=PRIMARY[i % 4],
                exposed=False,
                view=token("view", i),
                prompt=token("prompt", i),
                suite=token("suite", i),
                runtime=trials.runtime_id(runtime()),
                image=token("image"),
                starter=token("starter", i),
                reference=token("reference", i),
                blind=token("blind", i),
                eligibility=token("eligibility", i),
                reviewer="contract-reviewer",
                builder=token("blind-builder", i),
                controls={
                    name: [token(i, name, n) for n in (1, 2)]
                    for name in (
                        "starter",
                        "reference",
                        "blind",
                        "partial-a",
                        "partial-b",
                        "shortcut",
                    )
                },
                checks={
                    name: dict(clause=f"public {name}", lines=[42], missing_api=None)
                    for name in ("parse", "emit", "joint", "existing")
                },
                preserved=["existing"],
                skips={"platform": "unavailable"},
            )
        )
    return roster, config


def draw(slot, duration=600 * NS):
    start = slot["ordinal"] * 2000 * NS
    return dict(
        slot=deepcopy(slot),
        session=token(slot["id"], "session"),
        request=token(slot["id"], "request"),
        process=token(slot["id"], "process"),
        workspace=token(slot["id"], "workspace"),
        clock=token("clock"),
        start_ns=start,
        seal_ns=start + duration,
        stop_ns=start + duration,
        terminal="deadline" if duration == 1800 * NS else "submitted",
        submission=token(slot["id"], "submission"),
        transcript=token(slot["id"], "transcript"),
        isolated=True,
        integrity=True,
        cost_micros=0,
        tokens=3,
    )


def test_assignments_are_bound_round_robin_and_deterministic():
    roster, config = inputs()
    frozen = trials.schedule(roster, config)
    assert frozen == trials.schedule(*inputs())
    slots = frozen["assignments"]
    assert len({s["id"] for s in slots}) == len(slots) == 30
    assert [s["ordinal"] for s in slots] == list(range(1, 31))
    assert {s["freeze"] for s in slots} == {frozen["id"]}
    for n in (1, 2, 3):
        actual = [s["task"] for s in slots if s["round"] == n]
        expected = sorted((t["id"] for t in roster), key=lambda x: (seed("draw", [n, x]), x))
        assert actual == expected
    roster[0]["prompt"] = token("other")
    assert frozen["roster"][0]["prompt"] != roster[0]["prompt"]
    assert not {s["id"] for s in slots} & {
        s["id"] for s in trials.schedule(roster, config)["assignments"]
    }


@pytest.mark.parametrize(
    "defect",
    [
        "short",
        "family",
        "repository",
        "primary",
        "lineage",
        "exposure",
        "controls",
        "policy",
        "unknown",
        "reference",
        "clauses",
        "skips",
        "image",
        "mode",
        "category",
        "control_reuse",
    ],
)
def test_freeze_blocks_before_dispatch(defect):
    roster, config = inputs()
    first = roster[0]
    if defect == "short":
        roster.pop()
    elif defect in ("family", "repository", "primary", "lineage"):
        roster[2][defect] = first[defect]
    elif defect == "exposure":
        first["exposed"] = True
    elif defect == "controls":
        first["controls"]["blind"].pop()
    elif defect == "policy":
        config["profile"]["effort"] = "high"
    elif defect == "unknown":
        first["solves"] = 2
    elif defect == "reference":
        first["blind"] = first["reference"]
    elif defect == "clauses":
        first["checks"]["joint"]["clause"] = "public parse"
    elif defect == "skips":
        first["skips"]["parse"] = "disabled"
    elif defect == "image":
        first["image"] = ""
    elif defect == "mode":
        config["mode"] = "fake"
    elif defect == "category":
        first["primary"] = "arbitrary"
    elif defect == "control_reuse":
        roster[1]["controls"]["reference"] = first["controls"]["starter"]
    with pytest.raises(Reject):
        trials.schedule(roster, config)


def runtime():
    return dict(
        dependencies=token("dependencies"),
        worker=token("worker"),
        timeout=120,
        roots=["src"],
        suite_exclusions=[],
    )


def physical(request, start, failed=False):
    failed_ids = ["joint"] if failed else []
    log = "1 failed" if failed else "all passed"
    guest = dict(
        **runtime(),
        tree=request["tree"],
        suite=request["suite"],
        image=request["image"],
        grade_key=request["grade_key"],
        round=request["round"],
        tests=["emit", "existing", "joint", "parse", "platform"],
        passed=sorted({"emit", "existing", "joint", "parse"} - set(failed_ids)),
        failed=failed_ids,
        skipped=["platform"],
        errors=[],
        collection=[],
        failures={
            name: dict(type="AssertionError", line=42, detail="assert 1 == 2")
            for name in failed_ids
        },
        skip_reasons={"platform": "unavailable"},
        missing_api={},
        error_reasons={},
        code=int(failed),
        log=log,
        log_digest=digest(log.encode()),
        workspace=identity("workspace", {"execution": token("physical", request)}),
        execution_id=token("physical", request),
        started_ns=start,
        elapsed_ns=100,
        duration_ns=50,
        rss_kib=100,
    )
    guest["receipt"] = identity("receipt", guest)
    return trials.receipt(request, guest)


def attempt(slot, result=600):
    if result == "U":
        return dict(draw=dict(slot=slot, terminal="uncertain"), receipts=[])
    run = draw(slot, (result if type(result) is int else 100) * NS)
    requests = trials.grade_requests(run)
    if result == "F":
        requests.extend(trials.reproduction_requests(run))
    rows = [
        physical(req, run["stop_ns"] + i * 100, result == "F" and i < 2)
        for i, req in enumerate(requests)
    ]
    return dict(draw=run, receipts=rows)


def alter(row, **changes):
    """Record a new observation, distinct from corruption after sealing."""
    guest = row["guest"]
    guest.update(changes)
    guest.pop("receipt")
    guest["receipt"] = identity("receipt", guest)


@pytest.fixture
def slots():
    return trials.schedule(*inputs())["assignments"]


@pytest.mark.parametrize(("result", "code"), [(600, "S"), (1800, "S"), ("F", "F"), ("U", "U")])
def test_evidence_not_terminal_or_elapsed_time_decides_grade(slots, result, code):
    event = attempt(slots[0], result)
    record = trials.grade(**event)
    assert record["code"] == code
    if code == "F":
        assert record["failed"] == ["joint"]
        assert record["clauses"] == ["public joint"]
    elif code == "S":
        assert record["active_ns"] == result * NS
    else:
        assert record["reason"] == "uncertain"


@pytest.mark.parametrize(
    "field",
    [
        "session",
        "process",
        "request",
        "workspace",
        "transcript",
        "submission",
        "clock",
        "start_ns",
        "seal_ns",
        "stop_ns",
        "terminal",
        "isolated",
        "integrity",
        "tokens",
        "cost_micros",
    ],
)
def test_missing_process_evidence_never_scores(slots, field):
    event = attempt(slots[0], "F")
    del event["draw"][field]
    assert trials.grade(**event)["code"] == "U"


@pytest.mark.parametrize(
    "terminal",
    [
        "unstarted",
        "interrupted",
        "uncertain",
        "resources",
        "transport",
        "setup",
        "unknown",
    ],
)
def test_transport_and_interruption_take_precedence_over_grades(slots, terminal):
    event = attempt(slots[0], "F")
    event["draw"]["terminal"] = terminal
    assert trials.grade(**event)["code"] == "U"


def test_monotonic_deadline_and_snapshot_boundaries(slots):
    run = draw(slots[0], 1800 * NS)
    end = run["seal_ns"]
    for changes in (
        dict(seal_ns=end + 1, stop_ns=end + 1),
        dict(start_ns=end),
        dict(stop_ns=end - 1),
        dict(start_ns=True),
        dict(seal_ns=end - 1),
        dict(terminal="submitted"),
        dict(submission=None),
    ):
        assert trials.grade(run | changes, [])["code"] == "U"
        with pytest.raises(Reject):
            trials.grade_requests(run | changes)
    early = run | dict(terminal="submitted", seal_ns=end - 1)
    grades = [physical(req, end + 1) for req in trials.grade_requests(early)]
    assert trials.grade(early, grades)["active_ns"] == 1800 * NS - 1


@pytest.mark.parametrize(
    "defect",
    [
        "missing",
        "missing_blind",
        "reference",
        "skip",
        "collection",
        "error",
        "inventory",
        "duplicate",
        "extra_case",
        "partial",
        "disagreement",
        "wrong_site",
        "different_detail",
        "unrelated",
        "missing_api",
        "bool_exit",
        "bad_exit",
        "false_failure",
        "no_detail",
        "absent_status",
        "incomplete_preservation",
        "unreported_skip",
    ],
)
def test_uncertain_or_unattributable_result_is_unscorable(slots, defect):
    event = attempt(slots[0], "F")
    rows = event["receipts"]
    first = rows[0]["guest"]
    if defect == "missing":
        rows.pop(1)
    elif defect == "missing_blind":
        rows.pop()
    elif defect == "reference":
        rows[2] = physical(rows[2]["request"], rows[2]["guest"]["started_ns"], True)
    elif defect == "disagreement":
        rows[1] = physical(rows[1]["request"], rows[1]["guest"]["started_ns"])
    elif defect == "absent_status":
        del first["code"]
        alter(rows[0])
    elif defect in ("wrong_site", "unrelated", "missing_api", "no_detail", "different_detail"):
        change = {
            "wrong_site": dict(line=999),
            "unrelated": dict(type="ValueError"),
            "missing_api": dict(type="AttributeError"),
            "no_detail": dict(detail=""),
            "different_detail": dict(detail="assert 100 == 2"),
        }[defect]
        for row in rows[: 1 if defect == "different_detail" else 2]:
            row["guest"]["failures"]["joint"].update(change)
            alter(row)
    else:
        change = {
            "skip": dict(skip_reasons={"platform": "changed"}),
            "collection": dict(collection=["import failure"]),
            "error": dict(errors=["emit"]),
            "inventory": dict(tests=[]),
            "duplicate": dict(failed=["joint", "joint"]),
            "extra_case": dict(tests=first["tests"] + ["hidden"]),
            "partial": dict(failures={}),
            "bool_exit": dict(code=True),
            "bad_exit": dict(code=2),
            "false_failure": dict(code=0),
            "incomplete_preservation": dict(passed=["emit", "parse"]),
            "unreported_skip": dict(skipped=[]),
        }[defect]
        for row in rows[:2]:
            alter(row, **change)
    record = trials.grade(**event)
    assert record["code"] == "U" and record["reason"]


@pytest.mark.parametrize(
    "defect",
    [
        "clock",
        "isolated",
        "integrity",
        "execution_id",
        "workspace",
        "grade_key",
        "tree",
        "suite",
        "dependencies",
        "image",
        "worker",
        "round",
        "log",
        "changed_grade",
        "cross_task",
        "extra",
        "early_grade",
        "reproduction",
        "stale_submission",
        "duplicate",
    ],
)
def test_integrity_violations_are_never_downgraded_to_solver_failures(slots, defect):
    event = attempt(slots[0], "F")
    rows = event["receipts"]
    if defect in ("clock", "isolated", "integrity"):
        event["draw"][defect] = token("different") if defect == "clock" else False
    elif defect in ("execution_id", "workspace", "round"):
        alter(rows[1], **{defect: rows[0]["guest"][defect]})
    elif defect == "changed_grade":
        rows[0]["guest"]["code"] = 0
    elif defect == "cross_task":
        rows[0] = attempt(slots[1], "F")["receipts"][0]
    elif defect == "extra":
        rows.append(rows[-1])
    elif defect == "early_grade":
        alter(rows[1], started_ns=event["draw"]["stop_ns"] - 1)
    elif defect == "reproduction":
        rows[2] = rows[0]
    elif defect == "stale_submission":
        event["draw"]["submission"] = token("other")
    elif defect == "duplicate":
        rows[1] = rows[0]
    else:
        alter(rows[0], **{defect: token("other")})
    with pytest.raises(Reject):
        trials.grade(**event)


@pytest.mark.parametrize("result", [600, 1800, "F", "U"])
def test_attempt_from_cached_callbacks_roundtrips_exactly(slots, result):
    original = attempt(slots[0], result)
    launches = []
    pending = iter(original["receipts"])

    def solve(slot):
        assert slot == slots[0]
        launches.append(slot["id"])
        return {k: v for k, v in original["draw"].items() if k != "slot"}

    def execute(request):
        row = next(pending)
        assert request == row["request"]
        return row["guest"]

    recovered = trials.attempt(slots[0], solve, execute)
    assert recovered == original
    assert not list(pending) and launches == [slots[0]["id"]]


@pytest.mark.parametrize("failed_call", [0, 1, 2, 3, 4])
def test_attempt_keeps_partial_evidence_without_retry(slots, failed_call):
    original = attempt(slots[0], "F")
    visited = []

    def call(payload):
        number = len(visited)
        visited.append(payload)
        if number == failed_call:
            raise TimeoutError("no terminal")
        if number == 0:
            return {k: v for k, v in original["draw"].items() if k != "slot"}
        return original["receipts"][number - 1]["guest"]

    event = trials.attempt(slots[0], call, call)
    assert event["receipts"] == original["receipts"][: max(0, failed_call - 1)]
    assert trials.grade(**event)["code"] == "U"
    assert len(visited) == failed_call + 1


def test_attempt_rejects_wrong_slot_or_guest_before_further_execution(slots):
    def dangerous(_):
        pytest.fail("unsafe dispatch")

    with pytest.raises(Reject):
        trials.attempt(slots[0] | dict(prompt=token("other")), dangerous, dangerous)
    with pytest.raises(Reject):
        trials.attempt(slots[0], lambda _: draw(slots[1]), dangerous)

    raw = draw(slots[0])
    raw.pop("slot")
    seen = []

    def stale(req):
        seen.append(req)
        return attempt(slots[1])["receipts"][0]["guest"]

    with pytest.raises(Reject):
        trials.attempt(slots[0], lambda _: raw, stale)
    assert len(seen) == 1


def audit(task, events):
    reviewer = "independent-auditor"
    public = trials.public_review(task, reviewer, token("review", task["id"]))
    return dict(
        task=task["id"],
        reviewer=reviewer,
        role="zero-solve",
        public=public,
        evidence=trials.audit_evidence(task, events, public),
        verdict="accept",
        reason="disclosure and distinct blind solution verified",
        signature=token("signed", task["id"]),
    )


def campaign(example=EXAMPLES[0]):
    frozen = trials.schedule(*inputs())
    positions = {t["id"]: i for i, t in enumerate(frozen["roster"])}
    events = []
    for slot in frozen["assignments"]:
        result = example["draws"][positions[slot["task"]]][slot["round"] - 1]
        events.append(attempt(slot, result))
    reviews = []
    for i, row in enumerate(example["draws"], 1):
        if row == ["F"] * 3 and i not in example.get("missingAudit", []):
            task = frozen["roster"][i - 1]
            task_events = [e for e in events if e["draw"]["slot"]["task"] == task["id"]]
            reviews.append(audit(task, task_events))
    if not example.get("integrity", True):
        events[1]["receipts"][0] = deepcopy(events[0]["receipts"][0])
    return dict(freeze=frozen, draws=events, audits=reviews)


def replay(ledger, rebuild=inputs, mode="synthetic"):
    return trials.replay(trials.seal(ledger), rebuild=rebuild, mode=mode)


def test_contract_covers_fourteen_distinct_examples():
    assert len(EXAMPLES) == len({e["id"] for e in EXAMPLES}) == 14


@pytest.mark.parametrize("case", EXAMPLES, ids=lambda case: case["id"])
def test_decision_examples_from_physical_evidence(case):
    report = replay(campaign(case))
    assert report["status"] == case["expected"], report["reasons"]
    assert report["S"] + report["F"] + report["U"] == report["N"] == 30
    assert report["lower"] == [report["S"], 30]
    assert report["upper"] == [report["S"] + report["U"], 30]
    assert set(report["gates"]) == {f"SC-90{i}" for i in range(1, 7)}
    assert all(report["gates"].values()) == (report["status"] == "PASS")
    assert (report["first_failure"] is None) == (report["status"] == "PASS")
    if report["status"] == "PASS":
        assert report["qualifying"] == len(report["tasks"]) == 10
    if case["id"] == "no-solves":
        assert report["median_twice_ns"] is None
    if case["id"] == "median-479.5":
        assert report["median_twice_ns"] == 959 * NS


@pytest.mark.parametrize(
    ("boundary", "ns", "status"),
    [
        (480, -1, "MISS"),
        (480, 0, "PASS"),
        (900, 0, "PASS"),
        (900, 1, "MISS"),
    ],
)
def test_even_median_uses_half_nanoseconds(boundary, ns, status):
    ledger = campaign(dict(draws=[[boundary, "F", "F"] for _ in range(10)]))
    for event in ledger["draws"][:5]:
        event["draw"]["seal_ns"] += ns
        event["draw"]["stop_ns"] += ns
        for row in event["receipts"]:
            alter(row, started_ns=row["guest"]["started_ns"] + ns)
    report = replay(ledger)
    assert report["median_twice_ns"] == 2 * boundary * NS + ns
    assert report["status"] == status


def test_one_nanosecond_misses_individual_but_not_batch():
    ledger = campaign(EXAMPLES[2])
    event = next(
        e for e in ledger["draws"] if e["draw"]["slot"]["round"] == 2 and len(e["receipts"]) == 2
    )
    event["draw"]["seal_ns"] = event["draw"]["start_ns"] + 480 * NS - 1
    report = replay(ledger)
    assert report["status"] == "MISS" and report["qualifying"] == 9
    assert not report["gates"]["SC-904"] and report["gates"]["SC-905"]


def test_provisional_and_sealed_reports_and_replay_are_read_only():
    raw = campaign()
    assert trials.decide(raw)["status"] == "INCOMPLETE"
    sealed = trials.seal(raw)
    original = deepcopy(sealed)
    report = trials.replay(sealed, rebuild=inputs, mode="synthetic")
    assert report["status"] == "PASS"
    assert report["mode"] == "synthetic"
    assert report["tokens"] == 90 and report["cost_micros"] == 0
    assert report["root"] == original["root"]
    assert sealed == original and "decision" not in raw
    assert trials.replay(sealed, rebuild=inputs, mode="live")["status"] == "INVALID"
    assert trials.replay(sealed, rebuild=None, mode="synthetic")["status"] == "INCOMPLETE"
    assert trials.replay(raw, rebuild=inputs, mode="synthetic")["status"] == "INCOMPLETE"
    assert trials.replay(report, rebuild=inputs, mode="synthetic")["status"] == "INVALID"


@pytest.mark.parametrize("defect", ["clock", "profile", "receipt", "review", "root", "decision"])
def test_replay_detects_corruption_after_seal(defect):
    sealed = trials.seal(campaign(EXAMPLES[2]))
    if defect == "clock":
        sealed["draws"][0]["draw"]["start_ns"] += 1
    elif defect == "profile":
        sealed["freeze"]["config"]["profile"]["effort"] = "high"
    elif defect == "receipt":
        sealed["draws"][0]["receipts"][0]["guest"]["code"] = 2
    elif defect == "review":
        sealed["audits"][0]["reason"] = "changed"
    elif defect == "root":
        sealed["root"] = token("stale")
    elif defect == "decision":
        sealed["decision"]["S"] = 9
    assert trials.replay(sealed, rebuild=inputs, mode="synthetic")["status"] == "INVALID"


@pytest.mark.parametrize(
    "defect",
    [
        "draw",
        "order",
        "slot",
        "control",
        "clock",
        "profile",
        "exposure",
        "exclusion",
        "overlap",
        "cross-receipt",
        "workspace",
        "request",
        "session",
        "process",
        "extra",
    ],
)
def test_independent_replay_rechecks_identities_order_and_all_physical_receipts(defect):
    ledger = campaign()
    one, two = ledger["draws"][:2]
    roster, config = inputs()
    if defect == "draw":
        ledger["draws"].append(one)
    elif defect == "order":
        ledger["draws"].reverse()
    elif defect == "slot":
        ledger["freeze"]["assignments"][1]["ordinal"] = True
    elif defect == "control":
        roster[0]["controls"]["blind"][0] = token("different")
    elif defect == "clock":
        two["draw"]["start_ns"] = one["draw"]["stop_ns"]
    elif defect == "profile":
        two["draw"]["slot"]["profile"] = token("substitute")
    elif defect == "exposure":
        roster[0]["exposed"] = True
    elif defect == "exclusion":
        config["exclusions"] = token("different")
    elif defect == "overlap":
        two["draw"]["start_ns"] = one["draw"]["start_ns"] + NS
    elif defect == "cross-receipt":
        execution = one["receipts"][0]["guest"]["execution_id"]
        alter(
            two["receipts"][0],
            execution_id=execution,
            workspace=identity("workspace", {"execution": execution}),
        )
    elif defect == "extra":
        one["draw"]["score"] = "S"
    else:
        two["draw"][defect] = one["draw"][defect]
    assert replay(ledger, rebuild=lambda: (roster, config))["status"] == "INVALID"


def test_missing_assignment_is_u_with_original_denominator_and_specific_reason():
    ledger = campaign()
    ledger["draws"].pop(2)
    result = replay(ledger)
    assert result["status"] == "INCOMPLETE"
    assert result["lower"] == [9, 30] and result["upper"] == [10, 30]
    assert result["draws"][2]["reason"] == "unstarted" and len(result["draws"]) == 30


@pytest.mark.parametrize(
    ("defect", "expected"),
    [
        ("dependent", "INVALID"),
        ("public", "INVALID"),
        ("evidence", "INVALID"),
        ("signature", "INCOMPLETE"),
        ("pending", "INCOMPLETE"),
        ("negative", "INCOMPLETE"),
    ],
)
def test_zero_solve_review_must_be_independent_complete_and_bound_to_all_failures(defect, expected):
    ledger = campaign(EXAMPLES[2])
    review = ledger["audits"][0]
    if defect == "dependent":
        review["reviewer"] = ledger["freeze"]["roster"][1]["builder"]
    elif defect == "public":
        review["public"]["view"] = token("different")
    elif defect == "evidence":
        review["evidence"] = token("unrelated")
    elif defect == "signature":
        del review["signature"]
    elif defect == "pending":
        review["verdict"] = "pending"
    elif defect == "negative":
        review["verdict"] = "defect"
    result = replay(ledger)
    assert result["status"] == expected
    if defect == "negative":
        assert result["U"] == 3 and not result["gates"]["SC-903"]


def test_minimum_interaction_controls_are_required_at_freeze():
    roster, config = inputs()
    del roster[0]["controls"]["partial-a"]
    with pytest.raises(Reject):
        trials.schedule(roster, config)


def test_partial_evidence_does_not_hide_integrity_violations(slots):
    event = attempt(slots[0])
    event["draw"].pop("submission")
    event["receipts"][0] = attempt(slots[1])["receipts"][0]
    with pytest.raises(Reject):
        trials.grade(**event)


def test_observed_controls_must_follow_alleged_failure(slots):
    event = attempt(slots[0], "F")
    alter(event["receipts"][2], started_ns=event["draw"]["stop_ns"])
    with pytest.raises(Reject):
        trials.grade(**event)


def test_frozen_public_api_and_assertion_site_both_required():
    roster, config = inputs()
    for task in roster:
        task["checks"]["joint"]["missing_api"] = "src.new"
    slot = trials.schedule(roster, config)["assignments"][0]
    event = attempt(slot, "F")
    for row in event["receipts"][:2]:
        row["guest"]["failures"]["joint"]["type"] = "AttributeError"
        alter(row, missing_api={"joint": "src.new"})
    assert trials.grade(**event)["code"] == "F"
    for row in event["receipts"][:2]:
        alter(row, missing_api={"joint": "src.unrelated"})
    assert trials.grade(**event)["code"] == "U"


def test_independent_fairness_defect_also_invalidates_a_task_with_a_solve():
    ledger = campaign()
    task = ledger["freeze"]["roster"][0]
    events = [e for e in ledger["draws"] if e["draw"]["slot"]["task"] == task["id"]]
    ledger["audits"] = [audit(task, events) | dict(role="fairness", verdict="defect")]
    result = replay(ledger)
    assert result["status"] == "INCOMPLETE" and result["U"] == 3
    assert result["S"] == 9 and result["F"] == 18 and not result["gates"]["SC-903"]


def test_changed_evidence_during_upstream_rebuild_cannot_pass():
    sealed = trials.seal(campaign())

    def rebuild():
        sealed["draws"][0]["draw"]["start_ns"] += 1
        return inputs()

    assert trials.replay(sealed, rebuild=rebuild, mode="synthetic")["status"] == "INVALID"


def test_no_supply_and_no_attempts_have_no_inferred_successes():
    report = replay(dict(freeze=None, draws=[], audits=[]))
    assert report["status"] == "INCOMPLETE" and "supply" in report["first_failure"]
    frozen = trials.schedule(*inputs())
    report = replay(dict(freeze=frozen, draws=[], audits=[]))
    assert report["status"] == "INCOMPLETE" and report["U"] == 30
    assert report["median_twice_ns"] is None and report["upper"] == [30, 30]


def test_reidentified_malformed_assignment_never_reaches_solve(slots):
    def unexpected(_):
        pytest.fail("callback ran")

    for change in (dict(ordinal=True), dict(round=4), dict(invented=True), dict(mode="tuned")):
        slot = slots[0] | change
        slot.pop("id")
        slot["id"] = identity("assignment", slot)
        with pytest.raises(Reject):
            trials.attempt(slot, unexpected, unexpected)


def test_adapter_halts_before_blind_after_premature_reproduction(slots):
    event = attempt(slots[0], "F")
    alter(event["receipts"][2], started_ns=event["draw"]["stop_ns"])
    raw = event["draw"].copy()
    raw.pop("slot")
    guests = iter(row["guest"] for row in event["receipts"])
    with pytest.raises(Reject, match="premature"):
        trials.attempt(slots[0], lambda _: raw, lambda _: next(guests))
    assert next(guests) == event["receipts"][-1]["guest"]


def test_clock_and_usage_evidence_exclude_private_grading_from_active_time():
    ledger = campaign()
    draw = ledger["draws"][0]["draw"]
    draw["cost_micros"] = 37
    report = replay(ledger)
    first = report["draws"][0]
    assert first["active_ns"] == 600 * NS
    for key in ("start_ns", "seal_ns", "stop_ns", "cost_micros", "tokens"):
        assert first[key] == draw[key]
    assert report["active_ns"] == 8000 * NS
    assert report["cost_micros"] == 37
    assert report["grade_ns"] == (10 * 2 + 20 * 4) * 100
    final = ledger["draws"][-1]["receipts"][-1]["guest"]
    assert report["elapsed_ns"] == final["started_ns"] + final["elapsed_ns"] - draw["start_ns"]


@pytest.mark.parametrize("bad", [None, [], "cached", 0])
def test_invalid_guest_shape_is_rejected_even_on_replay(bad):
    ledger = campaign()
    ledger["draws"][0]["receipts"][0]["guest"] = bad
    assert replay(ledger)["status"] == "INVALID"


def test_trial_cannot_reuse_any_builder_session():
    ledger = campaign()
    ledger["draws"][0]["draw"]["session"] = ledger["freeze"]["roster"][9]["builder"]
    assert replay(ledger)["status"] == "INVALID"


def test_odd_median_uses_only_the_central_value():
    rows = [[seconds, "F", "F"] for seconds in (10, 11, 12, 480, 1000, 1100, 1200)]
    report = replay(campaign(dict(draws=rows + [["F"] * 3] * 3)))
    assert report["status"] == "PASS" and report["median_twice_ns"] == 960 * NS
