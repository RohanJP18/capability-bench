import hashlib
import sqlite3
from copy import deepcopy
from types import SimpleNamespace

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    assembly,
    encode,
    evidence,
    key,
    operator,
    valid_id,
)
from experiments.full_application_rl.v13.local_generation_v3.operator import (
    _ROLE_VIEWS,
    PHASES,
    ZERO,
    ReceiptReader,
    _claim_once,
    _fold,
    _replay_sealed_ledger,
    _validate_domain_coverage,
    _verify_aggregate_envelopes,
    _verify_registry_chain,
    _verify_store_chain,
    admit_production_reuse_capacity,
    claim_once,
    fixed_authority_root,
    fixed_grade_receipt_resolver,
    grant_commitment,
    measure_registry_volumes,
    read_production_store_chain,
    registry_store_quotas,
    store_order,
    validate_grants,
    validate_plan,
    validate_roots,
    verify_cold_grade_outcome,
    verify_production_aggregate,
    verify_production_custody,
    verify_production_grade_outcome,
    verify_production_store_chain,
)


def ident(label):
    return key("test-identity", label)


def fixed_grants():
    rows = [
        [ident(f"actor-{view}-{role}"), ident(f"key-{view}-{role}"), view, role, 4_102_444_800]
        for role, views in _ROLE_VIEWS.items()
        for view in views
    ]
    return sorted(rows, key=lambda row: row[0])


def test_order_is_the_exact_fifteen_serial_stores():
    assert store_order() == [
        (0, "intake"),
        (1, "intake"),
        (2, "open"),
        (2, "evaluation"),
        (3, "open"),
        (3, "evaluation"),
        (4, "open"),
        (4, "evaluation"),
        (5, "open"),
        (5, "evaluation"),
        (6, "open"),
        (6, "evaluation"),
        ("7a", "evaluation"),
        ("7b", "evaluation"),
        (8, "evaluation"),
    ]
    assert len(store_order()) == 15


def _signed(actor, domain, body):
    return {"actor": actor, "body": body, "signature": domain}


def _complete_store_chain():
    study, producer, catalogue, archive, roles = (
        ident(value) for value in ("s", "p", "c", "a", "r")
    )
    grants_list = fixed_grants()
    quotas = [8 << 20] * 15
    external = 0
    registry = {
        "version": "lg3",
        "study": study,
        "producer": producer,
        "catalogue": catalogue,
        "archive": archive,
        "roles": roles,
        "grants": grants_list,
        "quotas": quotas,
        "external": external,
        "roots": {name: "/tmp/" + name for name in ("intake", "open", "evaluation", "coordinator")},
        "final": ZERO,
    }
    grants = grant_commitment(registry)
    operators = {lane: ident("operator-" + lane) for lane in ("intake", "open", "evaluation")}
    coordinator = ident("coordinator")
    records, local, previous, serial = [], {}, None, 0
    for phase in PHASES:
        group, ready_envelopes = [], []
        lanes = [lane for expected_phase, lane in store_order() if expected_phase == phase]
        for lane in lanes:
            serial += 1
            items = []
            approvals = []
            if phase == 0:
                subject = ident("phase-0-inventory-subject")
                operation = key(
                    "op",
                    [
                        study,
                        producer,
                        catalogue,
                        phase,
                        lane,
                        1,
                        "inventory",
                        subject,
                        "intake",
                        None,
                        100,
                    ],
                )
                approval_body = [
                    study,
                    phase,
                    lane,
                    None,
                    None,
                    operation,
                    "intake",
                    "inventory",
                    ZERO,
                    [],
                    1,
                ]
                approval = _signed(operators[lane], "approval", approval_body)
                approval_id = key("approval", approval)
                items = [["inventory", subject, "intake", None, 100, ZERO, approval_id]]
                approvals = [approval]
            plan = {
                "salts": {
                    name: ident(f"salt-{serial}-{name}")
                    for name in ("input", "envelopes", "projection", "output", "ledger")
                },
                "items": items,
                "root": ZERO,
            }
            operation_ids = [operation] if items else []
            approval_ids = [items[0][6]] if items else []
            input_root = _fold("input", plan["salts"]["input"], operation_ids)
            common = {
                "study": study,
                "producer": producer,
                "catalogue": catalogue,
                "grants": grants,
                "roles": ZERO if phase in (0, 1) else roles,
                "phase": phase,
                "lane": lane,
                "previous": previous,
                "local": local.get(lane),
                "operator": operators[lane],
                "projection": key(
                    "projection",
                    [plan["salts"]["projection"], ZERO if phase in (0, 1) else roles, lane],
                ),
                "input": input_root,
            }
            ready_body = dict(
                common,
                envelopes=_fold("envelopes", plan["salts"]["envelopes"], approval_ids),
            )
            ready = _signed(operators[lane], "ready", ready_body)
            ready_envelopes.append(ready)
            group.append(
                {"phase": phase, "lane": lane, "plan": plan, "approvals": approvals, "ready": ready}
            )
        claim_body = [
            study,
            producer,
            phase,
            previous or ZERO,
            [key("ready", ready) for ready in ready_envelopes],
        ]
        claim = _signed(coordinator, "claim", claim_body)
        sibling_predecessor = None
        completion_ids = []
        for record in group:
            lane = record["lane"]
            ready = record["ready"]
            common = {
                name: ready["body"][name]
                for name in (
                    "study",
                    "producer",
                    "catalogue",
                    "grants",
                    "roles",
                    "phase",
                    "lane",
                    "previous",
                    "local",
                    "operator",
                    "projection",
                    "input",
                )
            }
            permit_body = dict(
                common,
                ready=key("ready", ready),
                position=lanes.index(lane),
                predecessor=sibling_predecessor,
                claim=key("claim", claim),
            )
            permit = _signed(coordinator, "permit", permit_body)
            completion_body = dict(
                common,
                permit=key("permit", permit),
                coverage=common["input"],
                output=key("output", [serial, lane]),
                ledger=key("ledger-pin", [serial, lane]),
                status="complete",
            )
            completion = _signed(operators[lane], "completion", completion_body)
            record.update(claim=claim, permit=permit, completion=completion)
            completion_id = key("completion", completion)
            completion_ids.append(completion_id)
            sibling_predecessor = completion_id
            local[lane] = completion_id
            records.append(record)
        previous = key("join", [study, phase, previous, completion_ids])
    registry["final"] = previous
    return records, registry


def _fixture_auth(actor, domain, message, signature):
    if signature != domain:
        return False
    # Every envelope in this fixture uses a domain-specific marker and the
    # exact canonical signed bytes are independently checked here.
    prefix = encode(["lg3", domain])[:-1] + b","
    return type(message) is bytes and message.startswith(prefix.rstrip())


def _operator_for_lane(lane):
    return ident("operator-" + lane)


