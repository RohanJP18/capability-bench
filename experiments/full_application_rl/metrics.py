"""Descriptive estimates on the frozen finite panel. No independence assumption."""

from collections import Counter, defaultdict
from statistics import median

from .replay import require


def rates(rows):
    n = len(rows)
    require(n and all(r["reward"] in (0, 1, None) for r in rows), "rewards")
    missing = sum(r["reward"] is None for r in rows)
    c = sum(r["reward"] == 1 for r in rows)
    m = n - missing
    return dict(
        issued=n,
        scored=m,
        solved=c,
        nulls=missing,
        completion=m / n,
        pass1=c / m if m else None,
        bounds=[c / n, (c + missing) / n],
    )


def repeats(rows):
    groups = defaultdict(dict)
    for r in rows:
        g = groups[r["policy"], r["task"]]
        require(r["draw"] not in g, "duplicate draw")
        g[r["draw"]] = r["reward"]
    require(all(set(g) == set(range(5)) for g in groups.values()), "group size")
    complete = [set(g.values()) for g in groups.values() if None not in g.values()]
    c = sum(1 in g for g in complete)
    n = len(complete)
    return dict(
        groups=len(groups),
        complete=n,
        solved=c,
        pass5=c / n if n else None,
        mixed=sum(g == {0, 1} for g in complete),
    )


def paired(a, b):
    def table(rows):
        return {(r["task"], r["draw"]): r["reward"] for r in rows}

    x, y = table(a), table(b)
    require(len(x) == len(a) == len(b) > 0 and x.keys() == y.keys(), "unpaired")
    obs = [v - y[k] for k, v in x.items() if v is not None and y[k] is not None]
    lo = sum((v or 0) - (1 if y[k] is None else y[k]) for k, v in x.items())
    hi = sum((1 if v is None else v) - (y[k] or 0) for k, v in x.items())
    return dict(
        complete_pairs=len(obs),
        wins=obs.count(1),
        losses=obs.count(-1),
        ties=obs.count(0),
        delta=sum(obs) / len(obs) if obs else None,
        bounds=[lo / len(x), hi / len(x)],
    )


def stratified(a, b):
    pooled = paired(a, b)
    families = sorted({r["family"] for r in a + b})
    pieces = {
        k: paired([r for r in a if r["family"] == k], [r for r in b if r["family"] == k])
        for k in families
    }
    deltas = [d["delta"] for d in pieces.values()]
    pooled["pooled_delta"] = pooled["delta"]
    pooled["delta"] = sum(deltas) / len(pieces) if None not in deltas else None
    pooled["bounds"] = [
        sum(d["bounds"][j] for d in pieces.values()) / len(pieces) for j in range(2)
    ]
    return dict(**pooled, by_family=pieces)


def describe(rows, multiple=False):
    status = Counter()
    cases = Counter()
    for r in rows:
        status.update(r["commands"])
        cases.update(r["transitions"] or {})
    out = dict(
        **rates(rows),
        actions=sum(status.values()),
        commands=dict(status),
        terminal=dict(Counter(r["terminal"] for r in rows)),
        outcomes=dict(Counter(r["outcome"] for r in rows)),
        generated=sum(r["tokens"] for r in rows),
        truncated=sum(r["truncated"] for r in rows),
        median_tokens=median(r["tokens"] for r in rows),
        read=sum(bool(r["files_read"]) for r in rows),
        distinct_reads=sum(len(r["files_read"]) for r in rows),
        targeted_reads=sum(bool(r["target_reads"]) for r in rows),
        targeted_edits=sum(bool(r["target_edits"]) for r in rows),
        edited=sum(bool(r["files_edited"]) for r in rows),
        changed=sum(bool(r["changed"]) for r in rows),
        all_targets_edited=sum(len(r["target_edits"]) == r["target_count"] for r in rows),
        tests=sum(r["public_tests"] for r in rows),
        public_executed=sum(r["public_executed"] for r in rows),
        tested=sum(r["public_executed"] > 0 for r in rows),
        shell_executed=sum(r["shell_executed"] for r in rows),
        invalid_repeats=sum(r["invalid_repeats"] for r in rows),
        repeated_invalid=sum(r["invalid_repeats"] > 0 for r in rows),
        submitted=sum(r["submitted"] for r in rows),
        submitted_changed=sum(r["submitted"] and bool(r["changed"]) for r in rows),
        panels=sum(r["transitions"] is not None for r in rows),
        case_transitions=dict(cases),
        exhausted=sum(
            r["terminal"] in {"token_limit", "turn_limit", "agent_deadline"} for r in rows
        ),
    )
    if multiple:
        out["repeats"] = repeats(rows)
        blocked = {(r["policy"], r["task"]) for r in rows if r["terminal"] == "agent_deadline"}
        out["deadline_free_mixed"] = repeats(
            [r for r in rows if (r["policy"], r["task"]) not in blocked]
        )["mixed"]
    return out


def timing(batches):
    rounds = [x for r in batches for x in r["timing"]]
    return dict(
        batches=len(batches),
        seconds=sum(r["elapsed"] for r in batches),
        median_batch=median(r["elapsed"] for r in batches),
        max_batch=max(r["elapsed"] for r in batches),
        recorded_generation=sum(x["generation"] for x in rounds),
        tools=sum(x["tools"] for x in rounds),
        peak_allocated=max(r["peak"] for r in batches),
    )


def summarize(rows, batches, pilot):
    def select(field, value):
        return [r for r in rows if r[field] == value]

    policies = sorted({r["policy"] for r in rows}, key=lambda k: (k != "base-0", k))
    families = sorted({r["family"] for r in rows})

    def group(col, key):
        return describe(select(col, key), pilot)

    comparisons = {}
    for i, policy in enumerate(policies):
        for other in policies[:i]:
            if pilot and other != "base-0":
                continue
            comparisons[policy + " minus " + other] = stratified(
                select("policy", policy), select("policy", other)
            )
    return dict(
        all=describe(rows, pilot),
        by_policy={k: group("policy", k) for k in policies},
        by_family={k: group("family", k) for k in families},
        cells={
            k: {
                fam: describe([r for r in select("policy", k) if r["family"] == fam], pilot)
                for fam in families
            }
            for k in policies
        },
        comparisons=comparisons,
        time=timing(batches),
    )
