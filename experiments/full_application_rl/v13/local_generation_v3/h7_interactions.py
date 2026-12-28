"""Bounded search over verified ancestry links for cross-module feature candidates."""

from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter
from itertools import islice, pairwise

from . import Reject, key, require
from .h7_discovery import MAX_STAGES, WINDOW, _basis

MAX_PER_END = 128


def _graph(index, links):
    earlier = defaultdict(dict)
    available = {}
    for link in links:
        i, j = link["indices"]
        require(i in index and j in index and i != j and i not in earlier[j], "invalid link")
        first, last = index[i], index[j]
        origin = first["origin"]
        distance = link["distance"]
        require(
            origin == last["origin"] == link["origin"]
            and first["revision"] == last["revision"]
            and first["fix"] != last["fix"]
            and type(distance) is int
            and 0 < distance <= WINDOW
            and link["basis"]
            and _basis(first, last) == link["basis"],
            "unverified ancestry or basis",
        )
        require(
            type(link["available"]) is bool
            and available.setdefault(origin, link["available"]) is link["available"],
            "mixed availability",
        )
        earlier[j][i] = distance
    try:
        tuple(TopologicalSorter(earlier).static_order())
    except CycleError as exc:
        raise Reject("cyclic history") from exc
    for i in set(earlier).union(*(set(e) for e in earlier.values())):
        row = index[i]
        functions = set(row["analysis"]["functions"])
        require(
            all(f.partition(":")[0] in row["production_paths"] for f in functions),
            "unbound function",
        )
        require(
            all(
                a in functions and b in functions and a != b
                for a, b in row["analysis"]["possible_calls"]
            ),
            "unbound call",
        )
    return {
        j: sorted(before, key=lambda i: (before[i], i)) for j, before in earlier.items()
    }, available


def _chains(graph, tail):
    # Nearest first, longest before prefixes. No dependence on SQLite row order or solver data.
    if len(tail) < MAX_STAGES:
        for i in graph.get(tail[0], ()):
            yield from _chains(graph, (i, *tail))
    if len(tail) >= 3:
        yield tail


def _profile(group, available):
    if not available:
        return "missing_history"
    if not all(r["changed_test_case_count"] or r["changed_test_assertion_count"] for r in group):
        return "no_case_or_assertion"
    if not all(set(a["test_paths"]) & set(b["test_paths"]) for a, b in pairwise(group)):
        return "different_native_suites"
    calls = set()
    functions = Counter()
    for row in group:
        functions.update(set(row["analysis"]["functions"]))
        calls.update(
            (a, b)
            for a, b in row["analysis"]["possible_calls"]
            if a.partition(":")[0] != b.partition(":")[0]
        )
    if not calls:
        return "no_cross_module_call"
    coupled = {name for edge in calls for name in edge if functions[name] > 1}
    if not coupled:
        return "call_disconnected_from_later_work"
    indices = [row["candidate_index"] for row in group]
    return dict(
        origin=group[0]["origin"],
        positions=indices,
        cross_module_calls=len(calls),
        revisited_endpoints=len(coupled),
        changed_functions=len(functions),
        distinct_suites=len({suite for r in group for suite in r["test_paths"]}),
        evidence=key(
            "h7-cross-module",
            [
                [r["task_id"] for r in group],
                [list(edge) for edge in sorted(calls)],
                sorted(coupled),
            ],
        ),
        verified=False,
    )


