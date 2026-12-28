"""Private H8 stage discovery. Never pass these manifests to a solver.

requirements maps clause ID to {change: patch digest, checks: {test: predicate digest}}.
Use a shared change for inseparable edits. Base witnesses have case, environment, starter,
reference and alternative digests, preserved checks, omissions {change: tree digest}
and interactions {joint test: {predicate: digest, events: [...]}}. Each event is a
requirement ID under "requirement" and lists "reads"/"writes" of observed value or
state IDs in that test. The final event consumes the input to the joint assertion.

Run every job in probes(req, base) once (two per control). Attach the resulting list
as runs, call discover, materialize each cumulative change set from the same starter,
then run boundaries(req, controls, trees). Attach trees and endpoints to controls
for schedule. A receipt contains request (exact executed job), nonce (digest), and
outcomes keyed by test. Values are "pass", {"assertion": failed predicate digest}
or {"unimplemented": omitted change digest}. The supervisor must bind actual
trees, changes, disclosures, assertions and executions to those records, including
the provenance of the observations. The ledger enforces global nonce uniqueness.
"""

from graphlib import TopologicalSorter

from . import Reject, encode, key, require, valid_id

_BASE = {
    "case",
    "starter",
    "environment",
    "reference",
    "alternative",
    "preserved",
    "omissions",
    "interactions",
}


def _record(row, fields):
    require(type(row) is dict and row.keys() == fields, "unexpected milestone record")


def _name(value):
    return type(value) is str and bool(value.strip())


def _checks(items):
    require(
        type(items) is dict and all(map(_name, items)) and all(map(valid_id, items.values())),
        "invalid check inventory",
    )


def _flow(events, requirements):
    require(type(events) is list and len(events) >= 2, "missing interaction")
    writers = {}
    involved = set()
    for event in events:
        _record(event, {"requirement", "reads", "writes"})
        target = event["requirement"]
        require(_name(target) and target in requirements, "unknown requirement")
        involved.add(target)
        for access in (event["reads"], event["writes"]):
            require(
                type(access) is list
                and all(map(_name, access))
                and len(set(access)) == len(access),
                "invalid data flow",
            )
        sources = {writers[v] for v in event["reads"] if v in writers} - {target}
        writers.update(dict.fromkeys(event["writes"], target))
    require(sources, "no observed predecessor for final assertion")
    return sources, target, involved


def _validate(req, base):
    _record(base, _BASE)
    require(type(req) is dict and len(req) >= 3 and all(map(_name, req)), "missing requirements")
    require(valid_id(base["case"]) and valid_id(base["environment"]), "missing binding")
    _checks(base["preserved"])
    checks = dict(base["preserved"])
    changes = set()
    for row in req.values():
        _record(row, {"change", "checks"})
        _checks(row["checks"])
        require(valid_id(row["change"]) and row["checks"], "missing change or local check")
        require(not checks.keys() & row["checks"].keys(), "shared local check")
        checks.update(row["checks"])
        changes.add(row["change"])
    omissions = base["omissions"]
    _record(omissions, changes)
    trees = [base["starter"], base["reference"], base["alternative"], *omissions.values()]
    require(
        len(changes) <= 12 and all(map(valid_id, trees)) and len(set(trees)) == len(trees),
        "invalid or repeated control tree",
    )
    interactions = base["interactions"]
    require(type(interactions) is dict and interactions, "missing joint checks")
    flows = {}
    for check, item in interactions.items():
        _record(item, {"events", "predicate"})
        require(_name(check) and check not in checks and valid_id(item["predicate"]), "joint check")
        flows[check] = _flow(item["events"], req)
        checks[check] = item["predicate"]
    require(len(set(checks.values())) == len(checks), "repeated assertion")
    return checks, flows


def _binding(req, base):
    try:
        return key("h8/v1/milestones", [req, base])
    except ValueError as exc:
        raise Reject("invalid milestone encoding") from exc


def _jobs(scope, role, tree, changes, disclosed, checks, stage=0, omitted=None):
    return [
        dict(
            scope=scope,
            role=role,
            tree=tree,
            changes=sorted(changes),
            stage=stage,
            disclosed=sorted(disclosed),
            checks=dict(sorted(checks.items())),
            isolated=True,
            instrumented=False,
            omitted=omitted,
            round=i,
        )
        for i in (1, 2)
    ]


def probes(requirements, witnesses):
    """Enumerate complete, independent and single-omission jobs before execution."""
    return _probes(requirements, witnesses)[0]


