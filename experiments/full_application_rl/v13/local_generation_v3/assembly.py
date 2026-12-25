"""Small fail-closed primitives for the V13 policy-time lock (R22)."""

import json
import re
from copy import deepcopy
from itertools import combinations, product

from . import encode, key, need, require, valid_id

_LIMIT_FIELDS = {"actions", "tokens", "seconds", "context", "per_turn", "command_seconds"}
_EVENT_FIELDS = {
    "kind",
    "run_id",
    "task_id",
    "budget_id",
    "supervisor_id",
    "host_clock_id",
    "clock_sequence",
    "monotonic_ns",
    "signature",
}
_REVIEW_ROWS = {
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


def _expected_limits(tier):
    require(tier in ("core", "advanced"), "invalid complexity tier")
    return {
        "actions": 32,
        "tokens": 8192,
        "seconds": 600 if tier == "core" else 1200,
        "context": 16384,
        "per_turn": 2048,
        "command_seconds": 60,
    }


def _attestation_parts(attestation):
    require(
        type(attestation) is dict and set(attestation) == {"reviewer_id", "payload", "signature"},
        "invalid complexity attestation",
    )
    require(valid_id(attestation["reviewer_id"]), "invalid rater ID")
    require(
        type(attestation["payload"]) is list and len(attestation["payload"]) == 4,
        "invalid rater payload",
    )
    require(
        type(attestation["signature"]) is str and 0 < len(attestation["signature"]) <= 65536,
        "missing rater signature",
    )


def make_policy_budget(task_id, tier, limits, criteria_digest, attestations, verify):
    """Validate two external signatures and freeze their full signed records.

    ``verify`` is an injected trust-root verifier. Production callers must use
    the fixed offline authority; tests may inject controlled signatures.
    """
    require(valid_id(task_id) and valid_id(criteria_digest), "invalid policy identity")
    expected = _expected_limits(tier)
    require(type(limits) is dict and set(limits) == _LIMIT_FIELDS, "invalid V13 limits")
    require(limits == expected, "limits do not match the tier policy")
    require(type(attestations) is list and len(attestations) == 2, "two raters required")
    limit_digest = key("policy-limits", limits)
    payload = [task_id, tier, limit_digest, criteria_digest]
    ordered = sorted(
        (deepcopy(item) for item in attestations), key=lambda item: item["reviewer_id"]
    )
    reviewers = []
    for item in ordered:
        _attestation_parts(item)
        require(item["payload"] == payload, "rater attested to different task criteria")
        need(verify(item["reviewer_id"], payload, item["signature"]), "rater signature unavailable")
        reviewers.append(item["reviewer_id"])
    require(len(set(reviewers)) == 2, "raters must be distinct")
    digests = [key("full-attestation", item) for item in ordered]
    budget_id = key("policy-budget", [task_id, tier, limits, criteria_digest, digests])
    return {
        "task_id": task_id,
        "tier": tier,
        "limits": deepcopy(limits),
        "criteria_digest": criteria_digest,
        "attestations": ordered,
        "budget_id": budget_id,
    }


def verify_policy_budget(policy, verify):
    require(
        type(policy) is dict
        and set(policy)
        == {"task_id", "tier", "limits", "criteria_digest", "attestations", "budget_id"},
        "invalid policy budget",
    )
    expected = make_policy_budget(
        policy["task_id"],
        policy["tier"],
        policy["limits"],
        policy["criteria_digest"],
        policy["attestations"],
        verify,
    )
    need(expected == policy, "policy budget commitment mismatch")
    return expected


def assemble_task_packages(families, manifests, verify_rater):
    """Bind selected V13 nominations to frozen, complexity-budgeted tasks.

    ``manifests`` is an exact candidate-ID keyed roster. A rejected, dropped,
    or excess nomination cannot be promoted by this adapter, and every
    selected candidate must have exactly one complete task contract.
    """
    require(type(families) is dict and families, "empty nomination families")
    require(type(manifests) is dict, "invalid task manifest roster")
    selected = []
    for family_id, family in families.items():
        require(valid_id(family_id), "invalid nomination family ID")
        require(
            type(family) is dict and type(family.get("selected")) is list,
            "invalid family nominations",
        )
        for candidate in family["selected"]:
            require(
                type(candidate) is dict and valid_id(candidate.get("cid")),
                "invalid selected candidate",
            )
            selected.append((family_id, candidate))
    candidate_ids = [candidate["cid"] for _, candidate in selected]
    need(len(candidate_ids) == len(set(candidate_ids)), "candidate selected more than once")
    need(
        set(manifests) == set(candidate_ids),
        "task manifests do not exactly cover selected candidates",
    )

    output = []
    for family_id, candidate in selected:
        task_id = candidate["cid"]
        manifest = manifests[task_id]
        fields = {
            "task_contract",
            "fixtures",
            "input_classes",
            "criteria",
            "change_map",
            "invariants",
            "transitions",
            "transition_traces",
            "boundary_pairs",
            "acceptance_checks",
            "attestations",
        }
        require(type(manifest) is dict and set(manifest) == fields, "invalid task manifest")
        require(type(manifest["task_contract"]) is dict, "invalid frozen task contract")
        validate_task_contract(manifest["task_contract"])
        need(
            manifest["task_contract"].get("candidate_id") == task_id,
            "task contract does not bind its nominated candidate",
        )
        contract_digest = key("task-contract", manifest["task_contract"])
        acceptance_digest = key("acceptance-checks", manifest["acceptance_checks"])
        complexity = classify_complexity(
            task_id,
            manifest["fixtures"],
            manifest["input_classes"],
            manifest["criteria"],
            manifest["change_map"],
            manifest["invariants"],
            manifest["transitions"],
            manifest["transition_traces"],
            manifest["boundary_pairs"],
        )
        criteria_digest = key(
            "complexity-criteria",
            [contract_digest, manifest["change_map"], acceptance_digest],
        )
        limits = _expected_limits(complexity["tier"])
        policy = make_policy_budget(
            task_id,
            complexity["tier"],
            limits,
            criteria_digest,
            manifest["attestations"],
            verify_rater,
        )
        body = {
            "candidate_id": task_id,
            "family_id": family_id,
            "nomination": deepcopy(candidate),
            "task_contract": deepcopy(manifest["task_contract"]),
            "complexity_evidence": {
                name: deepcopy(manifest[name])
                for name in (
                    "fixtures",
                    "input_classes",
                    "criteria",
                    "change_map",
                    "invariants",
                    "transitions",
                    "transition_traces",
                    "boundary_pairs",
                )
            },
            "acceptance_checks": deepcopy(manifest["acceptance_checks"]),
            "complexity": complexity,
            "policy": policy,
        }
        output.append(
            body | {"package_id": key("generated-task-package", _task_package_commitment(body))}
        )
    output.sort(key=lambda row: row["candidate_id"])
    return {
        "packages": output,
        "candidate_ids": [row["candidate_id"] for row in output],
        "root": key("generated-task-packages", [row["package_id"] for row in output]),
    }


def _task_package_commitment(body):
    """Commit arbitrary source bytes by digest while retaining exact package bytes."""
    nomination = deepcopy(body["nomination"])
    starter = nomination.pop("starter", None)
    require(type(starter) is dict, "invalid task starter")
    starter_root = key(
        "task-starter-files",
        [[path, raw.hex()] for path, raw in sorted(starter.items())],
    )
    return {**body, "nomination": nomination, "starter_root": starter_root}


def validate_task_contract(contract):
    """Validate the public, candidate-bound task message and template identity."""
    fields = {
        "candidate_id",
        "template_id",
        "task_family",
        "prompt",
        "workspace",
        "parameters",
    }
    require(type(contract) is dict and set(contract) == fields, "invalid public task contract")
    require(
        valid_id(contract["candidate_id"]) and valid_id(contract["template_id"]),
        "invalid task identity",
    )
    require(
        type(contract["task_family"]) is str
        and re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", contract["task_family"]),
        "invalid task family",
    )
    require(
        type(contract["prompt"]) is str
        and bool(contract["prompt"].strip())
        and len(contract["prompt"].encode("utf-8")) <= 65536,
        "invalid task prompt",
    )
    workspace = contract["workspace"]
    require(
        type(workspace) is str
        and bool(workspace)
        and not workspace.startswith("/")
        and "\\" not in workspace
        and all(part not in ("", ".", "..") for part in workspace.split("/")),
        "invalid task workspace",
    )
    require(type(contract["parameters"]) is dict, "invalid task parameters")
    encode(contract["parameters"])
    return contract


def expand_task_templates(families, templates_by_family):
    """Assign deterministic finite template/parameter instances to candidates.

    Template axes are explicitly enumerated. Candidate IDs are sorted before
    round-robin assignment, so registration order and model outcomes cannot
    steer which prompt variants are generated.
    """
    require(type(families) is dict and type(templates_by_family) is dict, "invalid template inputs")
    need(set(templates_by_family) == set(families), "template families do not match nominations")
    contracts = {}
    assignment = {}
    for family_id, family in sorted(families.items()):
        require(valid_id(family_id), "invalid source family ID")
        require(
            type(family) is dict and type(family.get("selected")) is list,
            "invalid nominated family",
        )
        template_rows = templates_by_family[family_id]
        require(
            type(template_rows) is list and 0 < len(template_rows) <= 10,
            "family needs one to ten task templates",
        )
        validated = []
        for template in template_rows:
            fields = {
                "source_family_id",
                "template_id",
                "task_family",
                "prompt_template",
                "workspace",
                "parameter_axes",
            }
            require(type(template) is dict and set(template) == fields, "invalid task template")
            need(
                template["source_family_id"] == family_id,
                "template belongs to another source family",
            )
            axes = template["parameter_axes"]
            require(type(axes) is dict and axes, "template has no parameter axes")
            require(
                all(
                    type(name) is str
                    and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name)
                    and type(values) is list
                    and values
                    and all(type(value) is str and value for value in values)
                    and values == sorted(set(values))
                    for name, values in axes.items()
                ),
                "invalid task parameter axis",
            )
            require(
                type(template["prompt_template"]) is str
                and bool(template["prompt_template"].strip()),
                "invalid task prompt template",
            )
            placeholders = set(
                re.findall(r"\{\{([a-z][a-z0-9_]*)\}\}", template["prompt_template"])
            )
            placeholder_matches = re.findall(
                r"\{\{([a-z][a-z0-9_]*)\}\}", template["prompt_template"]
            )
            require(
                template["prompt_template"].count("{{") == len(placeholder_matches)
                and template["prompt_template"].count("}}") == len(placeholder_matches),
                "malformed task template placeholder",
            )
            need(placeholders == set(axes), "template placeholders differ from parameter axes")
            core = [
                family_id,
                template["task_family"],
                template["prompt_template"],
                template["workspace"],
                axes,
            ]
            need(template["template_id"] == key("task-template", core), "task template ID mismatch")
            validate_task_contract(
                {
                    "candidate_id": key("template-candidate", template["template_id"]),
                    "template_id": template["template_id"],
                    "task_family": template["task_family"],
                    "prompt": "Template validation: " + template["prompt_template"],
                    "workspace": template["workspace"],
                    "parameters": {name: values[0] for name, values in axes.items()},
                }
            )
            validated.append(template)
        need(
            len({template["template_id"] for template in validated}) == len(validated),
            "duplicate family template ID",
        )

        candidate_ids = [row["cid"] for row in family["selected"]]
        require(
            all(valid_id(candidate_id) for candidate_id in candidate_ids),
            "invalid template candidate",
        )
        need(len(candidate_ids) <= 100, "family task count exceeds inherited top-100 limit")
        need(len(candidate_ids) == len(set(candidate_ids)), "duplicate template candidate")
        instances_by_template = []
        instance_bytes = 0
        for template in sorted(validated, key=lambda row: row["template_id"]):
            names = sorted(template["parameter_axes"])
            axes = [template["parameter_axes"][name] for name in names]
            combinations_count = 1
            for values in axes:
                combinations_count *= len(values)
                need(
                    combinations_count <= 100_000,
                    "task template expansion exceeds 100,000 instances",
                )
            if not candidate_ids:
                continue
            instances = []
            for values in product(*axes):
                parameters = dict(zip(names, values, strict=True))
                prompt = template["prompt_template"]
                for name, value in parameters.items():
                    prompt = prompt.replace("{{" + name + "}}", value)
                instance = {
                    "template_id": template["template_id"],
                    "task_family": template["task_family"],
                    "workspace": template["workspace"],
                    "prompt": prompt,
                    "parameters": parameters,
                }
                contract = {"candidate_id": candidate_ids[0], **instance}
                validate_task_contract(contract)
                instance_bytes += len(prompt.encode("utf-8"))
                need(instance_bytes <= 64 << 20, "family template prompt bytes exceed 64 MiB")
                instances.append(instance)
                if len(instances) >= len(candidate_ids):
                    break
            instances_by_template.append((template["template_id"], instances))
        family_assignments = []
        for index, candidate_id in enumerate(sorted(candidate_ids)):
            template_index = index % len(instances_by_template)
            _template_id, instances = instances_by_template[template_index]
            parameter_index = (index // len(instances_by_template)) % len(instances)
            instance = instances[parameter_index]
            contracts[candidate_id] = {"candidate_id": candidate_id, **deepcopy(instance)}
            assignment_id = key("task-template-instance", [family_id, instance])
            assignment[candidate_id] = assignment_id
            family_assignments.append(assignment_id)
        need(
            len(family_assignments) == len(set(family_assignments)),
            "finite template registry cannot give every selected task a distinct variant",
        )

    require(len(contracts) == len(assignment), "candidate assigned by multiple source families")

    return {
        "contracts": contracts,
        "assignment": assignment,
        "root": key(
            "task-template-assignment",
            [[candidate_id, assignment[candidate_id]] for candidate_id in sorted(assignment)],
        ),
    }


def render_public_task(package):
    """Project one verified package into exactly what a coding agent receives.

    Private classifier evidence and acceptance checks are intentionally absent.
    File bytes come from the frozen nominated starter.
    """
    fields = {
        "candidate_id",
        "family_id",
        "nomination",
        "task_contract",
        "complexity_evidence",
        "acceptance_checks",
        "complexity",
        "policy",
        "package_id",
    }
    require(type(package) is dict and set(package) == fields, "invalid generated task package")
    body = {name: value for name, value in package.items() if name != "package_id"}
    need(
        key("generated-task-package", _task_package_commitment(body)) == package["package_id"],
        "task package changed",
    )
    contract = validate_task_contract(package["task_contract"])
    need(contract["candidate_id"] == package["candidate_id"], "task contract candidate mismatch")
    nomination = package["nomination"]
    require(
        type(nomination) is dict and type(nomination.get("starter")) is dict, "invalid task starter"
    )
    files = nomination["starter"]
    require(
        all(
            type(path) is str
            and not path.startswith("/")
            and "\\" not in path
            and all(part not in ("", ".", "..") for part in path.split("/"))
            and type(raw) is bytes
            for path, raw in files.items()
        ),
        "invalid starter file map",
    )
    need(bool(files), "task starter is empty")
    return {
        "task_id": package["candidate_id"],
        "source_family_id": package["family_id"],
        "task_family": contract["task_family"],
        "template_id": contract["template_id"],
        "parameters": deepcopy(contract["parameters"]),
        "prompt": contract["prompt"],
        "workspace": contract["workspace"],
        "files": deepcopy(files),
        "tier": package["complexity"]["tier"],
        "budget_id": package["policy"]["budget_id"],
        "limits": deepcopy(package["policy"]["limits"]),
    }


def task_diversity_report(packages):
    """Measure source, template, route, parameter, starter and tier coverage."""
    require(type(packages) is list, "invalid package list")
    rows = []
    for package in packages:
        public = render_public_task(package)
        route = package["nomination"].get("route")
        require(type(route) is list and len(route) == 6, "invalid candidate route")
        rows.append(
            {
                "candidate_id": public["task_id"],
                "source_family_id": public["source_family_id"],
                "task_family": public["task_family"],
                "template_id": public["template_id"],
                "route_kind": route[2],
                "tier": public["tier"],
                "parameter_id": key(
                    "task-parameters", [public["template_id"], public["parameters"]]
                ),
                "starter_id": key(
                    "public-task-starter",
                    [[path, raw.hex()] for path, raw in sorted(public["files"].items())],
                ),
                "edit_id": key("public-task-edits", package["nomination"].get("edits")),
            }
        )

    def counts(field):
        totals = {}
        for row in rows:
            value = row[field]
            totals[value] = totals.get(value, 0) + 1
        return dict(sorted(totals.items()))

    report = {
        "task_count": len(rows),
        "source_families": counts("source_family_id"),
        "task_families": counts("task_family"),
        "templates": counts("template_id"),
        "route_kinds": counts("route_kind"),
        "tiers": counts("tier"),
        "parameter_instances": len({row["parameter_id"] for row in rows}),
        "starter_trees": len({row["starter_id"] for row in rows}),
        "edit_sets": len({row["edit_id"] for row in rows}),
        "task_ids": [row["candidate_id"] for row in rows],
    }
    return report | {"diversity_root": key("task-diversity-report", report)}


def validate_public_task_variants(contracts):
    """Refuse repeated task-facing variants across one generated cohort."""
    require(type(contracts) is list and contracts, "empty public task cohort")
    variants = []
    for contract in contracts:
        validate_task_contract(contract)
        variants.append(
            key(
                "public-task-variant",
                [contract["task_family"], contract["prompt"], contract["parameters"]],
            )
        )
    need(
        len(variants) == len(set(variants)),
        "generation contains duplicate public task variants",
    )
    return key("public-task-variant-roster", sorted(variants))


def validate_deadline(events, policy, verify_policy, verify_event):
    """Validate exactly one availability and one terminal event against budget.

    Event signature verification and supervisor/clock authorization are always
    delegated to the fixed external verifier.
    """
    verify_policy_budget(policy, verify_policy)
    require(
        type(events) is list and len(events) == 2, "one availability and terminal event required"
    )
    available, terminal = events
    for event in events:
        require(type(event) is dict and set(event) == _EVENT_FIELDS, "invalid supervisor event")
        require(
            event["kind"] in ("task_available", "task_submit", "task_expired"), "invalid event kind"
        )
        for name in ("run_id", "task_id", "budget_id", "supervisor_id", "host_clock_id"):
            require(valid_id(event[name]), "invalid event identity")
        require(
            type(event["clock_sequence"]) is int and type(event["monotonic_ns"]) is int,
            "invalid event clock",
        )
        require(event["clock_sequence"] > 0 and event["monotonic_ns"] >= 0, "invalid event clock")
        require(type(event["signature"]) is bytes and event["signature"], "missing event signature")
        need(verify_event(event), "supervisor event signature unavailable")
        need(
            event["task_id"] == policy["task_id"] and event["budget_id"] == policy["budget_id"],
            "event budget mismatch",
        )
    require(
        available["kind"] == "task_available"
        and terminal["kind"] in ("task_submit", "task_expired"),
        "invalid task event order",
    )
    need(
        available["clock_sequence"] == 1 and terminal["clock_sequence"] == 2,
        "duplicate or reversed clock sequence",
    )
    need(
        all(
            available[name] == terminal[name]
            for name in ("run_id", "supervisor_id", "host_clock_id")
        ),
        "task events have different authorities",
    )
    need(available["monotonic_ns"] < terminal["monotonic_ns"], "nonincreasing task time")
    deadline = available["monotonic_ns"] + policy["limits"]["seconds"] * 1_000_000_000
    if terminal["kind"] == "task_submit":
        need(terminal["monotonic_ns"] < deadline, "submission reached or passed deadline")
    else:
        need(terminal["monotonic_ns"] >= deadline, "expiry before deadline")
    return terminal["kind"]


def _scalar(value):
    return value is None or type(value) in (bool, int, str)


def _canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _predicate_matches(predicate, values):
    require(type(predicate) is dict and type(predicate.get("op")) is str, "invalid predicate")
    op = predicate["op"]
    if op in ("and", "or"):
        require(set(predicate) == {"op", "args"}, "invalid boolean predicate")
        args = predicate["args"]
        require(type(args) is list and len(args) >= 2, "predicate needs two operands")
        encodings = [_canonical_json(arg) for arg in args]
        require(encodings == sorted(set(encodings)), "predicate operands not canonical")
        results = [_predicate_matches(arg, values) for arg in args]
        return all(results) if op == "and" else any(results)
    if op == "not":
        require(set(predicate) == {"op", "arg"}, "invalid not predicate")
        return not _predicate_matches(predicate["arg"], values)
    require(op in ("eq", "ne", "lt", "le", "gt", "ge", "in"), "unknown predicate operator")
    require(set(predicate) == {"op", "field", "value"}, "invalid comparison predicate")
    field, target = predicate["field"], predicate["value"]
    require(valid_id(field) and field in values, "predicate field missing")
    actual = values[field]
    require(_scalar(actual), "unsupported fixture value")
    if op == "in":
        require(
            type(target) is list and target and all(_scalar(item) for item in target),
            "invalid in values",
        )
        require(len({encode(item) for item in target}) == len(target), "duplicate in value")
        require(all(type(item) is type(actual) for item in target), "mixed in value types")
        return any(type(actual) is type(item) and actual == item for item in target)
    require(_scalar(target), "unsupported predicate value")
    if op in ("eq", "ne"):
        equal = type(actual) is type(target) and actual == target
        return equal if op == "eq" else not equal
    require(
        type(actual) is type(target) and type(actual) in (int, str), "invalid ordered value types"
    )
    return {
        "lt": actual < target,
        "le": actual <= target,
        "gt": actual > target,
        "ge": actual >= target,
    }[op]


def validate_input_classes(task_id, fixtures, classes):
    """Validate an exact finite, disjoint fixture partition under typed predicates."""
    require(valid_id(task_id), "invalid task ID")
    require(type(fixtures) is list and fixtures, "empty fixture set")
    fixture_map = {}
    for fixture in fixtures:
        require(
            type(fixture) is dict and set(fixture) == {"fixture_id", "values"}, "invalid fixture"
        )
        fixture_id, values = fixture["fixture_id"], fixture["values"]
        require(valid_id(fixture_id) and fixture_id not in fixture_map, "duplicate fixture ID")
        require(type(values) is dict and values, "invalid fixture fields")
        require(
            all(valid_id(field) and _scalar(value) for field, value in values.items()),
            "invalid fixture field",
        )
        fixture_map[fixture_id] = values
    require(type(classes) is list and classes, "empty input classes")
    seen_ids, covered = set(), set()
    for item in classes:
        require(
            type(item) is dict and set(item) == {"input_class_id", "predicate", "fixture_ids"},
            "invalid input class",
        )
        ids = item["fixture_ids"]
        require(
            type(ids) is list and ids and all(valid_id(fid) for fid in ids),
            "invalid class membership",
        )
        encoded_ids = [encode(fid) for fid in ids]
        require(encoded_ids == sorted(set(encoded_ids)), "class fixture IDs not canonical")
        require(set(ids) <= set(fixture_map), "unknown fixture in class")
        expected = sorted(
            (
                fid
                for fid, values in fixture_map.items()
                if _predicate_matches(item["predicate"], values)
            ),
            key=encode,
        )
        need(ids == expected, "class membership differs from predicate")
        expected_id = key("input-class", [task_id, item["predicate"], ids])
        need(item["input_class_id"] == expected_id, "input-class identity mismatch")
        require(item["input_class_id"] not in seen_ids, "duplicate input-class identity")
        need(not covered.intersection(ids), "overlapping input classes")
        seen_ids.add(item["input_class_id"])
        covered.update(ids)
    need(covered == set(fixture_map), "input classes do not cover frozen fixtures")
    return sorted(seen_ids)


def validate_boundary_pair(fixtures, predicate, satisfying_id, failing_id):
    """Require adjacent finite-domain fixtures differing only at the tested field."""
    require(type(fixtures) is list, "invalid fixture set")
    require(
        type(predicate) is dict
        and set(predicate) == {"op", "field", "value"}
        and predicate["op"] in ("lt", "le", "gt", "ge"),
        "boundary must be an ordered comparison",
    )
    require(valid_id(satisfying_id) and valid_id(failing_id), "invalid boundary fixture IDs")
    require(
        all(
            type(row) is dict
            and set(row) == {"fixture_id", "values"}
            and valid_id(row["fixture_id"])
            and type(row["values"]) is dict
            for row in fixtures
        ),
        "invalid fixture record",
    )
    fixture_map = {row["fixture_id"]: row["values"] for row in fixtures}
    require(len(fixture_map) == len(fixtures), "duplicate fixture ID")
    need(satisfying_id in fixture_map and failing_id in fixture_map, "boundary fixture missing")
    satisfying, failing = fixture_map[satisfying_id], fixture_map[failing_id]
    field = predicate["field"]
    require(field in satisfying and field in failing, "boundary field missing")
    require(
        set(satisfying) == set(failing)
        and all(
            encode(satisfying[name]) == encode(failing[name])
            for name in satisfying
            if name != field
        ),
        "boundary fixtures differ outside compared field",
    )
    left, right, threshold = satisfying[field], failing[field], predicate["value"]
    require(
        type(left) is type(right) is type(threshold) and type(left) in (int, str),
        "invalid boundary types",
    )
    need(all(field in row["values"] for row in fixtures), "boundary field missing from fixture set")
    values = [row["values"][field] for row in fixtures]
    require(all(type(value) is type(left) for value in values), "mixed boundary domain")
    require(all(type(value) in (int, str) for value in values), "unsupported boundary domain")
    ordered = sorted(set(values))
    need(abs(ordered.index(left) - ordered.index(right)) == 1, "boundary fixtures are not adjacent")

    def evaluate(value):
        return _predicate_matches(predicate, {field: value})

    need(evaluate(left) and not evaluate(right), "boundary fixtures do not straddle predicate")
    return [satisfying_id, failing_id]


def freeze_family_seats(seats, confirmed_reuse_hits):
    """Apply confirmed reuse vetoes to the frozen ten seats without replacement."""
    require(type(seats) is list and len(seats) == 10, "ten family seats required")
    require(type(confirmed_reuse_hits) is list, "invalid reuse hit roster")
    fields = {"family_id", "slot", "role", "task_id"}
    require(all(type(row) is dict and set(row) == fields for row in seats), "invalid family seat")
    require(
        [row["slot"] for row in seats] == list(range(1, 11)),
        "family seats are not in canonical slot order",
    )
    require(
        all(valid_id(row["family_id"]) and valid_id(row["task_id"]) for row in seats),
        "invalid seat identity",
    )
    require(
        [row["role"] for row in seats] == ["train"] * 5 + ["dev"] * 3 + ["sealed"] * 2,
        "family split changed",
    )
    require(
        len({row["family_id"] for row in seats}) == 10
        and len({row["task_id"] for row in seats}) == 10,
        "duplicate family or selected task",
    )
    require(
        all(valid_id(task_id) for task_id in confirmed_reuse_hits)
        and len(set(confirmed_reuse_hits)) == len(confirmed_reuse_hits),
        "invalid or duplicate reuse hit",
    )
    selected = {row["task_id"] for row in seats}
    need(set(confirmed_reuse_hits) <= selected, "reuse hit is outside frozen seats")
    results = [
        {
            **row,
            "disposition": (
                "quarantined_reuse" if row["task_id"] in confirmed_reuse_hits else "selected"
            ),
        }
        for row in seats
    ]
    held = bool(confirmed_reuse_hits)
    return {
        "state": "held" if held else "ready",
        "seats": results,
        "refill_count": 0,
        "seat_root": key("frozen-family-seats", results),
    }


def _ordered_unique_ids(values, label):
    require(type(values) is list and values, f"invalid {label}")
    require(all(valid_id(value) for value in values), f"invalid {label} identity")
    encoded = [encode(value) for value in values]
    require(encoded == sorted(set(encoded)), f"noncanonical {label}")


def _predicate_fields(predicate):
    if predicate["op"] in ("and", "or"):
        return set().union(*(_predicate_fields(arg) for arg in predicate["args"]))
    if predicate["op"] == "not":
        return _predicate_fields(predicate["arg"])
    return {predicate["field"]}


def classify_complexity(
    task_id,
    fixtures,
    input_classes,
    criteria,
    change_map,
    invariants=None,
    transitions=None,
    transition_traces=None,
    boundary_pairs=None,
):
    """Validate behavior, invariant and transition evidence under all R22 tiers."""
    require(valid_id(task_id), "invalid task ID")
    validate_input_classes(task_id, fixtures, input_classes)
    fixture_map = {row["fixture_id"]: row["values"] for row in fixtures}
    class_ids = {row["input_class_id"] for row in input_classes}
    class_fixtures = {row["input_class_id"]: set(row["fixture_ids"]) for row in input_classes}
    require(type(criteria) is dict and criteria, "empty acceptance criteria")
    require(type(change_map) is dict and change_map, "empty change map")
    invariants = {} if invariants is None else invariants
    transitions = {} if transitions is None else transitions
    transition_traces = {} if transition_traces is None else transition_traces
    boundary_pairs = [] if boundary_pairs is None else boundary_pairs
    require(
        type(invariants) is dict and type(transitions) is dict and type(transition_traces) is dict,
        "invalid semantic maps",
    )
    require(type(boundary_pairs) is list, "invalid boundary-pair roster")
    for pair in boundary_pairs:
        require(
            type(pair) is dict
            and set(pair)
            == {
                "input_class_id",
                "predicate",
                "satisfying_fixture_id",
                "failing_fixture_id",
            },
            "invalid complexity boundary pair",
        )
        require(pair["input_class_id"] in class_ids, "unknown boundary input class")
        validate_boundary_pair(
            fixtures,
            pair["predicate"],
            pair["satisfying_fixture_id"],
            pair["failing_fixture_id"],
        )
    criterion_behavior, criteria_by_behavior = {}, {}
    for criterion_id, criterion in criteria.items():
        fields = {
            "observable_target",
            "precondition",
            "expected_postcondition",
            "input_class_ids",
            "fixture_ids",
        }
        require(
            type(criterion) is dict and set(criterion) == fields, "invalid acceptance criterion"
        )
        target = criterion["observable_target"]
        require(valid_id(target), "invalid observable target")
        classes = criterion["input_class_ids"]
        samples = criterion["fixture_ids"]
        _ordered_unique_ids(classes, "criterion input classes")
        _ordered_unique_ids(samples, "criterion fixtures")
        require(
            set(classes) <= class_ids and set(samples) <= set(fixture_map),
            "unknown criterion input",
        )
        allowed_fixtures = set().union(*(class_fixtures[class_id] for class_id in classes))
        need(set(samples) <= allowed_fixtures, "criterion fixture outside input classes")
        for fixture_id in samples:
            values = fixture_map[fixture_id]
            _predicate_matches(criterion["precondition"], values)
            _predicate_matches(criterion["expected_postcondition"], values)
        expected_id = key(
            "acceptance-criterion",
            [
                task_id,
                target,
                criterion["precondition"],
                criterion["expected_postcondition"],
                classes,
                samples,
            ],
        )
        need(criterion_id == expected_id, "acceptance criterion ID mismatch")
        behavior = key("behavior-change", [task_id, target])
        criterion_behavior[criterion_id] = behavior
        criteria_by_behavior.setdefault(behavior, []).append((criterion_id, criterion))

    assigned = []
    behavior_nodes = {}
    all_functions, all_paths = set(), set()
    normalized_nodes = {}
    node_fields = {
        "criterion_ids",
        "function_ids",
        "file_paths",
        "produces",
        "consumes",
        "depends_on",
    }
    for change_id, node in change_map.items():
        require(type(node) is dict and set(node) == node_fields, "invalid change-map node")
        criterion_ids = node["criterion_ids"]
        _ordered_unique_ids(criterion_ids, "change criteria")
        require(set(criterion_ids) <= set(criteria), "unknown change criterion")
        behaviors = {criterion_behavior[criterion] for criterion in criterion_ids}
        require(len(behaviors) == 1, "change node combines behavior targets")
        behavior = next(iter(behaviors))
        need(behavior not in behavior_nodes, "behavior split across change nodes")
        functions, paths = node["function_ids"], node["file_paths"]
        require(
            type(functions) is list
            and functions == sorted(set(functions))
            and all(
                type(item) is str and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", item)
                for item in functions
            ),
            "invalid canonical function IDs",
        )
        require(
            type(paths) is list
            and paths == sorted(set(paths))
            and all(
                type(path) is str
                and path
                and not path.startswith("/")
                and "\\" not in path
                and all(part not in ("", ".", "..") for part in path.split("/"))
                for path in paths
            ),
            "invalid change file paths",
        )
        for field in ("produces", "consumes", "depends_on"):
            values = node[field]
            require(type(values) is list, f"invalid {field}")
            require(
                values == sorted(set(values)) and all(valid_id(value) for value in values),
                f"invalid {field} IDs",
            )
        expected_id = key(
            "change-node",
            [
                task_id,
                criterion_ids,
                functions,
                paths,
                node["produces"],
                node["consumes"],
                node["depends_on"],
            ],
        )
        need(change_id == expected_id, "change node ID mismatch")
        assigned.extend(criterion_ids)
        behavior_nodes[behavior] = node
        normalized_nodes[change_id] = node
        all_functions.update(functions)
        all_paths.update(paths)
    need(len(assigned) == len(set(assigned)), "criterion assigned to multiple change nodes")

    invariant_rows = []
    invariant_targets, invariant_criterion_ids = set(), set()
    for invariant_id, invariant in invariants.items():
        invariant_fields = {"observable_target", "predicate", "input_class_ids", "fixture_ids"}
        require(type(invariant) is dict and set(invariant) == invariant_fields, "invalid invariant")
        target = invariant["observable_target"]
        require(valid_id(target) and target not in invariant_targets, "duplicate invariant target")
        classes, samples = invariant["input_class_ids"], invariant["fixture_ids"]
        _ordered_unique_ids(classes, "invariant input classes")
        _ordered_unique_ids(samples, "invariant fixtures")
        require(
            set(classes) <= class_ids and set(samples) <= set(fixture_map),
            "unknown invariant input",
        )
        allowed = set().union(*(class_fixtures[class_id] for class_id in classes))
        need(set(samples) <= allowed, "invariant fixture outside input classes")
        for fixture_id in samples:
            _predicate_matches(invariant["predicate"], fixture_map[fixture_id])
        expected_id = key("invariant", [task_id, target, invariant["predicate"], classes])
        need(invariant_id == expected_id, "invariant ID mismatch")
        matches = [
            criterion_id
            for criterion_id, criterion in criteria.items()
            if criterion["observable_target"] == target
        ]
        need(
            len(matches) == 1 and matches[0] not in invariant_criterion_ids,
            "invariant requires a separate graded criterion",
        )
        invariant_targets.add(target)
        invariant_criterion_ids.add(matches[0])
        invariant_rows.append((invariant_id, invariant))

    if len(invariant_rows) >= 2:
        for invariant_id, invariant in invariant_rows:
            isolated = any(
                not _predicate_matches(invariant["predicate"], fixture_map[fixture_id])
                and all(
                    any(
                        _predicate_matches(other["predicate"], fixture_map[fixture_id])
                        for other_id, other in invariant_rows
                        if other_id != invariant_id
                    )
                    for other_id, _ in invariant_rows
                    if other_id != invariant_id
                )
                for fixture_id in invariant["fixture_ids"]
            )
            need(isolated, "invariant lacks isolate-only counterexample")

    advanced_dependency = False
    for producer_id, producer in normalized_nodes.items():
        for consumer_id, consumer in normalized_nodes.items():
            if producer_id == consumer_id or producer_id not in consumer["depends_on"]:
                continue
            shared = set(producer["produces"]) & set(consumer["consumes"])
            if not shared or not set(producer["function_ids"]).isdisjoint(consumer["function_ids"]):
                continue
            consumer_criteria = [criteria[identifier] for identifier in consumer["criterion_ids"]]
            produced_is_observable = any(
                output in _predicate_fields(row["precondition"])
                or output in _predicate_fields(row["expected_postcondition"])
                for output in shared
                for row in consumer_criteria
            )
            producer_criteria = set(producer["criterion_ids"])
            consumer_fixture_sets = [set(row["fixture_ids"]) for row in consumer_criteria]
            producer_fixture_set = set().union(
                *(set(criteria[item]["fixture_ids"]) for item in producer_criteria)
            )
            combined_fixture = any(
                producer_fixture_set & sample for sample in consumer_fixture_sets
            )
            if produced_is_observable and combined_fixture:
                advanced_dependency = True
    advanced_three = False
    behaviors = sorted(behavior_nodes)
    if len(behaviors) >= 3 and (len(all_functions) >= 2 or len(all_paths) >= 2):
        need(
            len(behaviors) * (len(behaviors) - 1) * (len(behaviors) - 2) // 6 <= 100000,
            "complexity classification exceeds exact comparison cap",
        )
        for selected in combinations(behaviors, 3):
            isolated = True
            for index, behavior in enumerate(selected):
                other_behaviors = [item for pos, item in enumerate(selected) if pos != index]
                found = False
                for criterion_id in behavior_nodes[behavior]["criterion_ids"]:
                    criterion = criteria[criterion_id]
                    for fixture_id in criterion["fixture_ids"]:
                        values = fixture_map[fixture_id]
                        if _predicate_matches(criterion["expected_postcondition"], values):
                            continue
                        others_pass = all(
                            any(
                                fixture_id in other["fixture_ids"]
                                and _predicate_matches(other["expected_postcondition"], values)
                                for _, other in criteria_by_behavior[other_behavior]
                            )
                            for other_behavior in other_behaviors
                        )
                        if others_pass:
                            found = True
                            break
                    if found:
                        break
                isolated = isolated and found
            if isolated:
                advanced_three = True
                break

    ordered_transitions = []
    for transition_id, transition in transitions.items():
        fields = {"from_state", "to_state", "trigger", "precondition", "observable_effect"}
        require(type(transition) is dict and set(transition) == fields, "invalid state transition")
        require(
            all(
                valid_id(transition[name])
                for name in ("from_state", "to_state", "trigger", "observable_effect")
            ),
            "invalid transition identity",
        )
        expected_id = key(
            "state-transition",
            [
                task_id,
                transition["from_state"],
                transition["to_state"],
                transition["trigger"],
                transition["precondition"],
                transition["observable_effect"],
            ],
        )
        need(transition_id == expected_id, "transition ID mismatch")
        matching = [
            criterion
            for criterion in criteria.values()
            if criterion["observable_target"] == transition["observable_effect"]
            and transition["trigger"] in _predicate_fields(criterion["precondition"])
            and transition["observable_effect"]
            in _predicate_fields(criterion["expected_postcondition"])
        ]
        need(len(matching) == 1, "transition requires one graded trigger/effect criterion")
        criterion = matching[0]
        for fixture_id in criterion["fixture_ids"]:
            _predicate_matches(transition["precondition"], fixture_map[fixture_id])
        ordered_transitions.append((transition_id, transition, criterion))

    if transitions:
        outgoing, incoming = {}, {}
        for transition_id, transition, criterion in ordered_transitions:
            source, target = transition["from_state"], transition["to_state"]
            need(source not in outgoing and target not in incoming, "branching transition path")
            outgoing[source] = (target, transition_id, criterion)
            incoming[target] = source
        starts = set(outgoing) - set(incoming)
        need(len(starts) == 1, "transition graph is not one connected path")
        state = next(iter(starts))
        seen_states, path = {state}, []
        while state in outgoing:
            target, transition_id, criterion = outgoing[state]
            need(target not in seen_states, "transition path repeats a state")
            seen_states.add(target)
            path.append((transition_id, transitions[transition_id], criterion))
            state = target
        need(len(path) == len(transitions), "transition graph is disconnected")
        ordered_transitions = path

    validated_traces = []
    for trace_id, trace in transition_traces.items():
        require(
            type(trace) is dict and set(trace) == {"fixture_id", "state_rows"},
            "invalid transition traversal trace",
        )
        require(
            valid_id(trace["fixture_id"]) and trace["fixture_id"] in fixture_map,
            "unknown transition traversal fixture",
        )
        rows = trace["state_rows"]
        require(type(rows) is list and rows, "empty transition traversal trace")
        for row in rows:
            require(
                type(row) is dict and set(row) == {"state_id", "values"},
                "invalid transition state observation",
            )
            require(valid_id(row["state_id"]), "invalid observed state identity")
            require(
                type(row["values"]) is dict
                and all(valid_id(field) for field in row["values"])
                and all(
                    value is None or type(value) in (bool, int, str)
                    for value in row["values"].values()
                ),
                "invalid transition state values",
            )
        expected_trace_id = key("transition-trace", [task_id, trace["fixture_id"], rows])
        need(trace_id == expected_trace_id, "transition traversal trace ID mismatch")
        need(
            rows[0]["values"] == fixture_map[trace["fixture_id"]],
            "transition trace does not start at its frozen fixture",
        )
        validated_traces.append((trace_id, trace))

    advanced_transitions = False
    if len(ordered_transitions) >= 3 and len(invariant_rows) >= 2:
        common = set.intersection(
            *(set(criterion["fixture_ids"]) for _, _, criterion in ordered_transitions)
        )
        expected_states = [ordered_transitions[0][1]["from_state"]] + [
            transition["to_state"] for _, transition, _ in ordered_transitions
        ]
        for _, trace in validated_traces:
            rows = trace["state_rows"]
            if (
                trace["fixture_id"] not in common
                or [row["state_id"] for row in rows] != expected_states
                or len(rows) != len(ordered_transitions) + 1
            ):
                continue
            if all(
                _predicate_matches(transition["precondition"], rows[index]["values"])
                and _predicate_matches(
                    criterion["expected_postcondition"], rows[index + 1]["values"]
                )
                for index, (_, transition, criterion) in enumerate(ordered_transitions)
            ):
                advanced_transitions = True
                break

    advanced_invariants = False
    if len(behavior_nodes) == 1 and len(invariant_rows) >= 3:
        mapped_classes = [invariant["input_class_ids"] for _, invariant in invariant_rows]
        if all(len(classes) == 1 for classes in mapped_classes):
            distinct_classes = len({classes[0] for classes in mapped_classes}) == len(
                mapped_classes
            )
            boundary_ids = []
            boundary_classes = []
            mapped_class_fixtures = {
                class_id: class_fixtures[class_id]
                for classes in mapped_classes
                for class_id in classes
            }
            for pair in boundary_pairs:
                pair_ids = {pair["satisfying_fixture_id"], pair["failing_fixture_id"]}
                class_id = pair["input_class_id"]
                need(class_id in mapped_class_fixtures, "boundary pair class is not mapped")
                need(
                    pair_ids <= mapped_class_fixtures[class_id],
                    "boundary pair outside mapped class",
                )
                boundary_ids.append(key("boundary-predicate", pair["predicate"]))
                boundary_classes.append(class_id)
            advanced_invariants = (
                distinct_classes
                and len(set(boundary_ids)) >= 2
                and bool(invariant_criterion_ids)
                and len(set(boundary_classes)) >= 2
            )

    tier = (
        "advanced"
        if advanced_dependency or advanced_three or advanced_transitions or advanced_invariants
        else "core"
    )
    roots = {
        "change_map_root": key(
            "complexity-change-map",
            [[identifier, row] for identifier, row in sorted(change_map.items())],
        ),
        "criteria_root": key(
            "complexity-criteria-map",
            [[identifier, row] for identifier, row in sorted(criteria.items())],
        ),
        "fixture_root": key(
            "complexity-fixtures",
            [[identifier, values] for identifier, values in sorted(fixture_map.items())],
        ),
        "input_class_root": key(
            "complexity-input-classes",
            sorted(input_classes, key=lambda row: encode(row["input_class_id"])),
        ),
        "invariant_root": key(
            "complexity-invariants",
            [[identifier, row] for identifier, row in sorted(invariants.items())],
        ),
        "transition_root": key(
            "complexity-transitions",
            [[identifier, row] for identifier, row in sorted(transitions.items())],
        ),
        "transition_traces_root": key(
            "complexity-transition-traces",
            [[identifier, row] for identifier, row in sorted(transition_traces.items())],
        ),
        "boundary_root": key("complexity-boundaries", sorted(boundary_pairs, key=encode)),
    }
    result = {
        "task_id": task_id,
        "tier": tier,
        "behavior_count": len(behavior_nodes),
        "function_count": len(all_functions),
        "file_count": len(all_paths),
        "advanced_rule": (
            "a"
            if advanced_dependency
            else "b"
            if advanced_three
            else "c"
            if advanced_transitions
            else "d"
            if advanced_invariants
            else None
        ),
        **roots,
    }
    return result | {"classification_root": key("complexity-classification", result)}


def reuse_predictions(phase, mode, view, queries, donors_by_query):
    """Freeze lawful public-only transfer, self and consensus predictions.

    The operator supplies already authenticated per-query donor rosters. This
    function has no reference reader and returns a commitment before grading.
    """
    from .. import attacks
    from ..local_generation_v2 import verification

    require(phase in ("7a", "7b"), "invalid reuse phase")
    require(mode in ("primary", "comparison"), "invalid reuse mode")
    require(valid_id(view), "invalid prompt view")
    require(type(queries) is list and type(donors_by_query) is dict, "invalid reuse roster")
    require(len({query["task_id"] for query in queries}) == len(queries), "duplicate query")
    require(set(donors_by_query) == {query["task_id"] for query in queries}, "incomplete donor map")
    proposals = []
    for query_row in queries:
        required = {
            "task_id",
            "role",
            "family",
            "lineage",
            "ticket",
            "starter",
            "source_id",
            "selector_digest",
            "environment_digest",
        }
        require(type(query_row) is dict and set(query_row) == required, "invalid query row")
        require(query_row["role"] in ("train", "dev", "sealed"), "invalid query role")
        task = query_row["task_id"]
        require(
            all(
                valid_id(query_row[name])
                for name in (
                    "task_id",
                    "lineage",
                    "source_id",
                    "selector_digest",
                    "environment_digest",
                )
            ),
            "invalid query identity",
        )
        require(type(query_row["starter"]) is dict and query_row["starter"], "invalid starter")
        query = attacks.Query(
            task,
            query_row["family"],
            query_row["lineage"],
            query_row["ticket"],
            attacks._function_index(query_row["starter"])[0],
        )
        donors = donors_by_query[task]
        require(
            type(donors) is list and len({donor["task_id"] for donor in donors}) == len(donors),
            "duplicate donor",
        )
        require(all(donor["task_id"] != task for donor in donors), "self donor")
        references = []
        for donor in donors:
            fields = {
                "task_id",
                "role",
                "family",
                "lineage",
                "ticket",
                "starter_id",
                "starter",
                "edits",
            }
            require(type(donor) is dict and set(donor) == fields, "invalid donor row")
            require(donor["role"] == "train", "non-training donor")
            require(
                all(valid_id(donor[name]) for name in ("task_id", "lineage", "starter_id")),
                "invalid donor identity",
            )
            require(type(donor["starter"]) is dict and donor["starter"], "invalid donor starter")
            require(type(donor["edits"]) is list, "invalid donor edits")
            references.append(
                attacks.Reference(
                    donor["task_id"],
                    "train",
                    donor["family"],
                    donor["lineage"],
                    donor["ticket"],
                    tuple(tuple(edit) for edit in donor["edits"]),
                )
            )

        def add(proposal_class, donor_id, rule, tree, task=task, query_row=query_row):
            tree_digest = None if tree is None else key("public-tree", tree)
            abstention_reason = None
            if tree is None:
                abstention_reason = {
                    "individual_transfer": "transfer_not_applicable",
                    "self_restoration": "restoration_unavailable",
                    "aggregate_rule": "aggregate_unavailable",
                    "strict_majority": "no_strict_majority",
                    "unique_plurality": "no_unique_plurality",
                }[proposal_class]
            proposal_id = key(
                "proposal",
                [
                    phase,
                    mode,
                    task,
                    proposal_class,
                    donor_id,
                    rule,
                    view,
                    tree_digest,
                    abstention_reason,
                ],
            )
            proposals.append(
                {
                    "proposal_id": proposal_id,
                    "phase": phase,
                    "mode": mode,
                    "query_id": task,
                    "proposal_class": proposal_class,
                    "donor_id": donor_id,
                    "rule": rule,
                    "view": view,
                    "tree": tree,
                    "tree_digest": tree_digest,
                    "abstention_reason": abstention_reason,
                    "source_id": query_row["source_id"],
                    "selector_digest": query_row["selector_digest"],
                    "environment_digest": query_row["environment_digest"],
                }
            )

        for donor in donors:
            add(
                "individual_transfer",
                donor["task_id"],
                None,
                verification._public_edit(query_row["starter"], donor["edits"]),
            )
            add(
                "self_restoration",
                donor["task_id"],
                None,
                verification._public_edit(donor["starter"], donor["edits"]),
            )

        predicted = attacks._predict(query, references, lineage_out=(mode == "primary"))
        require(tuple(predicted) == attacks.RULES, "inherited rule order changed")
        for rule in attacks.RULES:
            edits = [list(edit) for edit in predicted[rule]]
            tree = (
                query_row["starter"]
                if rule == "noop"
                else verification._public_edit(query_row["starter"], edits)
            )
            add("aggregate_rule", None, rule, tree)

        starters = {}
        for donor in donors:
            restored = verification._public_edit(donor["starter"], donor["edits"])
            old_starter = starters.setdefault(donor["starter_id"], restored)
            require(
                encode(old_starter) == encode(restored),
                "starter identity maps to different restored answers",
            )
        votes = list(starters.values())
        strict = {}
        plurality = {}
        paths = (
            sorted(set().union(*(tree.keys() for tree in votes if tree is not None)))
            if any(tree is not None for tree in votes)
            else []
        )
        for path in paths:
            values = [None if tree is None else tree.get(path) for tree in votes]
            counts = {}
            for value in values:
                counts[value] = counts.get(value, 0) + 1
            if votes and any(
                count > len(votes) / 2 for value, count in counts.items() if value is not None
            ):
                strict[path] = max(
                    (value for value in counts if value is not None),
                    key=lambda value: counts[value],
                )
            ranked = sorted(
                counts, key=lambda value: (-counts[value], "" if value is None else value)
            )
            if (
                ranked
                and (len(ranked) == 1 or counts[ranked[0]] > counts[ranked[1]])
                and ranked[0] is not None
            ):
                plurality[path] = ranked[0]
        add("strict_majority", None, None, strict or None)
        add("unique_plurality", None, None, plurality or None)

    proposals.sort(key=lambda row: row["proposal_id"])
    require(
        len({row["proposal_id"] for row in proposals}) == len(proposals),
        "duplicate proposal identity",
    )
    return {
        "proposals": proposals,
        "prediction_root": key("reuse-predictions", [phase, mode, view, proposals]),
    }


def reuse_population(rows, joined, phase, views, selected=None):
    """Rebuild both inherited query populations and complete lawful train donors."""
    from ..local_generation_v2 import verification

    require(phase in ("7a", "7b"), "invalid reuse phase")
    require(
        type(views) is list
        and len(views) == 2
        and all(valid_id(view) for view in views)
        and len(set(views)) == 2,
        "two frozen prompt views required",
    )
    populations = verification.queries(rows, joined, selected)
    records = {row["task"]: row for row in rows}
    mapping = {row[0]: row for row in joined["mapping"]}
    index = []
    for task, record in records.items():
        mapped = mapping.get(task)
        if mapped is None or not mapped[-1] or record["role"] != "train":
            continue
        edits = verification._alignment(record)
        if edits is None:
            continue
        index.append((task, mapped[2], mapped[3], record, edits))
    output = {}
    for mode, task_ids in populations.items():
        per_query = {}
        for task in task_ids:
            _, _, lineage, component, *_ = mapping[task]
            donors = []
            for donor_id, donor_lineage, donor_component, donor_row, edits in index:
                if donor_id == task:
                    continue
                if mode == "primary" and (donor_lineage == lineage or donor_component == component):
                    continue
                donors.append(
                    {
                        "task_id": donor_id,
                        "role": "train",
                        "family": donor_row["family"],
                        "lineage": donor_lineage,
                        "ticket": donor_row["ticket"],
                        "starter_id": key("reuse-starter", donor_row["starter"]),
                        "starter": donor_row["starter"],
                        "edits": [list(edit) for edit in edits],
                    }
                )
            per_query[task] = donors
        output[mode] = {"query_ids": list(task_ids), "donors": per_query}
    require(set(output) == {"primary", "comparison"}, "incomplete reuse modes")
    return {"phase": phase, "views": views, "populations": populations, "modes": output}


def reuse_workload(population, proposals):
    """Recompute exact reuse proposal counts from frozen populations before grading."""
    from ..attacks import RULES

    require(
        type(population) is dict
        and set(population) == {"phase", "views", "populations", "modes"}
        and population["phase"] in ("7a", "7b"),
        "invalid reuse population",
    )
    require(type(population["modes"]) is dict, "invalid reuse modes")
    require(
        type(population["views"]) is list
        and len(population["views"]) == 2
        and all(valid_id(view) for view in population["views"])
        and len(set(population["views"])) == 2,
        "invalid frozen view roster",
    )
    require(set(population["modes"]) == {"primary", "comparison"}, "missing reuse mode")
    require(
        type(population["populations"]) is dict
        and set(population["populations"]) == {"primary", "comparison"},
        "invalid inherited query populations",
    )
    expected = {
        mode: {
            "queries": 0,
            "pairs": 0,
            "individual_transfer": 0,
            "self_restoration": 0,
            "aggregate_rule": 0,
            "consensus": 0,
        }
        for mode in ("primary", "comparison")
    }
    for mode, rows in population["modes"].items():
        require(
            type(rows) is dict and set(rows) == {"query_ids", "donors"},
            "invalid mode population",
        )
        query_ids, donors = rows["query_ids"], rows["donors"]
        require(
            type(query_ids) is list
            and len(query_ids) == len(set(query_ids))
            and all(valid_id(task) for task in query_ids),
            "invalid query roster",
        )
        need(population["populations"][mode] == query_ids, "query population changed")
        require(type(donors) is dict and set(donors) == set(query_ids), "incomplete donor index")
        expected[mode]["queries"] = len(query_ids)
        pairs = 0
        for query_id in query_ids:
            donor_rows = donors[query_id]
            require(type(donor_rows) is list, "invalid donor rows")
            donor_ids = []
            for donor in donor_rows:
                require(type(donor) is dict and valid_id(donor.get("task_id")), "invalid donor row")
                require(donor["role"] == "train", "non-training donor")
                require(donor["task_id"] != query_id, "self donor")
                donor_ids.append(donor["task_id"])
            require(len(donor_ids) == len(set(donor_ids)), "duplicate donor")
            pairs += len(donor_ids)
        expected[mode]["pairs"] = pairs
        expected[mode]["individual_transfer"] = 2 * pairs
        expected[mode]["self_restoration"] = 2 * pairs
        expected[mode]["aggregate_rule"] = 12 * len(query_ids)
        expected[mode]["consensus"] = 4 * len(query_ids)

    require(type(proposals) is list, "invalid proposal matrix")
    views = set(population["views"])
    actual_views = {row.get("view") for row in proposals if type(row) is dict}
    need(actual_views == views, "proposal views differ from frozen view roster")
    expected_slots = []
    for mode, rows in population["modes"].items():
        for query_id in rows["query_ids"]:
            for donor in rows["donors"][query_id]:
                expected_slots.extend(
                    [
                        (
                            population["phase"],
                            mode,
                            query_id,
                            "individual_transfer",
                            donor["task_id"],
                            None,
                            view,
                        )
                        for view in views
                    ]
                )
                expected_slots.extend(
                    [
                        (
                            population["phase"],
                            mode,
                            query_id,
                            "self_restoration",
                            donor["task_id"],
                            None,
                            view,
                        )
                        for view in views
                    ]
                )
            for rule in RULES:
                expected_slots.extend(
                    [
                        (population["phase"], mode, query_id, "aggregate_rule", None, rule, view)
                        for view in views
                    ]
                )
            for proposal_class in ("strict_majority", "unique_plurality"):
                expected_slots.extend(
                    [
                        (population["phase"], mode, query_id, proposal_class, None, None, view)
                        for view in views
                    ]
                )
    actual_slots = []
    for proposal in proposals:
        require(type(proposal) is dict, "invalid proposal row")
        need(proposal.get("phase") == population["phase"], "proposal phase mismatch")
        mode = proposal.get("mode")
        require(mode in expected, "invalid proposal mode")
        actual_slots.append(
            (
                proposal.get("phase"),
                mode,
                proposal.get("query_id"),
                proposal.get("proposal_class"),
                proposal.get("donor_id"),
                proposal.get("rule"),
                proposal.get("view"),
            )
        )
    need(
        sorted(actual_slots, key=lambda item: encode(list(item)))
        == sorted(expected_slots, key=lambda item: encode(list(item))),
        "proposal matrix differs from exact query/donor/view slots",
    )
    actual = {
        mode: {
            "individual_transfer": 0,
            "self_restoration": 0,
            "aggregate_rule": 0,
            "consensus": 0,
        }
        for mode in expected
    }
    for row in proposals:
        proposal_class = row.get("proposal_class")
        mode = row["mode"]
        require(
            proposal_class
            in (
                "individual_transfer",
                "self_restoration",
                "aggregate_rule",
                "strict_majority",
                "unique_plurality",
            ),
            "invalid proposal class",
        )
        actual[mode][
            "consensus"
            if proposal_class in ("strict_majority", "unique_plurality")
            else proposal_class
        ] += 1
    for mode in expected:
        for proposal_class in actual[mode]:
            need(
                actual[mode][proposal_class] == expected[mode][proposal_class],
                "proposal matrix differs from exact workload",
            )
    roster = grade_key_roster(proposals)
    total = len(proposals)
    need(
        total
        == sum(sum(mode.values()) - mode["queries"] - mode["pairs"] for mode in expected.values()),
        "logical proposal total mismatch",
    )
    return {
        "phase": population["phase"],
        "modes": expected,
        "logical_proposals": total,
        "unique_grade_keys": len(roster["grade_keys"]),
        "physical_receipts": roster["physical_receipts"],
        "proposal_root": roster["proposal_root"],
        "grade_key_root": roster["grade_key_root"],
        "roster_root": key(
            "reuse-workload",
            [population["phase"], expected, roster["proposal_root"], roster["grade_key_root"]],
        ),
    }


def admit_reuse_capacity(
    phase_inputs,
    store_quotas,
    volume_free_bytes,
    external_quota,
    external_volume_id,
    *,
    physical_receipt_limit_bytes,
    cold_payload_operation_limits,
):
    """Reserve exact planned grade receipts and cold payload operations before dispatch."""
    gib = 1 << 30
    mib = 1 << 20
    require(type(phase_inputs) is list and len(phase_inputs) == 2, "both reuse phases required")
    from .evidence import quota_page_capacity, reservation_pages

    require(
        type(physical_receipt_limit_bytes) is list
        and len(physical_receipt_limit_bytes) == 2
        and all(
            type(value) is int and 0 < value <= 16 * mib for value in physical_receipt_limit_bytes
        ),
        "two physical receipt byte limits required",
    )
    require(
        type(cold_payload_operation_limits) is list
        and len(cold_payload_operation_limits) == 2
        and all(
            type(limits) is list
            and len(limits) == 3
            and all(type(value) is int and 0 < value <= 16 * mib for value in limits)
            and sum(limits) <= 48 * mib
            for limits in cold_payload_operation_limits
        ),
        "invalid cold payload operation limits",
    )
    workloads = []
    for item, phase in zip(phase_inputs, ("7a", "7b"), strict=True):
        require(
            type(item) is dict and set(item) == {"population", "proposals"},
            "invalid phase input",
        )
        require(type(item["population"]) is dict, "invalid phase population")
        need(item["population"].get("phase") == phase, "reuse phase order mismatch")
        workloads.append(reuse_workload(item["population"], item["proposals"]))
    need(
        all(
            type(row["logical_proposals"]) is int and row["logical_proposals"] <= 400000
            for row in workloads
        ),
        "reuse phase cap exceeded",
    )
    need(
        sum(row["logical_proposals"] for row in workloads) <= 600000,
        "cumulative reuse cap exceeded",
    )
    require(
        type(store_quotas) is list and len(store_quotas) == 15,
        "fifteen store quotas required",
    )
    from .operator import store_order

    allocated_by_volume = {}
    quotas = 0
    for row, scope in zip(store_quotas, store_order(), strict=True):
        require(type(row) is list and len(row) == 4, "invalid store quota")
        phase, lane, quota, volume_id = row
        require((phase, lane) == scope, "store reservation order mismatch")
        require(type(quota) is int and quota >= 8 * mib, "store quota below minimum")
        require(valid_id(volume_id), "invalid store volume identity")
        allocated_by_volume[volume_id] = allocated_by_volume.get(volume_id, 0) + quota
        quotas += quota
    storage_reservations = []
    for phase, workload, receipt_limit, cold_limits in zip(
        ("7a", "7b"),
        workloads,
        physical_receipt_limit_bytes,
        cold_payload_operation_limits,
        strict=True,
    ):
        quota_index = store_order().index((phase, "evaluation"))
        quota = store_quotas[quota_index][2]
        limits = [receipt_limit] * workload["physical_receipts"] + [
            value for value in cold_limits if value
        ]
        logical_bytes = sum(limits)
        reserved_pages = sum(reservation_pages(limit) for limit in limits)
        need(
            logical_bytes <= quota and reserved_pages <= quota_page_capacity(quota),
            "reuse receipt and cold payload workload exceeds evaluation store quota",
        )
        storage_reservations.append(
            {
                "phase": phase,
                "physical_receipts": workload["physical_receipts"],
                "logical_bytes": logical_bytes,
                "reserved_pages": reserved_pages,
                "quota_bytes": quota,
            }
        )
    require(type(external_quota) is int and external_quota >= 0, "invalid external quota")
    require(valid_id(external_volume_id), "invalid external volume identity")
    allocated_by_volume[external_volume_id] = (
        allocated_by_volume.get(external_volume_id, 0) + external_quota
    )
    require(
        type(volume_free_bytes) is list
        and volume_free_bytes
        and all(type(row) is list and len(row) == 2 for row in volume_free_bytes),
        "invalid volume free-space roster",
    )
    volume_ids = [row[0] for row in volume_free_bytes]
    require(
        all(valid_id(volume_id) for volume_id in volume_ids)
        and volume_ids == sorted(set(volume_ids)),
        "noncanonical volume free-space roster",
    )
    require(
        {volume_id for volume_id in volume_ids} == set(allocated_by_volume),
        "volume reservation coverage mismatch",
    )
    for volume_id, free_bytes in volume_free_bytes:
        require(type(free_bytes) is int and free_bytes >= 0, "invalid free-space measurement")
        need(
            allocated_by_volume[volume_id] + gib <= free_bytes,
            "insufficient per-volume free-space floor",
        )
    quotas += external_quota
    need(quotas <= 8 * gib, "study storage budget exceeds 8 GiB")
    reserved_bytes = sum(allocated_by_volume.values())
    return {
        "state": "admitted",
        "proposal_counts": [row["logical_proposals"] for row in workloads],
        "physical_receipts": [row["physical_receipts"] for row in workloads],
        "storage_reservations": storage_reservations,
        "reserved_bytes": reserved_bytes,
        "volume_reservations": sorted(
            [volume_id, allocated] for volume_id, allocated in allocated_by_volume.items()
        ),
        "volume_free_bytes": volume_free_bytes,
        "admission_root": key(
            "reuse-capacity",
            [
                workloads,
                store_quotas,
                volume_free_bytes,
                external_quota,
                external_volume_id,
                physical_receipt_limit_bytes,
                cold_payload_operation_limits,
                storage_reservations,
            ],
        ),
    }


def grade_key_roster(proposals):
    """Map every prediction to its full physical grade identity before exposure."""
    from ..attacks import RULES

    require(type(proposals) is list, "invalid proposal list")
    by_key = {}
    proposal_ids = set()
    abstentions = []
    for proposal in proposals:
        fields = {
            "proposal_id",
            "phase",
            "mode",
            "query_id",
            "proposal_class",
            "donor_id",
            "rule",
            "view",
            "tree",
            "tree_digest",
            "abstention_reason",
            "source_id",
            "selector_digest",
            "environment_digest",
        }
        require(type(proposal) is dict and set(proposal) == fields, "invalid proposal")
        require(
            valid_id(proposal["proposal_id"]) and proposal["proposal_id"] not in proposal_ids,
            "duplicate proposal ID",
        )
        require(
            proposal["phase"] in ("7a", "7b")
            and proposal["mode"] in ("primary", "comparison")
            and proposal["proposal_class"]
            in (
                "individual_transfer",
                "self_restoration",
                "aggregate_rule",
                "strict_majority",
                "unique_plurality",
            ),
            "invalid proposal purpose",
        )
        require(
            valid_id(proposal["query_id"])
            and valid_id(proposal["view"])
            and valid_id(proposal["source_id"])
            and valid_id(proposal["selector_digest"])
            and valid_id(proposal["environment_digest"]),
            "invalid proposal identity",
        )
        require(
            proposal["donor_id"] is None or valid_id(proposal["donor_id"]),
            "invalid proposal donor",
        )
        require(
            proposal["rule"] is None or proposal["rule"] in RULES,
            "invalid inherited attack rule",
        )
        if proposal["proposal_class"] == "aggregate_rule":
            require(
                proposal["rule"] in RULES and proposal["donor_id"] is None,
                "invalid aggregate purpose",
            )
        elif proposal["proposal_class"] in ("strict_majority", "unique_plurality"):
            require(
                proposal["rule"] is None and proposal["donor_id"] is None,
                "invalid consensus purpose",
            )
        else:
            require(
                proposal["rule"] is None and valid_id(proposal["donor_id"]), "invalid pair purpose"
            )
        proposal_ids.add(proposal["proposal_id"])
        if proposal["tree"] is None:
            require(
                proposal["tree_digest"] is None
                and proposal["abstention_reason"]
                in {
                    "transfer_not_applicable",
                    "restoration_unavailable",
                    "aggregate_unavailable",
                    "no_strict_majority",
                    "no_unique_plurality",
                },
                "abstention lacks a reason",
            )
            expected_proposal_id = key(
                "proposal",
                [
                    proposal["phase"],
                    proposal["mode"],
                    proposal["query_id"],
                    proposal["proposal_class"],
                    proposal["donor_id"],
                    proposal["rule"],
                    proposal["view"],
                    None,
                    proposal["abstention_reason"],
                ],
            )
            need(expected_proposal_id == proposal["proposal_id"], "proposal identity mismatch")
            abstentions.append(
                [
                    proposal["proposal_id"],
                    proposal["phase"],
                    proposal["mode"],
                    proposal["query_id"],
                    proposal["proposal_class"],
                    proposal["donor_id"],
                    proposal["rule"],
                    proposal["view"],
                    proposal["abstention_reason"],
                ]
            )
            continue
        require(
            type(proposal["tree"]) is dict
            and proposal["tree"]
            and proposal["abstention_reason"] is None,
            "invalid proposal tree or abstention reason",
        )
        need(
            key("public-tree", proposal["tree"]) == proposal["tree_digest"],
            "prediction tree changed",
        )
        expected_proposal_id = key(
            "proposal",
            [
                proposal["phase"],
                proposal["mode"],
                proposal["query_id"],
                proposal["proposal_class"],
                proposal["donor_id"],
                proposal["rule"],
                proposal["view"],
                proposal["tree_digest"],
                None,
            ],
        )
        need(expected_proposal_id == proposal["proposal_id"], "proposal identity mismatch")
        purpose = [proposal["mode"], proposal["proposal_class"], proposal["rule"]]
        full_key = [
            proposal["phase"],
            proposal["query_id"],
            proposal["view"],
            proposal["tree_digest"],
            proposal["source_id"],
            proposal["selector_digest"],
            proposal["environment_digest"],
            purpose,
        ]
        digest_id = key("grade-key", full_key)
        entry = by_key.setdefault(digest_id, {"key": full_key, "proposal_ids": []})
        need(entry["key"] == full_key, "grade-key digest collision")
        entry["proposal_ids"].append(proposal["proposal_id"])
    ordered = [
        [grade_id, entry["key"], sorted(entry["proposal_ids"])]
        for grade_id, entry in sorted(by_key.items())
    ]
    return {
        "grade_keys": ordered,
        "proposal_ids": sorted(proposal_ids),
        "proposal_root": key("grade-proposals", sorted(proposal_ids)),
        "grade_key_root": key("grade-key-roster", ordered),
        "physical_receipts": 2 * len(ordered),
        "abstentions": sorted(abstentions),
    }


def _validate_signed_grade_roster(grade_keys, proposal_ids, abstentions):
    from ..attacks import RULES

    require(type(grade_keys) is list, "invalid signed grade-key roster")
    require(
        type(proposal_ids) is list
        and proposal_ids == sorted(set(proposal_ids))
        and all(valid_id(item) for item in proposal_ids),
        "invalid signed proposal roster",
    )
    reason_by_class = {
        "individual_transfer": "transfer_not_applicable",
        "self_restoration": "restoration_unavailable",
        "aggregate_rule": "aggregate_unavailable",
        "strict_majority": "no_strict_majority",
        "unique_plurality": "no_unique_plurality",
    }
    require(type(abstentions) is list, "invalid signed abstention roster")
    abstention_ids = []
    for row in abstentions:
        require(
            type(row) is list
            and len(row) == 9
            and valid_id(row[0])
            and row[1] in ("7a", "7b")
            and row[2] in ("primary", "comparison")
            and valid_id(row[3])
            and row[4] in reason_by_class
            and (row[5] is None or valid_id(row[5]))
            and (row[6] is None or type(row[6]) is str)
            and valid_id(row[7])
            and row[8] == reason_by_class[row[4]],
            "invalid signed abstention",
        )
        need(
            key("proposal", [*row[1:8], None, row[8]]) == row[0],
            "abstention identity mismatch",
        )
        if row[4] == "aggregate_rule":
            require(row[5] is None and row[6] in RULES, "invalid aggregate abstention")
        elif row[4] in ("strict_majority", "unique_plurality"):
            require(row[5] is None and row[6] is None, "invalid consensus abstention")
        else:
            require(valid_id(row[5]) and row[6] is None, "invalid pair abstention")
        abstention_ids.append(row[0])
    require(abstention_ids == sorted(set(abstention_ids)), "abstentions not canonical")
    previous = None
    assigned = []
    for row in grade_keys:
        require(type(row) is list and len(row) == 3, "invalid signed grade-key row")
        grade_id, full_key, ids = row
        require(valid_id(grade_id), "invalid grade-key ID")
        require(type(full_key) is list and len(full_key) == 8, "invalid full grade key")
        (
            phase,
            query_id,
            view,
            tree_digest,
            source_id,
            selector_digest,
            environment_digest,
            purpose,
        ) = full_key
        require(phase in ("7a", "7b"), "invalid grade phase")
        require(
            all(
                valid_id(value)
                for value in (
                    query_id,
                    view,
                    tree_digest,
                    source_id,
                    selector_digest,
                    environment_digest,
                )
            ),
            "invalid full grade identity",
        )
        require(
            type(purpose) is list
            and len(purpose) == 3
            and purpose[0] in ("primary", "comparison")
            and type(purpose[1]) is str
            and bool(purpose[1]),
            "invalid grade purpose",
        )
        need(key("grade-key", full_key) == grade_id, "grade-key digest mismatch")
        require(previous is None or previous < grade_id, "grade keys not canonical")
        previous = grade_id
        require(
            type(ids) is list and ids and ids == sorted(set(ids)) and all(valid_id(i) for i in ids),
            "invalid proposal aliases",
        )
        assigned.extend(ids)
    require(len(assigned) == len(set(assigned)), "proposal assigned to multiple grade keys")
    require(not set(assigned).intersection(abstention_ids), "proposal both graded and abstained")
    need(
        set(assigned).union(abstention_ids) == set(proposal_ids),
        "proposal missing grade or explicit abstention",
    )


def make_grade_plan(run_id, roster, signer, sign):
    """Sign the exact blind dispatch plan; the plan contains no grade results."""
    require(valid_id(run_id) and valid_id(signer), "invalid grading plan identity")
    require(
        type(roster) is dict
        and set(roster)
        == {
            "grade_keys",
            "proposal_ids",
            "proposal_root",
            "grade_key_root",
            "physical_receipts",
            "abstentions",
        },
        "invalid grade roster",
    )
    _validate_signed_grade_roster(
        roster["grade_keys"], roster["proposal_ids"], roster["abstentions"]
    )
    need(
        key("grade-proposals", roster["proposal_ids"]) == roster["proposal_root"],
        "proposal root mismatch",
    )
    need(
        key("grade-key-roster", roster["grade_keys"]) == roster["grade_key_root"],
        "grade-key root mismatch",
    )
    need(roster["physical_receipts"] == 2 * len(roster["grade_keys"]), "receipt count mismatch")
    unsigned = {
        "run_id": run_id,
        "grade_keys": roster["grade_keys"],
        "proposal_ids": roster["proposal_ids"],
        "proposal_root": roster["proposal_root"],
        "grade_key_root": roster["grade_key_root"],
        "physical_receipts": roster["physical_receipts"],
        "abstentions": roster["abstentions"],
        "signer_id": signer,
    }
    signature = sign(signer, key("grade-plan", unsigned))
    need(type(signature) is str and signature, "grade plan signature unavailable")
    return {
        **unsigned,
        "signature": signature,
        "plan_id": key("signed-grade-plan", [unsigned, signature]),
    }


def verify_grade_plan(plan, verify):
    fields = {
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
    require(type(plan) is dict and set(plan) == fields, "invalid grade plan")
    require(valid_id(plan["run_id"]) and valid_id(plan["signer_id"]), "invalid grade plan identity")
    require(
        type(plan["grade_keys"]) is list and type(plan["proposal_ids"]) is list,
        "invalid signed grade roster",
    )
    _validate_signed_grade_roster(plan["grade_keys"], plan["proposal_ids"], plan["abstentions"])
    need(
        key("grade-key-roster", plan["grade_keys"]) == plan["grade_key_root"],
        "signed grade-key roster changed",
    )
    need(
        key("grade-proposals", plan["proposal_ids"]) == plan["proposal_root"],
        "signed proposal roster changed",
    )
    need(plan["physical_receipts"] == 2 * len(plan["grade_keys"]), "signed receipt count mismatch")
    require(
        all(valid_id(plan[name]) for name in ("proposal_root", "grade_key_root")),
        "invalid grade roots",
    )
    require(
        type(plan["physical_receipts"]) is int and plan["physical_receipts"] >= 0,
        "invalid receipt count",
    )
    unsigned = {name: plan[name] for name in fields if name not in {"signature", "plan_id"}}
    need(type(plan["signature"]) is str and plan["signature"], "grade plan signature missing")
    need(
        verify(plan["signer_id"], key("grade-plan", unsigned), plan["signature"]),
        "grade plan signature invalid",
    )
    need(
        key("signed-grade-plan", [unsigned, plan["signature"]]) == plan["plan_id"],
        "grade plan changed",
    )
    return unsigned


def _validate_grade_receipts(plan, roster, receipts, verify_receipt):
    """Require authenticated receipts whose fixed verifier also resolves raw evidence."""
    require(callable(verify_receipt), "grade receipt verifier unavailable")
    require(type(receipts) is list, "invalid receipt roster")
    fields = {
        "grade_key",
        "receipt_id",
        "ordinal",
        "run_id",
        "plan_id",
        "signer_id",
        "source_receipt_id",
        "signature",
    }
    by_key = {}
    seen_ids, seen_sources = set(), set()
    grade_rows = {row[0]: row for row in roster["grade_keys"]}
    for receipt in receipts:
        require(type(receipt) is dict and set(receipt) == fields, "invalid grade receipt")
        require(
            all(
                valid_id(receipt[name])
                for name in (
                    "grade_key",
                    "receipt_id",
                    "run_id",
                    "plan_id",
                    "signer_id",
                    "source_receipt_id",
                )
            ),
            "invalid receipt identity",
        )
        require(
            type(receipt["ordinal"]) is int and receipt["ordinal"] in (1, 2),
            "invalid receipt order",
        )
        need(
            receipt["run_id"] == plan["run_id"] and receipt["plan_id"] == plan["plan_id"],
            "receipt plan binding mismatch",
        )
        need(
            receipt["grade_key"] in grade_rows
            and verify_receipt(receipt, grade_rows[receipt["grade_key"]], plan),
            "grade receipt evidence unavailable or invalid",
        )
        need(receipt["receipt_id"] not in seen_ids, "duplicate physical receipt")
        need(receipt["source_receipt_id"] not in seen_sources, "physical evidence reused")
        seen_ids.add(receipt["receipt_id"])
        seen_sources.add(receipt["source_receipt_id"])
        by_key.setdefault(receipt["grade_key"], []).append(receipt)
    expected_ids = [grade_id for grade_id, _full_key, _ids in roster["grade_keys"]]
    need(set(by_key) == set(expected_ids), "receipt grade keys differ from roster")
    need(
        all(
            len(by_key[grade_id]) == 2 and [row["ordinal"] for row in by_key[grade_id]] == [1, 2]
            for grade_id in expected_ids
        ),
        "two ordered receipts required",
    )
    need(
        [row["grade_key"] for row in receipts]
        == [grade_id for grade_id in expected_ids for _ in (1, 2)],
        "receipts are not in canonical roster order",
    )


def seal_grade_outcome(plan, roster, receipts, outcome, signer, sign, verify_plan, verify_receipt):
    """Bind two ordered, independently verified physical receipts after dispatch."""
    verify_grade_plan(plan, verify_plan)
    require(
        type(roster) is dict
        and set(roster)
        == {
            "grade_keys",
            "proposal_ids",
            "proposal_root",
            "grade_key_root",
            "physical_receipts",
            "abstentions",
        },
        "invalid grade roster",
    )
    need(
        key("grade-key-roster", roster["grade_keys"]) == roster["grade_key_root"]
        and roster["grade_key_root"] == plan["grade_key_root"]
        and roster["grade_keys"] == plan["grade_keys"]
        and roster["proposal_ids"] == plan["proposal_ids"]
        and roster["abstentions"] == plan["abstentions"]
        and key("grade-proposals", roster["proposal_ids"]) == plan["proposal_root"],
        "grade roster differs from signed plan",
    )
    need(
        roster["physical_receipts"] == 2 * len(roster["grade_keys"])
        and plan["physical_receipts"] == roster["physical_receipts"],
        "receipt count differs from signed roster",
    )
    require(valid_id(signer), "invalid outcome signer")
    _validate_grade_receipts(plan, roster, receipts, verify_receipt)
    require(type(outcome) is dict and outcome, "invalid grade outcome")
    body = {
        "run_id": plan["run_id"],
        "plan_id": plan["plan_id"],
        "receipt_root": key("grade-receipts", receipts),
        "outcome": outcome,
        "signer_id": signer,
    }
    signature = sign(signer, key("grade-outcome", body))
    need(type(signature) is str and signature, "grade outcome signature unavailable")
    return {
        **body,
        "signature": signature,
        "outcome_id": key("signed-grade-outcome", [body, signature]),
    }


def verify_grade_outcome(
    plan, roster, receipts, outcome_record, verify_plan, verify_outcome, verify_receipt
):
    """Cold-check outcome, plan, and physical receipts through a fixed evidence resolver."""
    verify_grade_plan(plan, verify_plan)
    require(
        type(roster) is dict
        and set(roster)
        == {
            "grade_keys",
            "proposal_ids",
            "proposal_root",
            "grade_key_root",
            "physical_receipts",
            "abstentions",
        },
        "invalid grade roster",
    )
    need(
        key("grade-key-roster", roster["grade_keys"]) == plan["grade_key_root"]
        and roster["grade_keys"] == plan["grade_keys"]
        and roster["proposal_ids"] == plan["proposal_ids"]
        and roster["abstentions"] == plan["abstentions"]
        and key("grade-proposals", roster["proposal_ids"]) == plan["proposal_root"]
        and roster["physical_receipts"] == plan["physical_receipts"],
        "grade roster differs from plan",
    )
    _validate_grade_receipts(plan, roster, receipts, verify_receipt)
    require(
        type(outcome_record) is dict
        and set(outcome_record)
        == {"run_id", "plan_id", "receipt_root", "outcome", "signer_id", "signature", "outcome_id"},
        "invalid grade outcome record",
    )
    need(
        outcome_record["run_id"] == plan["run_id"] and outcome_record["plan_id"] == plan["plan_id"],
        "grade outcome is for another plan",
    )
    need(
        outcome_record["receipt_root"] == key("grade-receipts", receipts),
        "grade outcome receipt root mismatch",
    )
    require(
        type(outcome_record["outcome"]) is dict and outcome_record["outcome"],
        "invalid grade result",
    )
    require(
        type(outcome_record["signature"]) is str and outcome_record["signature"],
        "missing outcome signature",
    )
    need(valid_id(outcome_record["signer_id"]), "invalid outcome signer")
    body = {
        name: outcome_record[name]
        for name in ("run_id", "plan_id", "receipt_root", "outcome", "signer_id")
    }
    need(
        verify_outcome(
            outcome_record["signer_id"], key("grade-outcome", body), outcome_record["signature"]
        ),
        "grade outcome signature invalid",
    )
    need(
        key("signed-grade-outcome", [body, outcome_record["signature"]])
        == outcome_record["outcome_id"],
        "grade outcome changed",
    )
    return body


def review_state(packet_digest, rubric_digest, attestations, verify, *, authors, operators, prior):
    """Require three fresh external 10/10 reviews on one immutable packet.

    This only changes the review state. It never authorizes publication, model
    execution, training, or spending.
    """
    require(valid_id(packet_digest) and valid_id(rubric_digest), "invalid review packet")
    require(type(attestations) is list and len(attestations) <= 3, "invalid review roster")
    excluded = set(authors) | set(operators) | set(prior)
    reviewers = set()
    for attestation in attestations:
        fields = {
            "reviewer_id",
            "review_role",
            "blind",
            "independent",
            "packet_digest",
            "rubric_digest",
            "row_scores",
            "findings",
            "signature",
        }
        require(type(attestation) is dict and set(attestation) == fields, "invalid review record")
        reviewer = attestation["reviewer_id"]
        require(valid_id(reviewer), "invalid reviewer identity")
        need(reviewer not in excluded and reviewer not in reviewers, "reviewer is not independent")
        require(attestation["review_role"] == "implementation", "invalid reviewer role")
        require(type(attestation["blind"]) is bool and attestation["blind"], "review was not blind")
        require(
            type(attestation["independent"]) is bool and attestation["independent"],
            "review was not independent",
        )
        need(
            attestation["packet_digest"] == packet_digest
            and attestation["rubric_digest"] == rubric_digest,
            "review packet changed",
        )
        scores = attestation["row_scores"]
        require(type(scores) is dict and set(scores) == _REVIEW_ROWS, "incomplete review scores")
        need(
            all(type(score) is int and score == 10 for score in scores.values()),
            "implementation review did not pass every row",
        )
        findings = attestation["findings"]
        require(type(findings) is list, "invalid review findings")
        finding_ids = set()
        for finding in findings:
            require(
                type(finding) is dict and set(finding) == {"finding_id", "resolved"},
                "invalid review finding",
            )
            require(valid_id(finding["finding_id"]), "invalid finding identity")
            require(type(finding["resolved"]) is bool, "invalid finding disposition")
            need(finding["finding_id"] not in finding_ids, "duplicate review finding")
            finding_ids.add(finding["finding_id"])
            need(finding["resolved"], "unresolved implementation finding")
        unsigned = {name: value for name, value in attestation.items() if name != "signature"}
        signature = attestation["signature"]
        require(type(signature) is str and signature, "missing reviewer signature")
        need(
            verify(reviewer, key("review-attestation", unsigned), signature),
            "review signature invalid",
        )
        reviewers.add(reviewer)
    if len(reviewers) < 3:
        return {"state": "review_pending", "reviewers": sorted(reviewers), "publication": "BLOCKED"}
    return {"state": "reviewed_10_of_10", "reviewers": sorted(reviewers), "publication": "BLOCKED"}
