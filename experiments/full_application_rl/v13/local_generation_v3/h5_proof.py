"""Offline H V5 evidence checks and development pilot selection.

Inputs are private, already collected observations. Their provenance, author independence,
test/tree hashes and workload calibration require external verification. These checks
establish consistency, never a signed rating, production budget or execution authority.
"""

from collections import Counter, defaultdict

from . import Hold, Reject, assembly, encode, key, need, valid_id
from .source_tasks import MAX_E2E_CANDIDATES_PER_SOURCE

_PROOF = {
    "classifier",
    "mechanism",
    "authors",
    "starter_root",
    "reference_root",
    "tests_root",
    "prior",
    "witnesses",
    "challenges",
    "isolates",
    "coupled",
    "masks",
    "alternative",
    "shortcuts",
    "performance",
}
_REQUIRED = {"fixtures", "input_classes", "criteria", "change_map"}
_OPTIONAL = {"invariants", "transitions", "transition_traces", "boundary_pairs"}
_OUTCOME = {
    "task_id",
    "run_id",
    "tree_root",
    "tests_root",
    "state",
    "exit_code",
    "elapsed_ns",
    "collected",
    "passed",
    "failed",
    "call_failures",
}
_CORE, _ADVANCED, _MECHANISMS = 6, 4, 3


def _fields(record, fields, label):
    need(type(record) is dict and record.keys() == fields, f"invalid {label} fields")


def _nodes(items, label):
    need(
        type(items) is list and all(type(s) is str and s.strip() == s and s for s in items),
        f"invalid {label} test IDs",
    )
    nodes = set(items)
    need(len(items) == len(nodes), f"duplicate {label} test ID")
    return nodes


def _classify(task_id, data):
    need(
        type(data) is dict and _REQUIRED <= data.keys() <= _REQUIRED | _OPTIONAL,
        "invalid R22 arguments",
    )
    result = assembly.classify_complexity(task_id, **data)
    # R22 accepts empty function lists for file-based evidence. Empty sets alone
    # cannot establish a dependency between distinct function boundaries.
    for node in data["change_map"].values():
        need(node["function_ids"] or node["file_paths"], "unlocated behavior")
        need(set(node["depends_on"]) <= data["change_map"].keys(), "unresolved dependency")
        if result["advanced_rule"] == "a":
            need(node["function_ids"], "missing dependency function")
    return result


def _inventory(proof):
    prior = _nodes(proof["prior"], "preservation")
    need(prior, "missing preservation tests")
    criteria = proof["classifier"]["criteria"]
    fixtures = {f["fixture_id"]: encode(f["values"]) for f in proof["classifier"]["fixtures"]}
    required = {(cid, fid) for cid, c in criteria.items() for fid in c["fixture_ids"]}
    inventory = set(prior)
    graded = set()
    public_fixtures = set()
    for panel in ("witnesses", "challenges"):
        mapping = proof[panel]
        need(type(mapping) is dict and mapping, f"missing {panel}")
        nodes = _nodes(list(mapping), panel)
        need(inventory.isdisjoint(nodes), "overlapping test panels")
        inventory.update(nodes)
        for pair in mapping.values():
            need(
                type(pair) is list
                and len(pair) == 2
                and all(map(valid_id, pair))
                and tuple(pair) in required,
                "ungraded test binding",
            )
            graded.add(tuple(pair))
            values = fixtures[pair[1]]
            if panel == "witnesses":
                public_fixtures.add(values)
            else:
                need(values not in public_fixtures, "reused challenge fixture")
    need(graded == required, "missing graded fixture")
    return inventory, prior


def _failures(row, extra, task_id, tests_root, inventory, prior, collected):
    """Reconcile actual calls, rejecting even one skip, setup error or uncollected test."""
    _fields(row, _OUTCOME | extra, "control")
    need(row["task_id"] == task_id and row["tests_root"] == tests_root, "control binding mismatch")
    need(valid_id(row["tree_root"]) and valid_id(row["run_id"]), "invalid control identity")
    need(type(row["elapsed_ns"]) is int and row["elapsed_ns"] > 0, "missing control duration")
    need(
        _nodes(row["collected"], "collected") == inventory and row["collected"] == collected,
        "changed test inventory",
    )
    passed = _nodes(row["passed"], "passed")
    failed = _nodes(row["failed"], "failed")
    need(_nodes(row["call_failures"], "call failures") == failed, "non-call test failure")
    need(passed.isdisjoint(failed) and passed | failed == inventory, "incomplete test outcomes")
    need(prior <= passed, "lost prior behavior")
    need(
        type(row["exit_code"]) is int
        and row["exit_code"] == int(bool(failed))
        and row["state"] == ("failed" if failed else "passed"),
        "inconsistent control exit",
    )
    return failed


