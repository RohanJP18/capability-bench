from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, encode, key
from experiments.full_application_rl.v13.local_generation_v3.assembly import (
    assemble_task_packages,
    classify_complexity,
    expand_task_templates,
    freeze_family_seats,
    make_grade_plan,
    make_policy_budget,
    render_public_task,
    reuse_population,
    reuse_predictions,
    seal_grade_outcome,
    task_diversity_report,
    validate_boundary_pair,
    validate_deadline,
    validate_input_classes,
    validate_public_task_variants,
    verify_grade_outcome,
    verify_policy_budget,
)
from experiments.full_application_rl.v13.local_generation_v3.execution import (
    generate_task_packages,
    verify_task_generation,
)


def _attest(task, tier, limits, criteria, reviewer):
    payload = [task, tier, key("policy-limits", limits), criteria]
    return {
        "reviewer_id": reviewer,
        "payload": payload,
        "signature": key("rater-attestation", [reviewer, payload]),
    }


def test_policy_budget_locks_complexity_and_deadline():
    task = key("task", "a")
    limits = {
        "seconds": 1200,
        "actions": 32,
        "tokens": 8192,
        "context": 16384,
        "per_turn": 2048,
        "command_seconds": 60,
    }
    criteria = key("criteria", "frozen")
    attestations = [
        _attest(task, "advanced", limits, criteria, key("r", "1")),
        _attest(task, "advanced", limits, criteria, key("r", "2")),
    ]

    def checker(reviewer, payload, signature):
        return signature == key("rater-attestation", [reviewer, payload])

    locked = make_policy_budget(task, "advanced", limits, criteria, attestations, checker)
    verify_policy_budget(
        locked,
        lambda reviewer, payload, digest: digest == key("rater-attestation", [reviewer, payload]),
    )
    available = _event("task_available", locked, 1, 10)
    submitted = _event("task_submit", locked, 2, 10 + 1199 * 1_000_000_000)

    def verify_policy(reviewer, payload, signature):
        return signature == key("rater-attestation", [reviewer, payload])

    assert (
        validate_deadline([available, submitted], locked, verify_policy, lambda event: True)
        == "task_submit"
    )
    with pytest.raises(Hold):
        validate_deadline(
            [available, _event("task_submit", locked, 2, 10 + 1200 * 1_000_000_000)],
            locked,
            verify_policy,
            lambda event: True,
        )


def _event(kind, policy, sequence, timestamp):
    return {
        "kind": kind,
        "run_id": key("run", "r"),
        "task_id": policy["task_id"],
        "budget_id": policy["budget_id"],
        "supervisor_id": key("sup", "s"),
        "host_clock_id": key("clock", "c"),
        "clock_sequence": sequence,
        "monotonic_ns": timestamp,
        "signature": b"test-signature",
    }


def test_policy_budget_rejects_duplicate_raters_and_changed_limits():
    task = key("task", "b")
    limits = {
        "seconds": 600,
        "actions": 32,
        "tokens": 8192,
        "context": 16384,
        "per_turn": 2048,
        "command_seconds": 60,
    }
    criteria = key("criteria", "frozen")
    attestation = _attest(task, "core", limits, criteria, key("r", "1"))
    with pytest.raises(Reject):
        make_policy_budget(
            task, "core", limits, criteria, [attestation, attestation], lambda *_: True
        )
    valid = make_policy_budget(
        task,
        "core",
        limits,
        criteria,
        [attestation, _attest(task, "core", limits, criteria, key("r", "2"))],
        lambda *_: True,
    )
    valid["limits"]["seconds"] = 1200
    with pytest.raises((Reject, Hold)):
        verify_policy_budget(valid, lambda reviewer, payload, digest: True)


