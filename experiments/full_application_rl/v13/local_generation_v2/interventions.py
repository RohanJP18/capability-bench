"""Static nomination and deterministic reducers for LG2. No repository execution."""

import ast
import dis
import operator
import types
import warnings
from collections import Counter, defaultdict
from importlib.util import resolve_name
from math import prod

from .. import features
from ..features import _Writes
from ..history import _objects
from ..local_generation import generators as legacy
from ..local_generation import sources as s
from ..local_generation.oracle import frame, unframe
from ..local_generation.sources import encode, require
from . import intake
from .intake import key


def _contrast(values, full, a, b):
    return values[full] - values[full ^ a] - values[full ^ b] + values[full ^ a ^ b]


def _integers(values, n):
    return (
        type(values) is list
        and len(values) == n
        and all(type(v) is int and -(2**63) <= v < 2**63 for v in values)
    )


def interaction(early: list[int], terminal: list[int], k: int = 2) -> bool:
    """Necessary contrast on both fields. Bit order here is producer to consumer.

    The contrast itself is symmetric in the pair. In a three-file proof with
    distinct intermediate values use the individual edge checks below.
    """
    return (
        type(k) is int
        and k in (2, 3)
        and all(
            _integers(values, 1 << k)
            and all(_contrast(values, (1 << k) - 1, 1 << i, 2 << i) != 0 for i in range(k - 1))
            for values in (early, terminal)
        )
    )


def _parse(raw):
    require(type(raw) is bytes and len(raw) <= 16 << 20)
    try:
        raw.decode("utf-8")
        return legacy._parse(raw)
    except (SyntaxError, RecursionError) as error:
        raise ValueError("unsupported syntax") from error


def hunks(healthy, parent):
    """R4-L. Consume prefix first, then suffix, preserving every interior island."""
    require(healthy.keys() == parent.keys())
    result = []
    cost = 0
    for path in sorted(healthy):
        a, b = healthy[path], parent[path]
        if a == b:
            continue
        _parse(a)
        _parse(b)
        start, end, stop = 0, len(a), len(b)
        while start < min(end, stop) and a[start] == b[start]:
            start += 1
        while min(end, stop) > start and a[end - 1] == b[stop - 1]:
            end -= 1
            stop -= 1
        cost += end + stop - 2 * start
        require(cost <= 256 << 10 and len(result) < 3, "patch budget")
        result.append([s.safe(path), start, end, a[start:end].hex(), b[start:stop].hex()])
    return result


def _replacement(edit, allow_empty=False):
    require(type(edit) is list and len(edit) == 5)
    path, start, end, before, after = edit
    s.safe(path)
    require(type(start) is type(end) is int and 0 <= start <= end <= 16 << 20)
    require(type(before) is type(after) is str and len(before) + len(after) <= 512 << 10)
    a, b = bytes.fromhex(before), bytes.fromhex(after)
    require(a.hex() == before and b.hex() == after and before != after)
    require(len(a) == end - start and (allow_empty or a and b))
    return a, b


def _rewrite(blob, start, before, after):
    stop = start + len(before)
    require(stop <= len(blob) and blob[start:stop] == before, "wrong preimage")
    return blob[:start] + after + blob[stop:]


def variant(source, origin, edits, mask, *, parent=None):
    """Build a mask after checking *all* bytes. All profiles have one edit per file."""
    require(type(edits) is list and 1 <= len(edits) <= 3)
    require(origin in ("H", "B", "D"))
    require(origin == "H" or ((origin == "B") == (len(edits) == 1)))
    require(type(mask) is int and 0 <= mask < 1 << len(edits))
    files = source.files.copy()
    if origin == "H":
        require(type(parent) is dict and encode(edits) == encode(hunks(files, parent)))
    else:
        require(parent is None)
    previous = ""
    cost = 0
    for i, edit in enumerate(edits):
        a, b = _replacement(edit, origin == "H")
        path, start = edit[:2]
        cost += len(a) + len(b)
        require(previous < path and cost <= 256 << 10, "duplicate, unsorted or oversize")
        previous = path
        require(path in files and s.production(path, source.record["plan"]["roots"]))
        raw = files[path]
        changed = _rewrite(raw, start, a, b)
        _parse(changed)
        require(_rewrite(changed, start, b, a) == raw)
        if parent is not None:
            require(changed == parent[path])
        if not mask & (1 << i):
            files[path] = changed
    intake.workspace(source, files)
    return files


def _span(offsets, node):
    return [
        offsets[node.lineno - 1] + node.col_offset,
        offsets[node.end_lineno - 1] + node.end_col_offset,
    ]


def _nodes(fn):
    """Own executable body only. A nested code object is a different invocation."""
    pending = list(reversed(fn.body))
    while pending:
        node = pending.pop()
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.Lambda,
                ast.GeneratorExp,
                ast.ListComp,
                ast.DictComp,
                ast.SetComp,
            ),
        ):
            continue
        yield node
        pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _args(fn):
    a = fn.args
    return [v.arg for v in a.posonlyargs + a.args + a.kwonlyargs]


def _arguments(fn, call):
    """Return only statically bound argument slots. No variadics or unpacking."""
    a = fn.args
    n = len(a.posonlyargs) + len(a.args)
    if (
        a.vararg
        or a.kwarg
        or len(call.args) > n
        or any(isinstance(x, ast.Starred) for x in call.args)
    ):
        return None
    names = _args(fn)
    index = {v: i for i, v in enumerate(names)}
    bound = dict(enumerate(call.args))
    for kw in call.keywords:
        slot = index.get(kw.arg, -1)
        if slot < len(a.posonlyargs) or slot in bound:
            return None
        bound[slot] = kw.value
    if any(i not in bound for i in range(n - len(a.defaults))):
        return None
    if any(default is None and i not in bound for i, default in enumerate(a.kw_defaults, n)):
        return None
    return bound


def _terminal(fn, expr):
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1:
        names = _args(fn)
        left, right = expr.left, expr.comparators[0]
        for arg, literal in ((left, right), (right, left)):
            if (
                isinstance(arg, ast.Name)
                and arg.id in names
                and isinstance(literal, (ast.Constant, ast.UnaryOp))
            ):
                return names.index(arg.id)
    return None