def _ledger_binding(phase=0, lane="intake"):
    return {
        "study": ident("ledger-study"),
        "producer": ident("ledger-producer"),
        "catalogue": ident("ledger-catalogue"),
        "grants": ident("ledger-grants"),
        "roles": ident("ledger-roles"),
        "parent": ZERO,
        "phase": str(phase),
        "lane": lane,
        "actor": ident("ledger-operator"),
        "permit": ident("ledger-permit"),
    }


def _ledger_case(tmp_path, payloads=(b"one",), *, lane="intake", phase=0, operations=None):
    from experiments.full_application_rl.v13.local_generation_v3.evidence import Ledger

    tmp_path.mkdir(parents=True, exist_ok=True)
    binding = _ledger_binding(phase, lane)
    quota = 8 << 20
    actor = binding["actor"]
    ready = _signed(
        actor,
        "ready",
        {
            "study": binding["study"],
            "producer": binding["producer"],
            "catalogue": binding["catalogue"],
            "grants": binding["grants"],
            "roles": binding["roles"],
            "phase": phase,
            "lane": lane,
            "previous": None,
            "local": None,
            "operator": actor,
            "projection": ident("projection"),
            "input": ident("input"),
            "envelopes": ident("envelopes"),
        },
    )
    claim = _signed(ident("coordinator"), "claim", {})
    permit = _signed(
        ident("coordinator"),
        "permit",
        {
            **{name: value for name, value in ready["body"].items() if name != "envelopes"},
            "ready": key("ready", ready),
            "position": 0,
            "predecessor": None,
            "claim": key("claim", claim),
        },
    )
    binding["permit"] = key("permit", permit)
    rows = []
    ledger = Ledger.create(tmp_path, binding, quota)
    try:
        for index, payload in enumerate(payloads):
            if operations is None:
                kind = f"kind-{index}"
                subject = ident(f"ledger-subject-{index}")
                role = "intake"
                task = None
            else:
                kind, subject, role, task = operations[index]
            salt = ident(f"ledger-salt-{index}")
            request = {
                "kind": kind,
                "subject": subject,
                "nonce": f"{index + 1:032x}",
                "parents": [],
                "salt": salt,
            }
            output = key("receipt", [subject, salt, hashlib.sha256(payload).hexdigest()])
            ledger.intent(request, max(1, len(payload)))
            ledger.stream([payload])
            ledger.message("observed", index, output)
            ledger.finish(f"sig-{index}".encode("ascii"))
            rows.append(
                [
                    request["kind"],
                    subject,
                    role,
                    task,
                    max(1, len(payload)),
                    ZERO,
                    ident(f"approval-{index}"),
                ]
            )
        root = ledger.seal()
    finally:
        ledger.close()
    plan = {
        "salts": {
            name: ident(f"plan-{name}")
            for name in ("input", "envelopes", "projection", "output", "ledger")
        },
        "items": rows,
        "root": ZERO,
    }
    approvals = []
    for index, item in enumerate(rows, start=1):
        kind, subject, role, task, limit, expected, _ = item
        operation = key(
            "op",
            [
                binding["study"],
                binding["producer"],
                binding["catalogue"],
                phase,
                lane,
                index,
                kind,
                subject,
                role,
                task,
                limit,
            ],
        )
        approval = _signed(
            actor,
            "approval",
            [
                binding["study"],
                phase,
                lane,
                None,
                None,
                operation,
                role,
                kind,
                expected,
                [],
                index,
            ],
        )
        item[6] = key("approval", approval)
        approvals.append(approval)
    record = {
        "phase": phase,
        "lane": lane,
        "plan": plan,
        "approvals": approvals,
        "ready": ready,
        "claim": claim,
        "permit": permit,
        "completion": _signed(actor, "completion", {}),
    }

    def authenticate(signer, domain, message, signature):
        if domain in {"permit", "approval"}:
            return signature == domain
        return (
            signer == actor
            and domain == "lg3"
            and signature.startswith("sig-")
            and message.startswith(b'["lg3","finish",')
        )

    return binding, quota, root, record, authenticate


def _replay_case(tmp_path, case, *, payload_kinds=()):
    binding, quota, root, record, authenticate = case
    return _replay_sealed_ledger(
        tmp_path,
        binding=binding,
        quota=quota,
        root=root,
        store_record=record,
        phase=record["phase"],
        lane=record["lane"],
        previous=None,
        local=None,
        authenticate=authenticate,
        payload_kinds=payload_kinds,
    )


def test_operator_ledger_replay_matches_ordered_plan_and_drains_raw(tmp_path):
    case = _ledger_case(tmp_path, (b"first raw", b"second raw"))
    receipts = _replay_case(tmp_path, case)
    assert [row["kind"] for row in receipts] == ["kind-0", "kind-1"]
    assert [row["status"] for row in receipts] == ["observed", "observed"]


def test_operator_replay_retains_only_selected_canonical_cold_payloads(tmp_path):
    payload = encode({"plan": {"run_id": ident("cold-run")}, "roster": {"grade_keys": []}})
    case = _ledger_case(
        tmp_path,
        (payload,),
        operations=[("grade-plan", ident("cold-run"), "grader", None)],
    )
    rows = _replay_case(tmp_path, case, payload_kinds={"grade-plan"})
    assert rows[0]["payload"] == payload

    rows = _replay_case(tmp_path, case)
    assert "payload" not in rows[0]