def test_task_packages_join_only_selected_candidates_and_lock_rater_budget():
    task = key("candidate", "selected")
    family_id = key("family", "one")
    fixture_id = key("fixture", "one")
    field_id = key("field", "kind")
    target_id = key("target", "result")
    predicate = {"op": "eq", "field": field_id, "value": "frozen"}
    input_class_id = key("input-class", [task, predicate, [fixture_id]])
    criterion = {
        "observable_target": target_id,
        "precondition": predicate,
        "expected_postcondition": {"op": "eq", "field": target_id, "value": True},
        "input_class_ids": [input_class_id],
        "fixture_ids": [fixture_id],
    }
    criterion_id = key(
        "acceptance-criterion",
        [
            task,
            target_id,
            criterion["precondition"],
            criterion["expected_postcondition"],
            [input_class_id],
            [fixture_id],
        ],
    )
    change = {
        "criterion_ids": [criterion_id],
        "function_ids": ["pkg.module.apply"],
        "file_paths": ["pkg/module.py"],
        "produces": [],
        "consumes": [],
        "depends_on": [],
    }
    change_id = key(
        "change-node",
        [task, [criterion_id], change["function_ids"], change["file_paths"], [], [], []],
    )
    template_body = [
        family_id,
        "value-validation",
        "Implement the frozen behavior for {{field}}.",
        "pkg",
        {"field": ["kind"]},
    ]
    template = {
        "source_family_id": family_id,
        "template_id": key("task-template", template_body),
        "task_family": template_body[1],
        "prompt_template": template_body[2],
        "workspace": template_body[3],
        "parameter_axes": template_body[4],
    }
    contract = {
        "candidate_id": task,
        "template_id": template["template_id"],
        "task_family": template["task_family"],
        "prompt": template["prompt_template"].replace("{{field}}", "kind"),
        "workspace": template["workspace"],
        "parameters": {"field": "kind"},
    }
    acceptance = {"commands": ["python -m pytest"]}
    contract_digest = key("task-contract", contract)
    acceptance_digest = key("acceptance-checks", acceptance)
    criteria_digest = key(
        "complexity-criteria", [contract_digest, {change_id: change}, acceptance_digest]
    )
    limits = {
        "seconds": 600,
        "actions": 32,
        "tokens": 8192,
        "context": 16384,
        "per_turn": 2048,
        "command_seconds": 60,
    }
    attestations = [
        _attest(task, "core", limits, criteria_digest, key("rater", "one")),
        _attest(task, "core", limits, criteria_digest, key("rater", "two")),
    ]

    def verify(reviewer, payload, signature):
        return signature == key("rater-attestation", [reviewer, payload])

    nomination = {
        family_id: {
            "selected": [
                {
                    "cid": task,
                    "route": ["behavior", key("source", "s"), "B", "", "", None],
                    "starter": {"pkg/module.py": b""},
                    "edits": [],
                }
            ],
            "dropped": [[key("candidate", "rejected"), "cid", task, key("proof", "p")]],
            "excess": [key("candidate", "excess")],
        }
    }
    manifest = {
        "task_contract": contract,
        "fixtures": [
            {
                "fixture_id": fixture_id,
                "values": {field_id: "frozen", target_id: True},
            }
        ],
        "input_classes": [
            {"input_class_id": input_class_id, "predicate": predicate, "fixture_ids": [fixture_id]}
        ],
        "criteria": {criterion_id: criterion},
        "change_map": {change_id: change},
        "invariants": {},
        "transitions": {},
        "transition_traces": {},
        "boundary_pairs": [],
        "acceptance_checks": acceptance,
        "attestations": attestations,
    }

    result = assemble_task_packages(nomination, {task: manifest}, verify)
    assert result["candidate_ids"] == [task]
    assert result["packages"][0]["complexity"]["tier"] == "core"
    assert result["packages"][0]["policy"]["limits"]["seconds"] == 600
    assert result["root"] == key("generated-task-packages", [result["packages"][0]["package_id"]])
    public_task = render_public_task(result["packages"][0])
    assert public_task["prompt"] == contract["prompt"]
    assert public_task["files"] == {"pkg/module.py": b""}
    assert "acceptance_checks" not in public_task
    diversity = task_diversity_report(result["packages"])
    assert diversity["task_count"] == 1
    assert diversity["task_families"] == {"value-validation": 1}
    with pytest.raises(Hold, match="exactly cover"):
        assemble_task_packages(nomination, {}, verify)
    generation = generate_task_packages(
        {
            "enrollment_id": key("enrollment", "e"),
            "catalogue_id": key("catalogue", "c"),
            "families": nomination,
        },
        {task: manifest},
        verify,
        {family_id: [template]},
    )
    assert generation["packages"] == result
    assert type(generation["generation_root"]) is str and len(generation["generation_root"]) == 64
    assert (
        verify_task_generation(
            generation,
            {
                "enrollment_id": key("enrollment", "e"),
                "catalogue_id": key("catalogue", "c"),
                "families": nomination,
            },
            verify,
            {family_id: [template]},
        )
        == generation
    )
    tampered = deepcopy(generation)
    tampered["packages"]["packages"][0]["complexity_evidence"]["fixtures"][0]["values"][
        target_id
    ] = False
    with pytest.raises(Hold, match="does not replay"):
        verify_task_generation(
            tampered,
            {
                "enrollment_id": key("enrollment", "e"),
                "catalogue_id": key("catalogue", "c"),
                "families": nomination,
            },
            verify,
            {family_id: [template]},
        )


def test_parameterized_templates_assign_balanced_reproducible_task_variants():
    family = key("family", "template")
    candidate_ids = [key("candidate", str(index)) for index in range(4)]
    families = {
        family: {
            "selected": [{"cid": value} for value in candidate_ids],
        }
    }
    template_body = [
        family,
        "input-validation",
        "Implement {{operation}} for {{entity}} in the nominated package.",
        "pkg",
        {"entity": ["events", "records"], "operation": ["normalization", "validation"]},
    ]
    template = {
        "source_family_id": family,
        "template_id": key("task-template", template_body),
        "task_family": template_body[1],
        "prompt_template": template_body[2],
        "workspace": template_body[3],
        "parameter_axes": template_body[4],
    }
    expanded = expand_task_templates(families, {family: [template]})
    contracts = expanded["contracts"]
    assert set(contracts) == set(candidate_ids)
    assert len({row["prompt"] for row in contracts.values()}) == 4
    assert len({key("params", row["parameters"]) for row in contracts.values()}) == 4
    assert all(row["template_id"] == template["template_id"] for row in contracts.values())

    reversed_family = {family: {"selected": list(reversed(families[family]["selected"]))}}
    replay = expand_task_templates(reversed_family, {family: [template]})
    assert replay == expanded


def test_template_expansion_holds_instead_of_repeating_when_variant_grid_is_too_small():
    family = key("family", "insufficient-template-grid")
    candidates = [key("candidate", str(index)) for index in range(2)]
    families = {family: {"selected": [{"cid": value} for value in candidates]}}
    body = [family, "single-variant", "Implement {{operation}}.", "pkg", {"operation": ["parse"]}]
    template = {
        "source_family_id": family,
        "template_id": key("task-template", body),
        "task_family": body[1],
        "prompt_template": body[2],
        "workspace": body[3],
        "parameter_axes": body[4],
    }

    with pytest.raises(Hold, match="cannot give every selected task a distinct variant"):
        expand_task_templates(families, {family: [template]})


def test_public_task_variant_roster_rejects_cross_family_prompt_duplicates():
    contracts = [
        {
            "candidate_id": key("candidate", f"variant-{index}"),
            "template_id": key("task-template", f"variant-{index}"),
            "task_family": "input-validation",
            "prompt": "Implement the same frozen behavior.",
            "workspace": "pkg",
            "parameters": {"entity": "records"},
        }
        for index in range(2)
    ]
    with pytest.raises(Hold, match="duplicate public task variants"):
        validate_public_task_variants(contracts)

    contracts[1]["parameters"] = {"entity": "events"}
    assert validate_public_task_variants(contracts) == key(
        "public-task-variant-roster",
        sorted(
            key(
                "public-task-variant",
                [row["task_family"], row["prompt"], row["parameters"]],
            )
            for row in contracts
        ),
    )