def _timings(performance, challenges):
    _fields(
        performance,
        {"witness", "limit_ns", "reference_ns", "alternative_ns", "slow_ns", "slow"},
        "performance",
    )
    need(performance["witness"] in challenges, "unknown timed challenge")
    limit = performance["limit_ns"]
    need(type(limit) is int and limit > 0, "invalid time threshold")
    repeats = len(performance["reference_ns"])
    for field in ("reference_ns", "alternative_ns", "slow_ns"):
        samples = performance[field]
        need(
            type(samples) is list
            and len(samples) == repeats >= 2
            and all(type(n) is int and n > 0 for n in samples),
            "missing repeated measurements",
        )
        need(
            min(samples) > limit if field == "slow_ns" else max(samples) < limit,
            "inconclusive performance separation",
        )


def _controls(task_id, proof, rule):
    inventory, prior = _inventory(proof)
    isolates = proof["isolates"]
    nodes = _nodes(isolates, "isolation")
    need(1 <= len(nodes) <= 3 and nodes <= proof["witnesses"].keys(), "invalid repair units")
    full = (1 << len(nodes)) - 1
    masks = proof["masks"]
    need(type(masks) is list and len(masks) == full + 1, "incomplete mask roster")
    common = proof["coupled"]
    if common is not None:
        need(full > 1 and common in proof["challenges"], "invalid coupled endpoint")
    if rule == "a" and full > 1:
        need(common is not None, "dependency lacks a common failing endpoint")

    runs, trees = set(), set()

    def failures(row, *extra):
        failed = _failures(
            row, set(extra), task_id, proof["tests_root"], inventory, prior, masks[0]["collected"]
        )
        need(row["run_id"] not in runs and row["tree_root"] not in trees, "reused control")
        runs.add(row["run_id"])
        trees.add(row["tree_root"])
        return failed

    for mask, row in enumerate(masks):
        failed = failures(row, "mask")
        need(type(row["mask"]) is int and row["mask"] == mask, "missing or reordered mask")
        if mask == full:
            need(row["tree_root"] == proof["reference_root"] and not failed, "reference not clean")
            continue
        if mask == 0:
            need(row["tree_root"] == proof["starter_root"], "starter mismatch")
            need(failed.intersection(proof["challenges"]), "starter passed fresh challenges")
        missing = {node for i, node in enumerate(isolates) if not mask & (1 << i)}
        need(failed & nodes == missing, "repair units lack isolating failures")
        need(common is None or common in failed, "partial repair passed common endpoint")

    need(not failures(proof["alternative"]), "alternative failed")
    need(type(proof["shortcuts"]) is list and proof["shortcuts"], "missing shortcut controls")
    for row in proof["shortcuts"]:
        failed = failures(row, "witness")
        need(
            row["witness"] in proof["challenges"] and row["witness"] in failed,
            "shortcut lacks its designated failure",
        )
    performance = proof["performance"]
    if performance is not None:
        _timings(performance, proof["challenges"])
        need(not failures(performance["slow"]), "slow program is incorrect")