def _grade_outcome_case(raw=None, phase="7a"):
    signer = key("signer", "grader")
    planner = key("signer", "planner")
    outcome_signer = key("signer", "outcome")
    run_id = key("run", ["one", phase])
    task_id = key("task", ["one", phase]) if raw is None else raw[0]["task"]
    proposal_id = key("proposal", "one")
    full_key = [
        phase,
        task_id,
        key("view", "v"),
        key("tree", "t"),
        key("source", "s"),
        key("selector", "s"),
        key("env", "e"),
        ["primary", "aggregate_rule", "first"],
    ]
    grade_id = key("grade-key", full_key)
    if raw is not None:
        assert all(row["subject"] == grade_id for row in raw)
    grade_keys = [[grade_id, full_key, [proposal_id]]]
    roster = {
        "grade_keys": grade_keys,
        "proposal_ids": [proposal_id],
        "proposal_root": key("grade-proposals", [proposal_id]),
        "grade_key_root": key("grade-key-roster", grade_keys),
        "physical_receipts": 2,
        "abstentions": [],
    }

    def sign(actor, message):
        return key("test-signature", [actor, message])

    def authenticate(actor, message, signature):
        return signature == sign(actor, message)

    plan = assembly.make_grade_plan(run_id, roster, planner, sign)
    synthetic_raw = raw is None
    raw = [] if synthetic_raw else raw
    receipts = []
    authorized_roles = {signer: "grader", key("signer", "rater1"): "rater1"}
    for ordinal in (1, 2):
        if synthetic_raw:
            source_id = key("receipt", ["raw-grade", ordinal])
            raw.append(
                {
                    "ordinal": ordinal,
                    "phase": phase,
                    "lane": "evaluation",
                    "kind": "grades",
                    "role": "grader",
                    "subject": grade_id,
                    "task": task_id,
                    "receipt": source_id,
                }
            )
        else:
            source_id = raw[ordinal - 1]["receipt"]
        receipt_signer = key("signer", raw[ordinal - 1]["role"])
        receipt = {
            "grade_key": grade_id,
            "receipt_id": key("physical", ["grade", ordinal]),
            "ordinal": ordinal,
            "run_id": run_id,
            "plan_id": plan["plan_id"],
            "signer_id": receipt_signer,
            "source_receipt_id": source_id,
        }
        receipt["signature"] = sign(receipt_signer, key("grade-receipt", receipt))
        receipts.append(receipt)

    resolver = fixed_grade_receipt_resolver(
        plan, roster, raw, authenticate=authenticate, authorized_roles=authorized_roles
    )
    outcome = assembly.seal_grade_outcome(
        plan,
        roster,
        receipts,
        {"decision": "accepted"},
        outcome_signer,
        sign,
        authenticate,
        resolver,
    )
    return {
        "plan": plan,
        "roster": roster,
        "receipts": receipts,
        "outcome": outcome,
        "raw": raw,
        "authenticate": authenticate,
        "signer": signer,
        "authorized_roles": authorized_roles,
        "planner": planner,
        "outcome_signer": outcome_signer,
        "task_id": task_id,
        "grade_id": grade_id,
    }


def _grade_outcome_for_proposals(proposals, phase, first_ordinal=3):
    signer = key("signer", "grader")
    planner = key("signer", "planner")
    outcome_signer = key("signer", "outcome")
    run_id = key("run", ["proposal-backed", phase])
    roster = assembly.grade_key_roster(proposals)

    def sign(actor, message):
        return key("test-signature", [actor, message])

    def authenticate(actor, message, signature):
        return signature == sign(actor, message)

    plan = assembly.make_grade_plan(run_id, roster, planner, sign)
    raw = []
    receipts = []
    for grade_id, full_key, _proposal_ids in roster["grade_keys"]:
        for ordinal in (1, 2):
            source_id = key("receipt", [phase, grade_id, ordinal])
            raw.append(
                {
                    "ordinal": first_ordinal + len(raw),
                    "phase": phase,
                    "lane": "evaluation",
                    "kind": "grades",
                    "role": "grader",
                    "subject": grade_id,
                    "task": full_key[1],
                    "receipt": source_id,
                }
            )
            receipt = {
                "grade_key": grade_id,
                "receipt_id": key("physical", [phase, grade_id, ordinal]),
                "ordinal": ordinal,
                "run_id": run_id,
                "plan_id": plan["plan_id"],
                "signer_id": signer,
                "source_receipt_id": source_id,
            }
            receipt["signature"] = sign(signer, key("grade-receipt", receipt))
            receipts.append(receipt)
    resolver = fixed_grade_receipt_resolver(
        plan, roster, raw, authenticate=authenticate, authorized_roles={signer: "grader"}
    )
    outcome = assembly.seal_grade_outcome(
        plan,
        roster,
        receipts,
        {"decision": "accepted"},
        outcome_signer,
        sign,
        authenticate,
        resolver,
    )
    return {
        "plan": plan,
        "roster": roster,
        "receipts": receipts,
        "outcome": outcome,
        "raw": raw,
        "authenticate": authenticate,
        "signer": signer,
        "planner": planner,
        "outcome_signer": outcome_signer,
    }


def _verify_grade_case(case, raw=None):
    return verify_cold_grade_outcome(
        case["plan"],
        case["roster"],
        case["receipts"],
        case["outcome"],
        case["raw"] if raw is None else raw,
        verify_plan=case["authenticate"],
        verify_outcome=case["authenticate"],
        authenticate=case["authenticate"],
        authorized_roles=case["authorized_roles"],
    )


def test_cold_grade_outcome_resolves_both_receipts_from_exact_raw_operations(tmp_path):
    seed = _grade_outcome_case()
    ledger_case = _ledger_case(
        tmp_path / "grade-ledger",
        (b"grader receipt one", b"grader receipt two"),
        lane="evaluation",
        phase="7a",
        operations=[
            ("grades", seed["grade_id"], "grader", seed["task_id"]),
            ("grades", seed["grade_id"], "rater1", seed["task_id"]),
        ],
    )
    replayed = _replay_case(tmp_path / "grade-ledger", ledger_case)
    case = _grade_outcome_case(replayed)
    assert _verify_grade_case(case)["outcome"] == case["outcome"]["outcome"]

    for field, wrong in (
        ("phase", "7b"),
        ("lane", "open"),
        ("task", key("task", "wrong")),
        ("ordinal", 3),
    ):
        altered = deepcopy(case["raw"])
        altered[0][field] = wrong
        with pytest.raises(Hold, match="operation mismatch"):
            _verify_grade_case(case, altered)

    altered_receipts = deepcopy(case["receipts"])
    altered_receipts[0]["signature"] = key("bad-signature", "receipt")
    with pytest.raises(Hold, match="grade receipt evidence unavailable or invalid"):
        _verify_grade_case({**case, "receipts": altered_receipts})

    altered_receipts = deepcopy(case["receipts"])
    altered_receipts[0]["source_receipt_id"] = key("receipt", "orphan")
    with pytest.raises(Hold, match="grade source receipt missing or ambiguous"):
        _verify_grade_case({**case, "receipts": altered_receipts})

    altered_raw = deepcopy(case["raw"])
    altered_raw[0]["role"] = "rater1"
    with pytest.raises(Hold, match="grade receipt operation mismatch"):
        _verify_grade_case(case, altered_raw)


def test_production_grade_path_replays_before_cold_receipt_resolution(monkeypatch):
    case = _grade_outcome_case()
    registry = {
        "grants": [
            [actor, key("fingerprint", role), "evaluation", role, 4_102_444_800]
            for actor, role in case["authorized_roles"].items()
        ]
    }
    trust = SimpleNamespace(verify=case["authenticate"])
    calls = []
    monkeypatch.setattr(operator, "_production_trust", lambda *_args, **_kwargs: (registry, trust))

    def replay(*args, **kwargs):
        calls.append((args, kwargs))
        return case["raw"]

    monkeypatch.setattr(operator, "replay_production_ledger", replay)
    arguments = (
        case["plan"],
        case["roster"],
        case["receipts"],
        case["outcome"],
        "/cold/ledger",
        {"binding": "fixed"},
        1024,
        "/cold/root",
        {"record": "sealed"},
    )
    keywords = {"previous": None, "local": None, "project_root": "/repo"}
    verified = verify_production_grade_outcome(*arguments, **keywords)
    assert verified["outcome"] == case["outcome"]["outcome"]
    assert calls and calls[0][0][0] == "/cold/ledger"

    altered = deepcopy(case["raw"])
    altered[1]["task"] = key("task", "wrong")
    monkeypatch.setattr(operator, "replay_production_ledger", lambda *_args, **_kwargs: altered)
    with pytest.raises(Hold, match="operation mismatch"):
        verify_production_grade_outcome(*arguments, **keywords)