def _probes(requirements, witnesses):
    checks, flows = _validate(requirements, witnesses)
    scope = _binding(requirements, witnesses)
    changes = set(witnesses["omissions"])
    jobs = _jobs(scope, "reference", witnesses["reference"], changes, requirements, checks)
    jobs += _jobs(scope, "alternative", witnesses["alternative"], [], requirements, checks)
    for change, tree in sorted(witnesses["omissions"].items()):
        jobs += _jobs(
            scope, "omission", tree, changes - {change}, requirements, checks, omitted=change
        )
    return jobs, flows


def _verify(jobs, runs, seen):
    require(type(runs) is list and len(runs) == len(jobs), "incomplete rounds")
    pending = {encode(job) for job in jobs}
    by_tree = {}
    for run in runs:
        _record(run, {"request", "outcomes", "nonce"})
        job = run["request"]
        try:
            identity = encode(job)
        except ValueError as exc:
            raise Reject("invalid job") from exc
        require(identity in pending, "wrong job or duplicate round")
        pending.remove(identity)
        nonce = run["nonce"]
        require(valid_id(nonce) and nonce not in seen, "reused physical execution")
        seen.add(nonce)
        outcomes = run["outcomes"]
        _record(outcomes, job["checks"].keys())
        for test, outcome in outcomes.items():
            if outcome != "pass":
                require(job["role"] == "omission", "solution failed cumulative suite")
                require(
                    outcome == {"assertion": job["checks"][test]}
                    or outcome == {"unimplemented": job["omitted"]},
                    "unattributed behavioral failure",
                )
        require(by_tree.setdefault(job["tree"], outcomes) == outcomes, "unstable execution")
    return by_tree


def _edges(req, base, flows, outcomes):
    edges = []
    for change, tree in sorted(base["omissions"].items()):
        result = outcomes[tree]
        omitted = {r for r, row in req.items() if row["change"] == change}
        failed = {case for case, status in result.items() if status != "pass"}
        require(not failed.intersection(base["preserved"]), "neighbor regression")
        for name, row in req.items():
            require(
                bool(failed.intersection(row["checks"])) == (name in omitted),
                "omission did not isolate local behavior",
            )
        for check, (sources, target, involved) in sorted(flows.items()):
            if check in failed:
                require(involved & omitted, "unrelated joint failure")
            # A joint check must distinguish the successor too, even when
            # it uses a different spelling of a predecessor assertion.
            without_target = base["omissions"][req[target]["change"]]
            if (
                target not in omitted
                and result[check] != "pass"
                and "assertion" in result[check]
                and outcomes[without_target][check] != "pass"
            ):
                for source in sorted(sources & omitted):
                    edges.append(dict(source=source, target=target, check=check))
    return edges


def _collapse(req, evidence):
    # At most 12 distinct edits. Transitive closure gives mutual reachability,
    # including cycles introduced by grouping clauses sharing an implementation.
    change = {r: row["change"] for r, row in req.items()}
    reach = {c: {c} for c in change.values()}
    for edge in evidence:
        reach[change[edge["source"]]].add(change[edge["target"]])
    for via in reach:
        for targets in reach.values():
            if via in targets:
                targets.update(reach[via])
    first = {}
    for name in sorted(req):
        first.setdefault(change[name], name)
    root = {c: min(first[t] for t in targets if c in reach[t]) for c, targets in reach.items()}
    components = {r: [] for r in sorted(set(root.values()))}
    for name in sorted(req):
        components[root[change[name]]].append(name)
    parents = {r: set() for r in components}
    for edge in evidence:
        a, b = root[change[edge["source"]]], root[change[edge["target"]]]
        if a != b:
            parents[b].add(a)
    levels = {}
    for r in TopologicalSorter(parents).static_order():
        levels[r] = 1 + max((levels[p] for p in parents[r]), default=0)
    edges = sorted([p, r] for r in parents for p in parents[r])
    return components, edges, levels


def _plan(req, controls, seen):
    _record(controls, _BASE | {"runs"})
    base = {k: controls[k] for k in _BASE}
    jobs, flows = _probes(req, base)
    outcomes = _verify(jobs, controls["runs"], seen)
    evidence = _edges(req, base, flows, outcomes)
    components, edges, levels = _collapse(req, evidence)
    depth = max(levels.values())
    stages = []
    active = set()
    checks = dict(base["preserved"])
    if depth >= 3:
        for i in range(1, min(depth, 5) + 1):
            new = sorted(
                r for c, members in components.items() if min(levels[c], 5) == i for r in members
            )
            active.update(new)
            for r in new:
                checks.update(req[r]["checks"])
            for case, (_, _, involved) in flows.items():
                if involved <= active:
                    checks[case] = base["interactions"][case]["predicate"]
            stages.append(
                dict(
                    stage=i,
                    new=new,
                    cumulative=sorted(active),
                    changes=sorted({req[r]["change"] for r in active}),
                    checks=dict(sorted(checks.items())),
                )
            )
    return dict(
        scope=jobs[0]["scope"],
        edges=edges,
        evidence=evidence,
        components=components,
        depth=depth,
        stages=stages,
    )