def _module(raw, path, root):
    # The package root, not an arbitrary suffix match, determines relative imports.
    suffix = path[len(root) + 1 : -3]
    parts = [root.rsplit("/", 1)[-1], *suffix.split("/")]
    init = parts[-1] == "__init__"
    module = ".".join(parts[:-1] if init else parts)
    package = module if init else module.rpartition(".")[0]
    tree = _parse(raw)
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    if raw.startswith(b"\xef\xbb\xbf"):
        offsets[0] = 3
    writes = _Writes()
    names = defaultdict(list)
    functions = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            writes.names.update(node.names)
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
            # ast.Name inside a.f = ... is a Load. Invalidate the entire possible
            # imported prefix, even if we cannot disambiguate a local shadow.
            base = node.value
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name):
                writes.names.add(base.id)
    try:
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                functions.append(node)
                names[node.name].append(f"{module}.{node.name}")
                writes.signature(node)
            elif isinstance(node, ast.ImportFrom):
                target = resolve_name("." * node.level + (node.module or ""), package)
                for a in node.names:
                    if a.name == "*":
                        raise ValueError("wildcard")
                    names[a.asname or a.name].append(target + "." + a.name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    name = a.asname or a.name.partition(".")[0]
                    names[name].append(a.name if a.asname else name)
            else:
                writes.visit(node)
    except (ValueError, ImportError):
        # Still report all starts and the necessary comparison ceiling.
        functions = [f for f in tree.body if isinstance(f, ast.FunctionDef)]
        names.clear()
    unique = {k: v[0] for k, v in names.items() if len(v) == 1 and k not in writes.names}
    return module, offsets, unique, functions


def _calls(fn, names, definitions):
    writes = _Writes()
    try:
        for stmt in fn.body:
            writes.visit(stmt)
    except ValueError:
        return
    writes.names.update(a.arg for a in ast.walk(fn.args) if isinstance(a, ast.arg))
    for call in _nodes(fn):
        if not isinstance(call, ast.Call):
            continue
        expr = call.func
        suffix = []
        while isinstance(expr, ast.Attribute):
            suffix.append(expr.attr)
            expr = expr.value
        if not isinstance(expr, ast.Name) or expr.id not in names or expr.id in writes.names:
            continue
        target = ".".join([names[expr.id], *reversed(suffix)])
        if target in definitions:
            callee = definitions[target]
            arguments = _arguments(callee, call)
            if arguments is not None:
                yield call, callee, arguments


def _body(fn):
    body = fn.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        return body[1:]
    return body


def _siblings(fn, calls, ids, offsets):
    """R9 sibling transfers end in a directly returned scalar comparison."""
    body = _body(fn)
    if (
        fn.decorator_list
        or not body
        or not isinstance(body[-1], ast.Return)
        or body[-1].value not in calls
    ):
        return
    bindings = {}
    for stmt in body[:-1]:
        if (
            not isinstance(stmt, ast.Assign)
            or len(stmt.targets) != 1
            or not isinstance(stmt.targets[0], ast.Name)
        ):
            return
        name = stmt.targets[0].id
        if name in bindings or name in _args(fn):
            return
        bindings[name] = stmt.value
    uses = Counter(callee for callee, _ in calls.values())
    steps = []
    call = body[-1].value
    slot = -1
    while call in calls and len(steps) < 3:
        callee, arguments = calls[call]
        statements = _body(callee)
        if (
            uses[callee] != 1
            or callee.decorator_list
            or len(statements) != 1
            or not isinstance(statements[0], ast.Return)
        ):
            break
        expr = statements[0].value
        comparison = expr.test if isinstance(expr, ast.IfExp) and steps else expr
        if not isinstance(comparison, ast.Compare) or len(comparison.ops) != 1:
            break
        steps.insert(0, [ids[callee], ids[fn][1], *_span(offsets, call), slot])
        if len({step[0][1] for step in steps}) != len(steps):
            break
        if len(steps) > 1:
            yield [0, ids[fn], steps.copy()]
        slot = _terminal(callee, comparison)
        actual = arguments.get(slot)
        if isinstance(actual, ast.Name):
            bound = bindings.get(actual.id)
            # An assignment that follows its read cannot be the reaching definition.
            if bound is None or _span(offsets, bound)[1] > _span(offsets, actual)[0]:
                break
            actual = bound
        call = actual


def paths(source):
    """Compute the paired static upper bounds. No execution or reach is implied."""
    source_id = source.id
    modules = {}
    counts = Counter()
    ids = {}
    terminals = []
    for path, raw in sorted(source.files.items()):
        roots = [r for r in source.record["plan"]["roots"] if s.production(path, [r])]
        if not roots:
            continue
        require(len(roots) == 1, "ambiguous package")
        mod, offsets, names, functions = _module(raw, path, roots[0])
        modules[path] = mod, offsets, names, functions
        counts[mod] += 1
        for fn in functions:
            ids[fn] = [source_id, path, fn.name, *_span(offsets, fn)]
            for node in _nodes(fn):
                if isinstance(node, ast.Return) and _terminal(fn, node.value) is not None:
                    terminals.append([ids[fn], *_span(offsets, node)])
    defs = {
        f"{mod}.{fn.name}": fn
        for mod, _, names, functions in modules.values()
        if counts[mod] == 1
        for fn in functions
        if fn.name in names
    }
    edges = defaultdict(list)
    rows = []
    prefixes = 0

    def result():
        overflow = prefixes > 100000
        return dict(
            files=len(modules),
            starts=len(ids),
            terminals=terminals,
            prefixes=prefixes,
            overflow=overflow,
            paths=[] if overflow else sorted(rows, key=encode),
        )

    for path, (mod, offsets, names, functions) in modules.items():
        if counts[mod] != 1:
            continue
        for fn in functions:
            if fn.name not in names:
                continue
            calls = {}
            for call, callee, arguments in _calls(fn, names, defs):
                calls[call] = callee, arguments
                if ids[callee][1] != path:
                    prefixes += 1
                    if prefixes > 100000:
                        return result()
                    step = [ids[callee], path, *_span(offsets, call), -1]
                    edges[fn].append((callee, step))
            for row in _siblings(fn, calls, ids, offsets):
                prefixes += 1
                if prefixes > 100000:
                    return result()
                rows.append(row)

    for fn, pairs in edges.items():
        endpoint = ids[fn]
        last = [endpoint, endpoint[1], *endpoint[3:], -1]
        for callee, step in pairs:
            rows.append([1, endpoint, [step, last]])
            for inner, first in edges.get(callee, ()):
                prefixes += 1
                if prefixes > 100000:
                    return result()
                if ids[inner][1] != endpoint[1]:
                    rows.append([1, endpoint, [first, step, last]])
    return result()


def _historical(source, source_id):
    """Keep the original Git restoration decision alongside R4's tighter patch budget."""
    history = legacy.history_leads(source)
    leads = history.pop("leads")
    restored = legacy.restore(source, leads)
    repo = s.repo(source.record["plan"]["origin"])
    rows = []
    for i in range(0, len(leads), 16):
        group = leads[i : i + 16]

        def blob_ids(batch):
            return sorted(
                {e[side] for r in batch for e in r["production"] for side in ("before", "after")}
            )

        try:
            window = _objects(repo, blob_ids(group), "blob")
        except ValueError:
            window = {}
        for lead, old in zip(group, restored[i : i + 16], strict=True):
            record = dict(id=key("H-static", [source_id, lead]), lead=lead, overlay=old)
            rows.append(record)
            if old["disposition"] == "excluded" and old["reason"] != "ValueError:patch budget":
                record.update(reason=old["reason"])
                continue
            try:
                for e in lead["production"]:
                    require(e["old_mode"] == e["new_mode"] == "100644", "mode drift")
                require(all(e["new_mode"] == "100644" for e in lead["tests"]), "test mode")
                blobs = window or _objects(repo, blob_ids([lead]), "blob")
                clean = {e["path"]: blobs[e["after"]] for e in lead["production"]}
                parent = {e["path"]: blobs[e["before"]] for e in lead["production"]}
                changes = hunks(clean, parent)
                require(len(changes) == len(clean), "empty change")
                for path, a, _, before, after in changes:
                    x, y = bytes.fromhex(before), bytes.fromhex(after)
                    require(_rewrite(clean[path], a, x, y) == parent[path])
                    require(_rewrite(parent[path], a, y, x) == clean[path])
                record.update(reason="unbound issue and regression", delta=key("hunks", changes))
            except ValueError as err:
                record.update(reason=str(err)[:100])
    return rows, history


def _edit(site):
    return [site[k] for k in ("path", "start", "end", "before", "after")]


def census(source):
    """Rebuild exposed static evidence only. H counts reversible unbound reconstructions."""
    plan = source.record["plan"]
    sid = source.id
    require(dict(plan, approval=sid) in intake.rows(), "outside open census")
    intake.workspace(source, source.files)
    intake.revisions([source])
    graph = paths(source)
    history, skips = _historical(source, sid)
    mutations = [
        dict(id=key("B-static", [sid, site]), edit=_edit(site), reason="no native activation")
        for path, raw in sorted(source.files.items())
        if s.production(path, plan["roots"])
        for site in legacy.sites(path, raw)
    ]
    deps = [
        dict(id=key("D-static", path), path=path, reason="no witnessed transfer")
        for path in graph["paths"]
    ]
    count = sum("delta" in r for r in history)
    edges = sum(len(r["path"][2]) == 2 for r in deps)
    strict = sum(r["path"][0] == 0 for r in deps)
    require(skips["visited"] == len(history) + sum(skips["skipped"].values()))
    summary = dict(
        files=graph["files"],
        starts=graph["starts"],
        terminals=len(graph["terminals"]),
        prefixes=graph["prefixes"],
        overflow=graph["overflow"],
        edges=edges,
        triples=len(deps) - edges,
        strict=strict,
        extended=len(deps) - strict,
        H=count,
        history_visited=skips["visited"],
        history_excluded=skips["visited"] - count,
        B=len(mutations),
        D=len(deps),
        qualified=0,
    )
    report = dict(
        source=sid,
        summary=summary,
        H=history,
        B=mutations,
        D=deps,
        terminals=graph["terminals"],
        history=skips,
    )
    require(len(encode(report)) < 16 << 20, "census size")
    return report


def limits(family, edits):
    """A shared per-file prefix, before path-specific reach and containment tests."""
    sites = defaultdict(lambda: defaultdict(dict))
    for edit in edits:
        _replacement(edit)
        sites[edit[0]][tuple(edit[:3])][encode(edit)] = edit
    excess = []
    files = {}

    def prefix(domain, owner, values, cap):
        ordered = sorted(values, key=lambda v: (key(domain, [13, family, v]), encode(v)))
        suffix = ordered[cap:]
        if suffix:
            excess.append([domain, owner, len(suffix), key("excess", suffix)])
        return ordered[:cap]

    for path, rows in sorted(sites.items()):
        files[path] = []
        for site in prefix("site", path, map(list, rows), 64):
            files[path].extend(prefix("substitution", site, rows[tuple(site)].values(), 4))
    return dict(files=files, excess=excess)


def materialize(axes, rank):
    """One mixed-radix tuple, last axis fastest. Store edits in registration order."""
    values = []
    for axis in reversed(axes):
        rank, i = divmod(rank, len(axis))
        values.append(axis[i])
    require(rank == 0)
    return sorted(values)


def expand(family, registered, edits, *, reached=None):
    """R4-M/R5 arithmetic over a prevalidated roster, also used to verify skip logs.

    No Cartesian suffix is ever visited. Call nominations to derive the roster and
    reached sites from source and independently verified healthy activations.
    """
    admitted = limits(family, edits)
    unique = {}
    multiplicity = Counter()
    for path in registered:
        pk = encode(path)
        unique[pk] = path
        multiplicity[pk] += 1
        require(len(unique) <= 100000, "path cap")
    visits, log, axes, counts = [], [], {}, []
    skipped = [0, 0]
    cache = {}
    for pos, (pk, path) in enumerate(sorted(unique.items())):
        profile, endpoint, steps = path
        require(type(profile) is int and profile in (0, 1))
        require(len(steps) in (2, 3) and len({s[0][1] for s in steps}) == len(steps))
        counts.append(multiplicity[pk])
        files = []
        roots = []
        for fn, *_ in steps:
            sid, name, _, start, end = fn
            require(sid == endpoint[0])
            files.append(key("file", [sid, name]))
            observed = None if reached is None else reached[pk]
            selector = (tuple(fn), observed)
            if selector not in cache:
                column = [
                    e
                    for e in admitted["files"].get(name, [])
                    if start <= e[1] < e[2] <= end
                    and (observed is None or tuple(e[:3]) in observed)
                ]
                root = key("axis", column)
                axes[root] = column
                cache[selector] = root
            roots.append(cache[selector])
        columns = [axes[r] for r in roots]
        sizes = list(map(len, columns))
        total = prod(sizes)
        take = min(10000 - len(visits), total)
        skipped[profile] += total - take
        log.append([path, files, roots, sizes, take, total])
        for rank in range(take):
            visits.append([pos, rank, materialize(columns, rank)])
    return dict(
        axes=axes,
        log=log,
        ranges=key("ranges", log),
        multiplicity=counts,
        skipped=skipped,
        visits=visits,
        excess=admitted["excess"],
    )


def _inventory(source):
    """LG1 operators plus the two reviewed extended D roles (slice and repeat)."""
    standard = defaultdict(list)
    extra = defaultdict(list)
    for path, raw in sorted(source.files.items()):
        if not s.production(path, source.record["plan"]["roots"]):
            continue
        for site in legacy.sites(path, raw):
            edit = _edit(site)
            standard[tuple(edit[:3])].append(edit)
        offsets = [0]
        for line in raw.splitlines(keepends=True):
            offsets.append(offsets[-1] + len(line))
        for node in ast.walk(_parse(raw)):
            if isinstance(node, ast.Slice):
                items = (node.lower, node.upper)
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
                items = (node.left, node.right)
            else:
                continue
            for item in items:
                if not isinstance(item, ast.Constant) or type(item.value) is not int:
                    continue
                a, b = _span(offsets, item)
                old = raw[a:b]
                if not old.isdigit() or not 0 <= item.value < 2**31:
                    continue
                for delta in (-1, 1):
                    new = str(item.value + delta).encode()
                    extra[path, a, b].append([path, a, b, old.hex(), new.hex()])
    return standard, extra


def _identity(value):
    return type(value) is str and s.HEX.fullmatch(value)


def _verified_parent(source, parent, read):
    # The independent operator reopens both signed registrations through intake.
    # A caller-provided parent dictionary cannot authenticate its own Git blobs.
    if not callable(getattr(read, "history", None)):
        raise LookupError("missing independently registered history")
    approved = read.history(source.id, parent.id)
    for original, checked in zip((source, parent), approved, strict=True):
        require(original.id == checked.id and original.ancestry == checked.ancestry)
        require(intake.modes(original) == intake.modes(checked))
        require(
            intake.workspace(original, original.files) == intake.workspace(checked, checked.files)
        )
    return _project_parent(source, parent)


def _project_parent(source, parent):
    """Pure overlay for intake.history_binding. Independent approval precedes nominations."""
    require(parent is not None and source.record["parents"] == [parent.record["oid"]])
    require(source.ancestry[source.record["oid"]] == source.record["parents"])
    require(all(source.record["plan"][k] == parent.record["plan"][k] for k in ("roots", "origin")))
    intake.workspace(source, source.files)
    intake.workspace(parent, parent.files)

    def production(x):
        return {p: v for p, v in x.files.items() if s.production(p, x.record["plan"]["roots"])}

    original = production(parent)
    require(original.keys() == production(source).keys())
    return source.files | original


def _compiled(path, raw):
    """Compile as data. Never import a module, create a function or invoke guest code."""
    from .tracing import _instructions

    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    if raw.startswith(b"\xef\xbb\xbf"):
        offsets[0] = 3
    comparisons = {}
    for node in ast.walk(_parse(raw)):
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            a = _span(offsets, node.left)[1]
            b = _span(offsets, node.comparators[0])[0]
            op = raw[a:b].strip()
            if op in (b"==", b"!=", b"<", b">", b"<=", b">="):
                start = a + raw[a:b].index(op)
                comparisons[tuple(_span(offsets, node))] = (start, start + len(op))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        compiled = compile(raw, path, "exec", dont_inherit=True)
    digest = s.sha(raw)
    pending = [compiled]
    result = defaultdict(list)
    while pending:
        code = pending.pop()
        pending.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
        if code is compiled:
            continue
        mapping = [path, digest, code.co_firstlineno, _instructions(code)]
        sites = defaultdict(list)
        calls = defaultdict(list)
        instructions = list(dis.get_instructions(code, show_caches=True))
        for index, i in enumerate(instructions):
            line, last, col, end = i.positions
            if None in i.positions or i.opname == "CACHE":
                continue
            span = offsets[line - 1] + col, offsets[last - 1] + end
            if i.opname == "COMPARE_OP" and span in comparisons:
                sites[comparisons[span]].append(i.offset)
            if i.opname in ("LOAD_CONST", "RETURN_CONST"):
                sites[span].append(i.offset)
            if i.opname == "CALL":
                # f_lasti in the invoking Python frame points past CALL's cache words.
                while index + 1 < len(instructions) and instructions[index + 1].opname == "CACHE":
                    index += 1
                calls[span].append((i.offset, instructions[index].offset))
        ops = list(dis.get_instructions(code))
        entry = next(i for i, op in enumerate(ops) if op.opname == "RESUME")
        active = [op for op in ops[entry + 1 :] if op.opname != "RESUME"]
        after_end = {
            op.offset: active[i + 1].offset
            for i, op in enumerate(active[:-1])
            if op.opname == "END_FOR"
        }
        successors = {None: {active[0].offset} if active else set()}
        returns = set()
        for i, op in enumerate(active):
            follows = set()
            if op.opname in ("RETURN_VALUE", "RETURN_CONST"):
                returns.add(op.offset)
            else:
                if op.opcode in dis.hasjrel or op.opcode in dis.hasjabs:
                    # CPython 3.12's FOR_ITER exhausts past the internal END_FOR.
                    follows.add(
                        after_end.get(op.argval, op.argval)
                        if op.opname == "FOR_ITER"
                        else op.argval
                    )
                if i + 1 < len(active) and op.opname not in (
                    "JUMP_FORWARD",
                    "JUMP_BACKWARD",
                    "JUMP_BACKWARD_NO_INTERRUPT",
                ):
                    follows.add(active[i + 1].offset)
            successors[op.offset] = follows
        result[code.co_qualname].append((mapping, sites, calls, successors, returns))
    return result


def _witness(source, route, record, read):
    """Pin a reported site to the same actual native invocation on both cold runs.

    read.trace authenticates the physical native and traced receipt IDs, healthy
    assertion, ordered full trace and branch semantics before providing the
    original maps and enrolled call-phase case. No asserted index fallback.
    """
    trace = getattr(read, "trace", None)
    if not callable(trace):
        raise LookupError("authenticated native trace unavailable")
    path = record["path"]
    first = None
    for repeat, (bare, tracked) in enumerate(zip(record["native"], record["traced"], strict=True)):
        maps, case = trace(route, bare, tracked, repeat, path)
        require(case["node"] == record["node"] and encode(case["input"]) == encode(record["arg"]))
        frames, events = case["frames"], case["events"]
        require(0 < len(frames) <= 20000 and 0 < len(events) <= 100000)
        view = encode([maps, case])
        require(len(view) <= 8 << 20 and (first is None or first == view), "native trace drift")
        first = view
    modules = {}
    bound = {}
    names = {}
    for index, (ordinal, parent, name, lasti) in enumerate(frames, 1):
        require(type(ordinal) is int and ordinal == index and name not in names and name in maps)
        if ordinal == 1:
            require(parent is None and lasti is None)
        else:
            require(type(parent) is type(lasti) is int and parent in bound)
        filename = maps[name][0]
        require(filename in source.files and s.production(filename, source.record["plan"]["roots"]))
        if filename not in modules:
            modules[filename] = _compiled(filename, source.files[filename])
        matches = modules[filename].get(name, [])
        require(len(matches) == 1, "unbound or ambiguous code object")
        original, sites, calls, successors, returns = matches[0]
        require(encode(original) == encode(maps[name]), "native instruction map drift")
        bound[ordinal] = (filename, name, sites, calls, successors, returns)
        names[name] = ordinal
    executed = Counter()
    last = {}
    stack = []
    for ordinal, offset, _ in events:
        require(type(ordinal) is type(offset) is int and ordinal in bound)
        if ordinal not in last:
            parent = frames[ordinal - 1][1]
            require(ordinal == len(last) + 1 and parent == (stack[-1] if stack else None))
            if parent:
                # A generator resumed inside a C primitive (join) observes CALL
                # itself. Direct Python calls observe the trailing inline cache.
                generator = bound[ordinal][1].endswith(".<locals>.<genexpr>")
                require(
                    any(
                        last[parent] == call
                        and frames[ordinal - 1][3] == (call if generator else lasti)
                        for calls in bound[parent][3].values()
                        for call, lasti in calls
                    ),
                    "detached child",
                )
            stack.append(ordinal)
        require(stack and stack[-1] == ordinal, "wrong active invocation")
        require(offset in bound[ordinal][4][last.get(ordinal)], "invalid opcode path")
        last[ordinal] = offset
        executed[ordinal, offset] += 1
        if offset in bound[ordinal][5]:
            stack.pop()
    require(not stack and last.keys() == bound.keys(), "partial native trace")
    expected = {}
    if path:
        rank, endpoint, steps = path
        require(bound[1][:2] == tuple(endpoint[1:3]), "wrong endpoint frame")
        for j, (identity, caller, a, b, _) in enumerate(steps):
            owner, fn = identity[1:3]
            require(fn in names and bound[names[fn]][0] == owner)
            expected[owner] = names[fn]
            if rank and j == len(steps) - 1:
                continue
            parent = names[steps[j + 1][0][2]] if rank else 1
            require(bound[parent][0] == caller)
            ops = bound[parent][3].get((a, b), [])
            require(len(ops) == 1, "ambiguous native call")
            call, lasti = ops[0]
            require(frames[names[fn] - 1][1:] == [parent, fn, lasti], "sibling invocation")
            require(executed[parent, call] == 1, "missing native call")
    for p, a, b, num, offset in record["site"]:
        require(num in bound and bound[num][0] == p)
        if path:
            require(p in expected)
            outer = expected[p]
            if num != outer:
                require(
                    frames[num - 1][1] == outer
                    and bound[num][1] == bound[outer][1] + ".<locals>.<genexpr>"
                )
        require(bound[num][2].get((a, b)) == [offset], "wrong edited expression opcode")
        require(executed[num, offset] > 0, "unexecuted expression")


def _activation(source, route, record, known, standard, extra, parent, read):
    """Check the independent healthy index, never infer any site from a line alone."""
    _, sid, origin, arg, node, issue = route
    schema = "source workspace node preserve arg profile site path native traced issue parent"
    require(set(record) == set(schema.split()))
    unframe(record["arg"])
    require(
        record["source"] == sid and record["workspace"] == intake.workspace(source, source.files)
    )
    require(
        record["node"] == node and record["issue"] == issue and key("input", record["arg"]) == arg
    )
    require(_identity(record["preserve"]) and record["preserve"] != node)
    native, traced = record["native"], record["traced"]
    require(type(native) is type(traced) is list and len(native) == 2)
    require(len(traced) == (0 if origin == "H" else 2))
    require(
        all(map(_identity, native + traced)) and len(set(native + traced)) == len(native + traced)
    )
    path = record["path"]
    if origin == "D":
        require(encode(path) in known, "unregistered dependency path")
        require(record["profile"] == ("strict", "extended")[path[0]])
    else:
        require(path is None and record["profile"] == origin)
    hits = record["site"]
    require(type(hits) is list and len(hits) <= 100000)
    if origin == "H":
        require(parent is not None and record["parent"] == parent.id and not hits)
    else:
        require(record["parent"] is None and hits)
    sites = set()
    for p, a, b, ordinal, offset in hits:
        require(all(type(n) is int for n in (a, b, ordinal, offset)))
        require(0 < ordinal <= 20000 and offset >= 0 and offset % 2 == 0)
        site = (p, a, b)
        require(site in standard or (record["profile"] == "extended" and site in extra))
        require(site not in sites, "ambiguous expression activation")
        sites.add(site)
    if path:
        for fn, *_ in path[2]:
            require(any(p == fn[1] and fn[3] <= a < b <= fn[4] for p, a, b in sites))
    if origin != "H":
        _witness(source, route, record, read)
    return frozenset(sites)


_PRIORITY = ("origin", "seed", "edits", "behavior", "input", "node", "issue", "route", "cid")


def _freeze(family, rows):
    def rank(row):
        behavior, _, origin, arg, node, issue = row["route"]
        edits = row["edits"]
        return (
            "HBD".index(origin),
            key("edit", [13, family, origin, edits]),
            encode(edits),
            behavior,
            arg,
            node,
            issue or "",
            encode(row["route"]),
            row["cid"],
        )

    ordered = sorted(rows, key=lambda r: (rank(r), r["position"], r["proof"]))
    winners = {}
    counts = Counter()
    chosen, excess, dropped = [], [], []
    for row in ordered:
        starter = row["starter"]
        order = rank(row)
        if starter in winners:
            previous = winners[starter]
            reason = next(
                (k for k, x, y in zip(_PRIORITY, previous, order, strict=True) if x != y),
                "identical",
            )
            dropped.append([row["cid"], reason, previous[-1], row["proof"]])
        else:
            winners[starter] = order
            counts[order[0]] += 1
            if counts[order[0]] <= 100:
                chosen.append(row)
            else:
                excess.append(row["cid"])
    return dict(associations=ordered, selected=chosen, dropped=dropped, excess=excess)


def _candidate(route, public, edits, lineage):
    behavior, sid, origin, arg, node, issue = route
    return key("candidate", [sid, public, origin, edits, behavior, arg, node, issue, lineage])


def nominations(source, routes, read, lineage, *, parent=None):
    """R15, one family. No scorer or guest dispatch.

    read(route) is the independent lane's exact verified healthy index. Its
    trace(route,native,traced,repeat,path) reopens the authenticated physical
    pair, validates actual branch choices and returns (maps, native case).
    history(fix_id,parent_id) reopens both signed intake records and must
    also authenticate the pre-fix issue binding and passing regression.
    Each row binds the two receipts per domain, path, node, preservation input,
    and [path,start,end,invocation,offset] sites. Never pass unverified claims.
    """
    require(type(lineage) is list and lineage and all(map(_identity, lineage)))
    require(type(routes) is list and len(encode(routes)) <= 8 << 20)
    family = source.record["plan"]["origin"]
    sid = source.id
    graph = paths(source)
    require(not graph["overflow"], "withheld family")
    known = {encode(p) for p in graph["paths"]}
    standard, extra = _inventory(source)
    history = None if parent is None else _verified_parent(source, parent, read)
    roster = []
    by_path = defaultdict(list)
    reached = defaultdict(set)
    pending = []
    proofs = {}
    associations = []
    unbound = []
    counts = Counter(map(encode, routes))
    for wire in sorted(counts):
        route = s.decode(wire)
        behavior, subject, origin, arg, node, issue = route
        require(origin in ("H", "B", "D") and subject == sid)
        require(all(map(_identity, [behavior, arg, node])))
        require(_identity(issue) if origin == "H" else issue is None)
        index = read(route)
        require(type(index) is list)
        if not index:
            unbound.append([route, counts[wire]])
        for row in index:
            sites = _activation(source, route, row, known, standard, extra, parent, read)
            proof = key("activation", row)
            proofs[proof] = row
            entry = (route, proof, sites)
            if origin == "D":
                path = row["path"]
                pk = encode(path)
                roster.append(path)
                reached[pk].update(sites)
                by_path[pk].append(entry)
            else:
                pending.append(entry)

    def submit(entry, edits, position):
        route, proof, sites = entry
        origin = route[2]
        if origin != "H" and not all(tuple(e[:3]) in sites for e in edits):
            return False
        require(len(associations) < 100000, "association limit")
        files = variant(source, origin, edits, 0, parent=history if origin == "H" else None)
        public = intake.starter(source, files)
        cid = _candidate(route, public, edits, lineage)
        associations.append(
            dict(
                cid=cid,
                route=route,
                edits=edits,
                profile=proofs[proof]["profile"],
                proof=proof,
                position=position,
                starter=public,
                lineage=lineage,
                multiplicity=counts[encode(route)],
            )
        )
        return True

    all_sites = set().union(*reached.values(), *(entry[2] for entry in pending))
    substitutions = [
        e for site in all_sites for e in (*standard.get(site, ()), *extra.get(site, ()))
    ]
    prefix = limits(family, substitutions)
    for entry in pending:
        if entry[0][2] == "H":
            submit(entry, hunks(source.files, history), [])
        else:
            for edits in prefix["files"].values():
                for e in edits:
                    if tuple(e[:3]) in standard:
                        submit(entry, [e], [])
    stream = expand(
        family,
        roster,
        substitutions,
        reached={pk: frozenset(sites) for pk, sites in reached.items()},
    )
    missed = []
    for pos, rank, edits in stream["visits"]:
        pk = encode(stream["log"][pos][0])
        matched = False
        for entry in by_path[pk]:
            matched |= submit(entry, edits, [pos, rank])
        if not matched:
            missed.append([pos, rank])
    return dict(
        _freeze(family, associations),
        stream=stream,
        proofs=proofs,
        unbound=unbound,
        unwitnessed=missed,
    )


def sequence(machine, observe):
    """LG1 framed, legal reset search and shrinking, within a shared 4,096 calls."""
    if machine.task == machine.oracle:
        return None
    return legacy.sequence(machine, observe)


def feature(changes, issue, observe):
    """Reconstruct only an independently linked feature, with paired native observations.

    The private observation adapter verifies the signed issue, fresh receipt,
    untouched suite and assertion/preservation identities for each projection.
    """
    require(len(issue) == 3 and _identity(issue[0]))
    closure = features.isolate(changes)
    require(issue[1:] == [closure.parent, closure.child])
    require(all(s.OID.fullmatch(oid) for oid in issue[1:]))
    parent, child = {}, {}
    for change in changes:
        for path, raw in change.before.items():
            parent.setdefault(path, raw)
        child.update(change.after)
    require(parent == closure.starter and child == closure.restored and hunks(child, parent))
    evidence = []
    seen = set()
    observed = {}
    for name, files in (
        ("parent", parent),
        ("child", child),
        ("removed", closure.starter),
        ("restored", closure.restored),
    ):
        for repeat in range(2):
            attempt, witness, control = observe(name, repeat, files.copy())
            require(_identity(attempt) and attempt not in seen)
            seen.add(attempt)
            unframe(witness)
            unframe(control)
            observed.setdefault(name, encode(witness))
            require(observed[name] == encode(witness))
            require(encode(control) == encode(["bool", True]))
            evidence.append([name, repeat, attempt, witness, control])
    require(observed["parent"] == observed["removed"] == encode(["bool", False]))
    require(observed["child"] == observed["restored"] == encode(["bool", True]))
    return dict(issue=issue, closure=list(closure.order), evidence=evidence)


_COMPARE = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


def _strict(fn, arg):
    """The deliberately narrow single-scalar R9 profile. Never eval source text."""
    names = _args(fn)
    require(len(names) == 1 and type(arg) in (bool, int, str))

    def value(node):
        if isinstance(node, ast.Name) and node.id == names[0]:
            return arg
        require(isinstance(node, ast.Constant) and type(node.value) is type(arg))
        return node.value

    body = _body(fn)
    require(len(body) == 1 and isinstance(body[0], ast.Return))
    expr = body[0].value
    cmp = expr.test if isinstance(expr, ast.IfExp) else expr
    require(_terminal(fn, cmp) == 0 and type(cmp.ops[0]) in _COMPARE)
    result = _COMPARE[type(cmp.ops[0])](value(cmp.left), value(cmp.comparators[0]))
    if isinstance(expr, ast.IfExp):
        return value(expr.body if result else expr.orelse)
    return result


def _first(files, step, fn, edit, operand):
    """Derive the first numeric value directly at the registered use, before recoding."""
    p, a, _, _, _ = edit
    raw = files[p]
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    require(step[1] == p)
    writes = Counter(
        n.id
        for n in _nodes(fn)
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
    )
    copies = {}
    for statement in _body(fn):
        if (
            isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
        ):
            name = statement.targets[0].id
            if writes[name] == 1 and name not in _args(fn):
                copies[name] = statement.value

    def direct(node):
        # Go strictly backwards through a single local store per name.
        while isinstance(node, ast.Name) and node.id in copies:
            prev = copies[node.id]
            if _span(offsets, prev)[1] > _span(offsets, node)[0]:
                return False
            node = prev
        return isinstance(node, ast.Call) and _span(offsets, node) == step[2:4]

    def literal(node):
        return isinstance(node, ast.Constant) and type(node.value) is int

    def target(node):
        return literal(node) and _span(offsets, node)[0] == a

    results = []
    for expr in _nodes(fn):
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Mult):
            for use, n in ((expr.left, expr.right), (expr.right, expr.left)):
                if target(n) and direct(use):
                    require(type(operand) is int)
                    results.append(operand * n.value)
        if (
            isinstance(expr, ast.Call)
            and isinstance(expr.func, ast.Name)
            and expr.func.id == "int"
            and len(expr.args) == 2
            and not expr.keywords
        ):
            use, base = expr.args
            if (
                not isinstance(use, ast.Subscript)
                or not direct(use.value)
                or not isinstance(use.slice, ast.Slice)
            ):
                continue
            low, high = use.slice.lower, use.slice.upper
            if target(low) or target(high):
                names = _Writes()
                names.visit(_parse(raw))
                for stmt in fn.body:
                    names.visit(stmt)
                require("int" not in names.names and "int" not in _args(fn), "shadowed int")
                require(type(operand) is str and literal(base) and 2 <= base.value <= 36)
                require(use.slice.step is None)
                require(all(n is None or literal(n) for n in (low, high)))
                text = operand[low.value if low else None : high.value if high else None]
                require(text.isascii() and text.isalnum())
                results.append(int(text, base.value))
    require(len(results) == 1, "unregistered or indirect operation")
    return results[0]


