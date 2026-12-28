"""Private H9 controls. Never import or execute input code here.

The caller authenticates the production inputs, fixed suite, guest executions,
independent shortcut reviews and blind session. The proof is for private replay.
"""

import ast
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from heapq import nsmallest
from itertools import combinations, zip_longest
from pathlib import PurePosixPath
from textwrap import dedent

from . import Reject, digest, encode, require
from .h9_history import identity, seed

CATEGORIES = (
    "Graph traversal and resolution",
    "Parsing and grammar",
    "Incremental protocols",
    "Compatibility and dispatch",
    "Numerical or ordering boundaries",
    "Error propagation",
)
_MAX_GROUPS, _MAX_PAIRS, _MAX_SHORTCUTS = 8, 8, 12
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_STRATEGIES = ("constant", "lookup", "branch", "state_loss")


def _parse(raw):
    try:
        return ast.parse(raw)
    except (SyntaxError, ValueError, RecursionError, UnicodeError) as exc:
        raise Reject("unsupported control syntax") from exc


def _definitions(module, owner=""):
    for node in module.body:
        if isinstance(node, ast.ClassDef):
            yield from _definitions(node, owner + node.name + ".")
        elif isinstance(node, _FUNCTIONS):
            yield owner + node.name, node


def _logic(fn):
    """Ignore docstrings, local spelling, annotations and trivial return temporaries."""
    if fn is None:
        return None
    body = [
        deepcopy(n)
        for n in fn.body
        if not isinstance(n, ast.Pass)
        and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))
    ]
    if len(body) >= 2:
        assign, ret = body[-2:]
        if (
            isinstance(assign, ast.Assign)
            and len(assign.targets) == 1
            and isinstance(assign.targets[0], ast.Name)
            and isinstance(ret, ast.Return)
            and isinstance(ret.value, ast.Name)
            and ret.value.id == assign.targets[0].id
        ):
            body[-2:] = [ast.Return(value=assign.value)]
    local = [node.arg for node in ast.walk(fn.args) if isinstance(node, ast.arg)]
    root = ast.Module(body=body, type_ignores=[])
    local.extend(
        n.id for n in ast.walk(root) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    )
    names = {name: f"@{i}" for i, name in enumerate(dict.fromkeys(local))}
    for node in ast.walk(root):
        if isinstance(node, ast.Name) and node.id in names:
            node.id = names[node.id]
    return digest(ast.dump(root).encode())


def _difference(old, new):
    """Count changed syntax nodes, excluding positions and unchanged subtrees."""
    if type(old) is not type(new):
        return sum(sum(1 for _ in ast.walk(n)) for n in (old, new) if isinstance(n, ast.AST))
    count = 0
    changed = False
    for field, value in ast.iter_fields(new):
        previous = getattr(old, field)
        pairs = zip_longest(previous, value) if isinstance(value, list) else [(previous, value)]
        for a, b in pairs:
            if isinstance(a, ast.AST) or isinstance(b, ast.AST):
                count += _difference(a, b)
            elif a != b:
                changed = True
    return count + int(changed)


@dataclass(frozen=True)
class _Edit:
    path: str
    name: str
    old: ast.AST | None
    new: ast.AST

    @property
    def symbol(self):
        return self.path + "::" + self.name


def _edits(before, after):
    for path in sorted(after):
        if not path.endswith(".py") or after[path] == before.get(path):
            continue
        old = dict(_definitions(_parse(before.get(path, b""))))
        seen = set()
        for name, fn in _definitions(_parse(after[path])):
            if _logic(fn) == _logic(old.get(name)):
                continue
            require(name not in seen, "ambiguous changed definition")
            seen.add(name)
            yield _Edit(path, name, old.get(name), fn)


