"""Maximum matching by shortest augmenting paths, with no Python recursion."""

from collections import deque
from time import perf_counter

from ..randomness import digest
from ..schemas import AllocationPayload, OracleResult, TaskSpec


def maximum_matching(graph: AllocationPayload) -> dict[str, str]:
    fixed = dict(graph.fixed)
    used = set(fixed.values())
    left = [p for p in graph.projects if p not in fixed]
    right = [r for r in graph.resources if r not in used]
    index = {v: i for i, v in enumerate(right)}
    edges = dict(graph.eligibility)
    adj = [[index[v] for v in edges[p] if v in index] for p in left]
    n = len(left)
    mate = [-1] * n
    owner = [-1] * n
    inf = n + 1
    while True:
        dist = [0 if m == -1 else inf for m in mate]
        queue = deque(i for i, d in enumerate(dist) if d == 0)
        shortest = inf
        while queue:
            u = queue.popleft()
            if dist[u] >= shortest:
                continue
            for v in adj[u]:
                w = owner[v]
                if w == -1:
                    shortest = dist[u] + 1
                elif dist[w] == inf:
                    dist[w] = dist[u] + 1
                    queue.append(w)
        if shortest == inf:
            break

        # Each edge is examined at most once per DFS phase. A dead end
        # cannot participate in another shortest path in this phase.
        cursors = [iter(row) for row in adj]
        for root in range(n):
            if mate[root] != -1:
                continue
            stack = [root]
            while stack:
                u = stack[-1]
                for v in cursors[u]:
                    w = owner[v]
                    if w == -1 and dist[u] + 1 == shortest:
                        # The old mate of each child becomes its parent's new mate.
                        for x in reversed(stack):
                            owner[v] = x
                            mate[x], v = v, mate[x]
                        stack.clear()
                        break
                    if w != -1 and dist[w] == dist[u] + 1 and dist[w] < shortest:
                        stack.append(w)
                        break
                else:
                    dist[u] = inf
                    stack.pop()
    return fixed | {left[i]: right[v] for i, v in enumerate(mate) if v != -1}


class MatchingOracle:
    def solve(self, task: TaskSpec) -> OracleResult:
        start = perf_counter()
        solution = maximum_matching(task.payload)
        ok = len(solution) == len(task.payload.projects)
        return OracleResult(
            task_hash=task.task_hash,
            config_hash=digest({"capacity": 1}),
            status="feasible" if ok else "infeasible",
            solution=tuple(solution.items()) if ok else None,
            elapsed_s=perf_counter() - start,
            reason="full coverage" if ok else "maximum matching leaves projects unmatched",
        )