def test_production_custody_holds_when_frozen_stores_have_no_grade_outcome_packet(
    monkeypatch, tmp_path
):
    roots = {}
    for lane in ("intake", "open", "evaluation", "coordinator"):
        root = tmp_path / lane
        root.mkdir()
        roots[lane] = str(root)
    registry = {"roots": roots, "quotas": [8 << 20] * len(store_order())}
    records = []
    for phase, lane in store_order():
        ready_body = {
            "study": ident("custody-study"),
            "producer": ident("custody-producer"),
            "catalogue": ident("custody-catalogue"),
            "grants": ident("custody-grants"),
            "roles": ident("custody-roles"),
            "previous": None,
            "operator": ident("custody-operator"),
            "local": None,
        }
        records.append(
            {
                "ready": {"body": ready_body},
                "completion": {"body": {"ledger": ident(f"ledger-{phase}-{lane}")}},
                "permit": {"phase": phase, "lane": lane},
            }
        )

    monkeypatch.setattr(operator, "load_production_registry", lambda *_args, **_kwargs: registry)
    monkeypatch.setattr(operator, "read_production_store_chain", lambda *_args, **_kwargs: records)
    monkeypatch.setattr(
        operator, "verify_production_store_chain", lambda *_args, **_kwargs: ident("final-chain")
    )
    replayed_scopes = []
    monkeypatch.setattr(
        operator,
        "replay_production_ledger",
        lambda _directory, binding, *_args, **_kwargs: (
            replayed_scopes.append((binding["phase"], binding["lane"]))
            or [{"receipt": ident("raw-receipt")}]
        ),
    )
    grade_calls = []
    monkeypatch.setattr(
        operator,
        "verify_cold_grade_outcome",
        lambda *_args, **_kwargs: grade_calls.append(True),
    )
    monkeypatch.setattr(
        operator,
        "verify_production_aggregate",
        lambda *_args, **_kwargs: pytest.fail("aggregate must not run without grade custody"),
    )

    with pytest.raises(Hold, match="cold phase input operation missing or duplicated"):
        verify_production_custody(tmp_path)

    assert replayed_scopes[-1] == ("7a", "evaluation")
    assert len(replayed_scopes) == 13
    assert not grade_calls


def test_production_custody_accepts_replayed_grade_and_science_payloads(monkeypatch, tmp_path):
    roots = {}
    for lane in ("intake", "open", "evaluation", "coordinator"):
        root = tmp_path / lane
        root.mkdir()
        roots[lane] = str(root)
    cases = {}
    planner = key("signer", "planner")
    grader = key("signer", "grader")
    outcome_signer = key("signer", "outcome")
    grants = [
        *fixed_grants(),
        [grader, ident("custody-grader-key"), "evaluation", "grader", 4_102_444_800],
        [planner, ident("custody-planner-key"), "evaluation", "rater1", 4_102_444_800],
        [outcome_signer, ident("custody-outcome-key"), "evaluation", "rater2", 4_102_444_800],
    ]
    registry = {"roots": roots, "quotas": [8 << 20] * len(store_order()), "grants": grants}
    records = []
    ledgers = {}
    for phase, lane in store_order():
        ready_body = {
            "study": ident("custody-study"),
            "producer": ident("custody-producer"),
            "catalogue": ident("custody-catalogue"),
            "grants": ident("custody-grants"),
            "roles": ident("custody-roles"),
            "previous": None,
            "operator": ident("custody-operator"),
            "local": None,
        }
        records.append(
            {
                "ready": {"body": ready_body},
                "completion": {"body": {"ledger": ident(f"ledger-{phase}-{lane}")}},
                "permit": {"phase": phase, "lane": lane},
            }
        )
        if phase not in ("7a", "7b") or lane != "evaluation":
            continue
        task_id = key("task", ["custody-proposal-backed", phase])
        rows = [
            {
                "task": task_id,
                "family": "test/family",
                "role": "train",
                "prior": False,
                "disposition": "eligible",
                "ticket": "task ticket",
                "starter": {"pkg.py": "def f(x):\n    return x\n"},
                "repair": {"pkg.py": "def f(x):\n    return x + 1\n"},
            }
        ]
        joined = {
            "mapping": [
                [
                    task_id,
                    ident("projection"),
                    ident("lineage"),
                    ident("component"),
                    [],
                    "train",
                    True,
                ]
            ]
        }
        query = {
            "task_id": task_id,
            "role": "train",
            "family": "test/family",
            "lineage": joined["mapping"][0][2],
            "ticket": "task ticket",
            "starter": rows[0]["starter"],
            "source_id": ident("source"),
            "selector_digest": ident("selector"),
            "environment_digest": ident("environment"),
        }
        views = [ident("view-a"), ident("view-b")]
        proposals = [
            proposal
            for mode in ("primary", "comparison")
            for view in views
            for proposal in assembly.reuse_predictions(phase, mode, view, [query], {task_id: []})[
                "proposals"
            ]
        ]
        phase_input = {
            "phase": phase,
            "rows": rows,
            "joined": joined,
            "selected": None,
            "views": views,
            "proposals": proposals,
        }
        case = _grade_outcome_for_proposals(proposals, phase)
        cases[phase] = case
        ledgers[(phase, lane)] = [
            {
                "ordinal": 1,
                "kind": "reuse-phase-input",
                "subject": key("reuse-phase-input", phase),
                "task": None,
                "receipt": ident(f"input-receipt-{phase}"),
                "payload": encode(phase_input),
            },
            {
                "ordinal": 2,
                "kind": "grade-plan",
                "subject": case["plan"]["run_id"],
                "task": None,
                "receipt": ident(f"plan-receipt-{phase}"),
                "payload": encode({"plan": case["plan"], "roster": case["roster"]}),
            },
            *case["raw"],
            {
                "ordinal": 3 + len(case["raw"]),
                "kind": "grade-outcome",
                "subject": case["plan"]["run_id"],
                "task": None,
                "receipt": ident(f"outcome-receipt-{phase}"),
                "payload": encode({"receipts": case["receipts"], "outcome": case["outcome"]}),
            },
        ]

    def authenticate(actor, message, signature):
        return any(case["authenticate"](actor, message, signature) for case in cases.values())

    monkeypatch.setattr(operator, "load_production_registry", lambda *_args, **_kwargs: registry)
    monkeypatch.setattr(operator, "read_production_store_chain", lambda *_args, **_kwargs: records)
    monkeypatch.setattr(
        operator, "verify_production_store_chain", lambda *_args, **_kwargs: ident("final-chain")
    )
    monkeypatch.setattr(
        operator,
        "_production_trust",
        lambda *_args, **_kwargs: (registry, SimpleNamespace(verify=authenticate)),
    )
    monkeypatch.setattr(
        operator,
        "replay_production_ledger",
        lambda _directory, binding, *_args, **_kwargs: ledgers.get(
            (binding["phase"], binding["lane"]), []
        ),
    )
    aggregate_inputs = []
    monkeypatch.setattr(
        operator,
        "verify_production_aggregate",
        lambda _root, _final, inputs, **_kwargs: (
            aggregate_inputs.extend(inputs) or ident("aggregate")
        ),
    )

    result = verify_production_custody(tmp_path)

    assert result["aggregate"] == ident("aggregate")
    assert [item["phase"] for item in aggregate_inputs] == ["7a", "7b"]
    assert [
        item["grade_outcome"]["outcome"] for item in result["stores"] if "grade_outcome" in item
    ] == [cases["7a"]["outcome"]["outcome"], cases["7b"]["outcome"]["outcome"]]

    phase = "7a"
    ledger = ledgers[(phase, "evaluation")]
    packet = {"plan": cases[phase]["plan"], "roster": deepcopy(cases[phase]["roster"])}
    packet["roster"]["proposal_ids"].pop()
    ledger[1] = {**ledger[1], "payload": encode(packet)}
    with pytest.raises(Hold, match="cold grade roster differs from proposal matrix"):
        verify_production_custody(tmp_path)