def discover(requirements, witnesses):
    """Replay all controls. Empty stages means insufficient depth for C/E.

    edges use the first clause in each merged component, ready for h8_select.rank.
    evidence retains the actual uncollapsed omission witnesses.
    """
    return _plan(requirements, witnesses, set())


def _boundaries(plan, controls, trees):
    require(
        plan["stages"]
        and type(trees) is list
        and len(trees) == len(plan["stages"])
        and all(map(valid_id, trees))
        and len(set(trees)) == len(trees)
        and trees[-1] == controls["reference"]
        and controls["alternative"] not in trees
        and controls["starter"] not in trees,
        "unverified or unsupported boundaries",
    )
    jobs = []
    # Each edge must have a usable witness when its successor is introduced.
    root = {r: c for c, members in plan["components"].items() for r in members}
    available = {r: s["checks"] for s in plan["stages"] for r in s["new"]}
    covered = {
        (root[e["source"]], root[e["target"]])
        for e in plan["evidence"]
        if e["check"] in available[e["target"]]
    }
    require(all(tuple(edge) in covered for edge in plan["edges"]), "joint needs future stage")
    probes = sorted(controls["runs"], key=lambda run: run["nonce"])
    binding = key("h8/v1/endpoints", [plan, trees, probes])
    omissions = controls["omissions"]
    for stage, tree in zip(plan["stages"], trees, strict=True):
        missing = omissions.keys() - set(stage["changes"])
        if len(missing) == 1:
            require(tree == omissions[missing.pop()], "inconsistent omission tree")
        else:
            require(tree not in omissions.values(), "wrong omission tree")
        jobs += _jobs(
            binding,
            "endpoint",
            tree,
            stage["changes"],
            stage["cumulative"],
            stage["checks"],
            stage["stage"],
        )
    return jobs


def boundaries(requirements, witnesses, trees):
    """Bind newly materialized reference trees in stage order to cumulative jobs."""
    return _boundaries(discover(requirements, witnesses), witnesses, trees)


def schedule(requirements, witnesses):
    """Return verified stage boundaries only after replaying every physical run."""
    _record(witnesses, _BASE | {"runs", "trees", "endpoints"})
    controls = {k: witnesses[k] for k in _BASE | {"runs"}}
    seen = set()
    plan = _plan(requirements, controls, seen)
    trees = witnesses["trees"]
    jobs = _boundaries(plan, controls, trees)
    _verify(jobs, witnesses["endpoints"], seen)
    for stage, tree in zip(plan["stages"], trees, strict=True):
        stage["tree"] = tree
    return plan


def feature_prefixes(rows, proof):
    """Propose cumulative restorations from the verified whole-feature graph.

    This is an engineering diagnostic. A passing prefix does not prove state
    flow, independent milestone controls, or safe disclosure of later work.
    """
    apis = {row["id"]: row["api"] for row in rows}
    require(
        len(rows) == len(apis) == len(set(apis.values()))
        and set(apis) == set(proof["requirements"]),
        "ambiguous change mapping",
    )
    parents = {rid: set() for rid in apis}
    for source, target in proof["edges"]:
        require(source in parents and target in parents, "unknown dependency")
        parents[target].add(source)
    levels = {}
    for rid in TopologicalSorter(parents).static_order():
        levels[rid] = 1 + max((levels[parent] for parent in parents[rid]), default=0)
    depth = max(levels.values(), default=0)
    if depth < 3:
        return []
    return [
        sorted(apis[rid] for rid, level in levels.items() if min(5, level) <= stage)
        for stage in range(1, min(depth, 5) + 1)
    ]


def check_prefix(rows, active, retained, runs, previous):
    """After guest inventory and outcome validation, check cumulative behavior."""
    require(
        len(runs) == 2
        and runs[0]["nonce"]
        and runs[1]["nonce"]
        and runs[0]["nonce"] != runs[1]["nonce"],
        "two fresh boundary runs",
    )
    passing = set(runs[0]["passed"])
    failing = set(runs[0]["failed"])
    require(
        passing == set(runs[1]["passed"])
        and failing == set(runs[1]["failed"])
        and not passing & failing,
        "unstable boundary",
    )
    require(set(retained) | previous <= passing, "regression at boundary")
    for row in rows:
        direct = set(row["positive"])
        require(direct, "missing local behavior")
        if row["api"] in active:
            require(direct <= passing, "unsatisfied cumulative requirement")
        else:
            require(direct & failing, "undisclosed requirement already satisfied")
    if len(active) == len(rows):
        require(not failing, "incomplete final restoration")
    return passing
