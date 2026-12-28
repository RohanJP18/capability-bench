"""Pure construction and verification of generated private behavior controls."""

import ast
from copy import deepcopy
from textwrap import indent

from . import Reject, h9_controls, h9_tasks, require
from .h9_history import identity

_PROBE = "tests/test_h10_oracle.py"
_PREFIX = "H10_VALUE:"
_ROLES = ("a_only", "b_only", "neither", "shortcut")


def probes(requests):
    """Only source produced by the bounded example synthesizer reaches this path."""
    require(0 < len(requests) <= 8, "probe count")
    lines = ["def test_protocol():", "    assert True"]
    for i, r in enumerate(requests):
        mod = ast.parse(r["body"])
        require(
            2 <= len(mod.body) <= 8
            and isinstance(mod.body[0], ast.Import)
            and isinstance(mod.body[-1], ast.Assign)
            and len(mod.body[-1].targets) == 1
            and ast.unparse(mod.body[-1].targets[0]) == "observed",
            "invalid probe",
        )
        require(
            all(
                isinstance(
                    node,
                    (
                        ast.Module,
                        ast.Expr,
                        ast.Assign,
                        ast.Import,
                        ast.alias,
                        ast.Name,
                        ast.Load,
                        ast.Store,
                        ast.Call,
                        ast.Attribute,
                        ast.Constant,
                        ast.Dict,
                        ast.List,
                        ast.Tuple,
                        ast.UnaryOp,
                        ast.USub,
                        ast.UAdd,
                        ast.keyword,
                    ),
                )
                for node in ast.walk(mod)
            ),
            "unsupported probe expression",
        )
        lines.extend(
            [
                f"def test_query_{i}():",
                indent(ast.unparse(mod), "    "),
                f"    assert False, '{_PREFIX}' + repr(observed)",
            ]
        )
    return {_PROBE: ("\n".join(lines) + "\n").encode()}


def answers(requests, rows, verify):
    targets = [f"{_PROBE}::test_query_{i}" for i in range(len(requests))]
    checked = verify(rows, targets=targets, failures=targets)
    out = {}
    for target, query in zip(targets, requests, strict=True):
        detail = checked["failures"][target]["detail"].splitlines()[0]
        require(detail.startswith(_PREFIX) and len(detail) <= 4096, "unknown oracle response")
        literal = detail[len(_PREFIX) :]
        ast.literal_eval(literal)
        out[query["id"]] = literal
    return out


def _ab(observations):
    require(len(observations) >= 3, "missing generated obligations")
    a, b, joint = list(observations)[:3]
    left, right, chain = [
        set(observations[k]["operations"]) - {"list", "tuple", "dict", "str", "sorted"}
        for k in (a, b, joint)
    ]
    x, y = (left - right) & chain, (right - left) & chain
    require(len(x) == len(y) == 1, "independent operation mapping")
    return a, b, joint, x.pop(), y.pop()


def _standin(fn, constant):
    """Leave the public name callable. Wrong return values must be observed, never crashes."""
    node = deepcopy(fn)
    args = [*fn.args.posonlyargs, *fn.args.args]
    while args and args[0].arg in {"self", "cls"}:
        args = args[1:]
    if constant:
        expr = ast.List(elts=[], ctx=ast.Load())
    else:
        require(args, "no safe pass-through argument")
        expr = ast.Name(id=args[0].arg, ctx=ast.Load())
    node.body = [ast.Return(value=expr)]
    return ast.fix_missing_locations(node)


def _substitute(files, edits, *, constant=False):
    out = files.copy()
    for edit in sorted(edits, key=lambda e: e.new.lineno, reverse=True):
        start, end = h9_controls._span(edit.new)
        replacement = (
            edit.old if edit.old is not None and not constant else _standin(edit.new, constant)
        )
        lines = out[edit.path].splitlines(keepends=True)
        pad = lines[start][: edit.new.col_offset].decode()
        lines[start:end] = [(indent(ast.unparse(replacement), pad) + "\n").encode()]
        raw = b"".join(lines)
        ast.parse(raw)
        out[edit.path] = raw
    return out