def test_reuse_predictions_freeze_rules_transfers_and_distinct_starter_votes():
    query_id = key("task", "query")
    donors = []
    for name, result in (("one", "1"), ("two", "2"), ("two-copy", "2"), ("three", "2")):
        task = key("task", name)
        old = "def calculate(value):\n    return value + 0\n"
        donors.append(
            {
                "task_id": task,
                "role": "train",
                "family": "example/pkg",
                "lineage": key("lineage", name),
                "ticket": f"ticket {name}",
                "starter_id": key("starter", "same" if name in ("two", "two-copy") else name),
                "starter": {"pkg.py": old},
                "edits": [("calculate", "return value + 0", f"return value + {result}")],
            }
        )
    query = {
        "task_id": query_id,
        "role": "train",
        "family": "example/pkg",
        "lineage": key("lineage", "query"),
        "ticket": "ticket query",
        "starter": {"pkg.py": "def calculate(value):\n    return value + 0\n"},
        "source_id": key("source", "query"),
        "selector_digest": key("selector", "query"),
        "environment_digest": key("environment", "query"),
    }
    result = reuse_predictions(
        "7a", "comparison", key("view", "original"), [query], {query_id: donors}
    )
    proposals = result["proposals"]
    assert len(proposals) == 2 * len(donors) + 6 + 2
    assert {row["rule"] for row in proposals if row["proposal_class"] == "aggregate_rule"} == {
        "first",
        "last",
        "longest",
        "shortest",
        "nearest",
        "noop",
    }
    assert len({row["proposal_id"] for row in proposals}) == len(proposals)
    majority = next(row for row in proposals if row["proposal_class"] == "strict_majority")
    assert "value + 2" in majority["tree"]["pkg.py"]
    assert all(row["query_id"] != row["donor_id"] for row in proposals if row["donor_id"])

    ambiguous = dict(
        donors[0],
        task_id=key("task", "ambiguous-donor"),
        starter_id=key("starter", "ambiguous-donor"),
        starter={"pkg.py": old + "    return value + 0\n"},
    )
    unresolved = reuse_predictions(
        "7a", "comparison", key("view", "original"), [query], {query_id: [ambiguous]}
    )
    assert all(
        row["tree"] is None
        for row in unresolved["proposals"]
        if row["proposal_class"] in ("strict_majority", "unique_plurality")
    )


def test_grade_plan_precedes_blind_dispatch_and_outcome_needs_two_fresh_receipts():
    query_id = key("task", "grade-query")
    query = {
        "task_id": query_id,
        "role": "train",
        "family": "example/pkg",
        "lineage": key("lineage", "grade-query"),
        "ticket": "fix it",
        "starter": {"pkg.py": "def f():\n    return 0\n"},
        "source_id": key("source", "q"),
        "selector_digest": key("selector", "q"),
        "environment_digest": key("environment", "q"),
    }
    frozen = reuse_predictions("7a", "primary", key("view", "public"), [query], {query_id: []})
    from experiments.full_application_rl.v13.local_generation_v3.assembly import grade_key_roster

    roster = grade_key_roster(frozen["proposals"])
    assert roster["abstentions"]
    omitted_abstention = {**roster, "abstentions": roster["abstentions"][1:]}
    signer = key("grader", "dispatch")

    def sign(actor, payload):
        return key("test-signature", [actor, payload])

    def verify(actor, payload, signature):
        return signature == sign(actor, payload)

    def verify_receipt(receipt, grade_row, receipt_plan):
        unsigned = {name: value for name, value in receipt.items() if name != "signature"}
        return (
            receipt["grade_key"] == grade_row[0]
            and receipt["run_id"] == receipt_plan["run_id"]
            and receipt["plan_id"] == receipt_plan["plan_id"]
            and receipt["signature"] == sign(receipt["signer_id"], key("grade-receipt", unsigned))
        )

    with pytest.raises(Hold, match="missing grade or explicit abstention"):
        make_grade_plan(key("run", "grade-omitted"), omitted_abstention, signer, sign)
    changed_reason_rows = [list(row) for row in roster["abstentions"]]
    changed_reason_rows[0][-1] = "fabricated_reason"
    with pytest.raises(Reject, match="invalid signed abstention"):
        make_grade_plan(
            key("run", "grade-reason-changed"),
            {**roster, "abstentions": changed_reason_rows},
            signer,
            sign,
        )
    plan = make_grade_plan(key("run", "grade"), roster, signer, sign)
    assert set(plan) == {
        "run_id",
        "grade_keys",
        "proposal_ids",
        "proposal_root",
        "grade_key_root",
        "physical_receipts",
        "abstentions",
        "signer_id",
        "signature",
        "plan_id",
    }
    assert not {"outcome", "pass", "receipt_ids", "disposition"} & set(plan)
    receipts = []
    for grade_id, _full_key, _proposal_ids in roster["grade_keys"]:
        for ordinal in (1, 2):
            unsigned = {
                "grade_key": grade_id,
                "receipt_id": key("receipt", [grade_id, ordinal]),
                "ordinal": ordinal,
                "run_id": plan["run_id"],
                "plan_id": plan["plan_id"],
                "signer_id": signer,
                "source_receipt_id": key("source-grade-receipt", [grade_id, ordinal]),
            }
            receipts.append(
                {
                    **unsigned,
                    "signature": sign(signer, key("grade-receipt", unsigned)),
                }
            )
    with pytest.raises(Hold):
        seal_grade_outcome(
            plan,
            roster,
            receipts[:-1],
            {"status": "complete"},
            signer,
            sign,
            verify,
            verify_receipt,
        )
    substituted = [dict(row) for row in receipts]
    substituted[0]["grade_key"] = key("grade-key", "unplanned")
    with pytest.raises(Hold):
        seal_grade_outcome(
            plan,
            roster,
            substituted,
            {"status": "complete"},
            signer,
            sign,
            verify,
            verify_receipt,
        )
    forged_signature = deepcopy(receipts)
    forged_signature[0]["signature"] = "forged"
    with pytest.raises(Hold, match="evidence unavailable or invalid"):
        seal_grade_outcome(
            plan,
            roster,
            forged_signature,
            {"status": "complete"},
            signer,
            sign,
            verify,
            verify_receipt,
        )
    sealed = seal_grade_outcome(
        plan,
        roster,
        receipts,
        {"status": "complete"},
        signer,
        sign,
        verify,
        verify_receipt,
    )
    assert sealed["plan_id"] == plan["plan_id"]
    assert sealed["receipt_root"] == key("grade-receipts", receipts)
    assert verify_grade_outcome(plan, roster, receipts, sealed, verify, verify, verify_receipt)[
        "outcome"
    ] == {"status": "complete"}
    changed = dict(sealed)
    changed["outcome"] = {"status": "failed"}
    with pytest.raises(Hold):
        verify_grade_outcome(plan, roster, receipts, changed, verify, verify, verify_receipt)