def _check_observations(plan, files, edge, data):
    """Join original invocation and site keys with the two typed probe observations."""
    require(type(data) is list and len(data) == 2 and encode(data[0]) == encode(plan["site"]))
    require(type(data[1]) is list and len(data[1]) == 2)
    path = plan["path"]
    steps = path[2] if path else []
    functions = []
    edits = {e[0]: e for e in plan["edits"]}
    for identity, *_ in steps:
        p, name = identity[1:3]
        matches = [
            n for n in _parse(files[p]).body if isinstance(n, ast.FunctionDef) and n.name == name
        ]
        require(len(matches) == 1)
        functions.append(matches[0])
    for arg, (out, hops) in zip(plan["inputs"], data[1], strict=True):
        final = unframe(out)
        require(len(hops) == max(0, len(steps) - 1))
        if not steps:
            continue
        strict = path[0] == 0
        if strict:
            expected = _strict(functions[0], unframe(arg))
        for i, (raw, used, early) in enumerate(hops):
            value = unframe(raw)
            operand = unframe(used)
            require(type(value) in (bool, int, str) and type(value) is type(operand))
            if edge != i:
                require(encode(raw) == encode(used))
            if strict:
                require(encode(raw) == encode(frame(expected)))
                expected = _strict(functions[i + 1], operand)
            else:
                edit = edits[steps[i + 1][0][1]]
                expected = _first(files, steps[i], functions[i + 1], edit, operand)
            require(encode(early) == encode(frame(expected)), "first result mismatch")
        if strict:
            require(encode(out) == encode(frame(expected)))
        else:
            require(type(final) is int)
    return data[1]