def screen(rows, links):
    index = {r["candidate_index"]: r for r in rows}
    require(len(index) == len(rows) and set(index) == set(range(1, len(index) + 1)), "position")
    graph, available = _graph(index, links)
    proposed = 0
    losses = []
    profiles = []
    truncated = []
    for end in sorted(graph):
        paths = list(islice(_chains(graph, (end,)), MAX_PER_END + 1))
        if len(paths) > MAX_PER_END:
            truncated.append(end)
        for ids in paths[:MAX_PER_END]:
            proposed += 1
            group = [index[i] for i in ids]
            result = _profile(group, available[group[0]["origin"]])
            if isinstance(result, str):
                losses.append(dict(positions=list(ids), reason=result))
            else:
                profiles.append(result)

    def priority(p):
        return (
            -p["revisited_endpoints"],
            -p["cross_module_calls"],
            -len(p["positions"]),
            -p["changed_functions"],
            p["positions"],
        )

    selected = []
    taken = set()
    shapes = set()
    starters = set()
    for profile in sorted(profiles, key=priority):
        ids = profile["positions"]
        shape = tuple(index[i]["shape"] for i in ids)
        starter = index[ids[0]]["starter_root"]
        if taken.intersection(ids):
            reason = "shared_change"
        elif starter in starters:
            reason = "same_starter"
        elif shape in shapes:
            reason = "same_edit_sequence"
        else:
            selected.append(profile)
            taken.update(ids)
            shapes.add(shape)
            starters.add(starter)
            continue
        losses.append(dict(positions=ids, reason=reason))
    return dict(
        proposed=proposed,
        excluded=dict(Counter(x["reason"] for x in losses)),
        dispositions=losses,
        truncated_endpoints=truncated,
        selected=selected,
        projects=dict(Counter(x["origin"] for x in selected)),
        admitted=0,
    )


def verify_endpoints(rows, chain):
    """Reject a profile whose restored endpoints or affected suites disagree."""
    require(
        len(rows) == len(chain["stages"]) and chain["starter_commit"] == rows[0]["parent"],
        "starter mismatch",
    )
    for row, stage in zip(rows, chain["stages"], strict=True):
        require(
            row["fix"] == stage["commit"]
            and row["parent"] == stage["parent"]
            and row["revision"] == chain["revision"]
            and row["source_id"] == chain["source_id"]
            and row["production_paths"] == stage["production_paths"]
            and set(row["test_paths"]) <= set(stage["native_changes"]),
            "endpoint mismatch",
        )


def interval(graph, start, end):
    """Bound the whole historical interval, not just commits with test changes."""
    result = []
    while end != start:
        parents = graph.get(end, [])
        require(
            len(parents) == 1 and len(result) < WINDOW and end not in result, "nonlinear history"
        )
        result.append(end)
        end = parents[0]
    require(result, "empty interval")
    return result[::-1]


def validate_span(edits, roots, targets, license_path):
    from .h7_feature import _production

    for changes in edits.values():
        for edit in changes:
            path = edit["path"]
            require(path != license_path, "license changed")
            if _production(path, roots):
                require(path in targets, "unrelated source in contiguous history")
                require(
                    edit["old_mode"] == edit["new_mode"] and edit["status"] == "M",
                    "source boundary changed",
                )


def contiguous(group, tests):
    """Restore whole endpoint trees including every intermediate production delta."""
    from ..history import _edits
    from ..local_generation import sources
    from . import h7_feature, h7_trials

    origin = group[0]["origin"]
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == origin)
    repo = sources.repo(origin)
    source = sources._read(spec)
    start = prev = group[0]["parent"]
    targets = {p for r in group for p in r["production_paths"]}
    spans = []
    for row in group:
        require(
            row["origin"] == origin and source.ancestry.get(row["fix"]) == [row["parent"]],
            "unregistered endpoint",
        )
        span = interval(source.ancestry, prev, row["fix"])
        spans.append(span)
        prev = row["fix"]
    edits = _edits(repo, [oid for span in spans for oid in span])
    validate_span(edits, spec["roots"], targets, spec["license"])
    base = h7_feature._snapshot(repo, start, spec, tests)
    stages = []
    seen = {h7_trials.tree(base["files"])}
    for row, span in zip(group, spans, strict=True):
        end = row["fix"]
        snap = h7_feature._snapshot(repo, end, spec, tests)
        current = h7_trials.tree(snap["files"])
        require(
            current not in seen
            and snap["modes"] == base["modes"]
            and snap["license"] == base["license"],
            "repeat or drift",
        )
        seen.add(current)
        paths = {edit["path"] for edit in edits[end]}
        require(set(row["test_paths"]) <= snap["native_files"].keys(), "missing suite")
        stages.append(
            dict(
                commit=end,
                parent=row["parent"],
                span=span,
                reference_files=snap["files"],
                native_files=snap["native_files"],
                production_paths=sorted(paths & targets),
                native_changes=sorted(paths & set(tests)),
            )
        )
    return dict(
        source_id=source.id,
        revision=spec["revision"],
        starter_commit=start,
        starter_files=base["files"],
        stages=stages,
    )