def test_reuse_population_keeps_inherited_denominators_and_mode_specific_donors():
    rows = []
    mapping = []
    for name, role, lineage, component in (
        ("a", "train", "l1", "c1"),
        ("b", "train", "l2", "c2"),
        ("c", "dev", "l1", "c3"),
    ):
        task = key("task", name)
        rows.append(
            {
                "task": task,
                "family": "org/" + name,
                "role": role,
                "prior": False,
                "disposition": "eligible",
                "ticket": "fix " + name,
                "starter": {"m.py": "def f(x):\n    return x + 1\n"},
                "repair": {"m.py": "def f(x):\n    return x + 2\n"},
            }
        )
        mapping.append(
            [
                task,
                key("projection", name),
                key("lineage", lineage),
                key("component", component),
                [],
                role,
                True,
            ]
        )
    result = reuse_population(
        rows,
        {"mapping": mapping},
        "7a",
        [key("view", "incident"), key("view", "full-prompt")],
    )
    assert result["populations"] == {
        "primary": sorted(row["task"] for row in rows),
        "comparison": sorted(row["task"] for row in rows if row["role"] == "train"),
    }
    primary = result["modes"]["primary"]["donors"]
    comparison = result["modes"]["comparison"]["donors"]
    a = key("task", "a")
    assert [donor["task_id"] for donor in primary[a]] == [key("task", "b")]
    assert {donor["task_id"] for donor in comparison[a]} == {key("task", "b")}
    assert all(row["role"] == "train" for donors in primary.values() for row in donors)


def test_reuse_workload_rederives_proposal_and_receipt_counts_before_capacity_admission():
    from experiments.full_application_rl.v13.local_generation_v3.assembly import (
        admit_reuse_capacity,
        reuse_workload,
    )
    from experiments.full_application_rl.v13.local_generation_v3.operator import store_order

    query_id = key("task", "capacity-query")
    query = {
        "task_id": query_id,
        "role": "train",
        "family": "example/pkg",
        "lineage": key("lineage", "capacity-query"),
        "ticket": "capacity task",
        "starter": {"pkg.py": "def calculate(value):\n    return value + 0\n"},
        "source_id": key("source", "capacity-query"),
        "selector_digest": key("selector", "capacity-query"),
        "environment_digest": key("environment", "capacity-query"),
    }
    donors = [
        {
            "task_id": key("task", f"capacity-donor-{index}"),
            "role": "train",
            "family": "example/pkg",
            "lineage": key("lineage", f"capacity-donor-{index}"),
            "ticket": f"capacity donor {index}",
            "starter_id": key("starter", f"capacity-donor-{index}"),
            "starter": query["starter"],
            "edits": [("calculate", "return value + 0", f"return value + {index + 1}")],
        }
        for index in range(2)
    ]

    def build_phase(phase):
        views = [key("view", "first"), key("view", "second")]
        population = {
            "phase": phase,
            "views": views,
            "populations": {"primary": [query_id], "comparison": [query_id]},
            "modes": {
                mode: {"query_ids": [query_id], "donors": {query_id: donors}}
                for mode in ("primary", "comparison")
            },
        }
        proposals = []
        for mode in ("primary", "comparison"):
            for view in views:
                proposals.extend(
                    reuse_predictions(phase, mode, view, [query], {query_id: donors})["proposals"]
                )
        return {"population": population, "proposals": proposals}

    phases = [build_phase("7a"), build_phase("7b")]
    plan = reuse_workload(phases[0]["population"], phases[0]["proposals"])
    assert plan["logical_proposals"] == 48
    assert plan["modes"]["primary"] == {
        "queries": 1,
        "pairs": 2,
        "individual_transfer": 4,
        "self_restoration": 4,
        "aggregate_rule": 12,
        "consensus": 4,
    }
    assert plan["physical_receipts"] == 2 * plan["unique_grade_keys"]
    with pytest.raises(Hold, match="proposal matrix differs"):
        reuse_workload(phases[0]["population"], phases[0]["proposals"][:-1])
    substituted = deepcopy(phases[0]["proposals"])
    pair = next(row for row in substituted if row["proposal_class"] == "individual_transfer")
    pair["donor_id"] = next(
        donor["task_id"] for donor in donors if donor["task_id"] != pair["donor_id"]
    )
    pair["proposal_id"] = key(
        "proposal",
        [
            pair["phase"],
            pair["mode"],
            pair["query_id"],
            pair["proposal_class"],
            pair["donor_id"],
            pair["rule"],
            pair["view"],
            pair["tree_digest"],
            pair["abstention_reason"],
        ],
    )
    with pytest.raises(Hold, match="exact query/donor/view slots"):
        reuse_workload(phases[0]["population"], substituted)
    unauthorized_view = deepcopy(phases[0]["proposals"])
    unauthorized_view[0]["view"] = key("view", "unregistered")
    with pytest.raises(Hold, match="proposal views differ"):
        reuse_workload(phases[0]["population"], unauthorized_view)

    volume_a, volume_b = key("volume", "a"), key("volume", "b")
    stores = [
        [phase, lane, 128 << 20, volume_a if index % 2 == 0 else volume_b]
        for index, (phase, lane) in enumerate(store_order())
    ]
    volume_space = [[volume, 4 << 30] for volume in sorted((volume_a, volume_b))]
    capacity = {
        "physical_receipt_limit_bytes": [1024, 1024],
        "cold_payload_operation_limits": [[1, 1, 1], [1, 1, 1]],
    }
    admitted = admit_reuse_capacity(phases, stores, volume_space, 1 << 20, volume_b, **capacity)
    assert admitted["state"] == "admitted"
    assert admitted["proposal_counts"] == [48, 48]
    altered_capacity = {
        **capacity,
        "cold_payload_operation_limits": [[2, 1, 1], [1, 1, 1]],
    }
    altered = admit_reuse_capacity(
        phases, stores, volume_space, 1 << 20, volume_b, **altered_capacity
    )
    assert altered["admission_root"] != admitted["admission_root"]
    with pytest.raises(Hold, match="per-volume"):
        admit_reuse_capacity(
            phases,
            stores,
            [
                [volume, 2 << 30 if volume == volume_a else 1 << 30]
                for volume in sorted((volume_a, volume_b))
            ],
            1 << 20,
            volume_b,
            **capacity,
        )
    with pytest.raises(Hold, match="per-volume"):
        admit_reuse_capacity(
            phases,
            stores,
            [[volume, 1 << 30] for volume in sorted((volume_a, volume_b))],
            1 << 20,
            volume_b,
            **capacity,
        )


