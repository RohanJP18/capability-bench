"""Pure H8 nomination, equivalence and allocation over private, verified evidence.

The caller resolves control digests and normalized predicate IDs against the private
store. Never infer evidence from a name, changed line count or observed solver result.
"""

import ast
import io
import keyword
import tokenize
from collections import Counter, defaultdict
from fractions import Fraction
from graphlib import CycleError, TopologicalSorter

from . import Reject, key, require, valid_id

MECHANISMS = (
    "Concurrency and scheduling",
    "Atomicity and rollback",
    "Resource lifetime",
    "Incremental protocols",
    "Persistence and recovery",
    "Cache coherence",
    "Graph traversal and resolution",
    "Parsing and grammar",
    "Compatibility and dispatch",
    "Numerical or ordering boundaries",
    "Error propagation",
    "Algorithmic efficiency",
)
QUOTAS = {
    "calibration": dict(E=4, D=6, C=30, B=40),
    "confirmation": dict(E=2, D=2, C=6, B=10),
}
MAX_STATES = 1_000_000


def _name(x):
    return type(x) is str and bool(x.strip())


def _ids(items):
    require(type(items) is list and all(map(_name, items)), "expected evidence IDs")
    return set(items)


def _depth(requirements, edges):
    graph = {r: set() for r in requirements}
    require(type(edges) is list, "missing dependency evidence")
    for edge in edges:
        require(
            type(edge) is list and len(edge) == 2 and _ids(edge) <= requirements,
            "unknown dependency",
        )
        graph[edge[1]].add(edge[0])
    lengths = {}
    try:
        for r in TopologicalSorter(graph).static_order():
            lengths[r] = 1 + max((lengths[x] for x in graph[r]), default=0)
    except CycleError as exc:
        raise Reject("unmerged dependency cycle") from exc
    return max(lengths.values())


def rank(proof):
    """Use distinct, post-control facts. speed is [slow_ns, expert_ns] or null.

    edges are witnessed predecessor/successor IDs on the collapsed graph. joint
    lists requirements of the joint witness, modules its production modules.
    """
    require(type(proof) is dict and valid_id(proof.get("controls")), "missing control binding")
    timed = proof.get("performance_only")
    require(type(timed) is bool, "unknown feature kind")
    requirements = _ids(proof.get("requirements"))
    joint = _ids(proof.get("joint"))
    modules = _ids(proof.get("modules"))
    require(
        len(requirements) >= (2 if timed else 3) and joint <= requirements,
        "missing independent requirements",
    )
    require(
        (len(joint) >= 2 and modules) or (timed and not joint and not modules),
        "missing joint witness",
    )
    speed = proof.get("speed")
    gain = 0
    if speed is not None:
        require(
            type(speed) is list
            and len(speed) == 2
            and all(type(t) is int and t > 0 for t in speed),
            "invalid speed measurements",
        )
        slow, expert = speed
        gain = int(2 * slow >= 3 * expert) + int(slow >= 3 * expert)
    require(not timed or gain, "unverified bottleneck")
    depth = _depth(requirements, proof.get("edges"))
    transitions, boundaries, protected = (
        len(_ids(proof.get(k))) for k in ("transitions", "boundaries", "protected")
    )
    raw = dict(
        depth=depth,
        modules=len(modules),
        transitions=transitions,
        requirements=len(requirements),
        boundaries=boundaries,
        speed=speed,
        protected=protected,
    )
    signals = dict(
        depth=min(2, depth - 1),
        modules=max(0, min(2, len(modules) - 1)),
        transitions=min(2, transitions),
        requirements=int(len(requirements) >= 3) + int(len(requirements) >= 5),
        boundaries=min(2, boundaries),
        speed=gain,
        protected=int(protected >= 1) + int(protected >= 3),
    )
    score = sum(signals.values())
    threshold = 5 if timed else 7
    return dict(raw=raw, signals=signals, score=score, threshold=threshold, high=score >= threshold)


def _shingles(source):
    require(_name(source), "missing implementation")
    tokens = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            kind, value = token.type, token.string
            if kind in (tokenize.NL, tokenize.COMMENT, tokenize.ENDMARKER):
                continue
            if kind == tokenize.NAME and not (
                keyword.iskeyword(value) or keyword.issoftkeyword(value)
            ):
                value = "ID"
            elif kind in (tokenize.NUMBER, tokenize.STRING):
                value = type(ast.literal_eval(value)).__name__
            elif kind in (
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.FSTRING_MIDDLE,
            ):
                value = ""
            require(kind != tokenize.ERRORTOKEN, "unsupported implementation token")
            tokens.append((kind, value))
    except (SyntaxError, ValueError, tokenize.TokenError) as exc:
        raise Reject("invalid implementation") from exc
    require(len(tokens) >= 5, "insufficient implementation tokens")
    return {tuple(tokens[i : i + 5]) for i in range(len(tokens) - 4)}


def _similar(a, b):
    common = len(a & b)
    return 5 * common >= 4 * (len(a) + len(b) - common)


