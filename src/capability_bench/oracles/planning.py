"""Public data only. A node is the set of completed recipes encoded as bits."""

from collections import Counter, deque
from functools import cache


def solve(t, sample_limit=12):
    rows = list(t["recipes"].items())
    full = set(t["goals"])
    deltas = []
    for _, (take, give, _, _) in rows:
        delta = Counter(give)
        delta.subtract(take)
        deltas.append(delta)
    stock = {0: Counter(t["stock"])}
    goals = {0: set()}
    parent = {0: None}
    graph = {}
    queue = deque([0])
    wins = set()
    while queue:
        s = queue.popleft()
        graph[s] = []
        if goals[s] == full:
            wins.add(s)
            continue
        if s.bit_count() == t["budget"]:
            continue
        for i, (name, (take, _, need, award)) in enumerate(rows):
            if s >> i & 1 or (need and need not in goals[s]) or award in goals[s]:
                continue
            if not Counter(take) <= stock[s]:
                continue
            u = s | 1 << i
            graph[s].append((name, u))
            if u not in stock:
                if len(stock) >= 50000:
                    raise OverflowError("state limit")
                stock[u] = stock[s] + deltas[i]
                goals[u] = goals[s] | set(award)
                parent[u] = (s, name)
                queue.append(u)
    if not wins:
        return None

    def path(s):
        out = []
        while s:
            s, a = parent[s]
            out.append(a)
        return out[::-1]

    @cache
    def count(s):
        if not graph[s]:
            return (int(s in wins), 1, float(s in wins))
        parts = [count(u) for a, u in graph[s]]
        return (
            sum(v[0] for v in parts),
            sum(v[1] for v in parts),
            sum(v[2] for v in parts) / len(parts),
        )

    good, total, chance = count(0)

    def mixed(s):
        return 0 < sum(count(u)[0] > 0 for a, u in graph[s]) < len(graph[s])

    @cache
    def minimum(s, metric):
        if s in wins:
            return 0
        return int(mixed(s) if metric == "mixed" else len(graph[s]) > 1) + min(
            minimum(u, metric) for a, u in graph[s] if count(u)[0]
        )

    end = min(wins, key=lambda s: (s.bit_count(), s))

    # Include every distinct winning sequence up to a bounded sample size.
    def plans(s):
        if s in wins:
            yield []
        for a, u in graph[s]:
            if count(u)[0]:
                for tail in plans(u):
                    yield [a] + tail

    from itertools import islice

    plan = path(end)
    trace = []
    s = 0
    for name in plan:
        options = {a: count(u)[0] for a, u in graph[s]}
        trace.append(
            dict(
                stock="".join(sorted(stock[s].elements())),
                goals=sorted(goals[s]),
                choose=name,
                winning_suffixes=options,
            )
        )
        s = dict(graph[s])[name]
    edges = sum(map(len, graph.values()))
    internal = sum(bool(v) for v in graph.values())
    lo, hi = 0.0, float(len(rows))
    through = sum(s.bit_count() <= len(plan) for s in graph)
    for _ in range(60):
        mid = (lo + hi) / 2
        if sum(mid**i for i in range(len(plan) + 1)) < through:
            lo = mid
        else:
            hi = mid
    return dict(
        effective_branch=hi,
        unreachable=sorted(set(t["recipes"]) - {a for v in graph.values() for a, u in v}),
        optimal=plan,
        horizon=len(plan),
        slack=t["budget"] - len(plan),
        states=len(graph),
        edges=edges,
        mean_branch=edges / internal,
        live_branch=sum(bool(count(u)[0]) for v in graph.values() for _, u in v)
        / sum(bool(v) and bool(count(s)[0]) for s, v in graph.items()),
        mixed_min=minimum(0, "mixed"),
        choice_min=minimum(0, "choice"),
        dead=sum(not count(s)[0] for s in graph),
        early_dead=sum(not count(s)[0] and s.bit_count() < t["budget"] for s in graph),
        winning=good,
        terminal=total,
        density=good / total,
        random_success=chance,
        trace=trace,
        sample=list(islice(plans(0), sample_limit)),
    )
