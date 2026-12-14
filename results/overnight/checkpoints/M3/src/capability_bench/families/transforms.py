"""Constructive checks for MFT, INV, DIR and matched controls."""

import random

from ..probes import Cycles, Graph, Horizon, Operation, Ordered, State
from ..schemas import AllocationPayload
from .commitments import generate
from .constraints import cycles
from .state_tracking import explicit


def rename(data, seed):
    rng = random.Random(seed)

    def shuffle(items):
        a = list(items)
        rng.shuffle(a)
        return tuple(a)

    def bijection(items):
        return dict(zip(items, shuffle(items), strict=True))

    if isinstance(data, State):
        keys = dict(data.initial)
        if all("." in k for k in keys):
            entities = bijection(dict.fromkeys(k.split(".")[0] for k in keys))
            names = {k: entities[k.split(".")[0]] + "." + k.split(".", 1)[1] for k in keys}
        else:
            names = bijection(keys)
        result = State(
            initial=shuffle((names[k], v) for k, v in data.initial),
            operations=tuple(
                Operation(op=o.op, target=names[o.target], operand=names.get(o.operand, o.operand))
                for o in data.operations
            ),
        )
        return result, names, {}
    g = data.graph
    p, r = bijection(g.projects), bijection(g.resources)
    order = g.projects if isinstance(data, Ordered) else shuffle(g.projects)
    edges = dict(g.eligibility)
    graph = AllocationPayload(
        projects=tuple(p[k] for k in order),
        resources=shuffle(r.values()),
        eligibility=tuple((p[k], shuffle(r[v] for v in edges[k])) for k in order),
        fixed=tuple((p[k], r[v]) for k, v in g.fixed),
    )
    return data.model_copy(update={"graph": graph}), p, r


def mapped(answer, p, r):
    return {p[k]: r.get(v, v) for k, v in answer.items()}


def simple(n, rows, ordered=False, fixed=()):
    p = tuple(f"P{i + 1}" for i in range(n))
    g = AllocationPayload(
        projects=p,
        resources=tuple("ABCDEF"[:n]),
        eligibility=tuple(zip(p, map(tuple, rows), strict=True)),
        fixed=fixed,
    )
    return Ordered(graph=g) if ordered else Graph(graph=g)


def mft():
    return (
        simple(2, ["A", "B"]),
        simple(1, ["A"], True),
        State(initial=(("A", 1),), operations=(Operation(op="ADD_CONST", target="A", operand=1),)),
    )


def directional():
    def register(a):
        return State(
            initial=(("A", a), ("B", 0)),
            operations=(
                Operation(op="SET_REF", target="B", operand="A"),
                Operation(op="ADD_CONST", target="B", operand=2),
            ),
        )

    return (
        (simple(2, ["AB", "AB"]), simple(2, ["AB", "AB"], fixed=(("P1", "A"),))),
        (simple(2, ["AB", "A"], True), simple(2, ["AB", "AB"], True)),
        (register(1), register(2)),
    )


def matched(data, seed):
    if isinstance(data, State):
        return (explicit(data), data)
    n = len(data.graph.projects)
    if isinstance(data, Ordered):
        return tuple(
            generate(Horizon(id="pair", n=n, distance=d, reversible=b), seed)
            for d in sorted({1, n // 2, n - 1})
            for b in (False, True)
        )
    sizes = [(n,)]
    if n >= 4:
        sizes.insert(0, (n // 2, n - n // 2))
    if n == 12:
        sizes.insert(0, (3, 3, 3, 3))
    return tuple(cycles(Cycles(id="pair", cycles=s), seed) for s in sizes)


def paired(task):
    """Counterfactual probes keep lineage even when their task hashes change."""
    from ..probes import Probe
    from ..randomness import derive_seed, digest
    from .commitments import generate
    from .constraints import cycles

    c = task.config
    if isinstance(c, Cycles) and c.anchors != (0,):
        raise ValueError("Matched topology requires one standard anchor")
    seed = task.seed
    if isinstance(task.data, State):
        variants = matched(task.data, seed)
    else:
        base = (cycles if isinstance(c, Cycles) else generate)(c, seed)
        variants = [rename(d, derive_seed(seed, "presentation"))[0] for d in matched(base, seed)]
    for i, d in enumerate(variants):
        # Config records the parent recipe. Actual treatment is in data.
        yield Probe(
            config=c,
            seed=seed,
            lineage_id=task.lineage_id,
            pair_id=digest([task.task_hash, seed, "pair"]),
            variant=f"matched-{i}",
            data=d,
        )