def lineages(proofs):
    """Collapse exact history, contract/behavior, span and near matches including exposures.

    spans are [path, inclusive start, inclusive end] in the same origin's coordinates.
    The smallest task ID names a closed component. Pass prior exposures in the same call.
    """
    require(
        type(proofs) is list and all(type(p) is dict and _name(p.get("id")) for p in proofs),
        "invalid lineage input",
    )
    parent = {p["id"]: p["id"] for p in proofs}
    require(len(parent) == len(proofs), "duplicate task")
    exact, facts = {}, {}
    intervals, postings = defaultdict(list), defaultdict(list)
    pairs = pruned = 0

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def merge(a, b):
        a, b = root(a), root(b)
        parent[max(a, b)] = min(a, b)

    for p in sorted(proofs, key=lambda row: row["id"]):
        task = p["id"]
        require(p.get("truncated", False) is False, "truncated comparison")
        require(
            type(p.get("exposed")) is bool
            and all(_name(p.get(k)) for k in ("family", "contract", "behavior")),
            "missing lineage evidence",
        )
        for h in _ids(p.get("history")):
            merge(task, exact.setdefault(("history", h), task))
        merge(task, exact.setdefault(("pair", p["contract"], p["behavior"]), task))
        require(type(p.get("spans")) is list and p["spans"], "missing spans")
        for span in p["spans"]:
            require(
                type(span) is list
                and len(span) == 3
                and _name(span[0])
                and type(span[1]) is type(span[2]) is int
                and 0 <= span[1] <= span[2],
                "invalid span",
            )
            intervals[p["family"], span[0]].append((span[1], span[2], task))
        predicates = _ids(p.get("predicates"))
        require(predicates, "missing predicates")
        shingles = _shingles(p.get("implementation"))
        facts[task] = (predicates, shingles)
        for other in {x for name in predicates for x in postings[name]}:
            before, tokens = facts[other]
            if any(
                5 * min(len(a), len(b)) < 4 * max(len(a), len(b))
                for a, b in ((before, predicates), (tokens, shingles))
            ):
                pruned += 1
                continue
            pairs += 1
            if _similar(before, predicates) and _similar(tokens, shingles):
                merge(other, task)
        for name in predicates:
            postings[name].append(task)

    # The interval with the furthest endpoint witnesses every overlap in a run.
    for spans in intervals.values():
        ordered = iter(sorted(spans))
        _, end, owner = next(ordered)
        for lo, hi, task in ordered:
            if lo <= end:
                merge(owner, task)
            if hi > end:
                end, owner = hi, task

    by_id = {x: root(x) for x in sorted(parent)}
    groups = {}
    for task, group in by_id.items():
        groups.setdefault(group, []).append(task)
    exposed = sorted({by_id[p["id"]] for p in proofs if p["exposed"]})
    return dict(
        raw=len(parent),
        unique=len(groups),
        by_id=by_id,
        groups=groups,
        exposed=exposed,
        pairs=pairs,
        pruned=pruned,
    )


def dominant(witnesses):
    """Map supported labels to {test, control} IDs from admitted negative controls."""
    require(
        type(witnesses) is dict and witnesses and witnesses.keys() <= set(MECHANISMS),
        "unknown or missing mechanism",
    )
    for row in witnesses.values():
        require(
            type(row) is dict and _name(row.get("test")) and _name(row.get("control")),
            "missing mechanism evidence",
        )
    return next(name for name in MECHANISMS if name in witnesses)


def validate_task(task):
    """Check a candidate's final score and supported presentations before allocation."""
    require(
        type(task) is dict
        and all(_name(task.get(k)) for k in ("id", "family", "lineage", "phase")),
        "missing task identity",
    )
    require(task.get("mechanism") == dominant(task.get("witnesses")), "wrong dominant mechanism")
    result = rank(task.get("proof"))
    require(type(task.get("score")) is int and task["score"] == result["score"], "stale score")
    arms = _ids(task.get("arms"))
    require(
        arms
        and len(arms) == len(task["arms"])
        and arms <= set("BCDE")
        and (arms == {"D"} if task["proof"]["performance_only"] else "D" not in arms),
        "unsupported presentation",
    )
    n = task.get("stages")
    require(
        type(n) is int
        and (3 <= n <= 5 and result["raw"]["depth"] >= 3 if arms & {"C", "E"} else n == 1),
        "unsupported stages",
    )
    require("E" not in arms or result["signals"]["speed"], "missing cost signal")
    require(type(task.get("exposed", False)) is bool, "unknown exposure")
    return result["high"]


def check_roster(tasks, phase, prior_mechanisms=()):
    """Recheck a frozen primary roster without making replacements."""
    require(phase in QUOTAS and type(tasks) is list, "unknown split")
    quotas = QUOTAS[phase]
    n = sum(quotas.values())
    for task in tasks:
        require(
            validate_task(task)
            and task["phase"] == phase
            and not task.get("exposed")
            and task.get("arm") in task["arms"],
            "ineligible assignment",
        )
    require(
        all(len({t[k] for t in tasks}) == n for k in ("id", "lineage"))
        and Counter(t["arm"] for t in tasks) == quotas,
        "wrong allocation",
    )
    families = Counter(t["family"] for t in tasks)
    mechanisms = Counter(t["mechanism"] for t in tasks)
    require(
        len(families) >= 10
        and max(families.values()) <= n // 10
        and len(mechanisms) >= (8 if phase == "calibration" else 5)
        and max(mechanisms.values()) <= n // 5,
        "diversity deficit",
    )
    if prior_mechanisms:
        require(len(set(mechanisms) | set(prior_mechanisms)) >= 10, "combined mechanism deficit")


