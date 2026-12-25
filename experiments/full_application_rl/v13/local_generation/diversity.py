"""Admit full bounded graphs only, with separate placement and exposure."""

import ast
import json
from collections import Counter
from dataclasses import asdict, replace
from textwrap import dedent

from .. import partition
from .sources import key, require

LIMIT = dict(
    rows=4096,
    total=8 << 20,
    row=64 << 10,
    depth=64,
    expand=2_000_000,
    align=100_000_000,
    pairs=50_000_000,
    work=2_000_000_000,
    ancestry=1_000_000,
)


def static_site(origin, tree, edit):
    return key(
        "static-site",
        [
            origin,
            tree,
            edit["path"],
            "Return" if edit["op"] == "toggle" else "Compare",
            *edit["span"],
        ],
    )


def static_parents(origin, tree, edit):
    base = static_site(origin, tree, edit)
    if edit["op"] != "bound":
        return (base,)
    return (base, key("literal-site", [origin, tree, edit["path"], edit["start"], edit["end"]]))


def concentration(labels):
    num = len(labels) ** 2
    den = sum(n * n for n in Counter(labels).values())
    return num, den, den > 0 and num >= 20 * den


def assign(rows, slots, pair, *, known=None):
    require(len(set(pair)) == 2 and set(pair) <= set(slots))
    if known is None:
        return partition.Assignment((), "HOLD", 0)
    require(type(known) in (tuple, list) and all(type(x) is str and x for x in known))
    rows = tuple(rows)
    prior = set(known) | {c.mechanism for c in rows if c.family not in pair}
    marked = [replace(c, new=c.new and c.mechanism not in prior) for c in rows]
    return partition.assign(
        marked, partition.cells(slots), partition.Floors(30, 5, tuple(pair), 20, 30, 15, 10)
    )


def affected(raw, start, end):
    require(0 <= start < end <= len(raw))
    lines = raw.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    tree = ast.parse(raw)
    options = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node in tree.body:
            ln = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            a, b = offsets[ln - 1], offsets[node.end_lineno]
            if a <= start and end <= b:
                options.append((b - a, a, b))
    require(options, "unmapped edit")
    _, a, b = min(options)
    result = dedent(raw[a:b].decode())
    ast.parse(result)
    return result


def charge(field, n):
    require(0 <= n <= LIMIT[field], "graph budget: " + field)
    return n