def _groups(edits):
    # A caller relying on a newly introduced helper cannot be restored without it.
    # Merge connected components before emitting partials, including method calls.
    introduced = defaultdict(list)
    for edit in edits:
        if edit.old is None:
            introduced[edit.new.name].append(edit)
    links = defaultdict(set)
    for edit in edits:
        for node in ast.walk(edit.new):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", None))
            options = introduced.get(name, [])
            if len(options) == 1:
                target = options[0]
                links[edit].add(target)
                links[target].add(edit)
    seen = set()
    groups = {}
    for edit in edits:
        if edit in seen:
            continue
        require(len(groups) < _MAX_GROUPS, "group cap reached")
        pending = [edit]
        members = []
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current)
                members.append(current)
                pending.extend(links[current] - seen)
        members.sort(key=lambda e: e.symbol)
        group_id = identity("group", [m.symbol for m in members])
        groups[group_id] = members
    require(len(groups) >= 2, "inseparable edits")
    return groups


def _span(fn):
    return min(n.lineno for n in [fn, *fn.decorator_list]) - 1, fn.end_lineno


def _imports(tree):
    return {
        ast.dump(n): n
        for n in tree.body
        if isinstance(n, (ast.Import, ast.ImportFrom))
        and getattr(n, "module", None) != "__future__"
    }


def _bindings(node):
    return {a.asname or a.name.split(".")[0] for a in node.names}


def _loads(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _restore_imports(old, current, lines, original, omitted):
    """Keep shared imports. Bring back old dependencies of a restored operation."""
    prior, imports = _imports(old), _imports(current)
    if prior.keys() == imports.keys():
        return
    used = _loads(current)
    needed = set().union(*(_loads(e.old) for e in omitted if e.old))
    removed = set().union(*(_loads(e.new) for e in omitted))
    retained = set()
    for key, node in reversed(imports.items()):
        names = _bindings(node)
        if key not in prior and names <= removed and not names & used:
            require(not node.col_offset, "inseparable import")
            del lines[node.lineno - 1 : node.end_lineno]
        else:
            retained.update(names)
    insert = []
    for key, node in prior.items():
        names = _bindings(node)
        if key not in imports and names & needed:
            require(not names & retained and not node.col_offset, "inseparable import")
            insert.extend(original[node.lineno - 1 : node.end_lineno])
    if insert:
        at = current.body[0].end_lineno if ast.get_docstring(current) is not None else 0
        for node in current.body:
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                at = node.end_lineno
        lines[at:at] = insert


def _restore(path, before, after, omitted):
    lines = after[path].splitlines(keepends=True)
    old = before.get(path, b"").splitlines(keepends=True)
    for edit in sorted(omitted, key=lambda e: e.new.lineno, reverse=True):
        start, end = _span(edit.new)
        replacement = []
        if edit.old:
            a, b = _span(edit.old)
            replacement = old[a:b]
            if end < len(lines) and not replacement[-1].endswith(b"\n"):
                replacement[-1] += b"\n"
        elif edit.new.col_offset:
            replacement = [lines[start][: edit.new.col_offset] + b"pass\n"]
        lines[start:end] = replacement
    parent = _parse(before.get(path, b""))
    _restore_imports(parent, _parse(b"".join(lines)), lines, old, omitted)
    source = b"".join(lines)
    if ast.dump(_parse(source)) == ast.dump(parent):
        return before.get(path)
    return source


def _statements(fn):
    def visit(node):
        if isinstance(node, (*_FUNCTIONS, ast.ClassDef, ast.Lambda)):
            return
        yield node
        for child in ast.iter_child_nodes(node):
            yield from visit(child)

    for stmt in fn.body:
        yield from visit(stmt)


def _lookup(edit, examples):
    rows = examples.get(edit.name)
    if not rows:
        return None
    args = [a.arg for a in (*edit.new.args.posonlyargs, *edit.new.args.args)]
    if args and args[0] in {"self", "cls"}:
        args.pop(0)
    require(args, "lookup needs arguments")
    # Only an explicitly supplied public example may contribute literals.
    encode(rows)
    result = "None"
    for row in reversed(rows):
        require(len(row["args"]) == len(args), "lookup example arity")
        result = f"{row['result']!r} if [{', '.join(args)}] == {row['args']!r} else ({result})"
    return "return " + result


def _targets(edit, examples):
    fn = edit.new
    if any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in _statements(fn)):
        return
    returns = [n.value for n in _statements(fn) if isinstance(n, ast.Return) and n.value]
    if returns:
        body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
        if body:
            constant = next(
                (n.value for n in returns if isinstance(n, ast.Constant) and n.value is not None),
                0,
            )
            yield "constant", body[0], body[-1], f"return {constant!r}"
            if lookup := _lookup(edit, examples):
                yield "lookup", body[0], body[-1], lookup
    for node in _statements(fn):
        if isinstance(node, (ast.If, ast.IfExp)):
            yield "branch", node.test, node.test, "False"
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, (ast.Attribute, ast.Subscript)) for t in targets):
                yield "state_loss", node, node, "pass"


