"""Source opportunities. Link evidence is never evidence of solvability."""

from collections import Counter

from . import key, require

WINDOW = 12
MAX_STAGES = 5


def _prefix(rows):
    built = [r for r in rows if "rejection" not in r]
    return dict(
        attempts=len(rows),
        built=len(built),
        unique=len({r["starter_root"] for r in built}),
        shapes=len({r["shape"] for r in built}),
        rejected=len(rows) - len(built),
        projects=len({r["origin"] for r in rows}),
    )


def _basis(first, last):
    basis = []
    if set(first["issues"]) & set(last["issues"]):
        basis.append("issue")
    a, b = first["analysis"], last["analysis"]
    if set(a["functions"]) & set(b["functions"]):
        basis.append("symbol")
    if {tuple(x) for x in a["possible_calls"]} & {tuple(x) for x in b["possible_calls"]}:
        basis.append("call")
    if basis and set(first["test_paths"]) & set(last["test_paths"]):
        basis.append("test")
    return basis


def _walk(row, parents):
    origin = row["origin"]
    seen = {row["fix"]}
    oid = row["parent"]
    for distance in range(1, WINDOW + 1):
        if not oid:
            break
        require(oid not in seen, "ancestry cycle")
        seen.add(oid)
        yield distance, oid
        oid = parents.get((origin, oid))


def scan(rows, pins, available, ancestry):
    """Keep all dispositions. Chase only proved, single-parent edges."""
    ordered = sorted(rows, key=lambda r: r["candidate_index"])
    require(ordered, "empty index")
    by_fix = {}
    identities = set()
    parents = dict(ancestry)
    performance = []
    for i, r in enumerate(ordered, 1):
        require(type(r["candidate_index"]) is int and r["candidate_index"] == i, "position")
        project = r["origin"]
        require(project in pins, "origin")
        if "rejection" in r:
            require(r["rejection"] and "task_id" not in r, "inconsistent rejection")
            continue
        require(r["revision"] == pins[project], "pin")
        identity = (project, r["fix"])
        require(r["task_id"] not in identities and identity not in by_fix, "duplicate change")
        require(parents.setdefault(identity, r["parent"]) == r["parent"], "conflicting parent")
        identities.add(r["task_id"])
        by_fix[identity] = r
        if "iteration" in r["analysis"]["signals"]:
            performance.append(i)
    links = []
    previous = {}
    for (origin, _), r in by_fix.items():
        for distance, oid in _walk(r, parents):
            before = by_fix.get((origin, oid))
            if before and (basis := _basis(before, r)):
                a, b = before["candidate_index"], r["candidate_index"]
                links.append(
                    dict(
                        origin=origin,
                        indices=[a, b],
                        basis=basis,
                        distance=distance,
                        available=origin in available,
                    )
                )
                # Keep all edges. Use the nearest supported predecessor to bound path growth.
                previous.setdefault(b, a)
    chains = []
    for end in sorted(previous):
        ids = [end]
        while len(ids) < MAX_STAGES and ids[-1] in previous:
            earlier = previous[ids[-1]]
            require(earlier not in ids, "cycle")
            ids.append(earlier)
        if len(ids) >= 3:
            chains.append(ids[::-1])
    projects = Counter(r["origin"] for r in ordered)
    return dict(
        prefixes={
            str(n): _prefix(ordered[:n])
            for n in sorted({100, 500, 1000, 10000, len(rows)})
            if n <= len(rows)
        },
        projects=dict(sorted(projects.items())),
        missing=sorted(set(projects) - set(available)),
        links=links,
        chains=chains,
        performance=performance,
        admitted=0,
        source_digest=key("h7-input", ordered),
    )