def test_input_classes_are_typed_exact_disjoint_finite_partitions():
    task = key("task", "classes")
    field = key("field", "count")
    fixtures = [
        {"fixture_id": key("fixture", str(value)), "values": {field: value}} for value in (1, 2, 3)
    ]
    classes = []
    for predicate in (
        {"op": "le", "field": field, "value": 2},
        {"op": "eq", "field": field, "value": 3},
    ):
        ids = sorted(
            (
                row["fixture_id"]
                for row in fixtures
                if (
                    row["values"][field] <= 2
                    if predicate["op"] == "le"
                    else row["values"][field] == 3
                )
            ),
            key=encode,
        )
        classes.append(
            {
                "input_class_id": key("input-class", [task, predicate, ids]),
                "predicate": predicate,
                "fixture_ids": ids,
            }
        )
    assert len(validate_input_classes(task, fixtures, classes)) == 2
    bad = [dict(row) for row in classes]
    bad[0] = {**bad[0], "fixture_ids": [fixtures[-1]["fixture_id"]]}
    with pytest.raises(Hold):
        validate_input_classes(task, fixtures, bad)
    boolean_fixture = [{"fixture_id": key("fixture", "bool"), "values": {field: True}}]
    bool_class = {
        "predicate": {"op": "eq", "field": field, "value": 1},
        "fixture_ids": [boolean_fixture[0]["fixture_id"]],
    }
    bool_class["input_class_id"] = key(
        "input-class", [task, bool_class["predicate"], bool_class["fixture_ids"]]
    )
    with pytest.raises(Hold):
        validate_input_classes(task, boolean_fixture, [bool_class])


def test_boundary_pair_must_be_adjacent_and_change_only_the_compared_field():
    field = key("field", "length")
    context = key("field", "kind")
    fixtures = [
        {
            "fixture_id": key("fixture", str(value)),
            "values": {field: value, context: "stable"},
        }
        for value in (1, 2, 3, 4)
    ]
    predicate = {"op": "le", "field": field, "value": 2}
    assert validate_boundary_pair(
        fixtures, predicate, key("fixture", "2"), key("fixture", "3")
    ) == [key("fixture", "2"), key("fixture", "3")]
    with pytest.raises(Hold):
        validate_boundary_pair(fixtures, predicate, key("fixture", "1"), key("fixture", "3"))


def test_confirmed_reuse_veto_keeps_original_seats_and_never_refills():
    seats = [
        {
            "family_id": key("family", str(index)),
            "slot": index,
            "role": "train" if index <= 5 else "dev" if index <= 8 else "sealed",
            "task_id": key("task", str(index)),
        }
        for index in range(1, 11)
    ]
    vetoed = freeze_family_seats(seats, [seats[2]["task_id"]])
    assert vetoed["state"] == "held"
    assert vetoed["refill_count"] == 0
    assert [row["task_id"] for row in vetoed["seats"]] == [row["task_id"] for row in seats]
    assert vetoed["seats"][2]["disposition"] == "quarantined_reuse"


