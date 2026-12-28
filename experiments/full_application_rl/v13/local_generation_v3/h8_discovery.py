"""Bounded, deterministic test-first discovery. No historical chain required."""

from collections import defaultdict

from . import key


def nominate(index, policy):
    groups = index["groups"]
    symbols = defaultdict(set)
    selective = defaultdict(set)
    maximum = min(64, len(groups) // 2 if len(groups) >= 10 else 64)
    for name, owners in index["users"].items():
        for group in owners - {"@fixture"}:
            symbols[group].add(name)
            if len(owners) < len(groups) and len(owners) <= maximum and "@fixture" not in owners:
                selective[group].add(name)
    # Collapse aliases before growing neighborhoods. Unattributed or fixture-only
    # invocations can protect a span but never contribute a discovery seed.
    by_path = defaultdict(list)
    for owner in sorted(symbols.keys() - index.get("blocked", set())):
        footprint = (
            tuple((n, tuple(sorted(index["lines"][n][owner]))) for n in sorted(symbols[owner])),
            tuple(sorted(index["edges"][owner])),
        )
        by_path[footprint].append(owner)
    aliases = {owners[0]: set(owners) for owners in by_path.values()}
    leader = {name: anchor for anchor, names in aliases.items() for name in names}
    seen = set()
    # Consider connected groups before singletons. Collapse repeated groups.
    for grouped in (True, False):
        for anchor in sorted(aliases):
            base = selective[anchor]
            members = {anchor}
            if grouped and base:
                neighbors = set().union(*(index["users"][s] for s in base)) - {anchor}
                similar = []
                for other in sorted({leader[g] for g in neighbors if g in leader} - {anchor}):
                    common = base & selective[other]
                    shared_entry = any(
                        not x.rsplit(".", 1)[-1].split(":")[-1].startswith("_") for x in common
                    )
                    linked = any(
                        a in common and b in common
                        for a, b in index["edges"][anchor] & index["edges"][other]
                    )
                    if shared_entry or (len(common) >= 2 and linked):
                        similar.append((-len(common) / len(base | selective[other]), other))
                members.update(x for _, x in sorted(similar)[:7])
            members = set().union(*(aliases[g] for g in members))
            identity = tuple(sorted(members))
            if identity in seen:
                continue
            seen.add(identity)
            funcs = set().union(*(symbols[g] for g in members))
            exclusive = sorted(s for s in funcs if index["users"][s] <= members)
            targets = sorted(t for g in members for t in groups[g])
            yield dict(
                id=key("h8/v1/seed", [policy.get("family", ""), list(identity), sorted(funcs)]),
                groups=list(identity),
                targets=targets,
                exclusive=exclusive,
                shared=sorted(funcs - set(exclusive)),
            )


def neighbors(index, draft):
    """Nominate shared callees. A graph edge alone never counts as protection."""
    spans = {(s["path"], s["line"], s["name"]) for s in draft["spans"]}
    bodies = index["bodies"]
    changed = {n for n, v in bodies.items() if (v[0]["path"], v[0]["line"], v[0]["name"]) in spans}
    targets, peers = defaultdict(dict), defaultdict(dict)
    failed_nodes = set(draft["failed"])
    for test in sorted(draft["failed"] + draft["retained"]):
        failed = test in failed_nodes
        if test.partition("[")[0] in index.get("blocked", set()):
            continue
        for src, dep in sorted(index["observed"].get(test, ())):
            if dep not in bodies or dep in changed or dep == src or src not in bodies:
                continue
            owners = index["users"].get(dep, set())
            if not owners or "@fixture" in owners or len(owners) > 64:
                continue
            if failed and src in changed:
                targets[dep].setdefault(src, test)
            if (
                not failed
                and src not in changed
                and not bodies[src][0]["name"].split(".")[-1].startswith("_")
            ):
                peers[dep].setdefault(src, test)
    result = {}
    for dep in sorted(targets.keys() & peers.keys(), key=lambda d: (-len(peers[d]), d))[:3]:
        focus, affected = min(targets[dep].items())
        result[dep] = [
            dict(dependency=dep, source=focus, affected=affected, caller=caller, protected=test)
            for caller, test in sorted(peers[dep].items())
        ]
    return result


def witnessed(nominations, rows):
    """Bind direct sibling callers to two consistent guest omission outcomes."""
    from . import require

    require(
        len(rows) == 2
        and all(type(r["nonce"]) is str and r["nonce"] for r in rows)
        and rows[0]["nonce"] != rows[1]["nonce"],
        "missing fresh neighbor probes",
    )
    first = rows[0]["outcomes"]
    require(first == rows[1]["outcomes"], "unstable neighboring behavior")
    seen = set()
    result = []
    for n in nominations:
        if (
            first.get(n["affected"]) != "unimplemented"
            or first.get(n["protected"]) != "unimplemented"
        ):
            continue
        group = n["protected"].partition("[")[0]
        if group not in seen:
            seen.add(group)
            result.append(n)
    return result
