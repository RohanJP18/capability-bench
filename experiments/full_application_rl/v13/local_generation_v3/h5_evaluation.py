"""Convert actual control observations into the existing R22 finite evidence format."""

import ast

from . import h5_proof, key, need
from .h5_validation import BLIND, STAGE, behavior_digest
from .source_tasks import _has_failure_witness


def _normalize(reference, runs):
    # Some upstream suites skip unavailable platform implementations. Preserve the
    # entire native collection and require identical non-executed cases on every run.
    # Only tests with real call results can enter the graded panel.
    active = set(reference["passed"])
    skipped = sorted(set(reference["collected"]) - active)
    need(not any(n.startswith((BLIND, STAGE)) for n in skipped), "skipped contract test")
    for row in runs.values():
        need(
            row["collected"] == reference["collected"]
            and sorted(row["passed"] + row["failed"]) == sorted(active),
            "coverage drift",
        )
    return {
        name: dict({k: v for k, v in run.items() if k != "output"}, collected=sorted(active))
        for name, run in runs.items()
    }, skipped


def _inputs(task, checks, nodes):
    modules = {}
    inputs = {}
    for node in sorted(nodes):
        # A parametrized test ID may itself contain "::", for example an IPv6 address.
        qualified, _, parameter = node.partition("[")
        path, *parts = qualified.split("::")
        if path not in modules:
            data = checks[path] if path in checks else task["starter_files"][path]
            modules[path] = ast.parse(data)
        scope = modules[path]
        for name in parts:
            scope = next((x for x in scope.body if getattr(x, "name", None) == name), None)
            need(
                isinstance(scope, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)),
                "cannot identify collected test body",
            )
        # Exclude names, locations and comments, retain literals, invocation and parameters.
        inputs[node] = key("h5-input", [ast.dump(x) for x in scope.body] + [parameter])
    return inputs


def _classifier(task, design, runs, isolates, witnesses, challenges, checks):
    """Fixtures record starter observations. A paired test vector is one fixture."""
    tid = task["task_id"]
    stages = design["stages"]
    targets = [key("h5-effect", [tid, stage["effect"]]) for stage in stages] or [
        key("h5-effect", tid)
    ]
    field = key("h5-applicable", tid)
    enabled = dict(op="eq", field=field, value=True)
    values = {}
    binding = {}
    failing = set(runs["mask0"]["failed"])
    inputs = _inputs(task, checks, witnesses | challenges)
    need(
        {inputs[n] for n in witnesses}.isdisjoint(inputs[n] for n in challenges),
        "reused test body and parameters",
    )
    for node in sorted(witnesses | challenges):
        stage = 0
        vector = node
        if node in isolates:
            stage = isolates.index(node)
            if len(stages) == 2:
                vector = "paired producer and consumer"
        if len(stages) == 3 and node.startswith(STAGE + "::"):
            prefix, index = node.rsplit("_", 1)
            stage = next(
                i
                for i, s in enumerate(stages)
                if prefix == STAGE + "::" + s["test"].rsplit("_", 1)[0]
            )
            vector = "country-case-" + index
        fid = key("h5-fixture", [tid, runs["mask0"]["tests_root"], vector])
        obs = values.setdefault(fid, {field: True})
        obs[key("h5-input-program", stage)] = inputs[node]
        target = targets[stage]
        need(target not in obs, "duplicate observation")
        obs[target] = node not in failing
        binding[node] = (stage, fid)
    ids = sorted(values)
    group = key("input-class", [tid, enabled, ids])
    criteria, changes, criterion_ids = {}, {}, []
    for index, target in enumerate(targets):
        sample = sorted(fid for fid, obs in values.items() if target in obs)
        linked = len(stages) == 2 and index == 1
        # The shared observation contains both stages. Other checks of the consumer
        # need only its postcondition, so use a common precondition on the panel.
        if linked:
            for fid in sample:
                need(targets[0] in values[fid], "missing producer observation")
        pre = dict(op="eq", field=targets[0], value=True) if linked else enabled
        post = dict(op="eq", field=target, value=True)
        cid = key("acceptance-criterion", [tid, target, pre, post, [group], sample])
        criteria[cid] = dict(
            observable_target=target,
            precondition=pre,
            expected_postcondition=post,
            input_class_ids=[group],
            fixture_ids=sample,
        )
        criterion_ids.append(cid)
        functions = [stages[index]["function"]] if stages else []
        paths = [stages[index]["path"]] if stages else task["source"]["production_paths"]
        produces = [target] if len(stages) == 2 and index == 0 else []
        consumes = [targets[0]] if linked else []
        depends = list(changes) if linked else []
        node_id = key("change-node", [tid, [cid], functions, paths, produces, consumes, depends])
        changes[node_id] = dict(
            criterion_ids=[cid],
            function_ids=functions,
            file_paths=paths,
            produces=produces,
            consumes=consumes,
            depends_on=depends,
        )
    classifier = dict(
        fixtures=[dict(fixture_id=i, values=values[i]) for i in ids],
        input_classes=[dict(input_class_id=group, predicate=enabled, fixture_ids=ids)],
        criteria=criteria,
        change_map=changes,
    )
    return classifier, {n: [criterion_ids[i], fid] for n, (i, fid) in binding.items()}