def _shortcut_targets(groups, examples):
    for gid, edits in groups.items():
        for edit in edits:
            for strategy, start, end, patch in _targets(edit, examples):
                target = identity(
                    "shortcut", [edit.symbol, strategy, start.lineno, start.col_offset, patch]
                )
                order = (_STRATEGIES.index(strategy), seed("shortcut", target), target)
                yield order, gid, edit, strategy, start, end, patch


def _replacement(raw, start, end, patch):
    lines = raw.splitlines(keepends=True)
    a, b = start.lineno - 1, end.end_lineno - 1
    source = b"".join(
        [
            *lines[:a],
            lines[a][: start.col_offset],
            patch.encode(),
            lines[b][end.end_col_offset :],
            *lines[b + 1 :],
        ]
    )
    _parse(source)
    return source


def _hashes(files):
    return {path: digest(data) if data is not None else None for path, data in files.items()}


def _production(path):
    p = PurePosixPath(path)
    return (
        p.suffix == ".py"
        and not p.is_absolute()
        and path == str(p)
        and not any(c in path for c in ("\\", ":", "\0"))
        and not any(
            part in {"..", "test", "tests", "testing"} or part.endswith("_tests")
            for part in p.parts
        )
        and not p.name.startswith(("test_", "conftest."))
        and not p.name.endswith("_test.py")
    )