def preflight(rows):
    n = charge("rows", len(rows))
    counters = Counter(rows=n)

    def add(field, k):
        counters[field] = charge(field, counters[field] + k)

    for row in rows:
        size = len(json.dumps(asdict(row), sort_keys=True, separators=(",", ":")).encode())
        add("total", charge("row", size))
        for src in (*row.sources, *(piece for pair in row.repairs for piece in pair)):
            stack = [(ast.parse(dedent(src)), 1)]
            nodes = funcs = 0
            while stack:
                obj, d = stack.pop()
                charge("depth", d)
                nodes += 1
                funcs += isinstance(obj, (ast.FunctionDef, ast.AsyncFunctionDef))
                stack.extend((child, d + 1) for child in ast.iter_child_nodes(obj))
            add("expand", nodes * (1 + funcs))
            add("align", nodes * nodes)
    count = Counter()
    sizes = Counter()
    add("pairs", n * (n - 1) // 2)
    for row in rows:
        exact, fields, spans, fail, pieces, terms = partition._features(row)
        entries = len(exact) + sum(map(len, fields.values())) + len(spans) + len(fail) + len(terms)
        for field, sets in pieces.items():
            size = sum(map(len, sets))
            k = len(sets)
            entries += size + k
            add("pairs", k * count[field])
            add("work", size * count[field] + k * sizes[field])
            sizes[field] += size
            count[field] += k
        add("work", entries * (n - 1))
    return dict(counters)


def cluster(rows, prior):
    """Inside the isolated graph process. No omission if an earlier observation is unavailable."""
    require(set(prior) <= {r.task for r in rows})
    preflight(rows)
    rows = [
        replace(r, fingerprints=r.fingerprints + tuple(_literals(pair) for pair in r.repairs))
        for r in rows
    ]
    preflight(rows)
    g = partition.cluster(rows)
    tainted = {g.components[t] for t in set(prior) | set(g.quarantined)}
    return replace(g, quarantined=tuple(sorted(t for t, c in g.components.items() if c in tainted)))


def predict(q, refs, members, mode):
    """Use the pinned predictor after the evaluator projects each signed mode's training set."""
    from .. import attacks

    require(mode in ("primary", "comparison") and type(q) is attacks.Query and q.ticket)
    require(all(type(r) is attacks.Reference and r.ticket and r.role == "train" for r in refs))
    require(sorted(r.task for r in refs) == sorted(members) and len(set(members)) == len(members))
    return attacks._predict(q, refs, lineage_out=mode == "primary")


def rate(queries, outcomes, selected=False):
    require(
        len(queries) > 0 and len(set(queries)) == len(queries) and set(queries) == set(outcomes)
    )
    require(set(outcomes.values()) <= {"solved", "failed", "no_match"})
    solved = sorted(k for k, v in outcomes.items() if v == "solved")
    return dict(
        numerator=len(solved),
        denominator=len(queries),
        gate=not solved if selected else len(solved) * 20 <= len(queries),
    )


def protected(slots, ranks):
    chosen = [n for n in slots if n in ranks]
    require(len(chosen) >= 3 and len({ranks[n] for n in chosen}) == len(chosen))
    return sorted(chosen, key=ranks.__getitem__)[:2]


def _assignment(graph, roster):
    """Recompute the selected set from the committed, eligible phase-7a inputs."""
    require(type(roster) is tuple and len(roster) == 4, "missing assignment inputs")
    rows, slots, ranks, known = roster
    require(type(ranks) is dict and set(ranks) <= set(slots))
    require(all(type(n) is int and n > 0 for n in ranks.values()))
    require(all(type(c) is partition.Candidate and c.new == (c.family in ranks) for c in rows))
    indexed = {c.task: c for c in rows}
    require(len(indexed) == len(rows) and not set(indexed).intersection(graph.quarantined))
    require(all(graph.components.get(c.task) == c.component and c.family in slots for c in rows))
    result = assign(rows, slots, protected(slots, ranks), known=known)
    require(result.status == "ACCEPT" and len(set(result.selected)) == 150)
    return {t: indexed[t].family for t in result.selected}


def index_digest(records):
    """Canonical upstream root for an already validated role and disposition projection."""
    from .sources import sha

    return sha(json.dumps(records, sort_keys=True, allow_nan=False, separators=(",", ":")).encode())


def _index(roster, universe, graph, queries, refs, *, selected=None):
    # The calling authority has to supply the independent stage 6 commitment.
    # A hash alone conveys no authorization.
    require(type(roster) is tuple and len(roster) == 2, "missing upstream inventory")
    records, root = roster
    require(type(records) is dict and set(records) == universe)
    require(index_digest(records) == root, "upstream membership changed")
    allowed = {}
    public = {}
    roles = {}
    for task, (role, query, reference) in records.items():
        require(role in ("train", "dev", "evaluation") and query.task == task)
        require(type(query.repo) is str and query.repo and query.repo == query.repo.strip())
        require(roles.setdefault(query.repo.casefold(), role) == role, "repository crosses roles")
        require(graph.components[task] == query.lineage)
        public[task] = query
        if role == "train" and task not in graph.quarantined:
            require(reference is not None and reference.task == task and reference.role == "train")
            allowed[task] = reference
        else:
            require(reference is None)
    if selected is not None:
        allowed = {t: v for t, v in allowed.items() if t in selected}
        require(all(records[t][0] == role for t, role in selected.items()))
    require(allowed == {r.task: r for r in refs})
    require(all(q == public.get(q.task) for q in queries))
    return root


def projection(queries, refs, members, graph, purpose, mode, *, roster=None, prior=()):
    """Commit every projected input. A producer cannot attest its own membership."""
    from .sources import sha

    require(queries and refs and members and len(set(members)) == len(members))
    require(sorted(members) == sorted(r.task for r in refs))
    require(len({q.task for q in queries}) == len(queries))
    require(purpose in ("original", "selected") and mode in ("primary", "comparison"))
    require(not set(members).intersection(graph.quarantined))
    require(set(prior) <= set(graph.quarantined) and set(prior) <= set(graph.components))
    require(
        all(
            graph.components.get(r.task) == r.lineage and r.ticket and r.role == "train"
            for r in refs
        )
    )
    require(all(graph.components.get(q.task) == q.lineage and q.ticket for q in queries))
    universe = set(graph.components) - set(prior)
    binding = None
    if purpose == "selected":
        require(type(roster) is tuple and len(roster) == 5, "missing authorized content")
        rows, slots, ranks, known, original = roster
        chosen = _assignment(graph, roster[:4])
        assigned = {
            t: ("train" if f in slots[:5] else "dev" if f in slots[5:8] else "evaluation")
            for t, f in chosen.items()
        }
        original_root = _index(original, universe, graph, queries, refs, selected=assigned)
        universe = set(chosen)
        require({t for t, f in chosen.items() if f in slots[:5]} == set(members))
        require(all(chosen.get(z.task) == z.repo for z in (*refs, *queries)))
        binding = [[asdict(c) for c in rows], slots, ranks, known, chosen, original_root]
    else:
        binding = _index(roster, universe, graph, queries, refs)
    require(set(members) <= universe)
    require({q.task for q in queries} == (set(members) if mode == "comparison" else universe))
    public = {q.task: (q.repo, q.ticket) for q in queries}
    require(all(public[r.task] == (r.repo, r.ticket) for r in refs))
    content = [
        purpose,
        mode,
        asdict(graph),
        list(queries),
        list(refs),
        list(members),
        binding,
        sorted(prior),
    ]
    return sha(json.dumps(content, sort_keys=True, allow_nan=False, separators=(",", ":")).encode())


def registered_sweep(
    commitment, queries, refs, members, graph, purpose, mode, *, roster=None, prior=()
):
    """The expected commitment must come from outside the query planner."""
    require(
        commitment
        == projection(queries, refs, members, graph, purpose, mode, roster=roster, prior=prior)
    )
    return sweep(queries, refs, members, graph, purpose, mode)


def sweep(queries, refs, members, graph, purpose, mode):
    """Pure plan expansion only. No proof of authorization or executable solve."""
    from .sources import sha

    require(
        purpose in ("original", "selected") and not set(members).intersection(graph.quarantined)
    )
    require(all(graph.components[r.task] == r.lineage for r in refs))
    if purpose == "selected":
        require(not {q.task for q in queries}.intersection(graph.quarantined))
    if mode == "comparison":
        require(all(q.task in members for q in queries), "comparison requires training query")
    plans = {}
    g = sha(json.dumps(asdict(graph), sort_keys=True, separators=(",", ":")).encode())
    for q in queries:
        require(q.task not in plans and graph.components[q.task] == q.lineage)
        rules = predict(q, refs, members, mode)
        projection = [list(q), [[*r[:5], [list(edit) for edit in r.edits]] for r in sorted(refs)]]
        plans[q.task] = {
            rule: key("attack", [purpose, mode, g, projection, rule, [list(e) for e in edits]])
            for rule, edits in rules.items()
        }
    return plans


def _literals(pair):
    values = {}

    class Generalize(ast.NodeTransformer):
        def visit_UnaryOp(self, node):
            value = node.operand
            if (
                type(node.op) in (ast.USub, ast.UAdd)
                and type(value) is ast.Constant
                and type(value.value) in (int, float, complex)
            ):
                signed = -value.value if type(node.op) is ast.USub else value.value
                return self.visit_Constant(ast.Constant(value=signed))
            return self.generic_visit(node)

        def visit_Constant(self, node):
            k = type(node.value).__name__, node.value
            if type(node.value) in (int, float, complex, str, bytes):
                node.value = (
                    type(node.value).__name__ + "_" + str(values.setdefault(k, len(values)))
                )
            return node

    forms = []
    bindings = {}
    for src in pair:
        tree = partition._Normalize(bindings).visit(ast.parse(dedent(src)))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                node.name = "function"
        forms.append(ast.dump(Generalize().visit(tree)))
    return key("literal-repair", forms)


def _graph_child(output, rows, prior, registry, digest):
    import sqlite3

    from .. import benchmark

    try:
        benchmark._limit(512)
        conn = sqlite3.connect("")
        try:
            conn.execute("CREATE TABLE families(oid TEXT, family TEXT, PRIMARY KEY(oid,family))")
            parents = {r.family: r.family for r in rows}

            def group(f):
                while parents[f] != f:
                    parents[f] = parents[parents[f]]
                    f = parents[f]
                return f

            import hashlib

            hasher = hashlib.sha256()
            with registry.open("rb") as f:
                for line in f:
                    hasher.update(line)
                    oid, family = json.loads(line)
                    require(family in parents and oid)
                    conn.execute("INSERT OR IGNORE INTO families VALUES(?,?)", (oid, family))
                    charge("ancestry", conn.total_changes)
            require(hasher.hexdigest() == digest)
            prev = None
            for oid, family in conn.execute("SELECT oid,family FROM families ORDER BY oid,family"):
                if oid != prev:
                    first = family
                a, b = group(first), group(family)
                parents[max(a, b)] = min(a, b)
                prev = oid
            compact = [replace(r, revisions=(group(r.family),)) for r in rows]
        finally:
            conn.close()
        output.send(cluster(compact, prior))
    finally:
        output.close()


def _wire_budget(rows, prior):
    """Bound the pure-data input and the projected graph before spawning a worker."""
    from dataclasses import fields

    charge("rows", len(rows))
    charge("rows", len(prior))
    total = 0
    for row in rows:
        require(type(row) is partition.Content)
        # Charge strings and nested tuple structure before copying or serializing.
        n = 0

        def inspect_value(x, depth):
            nonlocal n
            if depth > 2:
                raise ValueError("graph budget: nesting")
            if type(x) is tuple:
                n = charge("row", n + len(x))
                for v in x:
                    inspect_value(v, depth + 1)
            else:
                require(type(x) is str)
                n = charge("row", n + len(x))

        for field in fields(row):
            inspect_value(getattr(row, field.name), 0)
        augmented = replace(row, fingerprints=row.fingerprints + ("0" * 64,) * len(row.repairs))
        size = len(json.dumps(asdict(augmented), sort_keys=True, separators=(",", ":")).encode())
        total = charge("total", total + charge("row", size))
    require(all(type(k) is str and len(k) <= LIMIT["row"] for k in prior))
    require(set(prior) <= {r.task for r in rows})
    charge("total", total + sum(len(json.dumps(k)) + 1 for k in prior))


def isolated_graph(rows, prior):
    import multiprocessing

    from .. import benchmark
    from .sources import ROOT

    require(benchmark.capacity(**benchmark.detect(ROOT), workers=1, memory=512) == 1)
    require(type(rows) in (list, tuple) and type(prior) in (list, tuple, set, frozenset))
    import hashlib
    import shutil
    import tempfile
    from pathlib import Path

    charge("rows", len(rows))
    require(all(type(row) is partition.Content and type(row.revisions) is tuple for row in rows))
    compact = [replace(r, revisions=(r.family,)) for r in rows]
    _wire_budget(compact, prior)
    require(shutil.disk_usage(ROOT).free >= (1536 << 20))
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        registry = Path(folder) / "ancestry.jsonl"
        digest = hashlib.sha256()
        encountered = set()
        size = 0
        with registry.open("xb") as stream:
            for r in rows:
                require(len(r.revisions) <= LIMIT["ancestry"])
                marker = (r.family, id(r.revisions))
                if marker in encountered:
                    continue
                encountered.add(marker)
                for oid in r.revisions:
                    require(type(oid) is str and 0 < len(oid) <= 64 and len(r.family) <= 249)
                    data = json.dumps([oid, r.family], separators=(",", ":")).encode() + b"\n"
                    size += len(data)
                    require(size <= 128 << 20, "ancestry spool cap")
                    digest.update(data)
                    stream.write(data)
        return _spawn_graph(
            multiprocessing.get_context("spawn"), compact, prior, registry, digest.hexdigest()
        )


def _spawn_graph(ctx, rows, prior, registry, digest):
    rx, tx = ctx.Pipe(duplex=False)
    worker = ctx.Process(target=_graph_child, args=(tx, rows, prior, registry, digest))
    worker.start()
    tx.close()
    try:
        require(rx.poll(180), "graph timeout")
        result = rx.recv()
        worker.join(5)
        require(worker.exitcode == 0 and type(result) is partition.Clusters)
        return result
    finally:
        rx.close()
        if worker.is_alive():
            worker.kill()
        worker.join()