def _sensitivity(raw, bits, strict):
    full = len(raw) - 1
    terminal = [unframe(row[0][0]) for row in raw]
    for i, (up, down) in enumerate(zip(bits[:-1], bits[1:], strict=True)):
        facts = [row[0][1][i] for row in raw]
        early = [unframe(f[2]) for f in facts]
        for mask in range(full + 1):
            # A downstream edit must never change an upstream producer.
            if mask & down:
                require(encode(facts[mask][0]) == encode(facts[mask ^ down][0]))
            if strict and mask != full:
                continue
            if mask & up:
                require(encode(facts[mask][0]) != encode(facts[mask ^ up][0]))
                require(early[mask] != early[mask ^ up], "unrelated pair")
                if mask & down:
                    require(early[mask] != early[mask ^ down])
        if not strict:
            require(_contrast(early, full, up, down) != 0, "no pre-recoding interaction")
            require(_contrast(terminal, full, up, down) != 0, "no terminal interaction")


def _hook(domain, edge, seen, base, donor):
    for (out, hops), (plain, before), (other, cross) in zip(seen, base, donor, strict=True):
        raw, used, early = hops[edge]
        require(encode(hops[:edge]) == encode(before[:edge]))
        require(encode(raw) == encode(before[edge][0]))
        if domain == "crossover":
            require(encode(used) == encode(cross[edge][0]))
            require(encode(early) == encode(cross[edge][2]) and encode(out) == encode(other))
            require(encode(hops[edge + 1 :]) == encode(cross[edge + 1 :]))
        else:
            require((encode(raw) == encode(used)) == (domain == "identity"))
            require((encode(out) != encode(plain)) == (domain == "relevant"))
            if domain == "identity":
                require(encode(hops) == encode(before))