def select(pool, split, policy):
    """Most constrained arm first. Enumerate combinations once per arm, never permutations."""
    require(
        type(pool) is list
        and split in QUOTAS
        and type(policy) is dict
        and type(policy.get("seed")) is int,
        "invalid selection policy",
    )
    limit = policy.get("max_states", MAX_STATES)
    require(type(limit) is int and 1 <= limit <= MAX_STATES, "invalid state limit")
    previous = _ids(policy.get("prior_mechanisms", []))
    require(
        previous <= set(MECHANISMS) and (not previous or split == "confirmation"),
        "invalid prior mechanisms",
    )
    blocked = _ids(policy.get("excluded_lineages", []))
    excluded = _ids(policy.get("excluded_families", []))
    blocked.update(t.get("lineage") for t in pool if type(t) is dict and t.get("exposed"))
    tasks, ids, rejected = [], set(), {}
    for t in pool:
        high = validate_task(t)
        require(t["id"] not in ids, "repeated candidate")
        ids.add(t["id"])
        if t["phase"] != split or t["family"] in excluded:
            rejected[t["id"]] = "split"
        elif t["lineage"] in blocked or t.get("exposed"):
            rejected[t["id"]] = "exposed"
        elif not high:
            rejected[t["id"]] = "low"
        else:
            tasks.append(t)

    quotas = QUOTAS[split]
    n = sum(quotas.values())
    minimum = 8 if split == "calibration" else 5
    tasks.sort(key=lambda t: (-t["score"], key("h8/v1/tie", [policy["seed"], t["id"]])))
    indices = {arm: [i for i, t in enumerate(tasks) if arm in t["arms"]] for arm in quotas}
    remaining, start = quotas.copy(), dict.fromkeys(quotas, 0)
    used, chosen = set(), []
    families, mechanisms = Counter(), Counter()
    states = pruned = 0
    capped = False

    def feasible(available, left):
        # Upper bounds deliberately relax interactions. Only prune proven deficits.
        possible = {i for options in available.values() for i in options}
        if len({tasks[i]["lineage"] for i in possible}) < left:
            return False
        for field, counts, cap, distinct in (
            ("family", families, n // 10, 10),
            ("mechanism", mechanisms, n // 5, minimum),
        ):
            supply = Counter(tasks[i][field] for i in possible)
            if len(counts) + min(left, len(supply.keys() - counts.keys())) < distinct:
                return False
            if sum(min(v, cap - counts[k]) for k, v in supply.items()) < left:
                return False
            if field == "mechanism" and previous:
                combined = previous | counts.keys()
                if len(combined) + min(left, len(supply.keys() - combined)) < 10:
                    return False
        return True

    def search():
        nonlocal states, capped, pruned
        if states == limit:
            capped = True
            return False
        states += 1
        if len(chosen) == n:
            return len(mechanisms) >= minimum and (
                not previous or len(previous | mechanisms.keys()) >= 10
            )
        options, ratios = {}, {}
        for arm, count in remaining.items():
            if not count:
                continue
            options[arm] = [
                i
                for i in indices[arm]
                if i >= start[arm]
                and tasks[i]["lineage"] not in used
                and families[tasks[i]["family"]] < n // 10
                and mechanisms[tasks[i]["mechanism"]] < n // 5
            ]
            supply = len({tasks[i]["lineage"] for i in options[arm]})
            if supply < count:
                pruned += 1
                return False
            ratios[arm] = Fraction(supply, count)
        if not feasible(options, n - len(chosen)):
            pruned += 1
            return False
        arm = min(ratios, key=ratios.get)
        old = start[arm]
        remaining[arm] -= 1
        for i in options[arm]:
            task = tasks[i]
            start[arm] = i + 1
            used.add(task["lineage"])
            chosen.append(task | {"arm": arm})
            families[task["family"]] += 1
            mechanisms[task["mechanism"]] += 1
            if search():
                return True
            for counts, field in ((families, "family"), (mechanisms, "mechanism")):
                counts[task[field]] -= 1
                if not counts[task[field]]:
                    del counts[task[field]]
            chosen.pop()
            used.remove(task["lineage"])
            if capped:
                break
        start[arm] = old
        remaining[arm] += 1
        return False

    found = search()
    if found:
        check_roster(chosen, split, previous)
    return dict(
        status="selected" if found else "capped" if capped else "infeasible",
        tasks=chosen,
        phase=split,
        seed=policy["seed"],
        states=states,
        pruned=pruned,
        eligible=len({t["lineage"] for t in tasks}),
        rejected=rejected,
        supply={a: len({tasks[i]["lineage"] for i in indices[a]}) for a in quotas},
    )