def assess(task_id, proof):
    """Assess one private JSON proof. Only the inherited classifier determines the tier.

    See _PROOF and _OUTCOME for the exact keys and test_h5_proof._row for an example.
    Use LG3 IDs for run, tree, mechanism component and author identities. Pass R22
    keyword arguments other than task_id in classifier. Separate the collected node
    IDs into prior tests and two maps (witnesses, challenges) to [criterion, fixture].

    The ordered isolates are upstream witness node IDs, one per repair bit. Masks
    include both endpoints, starter at zero and reference at all bits set. A coupled
    endpoint names a challenge failed by every partial repair, or null if unclaimed.
    Shortcuts name their own failed challenge in witness. Optional performance evidence
    compares repeated challenge timings in ns, independently of the policy deadline.
    """
    held = {
        "state": "held",
        "eligible": False,
        "diagnostic_only": True,
        "task_id": task_id if valid_id(task_id) else None,
        "tier": None,
        "seconds": None,
        "advanced_rule": None,
        "classification": None,
        "proof_root": None,
        "starter_root": None,
        "mechanism_id": None,
        "kind": None,
    }
    try:
        need(valid_id(task_id), "invalid task ID")
        need(proof is not None, "missing proof")
        _fields(proof, _PROOF, "proof")
        proof_root = key("h5-proof", [task_id, proof])
        need(
            all(valid_id(proof[k]) for k in ("starter_root", "reference_root", "tests_root")),
            "invalid frozen roots",
        )
        authors = proof["authors"]
        _fields(authors, {"reference", "alternative", "oracle", "blind"}, "authors")
        actors = [authors[k] for k in ("reference", "alternative", "oracle")]
        need(
            authors["blind"] is True and all(map(valid_id, actors)) and len(set(actors)) == 3,
            "missing independent authorship",
        )
        mechanism = proof["mechanism"]
        _fields(mechanism, {"rule", "operation", "failure"}, "mechanism")
        need(all(map(valid_id, mechanism.values())), "invalid canonical mechanism")
        classification = _classify(task_id, proof["classifier"])
        _controls(task_id, proof, classification["advanced_rule"])
    except (Hold, Reject) as exc:
        return dict(held, reason=str(exc))
    except (KeyError, TypeError, ValueError, IndexError, RecursionError, OverflowError):
        return dict(held, reason="malformed evidence")
    tier = classification["tier"]
    return {
        "state": "eligible",
        "eligible": True,
        "reason": None,
        "diagnostic_only": True,
        "task_id": task_id,
        "tier": tier,
        "seconds": assembly._expected_limits(tier)["seconds"],
        "advanced_rule": classification["advanced_rule"],
        "classification": classification,
        "proof_root": proof_root,
        "starter_root": proof["starter_root"],
        "mechanism_id": key("h5-mechanism", mechanism),
        "kind": "performance" if proof["performance"] is not None else "semantic",
    }


def _representatives(plans):
    """Keep the earliest prefixes that could improve a future three-mechanism quota.

    For one mechanism, any future suffix short of three labels excludes at most two
    choices. For two, a suffix can obstruct the earliest pair only if it uses one or
    both of its labels. Keep the earliest pair omitting each such label as well.
    Families already processed can never be used again, so substitutions are safe.
    """
    buckets = defaultdict(list)
    for state, positions in plans.items():
        buckets[(*state[:-1], min(_MECHANISMS, len(state[-1])))].append((positions, state))
    kept = {}
    for group, options in buckets.items():
        options.sort(key=lambda item: item[0])
        for positions, state in options[: 3 if group[-1] == 1 else 1]:
            kept[state] = positions
        if group[-1] == 2:
            for label in options[0][1][-1]:
                for positions, state in options[1:]:
                    if label not in state[-1]:
                        kept[state] = positions
                        break
    return kept


def _shortages(state):
    core, advanced, performance, semantic, labels = state
    return {
        "core": _CORE - core,
        "advanced": _ADVANCED - advanced,
        "advanced_mechanisms": max(0, _MECHANISMS - len(labels)),
        "performance": int(not performance),
        "semantic": int(not semantic),
    }


def _choose(families):
    """Maximize seats, then required coverage, then prefer earlier input positions."""
    plans = {(0, 0, False, False, frozenset()): ()}
    for options in families.values():
        updated = plans.copy()
        for position, row in options:
            for state, prefix in plans.items():
                core, advanced, performance, semantic, labels = state
                if row["tier"] == "core":
                    if core == _CORE:
                        continue
                    core += 1
                else:
                    if advanced == _ADVANCED:
                        continue
                    advanced += 1
                    performance |= row["kind"] == "performance"
                    semantic |= row["interacting_semantic"]
                    labels = labels | {row["mechanism_id"]}
                target = (core, advanced, performance, semantic, labels)
                proposal = tuple(sorted((*prefix, position)))
                if target not in updated or proposal < updated[target]:
                    updated[target] = proposal
        plans = _representatives(updated)

    def rank(item):
        state, positions = item
        return -len(positions), sum(_shortages(state).values()), positions

    state, positions = min(plans.items(), key=rank)
    return positions, _shortages(state)