def test_complexity_classifier_counts_observable_targets_not_file_edits():
    task = key("task", "complexity")
    class_field = key("field", "class")
    targets = [key("target", str(index)) for index in range(3)]
    fixtures = []
    for mask in range(8):
        values = {class_field: "all"}
        values.update({target: bool(mask & (1 << index)) for index, target in enumerate(targets)})
        fixtures.append({"fixture_id": key("fixture", str(mask)), "values": values})
    all_fixture_ids = sorted((row["fixture_id"] for row in fixtures), key=encode)
    input_predicate = {"op": "eq", "field": class_field, "value": "all"}
    input_class_id = key("input-class", [task, input_predicate, all_fixture_ids])
    input_classes = [
        {
            "input_class_id": input_class_id,
            "predicate": input_predicate,
            "fixture_ids": all_fixture_ids,
        }
    ]
    criteria, change_map = {}, {}
    for index, target in enumerate(targets):
        precondition = {"op": "eq", "field": class_field, "value": "all"}
        postcondition = {"op": "eq", "field": target, "value": True}
        body = {
            "observable_target": target,
            "precondition": precondition,
            "expected_postcondition": postcondition,
            "input_class_ids": [input_class_id],
            "fixture_ids": all_fixture_ids,
        }
        criterion_id = key(
            "acceptance-criterion",
            [task, target, precondition, postcondition, [input_class_id], all_fixture_ids],
        )
        criteria[criterion_id] = body
        node = {
            "criterion_ids": [criterion_id],
            "function_ids": [f"pkg.module.behavior_{index}"],
            "file_paths": [f"pkg/file_{index % 2}.py"],
            "produces": [],
            "consumes": [],
            "depends_on": [],
        }
        change_id = key(
            "change-node",
            [task, node["criterion_ids"], node["function_ids"], node["file_paths"], [], [], []],
        )
        change_map[change_id] = node
    result = classify_complexity(task, fixtures, input_classes, criteria, change_map)
    assert result["tier"] == "advanced"
    assert result["advanced_rule"] == "b"
    assert result["behavior_count"] == 3

    two_nodes = dict(list(change_map.items())[:2])
    two_criteria = {
        change["criterion_ids"][0]: criteria[change["criterion_ids"][0]]
        for change in two_nodes.values()
    }
    assert (
        classify_complexity(task, fixtures, input_classes, two_criteria, two_nodes)["tier"]
        == "core"
    )
    first_change = next(iter(two_nodes.values()))
    first_criterion_id = first_change["criterion_ids"][0]
    first_criterion = two_criteria[first_criterion_id]
    duplicate_pre = {"op": "ne", "field": class_field, "value": "never"}
    duplicate_body = {**first_criterion, "precondition": duplicate_pre}
    duplicate_criterion_id = key(
        "acceptance-criterion",
        [
            task,
            duplicate_body["observable_target"],
            duplicate_pre,
            duplicate_body["expected_postcondition"],
            duplicate_body["input_class_ids"],
            duplicate_body["fixture_ids"],
        ],
    )
    duplicate_node = {
        "criterion_ids": [duplicate_criterion_id],
        "function_ids": ["pkg.module.renamed"],
        "file_paths": ["pkg/renamed.py"],
        "produces": [],
        "consumes": [],
        "depends_on": [],
    }
    duplicate_node_id = key(
        "change-node",
        [
            task,
            duplicate_node["criterion_ids"],
            duplicate_node["function_ids"],
            duplicate_node["file_paths"],
            [],
            [],
            [],
        ],
    )
    with pytest.raises(Hold):
        classify_complexity(
            task,
            fixtures,
            input_classes,
            {**two_criteria, duplicate_criterion_id: duplicate_body},
            {**two_nodes, duplicate_node_id: duplicate_node},
        )

    dependency = key("output", "producer-state")
    for row in fixtures:
        row["values"][dependency] = True
    producer_pre = {"op": "eq", "field": class_field, "value": "all"}
    producer_post = {"op": "eq", "field": targets[0], "value": True}
    producer_criterion = {
        "observable_target": targets[0],
        "precondition": producer_pre,
        "expected_postcondition": producer_post,
        "input_class_ids": [input_class_id],
        "fixture_ids": all_fixture_ids,
    }
    producer_criterion_id = key(
        "acceptance-criterion",
        [task, targets[0], producer_pre, producer_post, [input_class_id], all_fixture_ids],
    )
    producer_node = {
        "criterion_ids": [producer_criterion_id],
        "function_ids": ["pkg.module.producer"],
        "file_paths": ["pkg/producer.py"],
        "produces": [dependency],
        "consumes": [],
        "depends_on": [],
    }
    producer_id = key(
        "change-node",
        [
            task,
            producer_node["criterion_ids"],
            producer_node["function_ids"],
            producer_node["file_paths"],
            producer_node["produces"],
            [],
            [],
        ],
    )
    consumer_pre = {"op": "eq", "field": dependency, "value": True}
    consumer_post = {"op": "eq", "field": targets[1], "value": True}
    consumer_criterion = {
        "observable_target": targets[1],
        "precondition": consumer_pre,
        "expected_postcondition": consumer_post,
        "input_class_ids": [input_class_id],
        "fixture_ids": all_fixture_ids,
    }
    consumer_criterion_id = key(
        "acceptance-criterion",
        [task, targets[1], consumer_pre, consumer_post, [input_class_id], all_fixture_ids],
    )
    consumer_node = {
        "criterion_ids": [consumer_criterion_id],
        "function_ids": ["pkg.module.consumer"],
        "file_paths": ["pkg/consumer.py"],
        "produces": [],
        "consumes": [dependency],
        "depends_on": [producer_id],
    }
    consumer_id = key(
        "change-node",
        [
            task,
            consumer_node["criterion_ids"],
            consumer_node["function_ids"],
            consumer_node["file_paths"],
            [],
            consumer_node["consumes"],
            consumer_node["depends_on"],
        ],
    )
    dependent = classify_complexity(
        task,
        fixtures,
        input_classes,
        {producer_criterion_id: producer_criterion, consumer_criterion_id: consumer_criterion},
        {producer_id: producer_node, consumer_id: consumer_node},
    )
    assert dependent["tier"] == "advanced"
    assert dependent["advanced_rule"] == "a"