def compile_proof(task, spec, design, observations, authors, checks, timing=None):
    count = 1 << len(design["units"])
    reference = observations["mask" + str(count - 1)]
    starter = observations["mask0"]
    need(_has_failure_witness(task, reference, starter), "no native regression witness")
    runs, skipped = _normalize(reference, observations)
    inventory = set(reference["passed"])
    independent = {n for n in inventory if n.startswith(BLIND + "::")}
    need(independent.intersection(starter["failed"]), "starter passed blind challenges")
    need(not set(runs["alternative"]["failed"]), "invalid alternative")
    common = STAGE + "::" + design["effect_witness"] if design["effect_witness"] else None
    isolates = [STAGE + "::" + s["test"] for s in design["stages"]]
    if not isolates:
        isolates = [next(n for n in starter["failed"] if n.split("::")[0] in spec["test_paths"])]
    negative = runs["shortcut"]
    rejected = sorted(independent.intersection(negative["failed"]))
    need(rejected, "shortcut survived independent panel")
    challenges = independent | ({common} if common else set())
    # Ancillary upstream regressions are graded even when they are not isolators.
    witnesses = (
        {n for n in inventory if n.startswith(STAGE + "::")}
        | {n for r in runs.values() for n in r["failed"]}
    ) - challenges
    classifier, binding = _classifier(task, design, runs, isolates, witnesses, challenges, checks)
    performance = None
    if timing is not None:
        need(timing["passed"], "unresolved timing calibration")
        evidence = timing["evidence"]
        need(evidence["task_id"] == spec["task_id"], "speed control binding")
        performance = dict(
            witness=rejected[0],
            limit_ns=evidence["limit_ns_per_pair"] * evidence["pairs"],
            slow=runs["slow"],
        )
        for name in ("reference", "alternative", "slow"):
            row = evidence["controls"][name]
            tree = reference if name == "reference" else runs[name]
            need(tree["tree_root"] == row["tree_root"], "timing variant changed")
            performance[name + "_ns"] = row["timings"][-1]["samples_ns"]
    proof = dict(
        classifier=classifier,
        mechanism={k: key("h5-" + k, v) for k, v in spec["mechanism"].items()},
        authors=authors,
        starter_root=task["source"]["starter_root"],
        reference_root=task["source"]["reference_root"],
        tests_root=reference["tests_root"],
        prior=sorted(inventory - witnesses - challenges),
        witnesses={k: binding[k] for k in sorted(witnesses)},
        challenges={k: binding[k] for k in sorted(challenges)},
        isolates=isolates,
        coupled=common,
        masks=[dict(runs[f"mask{i}"], mask=i) for i in range(count)],
        alternative=runs["alternative"],
        shortcuts=[dict(negative, witness=rejected[0])],
        performance=performance,
    )
    decision = h5_proof.assess(spec["task_id"], proof)
    need(decision["eligible"], decision["reason"])
    return dict(
        proof=proof,
        skipped=skipped,
        observations={k: behavior_digest(r) for k, r in runs.items()},
        decision=decision,
    )