def _runtime(raw):
    """Ignore only contiguous, statically imported, no-body typing overloads."""
    module = h9_controls._parse(raw)
    declarations = [
        node
        for node in module.body
        if isinstance(node, ast.ImportFrom)
        and not node.level
        and node.module in {"typing", "typing_extensions"}
        and any(a.name == "overload" and not a.asname for a in node.names)
    ]
    bindings = [
        n
        for n in ast.walk(module)
        if (
            isinstance(n, ast.Name)
            and n.id == "overload"
            and isinstance(n.ctx, (ast.Store, ast.Del))
        )
        or (
            isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == "overload"
        )
        or (isinstance(n, ast.alias) and (n.asname or n.name) in ("overload", "*"))
    ]
    concrete = {}
    pending = None
    for node in module.body:
        is_func = isinstance(node, ast.FunctionDef)
        if pending:
            require(is_func and node.name == pending, "ambiguous changed definition")
        if is_func and any(
            isinstance(d, ast.Name) and d.id == "overload" for d in node.decorator_list
        ):
            require(
                len(declarations) == len(bindings) == 1
                and declarations[0].lineno < node.lineno
                and len(node.decorator_list) == 1
                and len(node.body) == 1
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and node.body[0].value.value is Ellipsis,
                "ambiguous changed definition",
            )
            pending = node.name
            continue
        if pending:
            require(not node.decorator_list, "ambiguous decorated implementation")
        pending = None
        if is_func or isinstance(node, ast.AsyncFunctionDef):
            entries = [(node.name, node)]
        elif isinstance(node, ast.ClassDef):
            entries = h9_controls._definitions(node, node.name + ".")
        else:
            continue
        for name, definition in entries:
            require(name not in concrete, "ambiguous changed definition")
            concrete[name] = definition
    require(not pending, "overload without implementation")
    return concrete


def runtime_edits(before, after):
    for path in sorted(after):
        if not path.endswith(".py") or before.get(path) == after[path]:
            continue
        old = _runtime(before.get(path, b""))
        for name, fn in _runtime(after[path]).items():
            previous = old.get(name)
            if h9_controls._logic(previous) != h9_controls._logic(fn):
                yield h9_controls._Edit(path, name, previous, fn)


def distinct_solution(pack, blind):
    edits = list(runtime_edits(pack["starter"], pack["reference"]))
    original = {e.symbol: h9_controls._logic(e.old) for e in edits}
    answer = {e.symbol: h9_controls._logic(e.new) for e in edits}
    return h9_controls._blind(dict(original=original, solution=answer), blind)


def interventions(before, after, observations):
    """Rollback one public operation at a time with other supporting edits held fixed."""
    _, _, _, a, b = _ab(observations)
    edits = list(runtime_edits(before, after))

    def resolve(name):
        op = {"|": "or", "|=": "ior", "+": "add", "+=": "iadd"}.get(name)
        target = f"__{op}__" if op else name
        matches = [e for e in edits if e.new.name == target]
        require(len(matches) == 1, "ambiguous or unchanged operation")
        return matches[0]

    left, right = resolve(a), resolve(b)
    trees = dict(
        a_only=_substitute(after, [right]),
        b_only=_substitute(after, [left]),
        neither=_substitute(after, [left, right]),
        shortcut=_substitute(after, [left, right], constant=True),
    )
    require(
        len({h9_tasks.tree(t) for t in [*trees.values(), after]}) == 5, "duplicate intervention"
    )
    return trees


def witness(observations, failed):
    a, b, joint, _, _ = _ab(observations)
    require(set(failed) == set(_ROLES), "incomplete matrix")
    require(
        all(v and set(v) <= observations.keys() for v in failed.values()),
        "protected or accepted shortcut",
    )
    target = {a, b, joint}
    for name, required in (("a_only", {b, joint}), ("b_only", {a, joint}), ("neither", target)):
        require(set(failed[name]) & target == required, "no shared interaction")
    obligations = {r["obligation"] for r in observations.values()}
    missed = {observations[n]["obligation"] for role in ("a_only", "b_only") for n in failed[role]}
    require(missed == obligations, "unproven additional requirement")
    return dict(
        a=a, b=b, combined=joint, failed=failed, id=identity("h10/witness", [observations, failed])
    )


def category(observation):
    """Retain H9 categories. Decline to infer a category from an API name."""
    try:
        return h9_controls.classify(observation)["primary"]
    except Reject:
        return None