def test_phase_eight_aggregate_requires_cold_scientific_inputs_before_trust_load(tmp_path):
    with pytest.raises(Hold, match="phase 8 cold scientific inputs unavailable"):
        verify_production_aggregate(tmp_path, ident("stage-eight"))


def test_operator_ledger_replay_rejects_missing_extra_and_reordered_receipts(tmp_path):
    case = _ledger_case(tmp_path, (b"first", b"second"))
    binding, quota, root, record, authenticate = case
    record["plan"]["items"].pop()
    with pytest.raises(Reject):
        _replay_case(tmp_path, case)

    case = _ledger_case(tmp_path / "reordered", (b"first", b"second"))
    case[3]["plan"]["items"].reverse()
    with pytest.raises(Reject):
        _replay_case(tmp_path / "reordered", case)

    case = _ledger_case(tmp_path / "missing", (b"first",))
    binding, _quota, _root, store, _authenticate = case
    second_subject = ident("missing-second")
    operation = key(
        "op",
        [
            binding["study"],
            binding["producer"],
            binding["catalogue"],
            0,
            "intake",
            2,
            "missing",
            second_subject,
            "intake",
            None,
            1,
        ],
    )
    approval = _signed(
        binding["actor"],
        "approval",
        [binding["study"], 0, "intake", None, None, operation, "intake", "missing", ZERO, [], 2],
    )
    store["plan"]["items"].append(
        ["missing", second_subject, "intake", None, 1, ZERO, key("approval", approval)]
    )
    store["approvals"].append(approval)
    with pytest.raises(Hold):
        _replay_case(tmp_path / "missing", case)


def test_operator_ledger_replay_rejects_wrong_binding_and_altered_raw_bytes(tmp_path):
    case = _ledger_case(tmp_path / "wrong-binding")
    case[0]["parent"] = ident("different-parent")
    with pytest.raises(Hold):
        _replay_case(tmp_path / "wrong-binding", case)

    raw_dir = tmp_path / "altered-raw"
    case = _ledger_case(raw_dir, (b"original",))
    database = raw_dir / "evidence.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("UPDATE chunks SET data=?", (b"tampered",))
    connection.commit()
    tip = connection.execute("SELECT tip FROM events ORDER BY seq DESC LIMIT 1").fetchone()[0]
    connection.close()
    binding, quota, _root, record, authenticate = case
    forged_root = key(
        "ledger",
        [key("binding", [binding, quota]), tip, 1, evidence._file_digest(database)],
    )
    forged_case = (binding, quota, forged_root, record, authenticate)
    with pytest.raises(Hold):
        _replay_case(raw_dir, forged_case)


