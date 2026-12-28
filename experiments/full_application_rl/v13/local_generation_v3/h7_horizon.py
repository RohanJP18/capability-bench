"""Measure dependencies from reviewed omission controls and diagnose staged solver histories."""

from collections import Counter

from . import key, require, valid_id


def edges(proofs):
    """Called only after series.verify checks both full control sets and reference inventories."""
    n = len(proofs[0])
    require(len(proofs) == 2 and len(proofs[1]) == n and 2 <= n <= 5, "missing control round")
    seen = set()
    links = []
    for i in range(1, n):
        role = f"omit_{i}"
        previous = None
        for proof in proofs:
            require(role in proof[-1], "missing omission")
            control = proof[-1][role]
            run = control["run_id"]
            require(valid_id(run) and run not in seen, "reused omission")
            seen.add(run)
            failed = set(control["failed"])
            require(
                f"test_series_{i}.py::test_feature" in failed
                and (previous is None or failed == previous),
                "unconfirmed omission",
            )
            previous = failed
        for j in range(i + 1, n + 1):
            if f"test_series_{j}.py::test_joint" in previous:
                links.append((i, j))
    return tuple(links)


def depth(stages, links):
    require(
        type(stages) is int and 2 <= stages <= 5 and len(set(links)) == len(links),
        "invalid stage count or duplicate link",
    )
    lengths = [1] * (stages + 1)
    for earlier, later in sorted(links):
        require(
            type(earlier) is type(later) is int and 1 <= earlier < later <= stages,
            "invalid dependency",
        )
        lengths[later] = max(lengths[later], lengths[earlier] + 1)
    return max(lengths)


def select(cases, *, stages, min_depth, seed, count, coalesce=False):
    """Select by observed dependency shape independently of solver grades."""
    from .h7_trials import tree

    require(
        all(type(v) is int for v in (stages, min_depth, seed, count))
        and 3 <= stages <= 5
        and 1 <= min_depth <= stages
        and 0 <= seed < 2**63
        and 1 <= count <= 10000,
        "invalid generation parameters",
    )
    require(type(coalesce) is bool, "invalid grouping option")
    chosen = []
    excluded = Counter()
    families = Counter()
    starters = set()
    ids = set()
    shapes = Counter()
    for case in sorted(cases, key=lambda c: key("h7-selection", [seed, c.task_id])):
        require(valid_id(case.task_id) and case.task_id not in ids, "repeated case")
        ids.add(case.task_id)
        if case.dependencies is None:
            excluded["unmeasured"] += 1
            continue
        n = len(case.stages)
        length = depth(n, case.dependencies)
        shapes[f"{n}/{length}"] += 1
        if coalesce and n > stages:
            for target in range(stages, min_depth - 1, -1):
                variant = compile_case(case, stages=stages, dependency_depth=target)
                if variant is not None:
                    case, n, length = variant, stages, target
                    break
        if n != stages:
            excluded["stages"] += 1
        elif length < min_depth:
            excluded["depth"] += 1
        elif len(chosen) >= count:
            excluded["capacity"] += 1
        elif families[case.origin] >= 2:
            excluded["family_cap"] += 1
        elif (starter := tree(case.files)) in starters:
            excluded["duplicate_starter"] += 1
        else:
            starters.add(starter)
            families[case.origin] += 1
            chosen.append(case)
    return chosen, dict(
        requested=count,
        shortfall=count - len(chosen),
        selected=len(chosen),
        excluded=dict(excluded),
        stages_and_depth=dict(shapes),
        families=dict(families),
    )


def diagnostics(rows):
    """Separate final and uninterrupted success on previously validated staged records."""
    stages = [r for r in rows if r["plan"]["arm"] in ("C", "E")]
    scored = [r for r in stages if r["outcome"] in ("success", "semantic", "efficiency", "timeout")]
    first = Counter()
    recovered = 0
    for row in scored:
        failed = next((s for s in row["stages"] if s["outcome"] != "success"), None)
        if failed:
            first[str(failed["stage"])] += 1
            recovered += row["outcome"] == "success"
    return dict(
        scheduled_observed=len(stages),
        scored=len(scored),
        all_stages_passed=len(scored) - sum(first.values()),
        final_passed=sum(r["outcome"] == "success" for r in scored),
        first_failure=dict(first),
        recovered=recovered,
        regressed=sum(r["regressions"] > 0 for r in scored),
    )


def compile_case(case, *, stages, dependency_depth):
    """Group consecutive milestones. Each endpoint retains its original cumulative grader."""
    from dataclasses import replace
    from itertools import combinations

    from .h7_trials import tree

    require(
        type(stages) is type(dependency_depth) is int
        and 3 <= stages <= 5
        and 1 <= dependency_depth <= stages,
        "invalid shape",
    )
    n = len(case.stages)
    if case.dependencies is None or n < stages or case.cost or case.kind != "feature":
        return None
    original_depth = depth(n, case.dependencies)
    if n == stages:
        return case if original_depth == dependency_depth else None
    for prefix in combinations(range(1, n), stages - 1):
        boundaries = (*prefix, n)
        groups = {
            i: j
            for j, (a, b) in enumerate(zip((0, *prefix), boundaries, strict=True), 1)
            for i in range(a + 1, b + 1)
        }
        contracted = tuple(
            sorted({(groups[i], groups[j]) for i, j in case.dependencies if groups[i] != groups[j]})
        )
        if depth(stages, contracted) == dependency_depth:
            break
    else:
        return None
    requests = [
        "\n\n".join(case.stages[a:b]) for a, b in zip((0, *prefix), boundaries, strict=True)
    ]
    require("\n\n".join(requests) == "\n\n".join(case.stages), "changed feature contract")
    task_id = key(
        "h7-coalesced",
        [
            case.task_id,
            case.grader_id,
            tree(case.files),
            requests,
            list(boundaries),
            [list(x) for x in contracted],
        ],
    )

    def original(stage):
        require(type(stage) is int and 1 <= stage <= stages, "invalid boundary")
        return boundaries[stage - 1]

    def grade(stage, files, arm):
        require(arm == "C" or (arm == "B" and stage == stages), "unexpected presentation")
        return case.grade(original(stage), files, arm)

    class Binding:
        endpoints = boundaries

        def verify(self, stage, files, receipt):
            case.native_binding.verify(original(stage), files, receipt)

    return replace(
        case,
        files=dict(case.files),
        stages=requests,
        task_id=task_id,
        grader_id=key("h7-endpoint-map", [task_id, case.grader_id]),
        grade=grade,
        native_binding=Binding() if case.native_binding else None,
        dependencies=contracted,
    )