def propose(before: dict[str, bytes], after: dict[str, bytes], *, examples=None):
    """Apply each sparse overlay to the production parent, deleting None paths."""
    base = {
        path: after.get(path)
        for path in sorted(before.keys() | after.keys())
        if before.get(path) != after.get(path)
    }
    require(all(map(_production, base)), "invalid production path")
    edits = list(_edits(before, after))
    groups = _groups(edits)
    controls, pairs, shortcuts, caps = [], [], [], []
    reference = identity("overlay", _hashes(base))
    seen = {identity("overlay", {}): "starter", reference: "reference"}
    original = _hashes(before)
    trees = {"starter": identity("tree", original), "reference": identity("tree", _hashes(after))}

    def add(kind, overlay, group_ids, **metadata):
        overlay = {p: raw for p, raw in overlay.items() if raw != before.get(p)}
        hashes = _hashes(overlay)
        key = identity("overlay", hashes)
        if key not in seen:
            seen[key] = key
            trees[key] = identity("tree", {p: h for p, h in (original | hashes).items() if h})
            controls.append(dict(id=key, kind=kind, overlay=overlay, groups=group_ids, **metadata))
        return seen[key]

    def omit(ids):
        by_path = defaultdict(list)
        for gid in ids:
            for edit in groups[gid]:
                by_path[edit.path].append(edit)
        restored = {p: _restore(p, before, after, selected) for p, selected in by_path.items()}
        return add("omission" if len(ids) == 1 else "neither", base | restored, ids)

    rows = [
        dict(
            id=gid,
            symbols=[e.symbol for e in members],
            nodes=sum(_difference(e.old, e.new) for e in members),
            omission=omit([gid]),
        )
        for gid, members in sorted(groups.items())
    ]
    candidates = []
    for a, b in combinations(rows, 2):
        pair = identity("pair", [a["id"], b["id"]])
        candidates.append((a["nodes"] + b["nodes"], seed("pair", pair), pair, a, b))
    for size, _, pair, a, b in sorted(candidates)[:_MAX_PAIRS]:
        ids = [a["id"], b["id"]]
        pairs.append(
            dict(
                id=pair,
                groups=ids,
                nodes=size,
                neither=omit(ids),
                a_only=b["omission"],
                b_only=a["omission"],
                both="reference",
            )
        )
    targets = nsmallest(
        _MAX_SHORTCUTS, _shortcut_targets(groups, examples or {}), key=lambda t: t[0]
    )
    for _, group, edit, strategy, start, end, patch in targets:
        source = _replacement(after[edit.path], start, end, patch)
        key = add("shortcut", base | {edit.path: source}, [group], strategy=strategy)
        if key not in ("starter", "reference"):
            shortcuts.append(dict(id=key, strategy=strategy, group=group))
    if len(groups) == _MAX_GROUPS:
        caps.append("groups")
    if len(candidates) >= _MAX_PAIRS:
        caps.append("pairs")
    if len(targets) >= _MAX_SHORTCUTS:
        caps.append("shortcuts")
    return dict(
        groups=rows,
        pairs=pairs,
        controls=controls,
        shortcuts=shortcuts,
        caps=caps,
        original={e.symbol: _logic(e.old) for e in edits},
        solution={e.symbol: _logic(e.new) for e in edits},
        trees=trees,
    )


def _operation(call):
    fn = call.func
    return getattr(fn, "id", getattr(fn, "attr", None))


def _assertion(stmt):
    """Return the observed expression, its expected result and any expected exception."""
    if isinstance(stmt, ast.Assert):
        test = stmt.test
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
            return test.left, test.comparators[0], False
        if isinstance(test, ast.Call):
            return test, ast.Constant(True), False
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        call = stmt.value
        if _operation(call) == "assertEqual" and len(call.args) >= 2:
            return call.args[0], call.args[1], False
    if isinstance(stmt, ast.With) and len(stmt.items) == len(stmt.body) == 1:
        call = stmt.items[0].context_expr
        if (
            isinstance(call, ast.Call)
            and _operation(call) in {"raises", "assertRaises"}
            and len(call.args) == 1
            and isinstance(call.args[0], (ast.Name, ast.Attribute))
            and isinstance(stmt.body[0], ast.Expr)
        ):
            return stmt.body[0].value, call.args[0], True
    raise Reject("missing single combined assertion")


def _trace(source, public):
    """Follow a single value backwards through calls, assignments or one receiver."""
    body = _parse(dedent(source)).body
    if len(body) == 1 and isinstance(body[0], _FUNCTIONS):
        body = body[0].body
    require(body, "empty combined observation")
    value, expected, error = _assertion(body[-1])
    assigned, updates = {}, defaultdict(list)
    for index, node in enumerate(body[:-1]):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            require(isinstance(target, ast.Name), "ambiguous combined binding")
            assigned[target.id] = (index, node.value)
            updates.pop(target.id, None)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            require(
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and _operation(call) in public,
                "unrelated combined check",
            )
            updates[call.func.value.id].append((index, call))
        elif not isinstance(node, (ast.Import, ast.ImportFrom)):
            raise Reject("unsupported combined setup")

    limit = len(body)
    chain = []
    state = False
    while True:
        if isinstance(value, ast.Name) and value.id in assigned:
            index, binding = assigned[value.id]
            require(index < limit, "ambiguous combined binding")
            value, limit = binding, index
        if not isinstance(value, ast.Call) or _operation(value) not in public:
            break
        chain.append(value)
        receiver = getattr(value.func, "value", None)
        if isinstance(receiver, ast.Name) and receiver.id in updates:
            prior = [step for i, step in updates[receiver.id] if i < limit]
            if prior:
                state = True
                chain.extend(reversed(prior))
                break
        inputs = [receiver, *value.args, *(kw.value for kw in value.keywords)]
        upstream = [
            v
            for v in inputs
            if isinstance(v, ast.Call) or (isinstance(v, ast.Name) and v.id in assigned)
        ]
        if len(upstream) != 1:
            break
        value = upstream[0]
    chain.reverse()
    require(len({_operation(c) for c in chain}) >= 2, "no shared operation trace")
    return chain, expected, state, error