def test_operator_ledger_replay_rejects_reused_nonce_salt_and_bad_signature(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.evidence import Ledger

    for duplicate_field, second_value in (("nonce", "a" * 32), ("salt", ident("duplicate-salt"))):
        directory = tmp_path / f"duplicate-{duplicate_field}"
        directory.mkdir()
        ledger = Ledger.create(directory, _ledger_binding(), 8 << 20)
        request = {
            "kind": "one",
            "subject": ident(f"duplicate-subject-{duplicate_field}"),
            "nonce": "a" * 32,
            "parents": [],
            "salt": ident("duplicate-salt"),
        }
        ledger.intent(request, 1)
        ledger.stream([b"x"])
        ledger.message("observed", 0, ident("duplicate-output"))
        ledger.finish(b"sig")
        changed = dict(request, kind="two", subject=ident(f"other-{duplicate_field}"))
        if duplicate_field == "nonce":
            changed["salt"] = ident("fresh-salt")
        else:
            changed["nonce"] = "b" * 32
        assert changed[duplicate_field] == second_value
        with pytest.raises(sqlite3.IntegrityError):
            ledger.intent(changed, 1)
        ledger.close()

    case = _ledger_case(tmp_path / "bad-signature")
    binding, quota, root, record, _authenticate = case
    with pytest.raises(Reject):
        _replay_sealed_ledger(
            tmp_path / "bad-signature",
            binding=binding,
            quota=quota,
            root=root,
            store_record=record,
            phase=record["phase"],
            lane=record["lane"],
            previous=None,
            local=None,
            authenticate=lambda _actor, domain, _message, _signature: domain == "permit",
        )


def _authorize_fixture_actor(lane, role, task):
    assert role == "intake" and task is None
    return _operator_for_lane(lane)


def test_complete_serial_chain_replays_all_fifteen_stores():
    chain, registry = _complete_store_chain()
    assert len(chain) == 15
    assert valid_id(
        _verify_store_chain(
            chain,
            registry=registry,
            authenticate=_fixture_auth,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
            authorize_actor=_authorize_fixture_actor,
        )
    )


def test_serial_chain_rejects_swapped_sibling_parent_changed_salt_and_reused_claim():
    chain, registry = _complete_store_chain()
    changed_parent = deepcopy(chain)
    changed_parent[2]["ready"]["body"]["previous"] = ident("swapped-parent")
    with pytest.raises(Reject):
        _verify_store_chain(
            changed_parent,
            registry=registry,
            authenticate=_fixture_auth,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
            authorize_actor=_authorize_fixture_actor,
        )
    changed_salt = deepcopy(chain)
    changed_salt[1]["plan"]["salts"]["input"] = changed_salt[0]["plan"]["salts"]["input"]
    with pytest.raises(Reject):
        _verify_store_chain(
            changed_salt,
            registry=registry,
            authenticate=_fixture_auth,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
            authorize_actor=_authorize_fixture_actor,
        )
    repeated_claim = deepcopy(chain)
    repeated_claim[1]["claim"] = repeated_claim[0]["claim"]
    with pytest.raises(Reject):
        _verify_store_chain(
            repeated_claim,
            registry=registry,
            authenticate=_fixture_auth,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
            authorize_actor=_authorize_fixture_actor,
        )
    omitted = deepcopy(chain)
    omitted[0]["approvals"] = []
    with pytest.raises(Reject):
        _verify_store_chain(
            omitted,
            registry=registry,
            authenticate=_fixture_auth,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
            authorize_actor=_authorize_fixture_actor,
        )
    stale_approval = deepcopy(chain)
    stale_approval[0]["approvals"][0]["body"][7] = "different-operation"
    with pytest.raises(Reject):
        _verify_store_chain(
            stale_approval,
            registry=registry,
            authenticate=_fixture_auth,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
            authorize_actor=_authorize_fixture_actor,
        )


def test_coordinator_claim_is_exclusive_durable_and_parent_bound(tmp_path):
    study, producer, operator, coordinator = (
        ident(value) for value in ("claim-study", "claim-producer", "operator", "coordinator")
    )
    ready = _signed(
        operator,
        "ready",
        {
            "study": study,
            "producer": producer,
            "phase": 0,
            "lane": "intake",
            "previous": None,
            "operator": operator,
        },
    )
    claim = _signed(coordinator, "claim", [study, producer, 0, ZERO, [key("ready", ready)]])
    root = tmp_path / "coordinator"
    root.mkdir(mode=0o700)
    result = _claim_once(
        root,
        study=study,
        producer=producer,
        phase=0,
        previous=None,
        ready_envelopes=[ready],
        claim_envelope=claim,
        coordinator=coordinator,
        authenticate=_fixture_auth,
    )
    slot = root / key("claim-slot", [study, ZERO])
    assert result == key("claim", claim)
    assert (slot / "claim.json").read_bytes() == encode(claim)
    with pytest.raises(Hold):
        _claim_once(
            root,
            study=study,
            producer=producer,
            phase=0,
            previous=None,
            ready_envelopes=[ready],
            claim_envelope=claim,
            coordinator=coordinator,
            authenticate=_fixture_auth,
        )
    wrong_parent = deepcopy(claim)
    wrong_parent["body"][3] = ident("wrong-parent")
    with pytest.raises(Reject):
        _claim_once(
            tmp_path / "unused",
            study=study,
            producer=producer,
            phase=0,
            previous=None,
            ready_envelopes=[ready],
            claim_envelope=wrong_parent,
            coordinator=coordinator,
            authenticate=_fixture_auth,
        )


def test_grants_are_exact_sorted_unique_and_unexpired():
    grants = [[ident("a"), ident("key-a"), "open", "runner", 200]]
    assert validate_grants(grants, now=199) == grants
    for bad, now in [
        ([[ident("a"), ident("key-a"), "open", "runner", 200]], 200),
        (grants + deepcopy(grants), 100),
        ([[ident("a"), ident("key-a"), "open", "runner", True]], 100),
        ([[ident("a"), ident("key-a"), "open", "runner", 200, "extra"]], 100),
    ]:
        with pytest.raises((Reject, Hold)):
            validate_grants(bad, now=now)


def test_grants_reject_actor_key_and_view_role_aliases():
    rows = [
        [ident("a"), ident("key-a"), "open", "runner", 200],
        [ident("b"), ident("key-a"), "evaluation", "runner", 200],
    ]
    with pytest.raises(Reject):
        validate_grants(rows, now=100)
    rows[1][1] = ident("key-b")
    rows[1][2:4] = ["open", "runner"]
    with pytest.raises(Reject):
        validate_grants(rows, now=100)


def test_roots_reject_symlinks_overlaps_and_project_or_system_aliases(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    system = tmp_path / "system"
    system.mkdir()
    roots = {name: str(tmp_path / name) for name in ("intake", "open", "evaluation", "coordinator")}
    validate_roots(roots, project_root=project, system_root=system)
    roots["open"] = str(tmp_path / "intake" / "nested")
    with pytest.raises(Reject):
        validate_roots(roots, project_root=project, system_root=system)
    roots["open"] = str(project / "lane")
    with pytest.raises(Reject):
        validate_roots(roots, project_root=project, system_root=system)
    roots["open"] = str(tmp_path / "alias")
    (tmp_path / "alias").symlink_to(tmp_path / "real")
    with pytest.raises(Reject):
        validate_roots(roots, project_root=project, system_root=system)


def test_registry_chain_checks_pin_and_all_three_domain_signatures(tmp_path):
    manifest = [["a.py", ident("file-a")]]
    body = {
        "version": "lg3",
        "study": ident("study"),
        "producer": key("producer", manifest),
        "catalogue": ident("catalogue"),
        "archive": ident("archive"),
        "roles": ZERO,
        "grants": fixed_grants(),
        "quotas": [8 << 20] * 15,
        "external": 0,
        "roots": {
            name: str(tmp_path / name) for name in ("intake", "open", "evaluation", "coordinator")
        },
        "final": ZERO,
    }
    registrar = ident("registrar")
    initial = {"actor": registrar, "body": body, "signature": "initial"}
    placed_body = [key("initial", initial), ident("placement-join"), ident("roles")]
    placed = {"actor": registrar, "body": placed_body, "signature": "placed"}
    closed_body = [key("placed", placed), ident("final-join")]
    closed = {"actor": registrar, "body": closed_body, "signature": "closed"}
    trusted = {"initial", "placed", "closed"}

    def auth(actor, domain, message, signature):
        return (
            actor == registrar
            and signature == domain
            and message
            == encode(
                [
                    "lg3",
                    domain,
                    (
                        body
                        if domain == "initial"
                        else placed_body
                        if domain == "placed"
                        else closed_body
                    ),
                ]
            )
        )

    result = _verify_registry_chain(
        [initial, placed, closed],
        registrar=registrar,
        authenticate=auth,
        manifest=manifest,
        now=100,
        project_root=tmp_path / "project",
        system_root=tmp_path / "system",
    )
    assert result["roles"] == placed_body[2]
    assert result["final"] == closed_body[1]
    assert result["producer"] == body["producer"]
    assert trusted == {item["signature"] for item in [initial, placed, closed]}

    swapped = [initial, closed, placed]
    with pytest.raises(Reject):
        _verify_registry_chain(
            swapped,
            registrar=registrar,
            authenticate=auth,
            manifest=manifest,
            now=100,
            project_root=tmp_path / "project",
            system_root=tmp_path / "system",
        )


def test_registry_rejects_old_producer_fingerprint_and_expired_grant(tmp_path):
    manifest = [["a.py", ident("file-a")]]
    body = {
        "version": "lg3",
        "study": ident("study"),
        "producer": key("producer", [["a.py", ident("old-file")]]),
        "catalogue": ident("catalogue"),
        "archive": ident("archive"),
        "roles": ZERO,
        "grants": [[ident("actor"), ident("fingerprint"), "open", "runner", 10]],
        "quotas": [8 << 20] * 15,
        "external": 0,
        "roots": {
            name: str(tmp_path / name) for name in ("intake", "open", "evaluation", "coordinator")
        },
        "final": ZERO,
    }
    registrar = ident("registrar")
    chain = [{"actor": registrar, "body": body, "signature": "sig"}]
    with pytest.raises(Reject):
        _verify_registry_chain(
            chain,
            registrar=registrar,
            authenticate=lambda *_: True,
            manifest=manifest,
            now=1,
            project_root=tmp_path / "project",
            system_root=tmp_path / "system",
            require_chain=False,
        )


def test_plan_rejects_changed_salts_and_duplicate_items():
    plan = {
        "salts": {
            name: ident(name) for name in ("input", "envelopes", "projection", "output", "ledger")
        },
        "items": [["run", ident("subject"), "runner", None, 100, ZERO, ident("approval")]],
        "root": ZERO,
    }
    assert validate_plan(plan, phase=0, lane="intake", previous=None, local=None) == plan["items"]
    changed = deepcopy(plan)
    changed["salts"]["output"] = changed["salts"]["input"]
    with pytest.raises(Reject):
        validate_plan(changed, phase=0, lane="intake", previous=None, local=None)
    changed = deepcopy(plan)
    changed["items"].append(deepcopy(changed["items"][0]))
    with pytest.raises(Reject):
        validate_plan(changed, phase=1, lane="intake", previous=None, local=None)


def test_domain_coverage_requires_exact_ordered_subjects_and_proofs():
    required = [
        {
            "kind": "inventory",
            "subject": ident("source"),
            "domain": "inventory-proof",
            "body": [ident("source"), ident("inventory-digest")],
        },
        {
            "kind": "run",
            "subject": ident("source"),
            "domain": "run-proof",
            "body": [ident("source"), ident("run-digest")],
        },
    ]
    actual = [
        {
            "kind": "inventory",
            "subject": ident("source"),
            "proof": _signed(ident("test-authority"), "inventory-proof", required[0]["body"]),
        },
        {
            "kind": "run",
            "subject": ident("source"),
            "proof": _signed(ident("test-authority"), "run-proof", required[1]["body"]),
        },
    ]
    assert _validate_domain_coverage(required, actual, authenticate=_fixture_auth) == actual
    with pytest.raises(Reject):
        _validate_domain_coverage(required, actual[:1], authenticate=_fixture_auth)
    with pytest.raises(Reject):
        _validate_domain_coverage(required, actual[::-1], authenticate=_fixture_auth)
    with pytest.raises(Reject):
        _validate_domain_coverage(
            required, actual + [deepcopy(actual[-1])], authenticate=_fixture_auth
        )
    forged = deepcopy(actual)
    forged[0]["proof"]["body"] = [ident("source"), ident("wrong-digest")]
    with pytest.raises(Reject):
        _validate_domain_coverage(required, forged, authenticate=_fixture_auth)


def test_receipt_reader_holds_missing_raw_and_rejects_duplicate_claims():
    reader = ReceiptReader()
    request = {
        "kind": "native",
        "subject": ident("task"),
        "nonce": "a" * 32,
        "parents": [ident("parent")],
        "salt": ident("salt"),
    }
    with pytest.raises(Hold):
        reader.accept(request, None)
    reader.accept(request, {"wall": 1, "data": {"result": "ok"}})
    with pytest.raises(Reject):
        reader.accept(request, {"wall": 1, "data": {"result": "ok"}})
    swapped = dict(request, parents=[ident("other")])
    with pytest.raises(Reject):
        reader.accept(swapped, {"wall": 1, "data": {"result": "ok"}})


def test_store_chain_rejects_swapped_or_missing_parent_and_repeated_claim():
    records, registry = _complete_store_chain()
    with pytest.raises(Hold):
        _verify_store_chain(
            records[:-1],
            registry=registry,
            authenticate=lambda *_: True,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
        )
    with pytest.raises(Reject):
        _verify_store_chain(
            records[::-1],
            registry=registry,
            authenticate=lambda *_: True,
            operator_for_lane=_operator_for_lane,
            coordinator_actor=ident("coordinator"),
        )


def test_phase_catalogue_is_exactly_frozen():
    assert PHASES == (0, 1, 2, 3, 4, 5, 6, "7a", "7b", 8)


def test_aggregate_verifier_requires_three_ordered_matching_auditors():
    actors = [ident(name) for name in ("evaluation", "auditor1", "auditor2")]
    body = {
        "study": ident("aggregate-study"),
        "producer": ident("aggregate-producer"),
        "stage8": ident("aggregate-stage8"),
        "counts": {"tasks": 150},
        "checks": {"all_pass": False},
        "qualification": "hold",
        "production": False,
    }
    envelopes = [
        {"actor": actor, "body": body, "signature": f"signature-{index}"}
        for index, actor in enumerate(actors)
    ]

    def verify(*_args):
        return True

    result = _verify_aggregate_envelopes(
        envelopes,
        authenticate=verify,
        expected_actors=actors,
        study=body["study"],
        producer=body["producer"],
        stage8=body["stage8"],
    )
    assert valid_id(result)
    with pytest.raises(Reject, match="signer order"):
        _verify_aggregate_envelopes(
            [envelopes[1], envelopes[0], envelopes[2]],
            authenticate=verify,
            expected_actors=actors,
            study=body["study"],
            producer=body["producer"],
            stage8=body["stage8"],
        )
    changed = dict(body, counts={"tasks": 149})
    with pytest.raises(Hold, match="disagree"):
        _verify_aggregate_envelopes(
            [envelopes[0], envelopes[1], {**envelopes[2], "body": changed}],
            authenticate=verify,
            expected_actors=actors,
            study=body["study"],
            producer=body["producer"],
            stage8=body["stage8"],
        )


def test_missing_production_authority_holds_without_fixture_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.operator.AUTHORITY_ROOT",
        tmp_path / "absent-authority",
    )
    with pytest.raises(Hold):
        fixed_authority_root()
    with pytest.raises(Hold):
        claim_once(tmp_path, 0, None, [], {}, now=1)
    with pytest.raises(Hold):
        verify_production_store_chain([], tmp_path, now=1)


def test_production_store_reader_reconstructs_frozen_lane_and_claim_layout(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3.operator import _LANES

    roots = {}
    for name in ("intake", "open", "evaluation", "coordinator"):
        roots[name] = tmp_path / name
        roots[name].mkdir()
    registry = {
        "roots": {name: str(root) for name, root in roots.items()},
        "study": ident("study"),
        "quotas": [8 << 20] * 15,
    }
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.operator.load_production_registry",
        lambda *_args, **_kwargs: registry,
    )
    previous = None
    expected_records = []
    store_index = 0
    for phase in PHASES:
        phase_records = []
        ready_rows = []
        for lane in _LANES[phase]:
            directory = roots[lane] / str(phase) / "store"
            directory.mkdir(parents=True)
            (directory / "evidence.sqlite3").write_bytes(b"fixture")
            row = {
                "phase": phase,
                "lane": lane,
                "plan": {"phase": phase, "lane": lane},
                "approvals": [],
                "ready": {"phase": phase, "lane": lane},
                "permit": {"phase": phase, "lane": lane},
                "completion": {"phase": phase, "lane": lane},
            }
            for name in ("plan", "approvals", "ready", "permit", "completion"):
                (directory / f"{name}.json").write_bytes(encode(row[name]))
            if phase == 8:
                (directory / "aggregate.json").write_bytes(encode([]))
            phase_records.append(row)
            expected_records.append({**row, "claim": {"claim": phase}})
            ready_rows.append(row["ready"])
            store_index += 1
        claim_dir = roots["coordinator"] / key("claim-slot", [registry["study"], previous or ZERO])
        claim_dir.mkdir()
        claim = {"claim": phase}
        (claim_dir / "claim.json").write_bytes(encode(claim))
        expected_records[-len(phase_records) :] = [
            {**row, "claim": claim} for row in expected_records[-len(phase_records) :]
        ]
        completion_ids = [key("completion", row["completion"]) for row in phase_records]
        previous = key("join", [registry["study"], phase, previous, completion_ids])

    assert read_production_store_chain(tmp_path) == expected_records
    (roots["coordinator"] / "stale-claim").mkdir()
    with pytest.raises(Hold, match="coordinator claim directory set mismatch"):
        read_production_store_chain(tmp_path)


def test_production_store_reader_rejects_unregistered_lane_directory(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3.operator import _LANES

    roots = {}
    for name in ("intake", "open", "evaluation", "coordinator"):
        roots[name] = tmp_path / name
        roots[name].mkdir()
    registry = {
        "roots": {name: str(root) for name, root in roots.items()},
        "study": ident("study"),
        "quotas": [8 << 20] * 15,
    }
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.operator.load_production_registry",
        lambda *_args, **_kwargs: registry,
    )
    phase, lane = PHASES[0], _LANES[PHASES[0]][0]
    directory = roots[lane] / str(phase) / "store"
    directory.mkdir(parents=True)
    for name in ("plan", "approvals", "ready", "permit", "completion"):
        (directory / f"{name}.json").write_bytes(encode([]))
    (directory / "evidence.sqlite3").write_bytes(b"fixture")
    (directory / "unexpected").write_bytes(b"x")
    with pytest.raises(Hold, match="lane root directory set mismatch"):
        read_production_store_chain(tmp_path)


def test_registry_volume_measurement_groups_roots_by_actual_device(tmp_path, monkeypatch):
    from types import SimpleNamespace

    roots = {}
    for name in ("intake", "open", "evaluation", "coordinator"):
        path = tmp_path / name
        path.mkdir()
        roots[name] = str(path)
    registry = {
        "version": "lg3",
        "study": ident("study"),
        "producer": ident("producer"),
        "catalogue": ident("catalogue"),
        "archive": ident("archive"),
        "roles": ident("roles"),
        "grants": fixed_grants(),
        "quotas": [8 << 20] * 15,
        "external": 16 << 20,
        "roots": roots,
        "final": ident("final"),
    }
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.operator.shutil.disk_usage",
        lambda _path: SimpleNamespace(free=3 << 30),
    )

    measured = measure_registry_volumes(registry)
    assert len(measured["volume_free_bytes"]) == 1
    assert measured["volume_free_bytes"][0][1] == 3 << 30
    quotas = registry_store_quotas(registry, measured)
    assert len(quotas) == 15
    assert all(row[3] == measured["root_volumes"][row[1]] for row in quotas)