def _conflicts(rows):
    """Quarantine contradictory family declarations before considering any proof."""
    splits, owners = defaultdict(set), defaultdict(set)
    for row in rows:
        if type(row) is not dict or not valid_id(row.get("family_id")):
            continue
        family = row["family_id"]
        split = row.get("split")
        splits[family].add(split if type(split) is str else None)
        proof = row.get("proof")
        starter = proof.get("starter_root") if type(proof) is dict else None
        for field, value in (("task", row.get("task_id")), ("starter", starter)):
            if valid_id(value):
                owners[field, value].add(family)
    blocked = {family for family, roles in splits.items() if len(roles) > 1}
    for group in owners.values():
        if len(group) > 1:
            blocked.update(group)
    return blocked


def _independent_families(rows, decisions):
    """Reject both claims to a reused execution, even across different control roles."""
    owners = {}
    for row, decision in zip(rows, decisions, strict=True):
        if not decision["eligible"]:
            continue
        proof = row["proof"]
        controls = [*proof["masks"], proof["alternative"], *proof["shortcuts"]]
        if proof["performance"] is not None:
            controls.append(proof["performance"]["slow"])
        for control in controls:
            first = owners.setdefault(control["run_id"], decision)
            if first is not decision:
                for claim in (first, decision):
                    claim.update(
                        eligible=False, reason="reused_control_run", tier=None, seconds=None
                    )
    families = defaultdict(list)
    for decision in decisions:
        if decision["eligible"]:
            families[decision["family_id"]].append((decision["candidate_index"], decision))
    return families


def select(rows):
    """Freeze a single development pilot from ordered, unfiltered proposals.

    Rows have exactly task_id, family_id, split and proof. Use null for missing
    evidence. No grades, schedules, production family seats or refill input.
    """
    need(type(rows) is list, "ordered candidate list required")
    blocked = _conflicts(rows)
    counts, seen = Counter(), set()
    decisions = []
    for index, row in enumerate(rows, 1):
        item = row if type(row) is dict else {}
        family, task = item.get("family_id"), item.get("task_id")
        decision = {
            "candidate_index": index,
            "family_id": family if valid_id(family) else None,
            "task_id": task if valid_id(task) else None,
            "split": item.get("split") if type(item.get("split")) is str else None,
            "selected": False,
            "eligible": False,
        }
        decisions.append(decision)
        if valid_id(family):
            counts[family] += 1
        if (
            item.keys() != {"family_id", "task_id", "split", "proof"}
            or not valid_id(family)
            or not valid_id(task)
        ):
            decision["reason"] = "invalid_candidate"
        elif decision["split"] != "dev":
            decision["reason"] = "outside_development"
        elif family in blocked:
            decision["reason"] = "family_conflict"
        elif counts[family] > MAX_E2E_CANDIDATES_PER_SOURCE:
            decision["reason"] = "family_attempt_cap"
        elif task in seen:
            decision["reason"] = "duplicate_task"
        else:
            seen.add(task)
            result = assess(task, item["proof"])
            decision.update(
                {
                    k: result[k]
                    for k in (
                        "eligible",
                        "reason",
                        "tier",
                        "advanced_rule",
                        "seconds",
                        "proof_root",
                        "starter_root",
                        "kind",
                        "mechanism_id",
                    )
                }
            )
            if result["eligible"]:
                decision["interacting_semantic"] = result["kind"] == "semantic" and (
                    item["proof"]["coupled"] is not None or result["advanced_rule"] in ("a", "c")
                )

    positions, shortages = _choose(_independent_families(rows, decisions))
    seats = []
    for index in positions:
        decision = decisions[index - 1]
        decision["selected"] = True
        seats.append(dict(decision, slot=len(seats) + 1))
    manifest = {
        "diagnostic_only": True,
        "state": "held" if any(shortages.values()) else "ready",
        "decisions": decisions,
        "seats": seats,
        "shortages": shortages,
        "refill_count": 0,
    }
    return dict(manifest, manifest_root=key("h5-development-pilot", manifest))
