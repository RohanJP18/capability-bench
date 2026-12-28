"""Normalize attributed guest evidence into an inverted behavior index."""

from collections import defaultdict

from . import require


def collect(events, inventory, tree):
    require(
        set(events) <= set(inventory) and len(set(inventory)) == len(inventory),
        "invalid trace inventory",
    )
    blocked = set()
    groups = defaultdict(list)
    users = defaultdict(set)
    lines = defaultdict(lambda: defaultdict(set))
    edges = defaultdict(set)
    observed = {}
    for node in sorted(inventory):
        group = node.partition("[")[0]
        groups[group].append(node)
        if "background" in events.get(node, {}):
            blocked.add(group)
        for phase, record in events.get(node, {}).items():
            require(phase in {"call", "setup", "teardown", "background"}, "unknown phase")
            for name, nums in record["lines"].items():
                path, line, _qualified = name.split(":", 2)
                require(
                    path in tree and int(line) > 0 and all(type(x) is int and x > 0 for x in nums),
                    "unbound function",
                )
                owner = group if phase == "call" and group not in blocked else "@fixture"
                users[name].add(owner)
                lines[name][owner].update(nums)
            if phase == "call":
                observed[node] = set(map(tuple, record["edges"]))
                edges[group].update(observed[node])
    return dict(
        observed=observed,
        blocked=blocked,
        groups=dict(groups),
        users=dict(users),
        lines=dict(lines),
        edges=edges,
    )