def test_production_capacity_adapter_uses_verified_registry_shares(tmp_path, monkeypatch):
    roots = {name: str(tmp_path / name) for name in ("intake", "open", "evaluation", "coordinator")}
    registry = {"roots": roots, "quotas": [8 << 20] * 15, "external": 16 << 20}
    volumes = {name: ident("volume-" + name) for name in roots}
    measured = {
        "root_volumes": volumes,
        "volume_free_bytes": [[value, 2 << 30] for value in sorted(set(volumes.values()))],
    }
    captured = {}
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.operator.load_production_registry",
        lambda *_args, **_kwargs: registry,
    )
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.operator.measure_registry_volumes",
        lambda value: measured,
    )

    def admit(
        phase_inputs,
        store_quotas,
        free,
        external,
        external_volume,
        *,
        physical_receipt_limit_bytes,
        cold_payload_operation_limits,
    ):
        captured.update(
            store_quotas=store_quotas,
            free=free,
            external=external,
            external_volume=external_volume,
            physical_receipt_limit_bytes=physical_receipt_limit_bytes,
            cold_payload_operation_limits=cold_payload_operation_limits,
        )
        return {"state": "admitted"}

    monkeypatch.setattr(
        "experiments.full_application_rl.v13.local_generation_v3.assembly.admit_reuse_capacity",
        admit,
    )
    receipt_limits = [70 << 10, 70 << 10]
    cold_limits = [[64 << 10, 64 << 10, 64 << 10] for _ in range(2)]
    assert admit_production_reuse_capacity(
        tmp_path,
        [{"fixture": 1}],
        physical_receipt_limit_bytes=receipt_limits,
        cold_payload_operation_limits=cold_limits,
    ) == {"state": "admitted"}
    assert captured["external"] == 16 << 20
    assert captured["external_volume"] == volumes["coordinator"]
    assert len(captured["store_quotas"]) == 15
    assert captured["physical_receipt_limit_bytes"] == receipt_limits
    assert captured["cold_payload_operation_limits"] == cold_limits