def _literal(expr):
    try:
        return ast.literal_eval(expr)
    except (ValueError, TypeError, SyntaxError, RecursionError):
        return None


def _multi_edge(args, result):
    if len(args) != 2 or not isinstance(args[0], dict):
        return False
    mapping, current = args
    visited = set()
    while type(current) in (int, str) and current in mapping and current not in visited:
        visited.add(current)
        current = mapping[current]
        if len(visited) >= 2 and current == result and current is not None:
            return True
    return False


def _composition(value):
    if type(value) is not str:
        return False
    try:
        expr = ast.parse(value, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        return False
    constructs = (
        ast.Subscript,
        ast.Attribute,
        ast.Call,
        ast.BinOp,
        ast.BoolOp,
        ast.Compare,
        ast.UnaryOp,
        ast.Dict,
        ast.List,
        ast.Tuple,
    )
    return len({type(n) for n in ast.walk(expr) if isinstance(n, constructs)}) >= 2


def _boundary(values, result):
    if not (
        isinstance(values, (list, tuple))
        and isinstance(result, (list, tuple))
        and len(values) == len(result)
        and all(type(v) is int for v in values)
    ):
        return False
    if all(type(v) is int for v in result):
        return 1 < len(set(values)) < len(values) and list(result) in (
            sorted(values),
            sorted(values, reverse=True),
        )
    # Consecutive integers straddling a single observed predicate transition.
    return (
        len(values) >= 3
        and all(type(v) is bool for v in result)
        and all(v == values[0] + i for i, v in enumerate(values))
        and sum(a != b for a, b in zip(result[:-1], result[1:], strict=True)) == 1
    )


def classify(observation):
    """Derive categories from the joint check, never its labels or the project name."""
    public = set(observation["operations"])
    chain, expected, state, error = _trace(observation["source"], public)
    inputs = [*chain[0].args, *(kw.value for kw in chain[0].keywords)]
    args = [_literal(arg) for arg in inputs]
    result = _literal(expected)
    dispatch = (
        isinstance(expected, ast.Call)
        and _operation(expected) in public - {_operation(c) for c in chain}
        and not expected.keywords
        and inputs
        and [ast.dump(arg) for arg in inputs] == [ast.dump(arg) for arg in expected.args]
    )
    checks = (
        _multi_edge(args, result),
        any(_composition(arg) for arg in args),
        state,
        dispatch,
        any(_boundary(arg, result) for arg in args),
        error,
    )
    categories = [c for c, ok in zip(CATEGORIES, checks, strict=True) if ok]
    require(categories, "unsupported challenge type")
    return dict(
        primary=categories[0],
        secondary=categories[1:],
        operations=[_operation(call) for call in chain],
        trace=[ast.unparse(call) for call in chain],
        input=[ast.unparse(arg) for arg in inputs],
        expected=ast.unparse(expected),
    )


def _text(value):
    return type(value) is str and bool(value.strip())


def _validate_observations(observations):
    require(type(observations) is dict and observations, "missing observations")
    for node, obs in observations.items():
        require(
            _text(node)
            and type(obs) is dict
            and all(_text(obs.get(k)) for k in ("obligation", "source", "clause"))
            and type(obs.get("line")) is int
            and obs["line"] > 0
            and type(obs.get("operations")) is list
            and obs["operations"]
            and all(map(_text, obs["operations"])),
            "invalid observation",
        )
    for key in ("clause", "obligation"):
        require(len({o[key] for o in observations.values()}) >= 3, "too few distinct obligations")


def _round(row, observations):
    require(
        type(row) is dict and not row.get("collection") and row.get("errors") == [],
        "control execution error",
    )
    inventory = set()
    for key in ("passed", "failed", "skipped"):
        nodes = row.get(key)
        require(
            type(nodes) is list
            and all(map(_text, nodes))
            and len(nodes) == len(set(nodes))
            and not inventory.intersection(nodes),
            "invalid control inventory",
        )
        inventory.update(nodes)
    if "tests" in row:
        require(
            type(row["tests"]) is list
            and len(row["tests"]) == len(inventory)
            and set(row["tests"]) == inventory,
            "incomplete control inventory",
        )
    problems = row.get("failures")
    require(
        type(problems) is dict
        and problems.keys() == set(row["failed"])
        and problems.keys() <= observations.keys()
        and observations.keys() <= inventory - set(row["skipped"]),
        "protected failure or missing target",
    )
    for node, failure in problems.items():
        obs = observations[node]
        require(
            type(failure) is dict
            and failure.get("type") == "AssertionError"
            and _text(failure.get("detail"))
            and type(failure.get("line")) is int
            and failure["line"] in obs.get("lines", [obs["line"]]),
            "not a witnessed assertion failure",
        )
    fixed = {
        k: row[k]
        for k in (
            "suite",
            "image",
            "dependencies",
            "worker",
            "roots",
            "timeout",
            "suite_exclusions",
            "skip_reasons",
        )
        if k in row
    }
    return inventory, set(row["skipped"]), fixed


def _results(plan, grades, observations):
    _validate_observations(observations)
    ids = {c["id"] for c in plan["controls"]}
    require(
        type(grades) is dict
        and {"starter", "reference"} <= grades.keys() <= ids | {"starter", "reference", "blind"},
        "missing or unknown control",
    )
    for control in plan["controls"]:
        require(
            identity("overlay", _hashes(control["overlay"])) == control["id"],
            "control overlay changed",
        )
    seen, receipts, failures = set(), {}, {}
    expected = None
    for name, pair in sorted(grades.items()):
        require(type(pair) in (list, tuple) and len(pair) == 2, "need two control grades")
        receipts[name] = []
        for index, row in enumerate(pair, 1):
            actual = _round(row, observations)
            if "tree" in row and name != "blind":
                require(row["tree"] == plan["trees"][name], "wrong control tree")
            if expected is None:
                expected = actual
            require(actual == expected, "changed suite, skip policy or control inventory")
            require(row.get("round", index) == index, "wrong physical round")
            for field in ("receipt", "execution_id", "workspace"):
                if field == "receipt" or field in row:
                    token = row.get(field)
                    require(_text(token) and token not in seen, "missing or reused control receipt")
                    seen.add(token)
            receipts[name].append(row["receipt"])
        first, second = pair
        require(
            all(first.get(k) == second.get(k) for k in ("tree", "grade_key", "failures")),
            "unstable control grades",
        )
        failures[name] = first["failures"]
    require(not failures["reference"], "reference failed")
    require(failures["starter"], "starter passed")
    return failures, receipts


def _pair_witness(pair, failures, observations):
    neither, left, right = [pair[k] for k in ("neither", "a_only", "b_only")]
    require({neither, left, right} <= failures.keys(), "missing partial control grades")
    baseline = failures[neither].keys() & failures["starter"].keys()
    a_failed, b_failed = failures[left].keys(), failures[right].keys()
    a_checks = sorted(baseline & b_failed - a_failed)
    b_checks = sorted(baseline & a_failed - b_failed)
    for joint in sorted(baseline & a_failed & b_failed):
        obs = observations[joint]
        if len(set(obs["operations"])) < 2:
            continue
        problems = {name: failures[name][joint] for name in (neither, left, right)}
        if len({problem["line"] for problem in problems.values()}) != 1:
            continue
        try:
            evidence = classify(obs)
        except Reject:
            continue
        traced = set(evidence["operations"])
        for a in a_checks:
            a_ops = traced.intersection(observations[a]["operations"])
            if not a_ops:
                continue
            for b in b_checks:
                b_ops = traced.intersection(observations[b]["operations"])
                if not b_ops - a_ops or not a_ops - b_ops:
                    continue
                checks = [observations[n] for n in (a, b, joint)]
                if any(len({c[key] for c in checks}) < 3 for key in ("obligation", "clause")):
                    continue
                return dict(
                    pair=pair["id"],
                    a=a,
                    b=b,
                    combined=joint,
                    failures=problems,
                    **evidence,
                )
    return None


def _first(plan, failures, observations):
    for pair in plan["pairs"]:
        if proof := _pair_witness(pair, failures, observations):
            return proof
    raise Reject("no witnessed interaction")


def first_witness(plan, grades, observations):
    """Probe after each pair, in plan order. Full admission still requires verify()."""
    failures, _ = _results(plan, grades, observations)
    return _first(plan, failures, observations)


def _blind(plan, blind):
    require(type(blind) is dict and blind, "missing blind implementation")
    names = plan["solution"]
    logic = dict.fromkeys(names)
    for path in {name.split("::", 1)[0] for name in names}:
        if path in blind:
            for name, fn in _definitions(_parse(blind[path])):
                symbol = path + "::" + name
                if symbol in logic:
                    logic[symbol] = _logic(fn)
    require(logic not in (plan["solution"], plan["original"]), "duplicate blind implementation")
    return identity("tree", _hashes(blind))


def verify(plan, grades, observations, *, blind=None, cheap=False, shortcut_reviews=None):
    """Validate two independent grades per tree. Cheap mode cannot qualify a task."""
    failures, receipts = _results(plan, grades, observations)
    witness = _first(plan, failures, observations)
    omissions = defaultdict(list)
    for group in plan["groups"]:
        name = group["omission"]
        require(name in failures, "missing omission grades")
        for node in sorted(failures[name]):
            obligation = observations[node]["obligation"]
            omissions[obligation].append(
                dict(control=name, node=node, failure=failures[name][node])
            )
    obligations = {obs["obligation"] for obs in observations.values()}
    require(set(omissions) == obligations, "missing requirement omission")
    require(
        {observations[n]["obligation"] for n in failures["starter"]} == obligations,
        "unwitnessed starter obligation",
    )
    shortcuts = {}
    reviews = shortcut_reviews or {}
    for control in plan["shortcuts"]:
        name = control["id"]
        require(name in failures, "missing shortcut grades")
        if not failures[name]:
            require(reviews.get(name) == "correct", "incorrect or unresolved accepted shortcut")
        shortcuts[name] = dict(
            strategy=control["strategy"],
            failures=failures[name],
            verdict="detected" if failures[name] else "correct",
        )
    require(shortcuts and reviews.keys() <= shortcuts.keys(), "missing or unknown shortcut")
    if cheap:
        require("blind" not in failures and blind is None, "blind build in cheap phase")
        alternate = None
    else:
        require("blind" in failures and not failures["blind"], "missing or failed blind build")
        alternate = _blind(plan, blind)
        require(grades["blind"][0].get("tree", alternate) == alternate, "wrong blind tree")
    return dict(
        primary=witness["primary"],
        secondary=witness["secondary"],
        witness=witness,
        omissions=dict(omissions),
        shortcuts=shortcuts,
        receipts=receipts,
        blind=alternate,
    )