def intervene(source, candidate, activation, cases, read, *, parent=None):
    """Replay the same intervention schedule at admission, stage 6 and offline.

    The lane supplies a freshly recomputed nomination and an authenticated
    read(request,files) adapter. It verifies every trace, physical request, nonce,
    signed intervention transformation, original instruction, and native suite.
    The reduced data here are not standalone evidence. No dispatch authority.
    """
    route = candidate["route"]
    edits = candidate["edits"]
    origin = route[2]
    profile = candidate["profile"]
    require(candidate["proof"] == key("activation", activation))
    require(profile == activation["profile"] and source.id == route[1])
    graph = paths(source)
    require(not graph["overflow"])
    standard, extra = _inventory(source)
    sites = _activation(
        source,
        route,
        activation,
        {encode(p) for p in graph["paths"]},
        standard,
        extra,
        parent,
        read,
    )
    history = _verified_parent(source, parent, read) if origin == "H" else None
    if origin != "H":
        for e in edits:
            loc = tuple(e[:3])
            require(loc in sites and e in standard.get(loc, []) + extra.get(loc, []))
    require(len(cases) == 2)
    for arg, expected in cases:
        unframe(arg)
        unframe(expected)
    require(encode(cases[0][0]) == encode(activation["arg"]) != encode(cases[1][0]))
    require(origin != "D" or len(edits) == len(activation["path"][2]))
    plans = dict(
        source=source.id,
        profile=profile,
        path=activation["path"],
        site=activation["site"],
        candidate=candidate["cid"],
        edits=edits,
        node=route[4],
        preserve=activation["preserve"],
        inputs=[x[0] for x in cases],
        endpoint=key("endpoint", [route[0], route[4]]),
    )
    full = (1 << len(edits)) - 1
    masks = list(range(full + 1)) if origin == "D" else [0, full]
    variants = {m: variant(source, origin, edits, m, parent=history) for m in masks}
    require(candidate["starter"] == intake.starter(source, variants[0]))
    require(
        candidate["cid"] == _candidate(route, candidate["starter"], edits, candidate["lineage"])
    )
    trees = {m: intake.workspace(source, files) for m, files in variants.items()}
    require(len(set(trees.values())) == len(masks))
    bits = []
    if origin == "D":
        files = [e[0] for e in edits]
        bits = [1 << files.index(step[0][1]) for step in activation["path"][2]]
    jobs = []
    evidence = {}

    def collect(repeat, mask, domain, edge=None, donors=None):
        q = dict(
            plans,
            repeat=repeat,
            mask=mask,
            workspace=trees[mask],
            domain=domain,
            edge=edge,
            donors=donors,
        )
        wire = encode(q)
        answer = read(s.decode(wire), variants[mask].copy())
        require(set(answer) == {"request", "attempt", "data"} and encode(answer["request"]) == wire)
        attempt = answer["attempt"]
        require(
            _identity(attempt) and attempt not in jobs + activation["native"] + activation["traced"]
        )
        jobs.append(attempt)
        data = answer["data"]
        digest = key("observation", data)
        require(evidence.setdefault((mask, domain, edge), digest) == digest, "repeat drift")
        if domain == "native":
            expected = [None if mask == full else plans["endpoint"], True]
            require(encode(data) == encode(expected), "wrong assertion or preservation")
            return None
        return _check_observations(plans, variants[mask], edge, data)

    for repeat in range(2):
        raw = []
        for mask in masks:
            collect(repeat, mask, "native")
            trace = collect(repeat, mask, "native-traced") if origin != "H" else None
            pair = collect(repeat, mask, "raw")
            if trace is not None:
                require(encode(pair) == encode(trace))
            require((encode(pair[0][0]) == encode(cases[0][1])) == (mask == full))
            require(encode(pair[1][0]) == encode(cases[1][1]))
            raw.append(pair)
        if bits:
            _sensitivity(raw, bits, profile == "strict")
        if profile == "extended":
            for mask in masks:
                for i, bit in enumerate(bits[:-1]):
                    donor = raw[mask ^ bit]
                    for domain in ("identity", "relevant", "irrelevant", "crossover"):
                        donors = [r[1][i][0] for r in donor] if domain == "crossover" else None
                        seen = collect(repeat, mask, domain, i, donors)
                        _hook(domain, i, seen, raw[mask], donor)
    root = key("intervention", [plans, cases, jobs, list(evidence.values())])
    return dict(jobs=jobs, masks=len(masks), root=root)