def test_complexity_classifier_rule_d_needs_three_independent_classed_invariants():
    task = key("task", "invariant-tier")
    category = key("field", "category")
    length = key("field", "length")
    letter = key("field", "letter")
    invariant_fields = [key("field", f"invariant-{index}") for index in range(3)]
    main_target = key("target", "main")
    fixtures, classes = [], []
    class_ids = {}
    boundary_fixtures = {}
    for name in ("A", "B", "C"):
        members = []
        cases = (
            [("edge-ok", 2, "c", None), ("edge-fail", 3, "c", None), ("counter", 1, "c", 0)]
            if name == "A"
            else [("edge-ok", 1, "a", None), ("edge-fail", 1, "b", None), ("counter", 1, "c", 1)]
            if name == "B"
            else [("counter", 1, "c", 2), ("pass", 1, "c", None)]
        )
        for label, length_value, letter_value, failing_invariant in cases:
            fixture_id = key("fixture", [name, label])
            values = {
                category: name,
                length: length_value,
                letter: letter_value,
                main_target: True,
            }
            values.update(
                {
                    field: (False if pos == failing_invariant else True)
                    for pos, field in enumerate(invariant_fields)
                }
            )
            fixtures.append({"fixture_id": fixture_id, "values": values})
            members.append(fixture_id)
            boundary_fixtures[(name, label)] = fixture_id
        members.sort(key=encode)
        predicate = {"op": "eq", "field": category, "value": name}
        class_id = key("input-class", [task, predicate, members])
        class_ids[name] = class_id
        classes.append({"input_class_id": class_id, "predicate": predicate, "fixture_ids": members})
    all_ids = sorted((row["fixture_id"] for row in fixtures), key=encode)
    main_pre = {"op": "eq", "field": category, "value": "A"}
    main_post = {"op": "eq", "field": main_target, "value": True}
    main_body = {
        "observable_target": main_target,
        "precondition": main_pre,
        "expected_postcondition": main_post,
        "input_class_ids": sorted(class_ids.values(), key=encode),
        "fixture_ids": all_ids,
    }
    main_id = key(
        "acceptance-criterion",
        [task, main_target, main_pre, main_post, main_body["input_class_ids"], all_ids],
    )
    node = {
        "criterion_ids": [main_id],
        "function_ids": ["pkg.module.main"],
        "file_paths": ["pkg/main.py"],
        "produces": [],
        "consumes": [],
        "depends_on": [],
    }
    node_id = key(
        "change-node",
        [task, node["criterion_ids"], node["function_ids"], node["file_paths"], [], [], []],
    )
    criteria = {main_id: main_body}
    invariants = {}
    for index, name in enumerate(("A", "B", "C")):
        target = key("target", f"invariant-{index}")
        inv_predicate = {"op": "eq", "field": invariant_fields[index], "value": True}
        members = next(
            row["fixture_ids"] for row in classes if row["input_class_id"] == class_ids[name]
        )
        pre = {"op": "eq", "field": category, "value": name}
        criterion = {
            "observable_target": target,
            "precondition": pre,
            "expected_postcondition": inv_predicate,
            "input_class_ids": [class_ids[name]],
            "fixture_ids": members,
        }
        criterion_id = key(
            "acceptance-criterion",
            [task, target, pre, inv_predicate, [class_ids[name]], members],
        )
        criteria[criterion_id] = criterion
        invariants[key("invariant", [task, target, inv_predicate, [class_ids[name]]])] = {
            "observable_target": target,
            "predicate": inv_predicate,
            "input_class_ids": [class_ids[name]],
            "fixture_ids": members,
        }
    pairs = [
        {
            "input_class_id": class_ids["A"],
            "predicate": {"op": "le", "field": length, "value": 2},
            "satisfying_fixture_id": boundary_fixtures[("A", "edge-ok")],
            "failing_fixture_id": boundary_fixtures[("A", "edge-fail")],
        },
        {
            "input_class_id": class_ids["B"],
            "predicate": {"op": "lt", "field": letter, "value": "b"},
            "satisfying_fixture_id": boundary_fixtures[("B", "edge-ok")],
            "failing_fixture_id": boundary_fixtures[("B", "edge-fail")],
        },
    ]
    result = classify_complexity(
        task, fixtures, classes, criteria, {node_id: node}, invariants, boundary_pairs=pairs
    )
    assert result["tier"] == "advanced"
    assert result["advanced_rule"] == "d"
    concentrated = [{**pairs[0]}, {**pairs[1], "input_class_id": class_ids["A"]}]
    with pytest.raises(Hold, match="outside mapped class"):
        classify_complexity(
            task,
            fixtures,
            classes,
            criteria,
            {node_id: node},
            invariants,
            boundary_pairs=concentrated,
        )


def test_complexity_classifier_rule_c_requires_connected_transitions_and_invariants():
    task = key("task", "transition-tier")
    class_field = key("field", "class")
    main_target = key("target", "main")
    invariant_targets = [key("target", f"inv-{index}") for index in range(2)]
    invariant_fields = [key("field", f"inv-{index}") for index in range(2)]
    triggers = [key("field", f"trigger-{index}") for index in range(3)]
    effects = [key("target", f"effect-{index}") for index in range(3)]
    fixtures = []
    for failed in (0, 1):
        values = {class_field: "all", main_target: True}
        values.update({field: pos != failed for pos, field in enumerate(invariant_fields)})
        values.update({field: True for field in triggers + effects})
        fixtures.append({"fixture_id": key("fixture", failed), "values": values})
    fixture_ids = sorted((row["fixture_id"] for row in fixtures), key=encode)
    class_predicate = {"op": "eq", "field": class_field, "value": "all"}
    class_id = key("input-class", [task, class_predicate, fixture_ids])
    classes = [
        {"input_class_id": class_id, "predicate": class_predicate, "fixture_ids": fixture_ids}
    ]
    criteria = {}
    main_post = {"op": "eq", "field": main_target, "value": True}
    main_pre = class_predicate
    main_id = key(
        "acceptance-criterion", [task, main_target, main_pre, main_post, [class_id], fixture_ids]
    )
    criteria[main_id] = {
        "observable_target": main_target,
        "precondition": main_pre,
        "expected_postcondition": main_post,
        "input_class_ids": [class_id],
        "fixture_ids": fixture_ids,
    }
    node = {
        "criterion_ids": [main_id],
        "function_ids": ["pkg.module.main"],
        "file_paths": ["pkg/main.py"],
        "produces": [],
        "consumes": [],
        "depends_on": [],
    }
    node_id = key(
        "change-node",
        [task, node["criterion_ids"], node["function_ids"], node["file_paths"], [], [], []],
    )
    invariants = {}
    for index, target in enumerate(invariant_targets):
        predicate = {"op": "eq", "field": invariant_fields[index], "value": True}
        precondition = class_predicate
        criterion_id = key(
            "acceptance-criterion", [task, target, precondition, predicate, [class_id], fixture_ids]
        )
        criteria[criterion_id] = {
            "observable_target": target,
            "precondition": precondition,
            "expected_postcondition": predicate,
            "input_class_ids": [class_id],
            "fixture_ids": fixture_ids,
        }
        invariants[key("invariant", [task, target, predicate, [class_id]])] = {
            "observable_target": target,
            "predicate": predicate,
            "input_class_ids": [class_id],
            "fixture_ids": fixture_ids,
        }
    transitions = {}
    for index in range(3):
        precondition = {"op": "eq", "field": triggers[index], "value": True}
        effect = {"op": "eq", "field": effects[index], "value": True}
        criterion_id = key(
            "acceptance-criterion",
            [task, effects[index], precondition, effect, [class_id], fixture_ids],
        )
        criteria[criterion_id] = {
            "observable_target": effects[index],
            "precondition": precondition,
            "expected_postcondition": effect,
            "input_class_ids": [class_id],
            "fixture_ids": fixture_ids,
        }
        transition = {
            "from_state": key("state", index),
            "to_state": key("state", index + 1),
            "trigger": triggers[index],
            "precondition": precondition,
            "observable_effect": effects[index],
        }
        transitions[
            key(
                "state-transition",
                [
                    task,
                    transition["from_state"],
                    transition["to_state"],
                    transition["trigger"],
                    precondition,
                    effects[index],
                ],
            )
        ] = transition
    trace_rows = []
    for index in range(4):
        values = (
            dict(fixtures[0]["values"])
            if index == 0
            else {field: True for field in triggers + effects}
        )
        trace_rows.append({"state_id": key("state", index), "values": values})
    trace = {"fixture_id": fixture_ids[0], "state_rows": trace_rows}
    trace_id = key("transition-trace", [task, trace["fixture_id"], trace_rows])
    result = classify_complexity(
        task,
        fixtures,
        classes,
        criteria,
        {node_id: node},
        invariants,
        transitions,
        {trace_id: trace},
    )
    assert result["tier"] == "advanced"
    assert result["advanced_rule"] == "c"
    false_fixture_trace = deepcopy(trace)
    false_fixture_trace["state_rows"][0]["values"][class_field] = "other"
    false_fixture_id = key(
        "transition-trace",
        [task, false_fixture_trace["fixture_id"], false_fixture_trace["state_rows"]],
    )
    with pytest.raises(Hold, match="does not start at its frozen fixture"):
        classify_complexity(
            task,
            fixtures,
            classes,
            criteria,
            {node_id: node},
            invariants,
            transitions,
            {false_fixture_id: false_fixture_trace},
        )
    without_trace = classify_complexity(
        task, fixtures, classes, criteria, {node_id: node}, invariants, transitions
    )
    assert without_trace["advanced_rule"] != "c"
    middle_id, middle = list(transitions.items())[1]
    disconnected = {**middle, "from_state": key("state", "disconnected")}
    disconnected_transitions = dict(transitions)
    del disconnected_transitions[middle_id]
    disconnected_transitions[
        key(
            "state-transition",
            [
                task,
                disconnected["from_state"],
                disconnected["to_state"],
                disconnected["trigger"],
                disconnected["precondition"],
                disconnected["observable_effect"],
            ],
        )
    ] = disconnected
    with pytest.raises(Hold, match="transition graph"):
        classify_complexity(
            task,
            fixtures,
            classes,
            criteria,
            {node_id: node},
            invariants,
            disconnected_transitions,
            {trace_id: trace},
        )


def test_external_review_gate_requires_fresh_matching_independent_perfect_votes():
    from experiments.full_application_rl.v13.local_generation_v3.assembly import review_state

    packet = key("packet", "implementation")
    rubric = key("rubric", "lg3")
    authors = [key("actor", "author")]
    operators = [key("actor", "operator")]
    prior = [key("actor", "prior-reviewer")]
    row_names = {
        "source",
        "execution",
        "generation",
        "semantics",
        "oracle",
        "verification",
        "diversity",
        "shortcuts",
        "scaling",
        "integration",
    }

    def attestation(name, **changes):
        record = {
            "reviewer_id": key("actor", name),
            "review_role": "implementation",
            "blind": True,
            "independent": True,
            "packet_digest": packet,
            "rubric_digest": rubric,
            "row_scores": dict.fromkeys(row_names, 10),
            "findings": [],
            "signature": "external-test-signature",
        }
        record.update(changes)
        return record

    def verify(_reviewer, _payload, signature):
        return signature == "external-test-signature"

    result = review_state(
        packet,
        rubric,
        [attestation("one"), attestation("two")],
        verify,
        authors=authors,
        operators=operators,
        prior=prior,
    )
    assert result["state"] == "review_pending"
    assert result["publication"] == "BLOCKED"

    with pytest.raises(Hold, match="reviewer is not independent"):
        review_state(
            packet,
            rubric,
            [attestation("one"), attestation("two"), attestation("author", reviewer_id=authors[0])],
            verify,
            authors=authors,
            operators=operators,
            prior=prior,
        )

    with pytest.raises(Hold, match="review packet changed"):
        review_state(
            packet,
            rubric,
            [attestation("one", packet_digest=key("packet", "stale"))],
            verify,
            authors=authors,
            operators=operators,
            prior=prior,
        )

    with pytest.raises(Hold, match="implementation review did not pass"):
        poor_scores = dict.fromkeys(row_names, 10)
        poor_scores["execution"] = 9
        review_state(
            packet,
            rubric,
            [attestation("one", row_scores=poor_scores)],
            verify,
            authors=authors,
            operators=operators,
            prior=prior,
        )

    with pytest.raises(Hold, match="unresolved implementation finding"):
        review_state(
            packet,
            rubric,
            [
                attestation(
                    "one", findings=[{"finding_id": key("finding", "open"), "resolved": False}]
                )
            ],
            verify,
            authors=authors,
            operators=operators,
            prior=prior,
        )
