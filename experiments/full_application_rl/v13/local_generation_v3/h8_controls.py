"""Private H8 candidate controls and replay for whole features.

Only process bytes and verified guest records here. The caller must authenticate
the builder or upstream provenance and bind each receipt to a fresh guest.
"""

import ast
import doctest
import re
from collections import defaultdict
from copy import deepcopy

from . import Reject, digest, encode, h8_contract, h8_extract, h8_select, key, require, valid_id


def tree_id(files):
    """Bind every file, including the private suite, without depending on insertion order."""
    require(type(files) is dict and files and all(type(p) is str for p in files), "invalid tree")
    return key("h8/v1/tree", {p: digest(raw) for p, raw in files.items()})


def _body(fn):
    return fn.body[1:] if ast.get_docstring(fn) is not None else fn.body


def _region(fn, span, bounds):
    body = _body(fn)
    require(body, "empty implementation")
    if span.get("branch"):
        for node in body:
            if isinstance(node, ast.If):
                for part in (node.body, node.orelse):
                    if part and bounds(part[0], part[-1]) == (span.get("start"), span.get("end")):
                        return part
        raise Reject("unresolved branch")
    return body


def _positions(raw):
    try:
        raw.decode("utf-8")
    except UnicodeError as exc:
        raise Reject("unsupported mutation encoding") from exc
    starts = [0]
    for line in raw.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))

    def bounds(first, last):
        return (
            starts[first.lineno - 1] + first.col_offset,
            starts[last.end_lineno - 1] + last.end_col_offset,
        )

    return bounds


def _nodes(statements):
    for n in statements:
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            yield n
            yield from _nodes(ast.iter_child_nodes(n))


def _example_guard(fn):
    args = [*fn.args.posonlyargs, *fn.args.args]
    if args and args[0].arg in ("self", "cls"):
        args = args[1:]
    if not args:
        return None
    values = []
    try:
        doc = ast.get_docstring(fn) or ""
        if ">>>" in doc:
            for example in doctest.DocTestParser().get_examples(doc):
                for call in ast.walk(ast.parse(example.source)):
                    if isinstance(call, ast.Call) and ast.unparse(call.func) == fn.name:
                        if not call.args:
                            return None
                        h8_contract._literal(call.args[0])
                        values.append(ast.unparse(call.args[0]))
        else:
            values.append(h8_contract._sample(ast.Name(id=args[0].arg), args[0].annotation))
    except (SyntaxError, ValueError, RecursionError):
        return None
    if not values:
        return None
    choices = ", ".join(dict.fromkeys(values))
    return f"if {args[0].arg} not in ({choices},): return None"


_BOUNDARIES = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}


# These expressions are inserted into guest code only. A lambda evaluates the original
# return exactly once, preserving any validation, exceptions and earlier state changes.
_ROTATE = "x[1:] + x[:1]"
_NAMED = "isinstance(x, tuple) and hasattr(type(x), '_fields') and hasattr(type(x), '_make')"
_PARTIAL = (
    f"type(x)._make({_ROTATE}) if {_NAMED} else "
    f"{_ROTATE} if type(x) in (tuple, list, bytes) else "
    "x[:-2] + x[-2:][::-1] if type(x) is str else "
    "x - 1 if type(x) is int and x > 0 else x"
)


def _constant_result(fn):
    """Extract data only. Never invoke or copy an example's constructor or other code."""
    try:
        examples = doctest.DocTestParser().get_examples(ast.get_docstring(fn) or "")
    except ValueError:
        return None
    for ex in examples:
        if not ex.want or ex.exc_msg:
            continue
        try:
            call = ast.parse(ex.source, mode="eval").body
            if not isinstance(call, ast.Call) or ast.unparse(call.func) != fn.name:
                continue
            node = ast.parse(ex.want.strip(), mode="eval").body
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                fields = [k.arg for k in node.keywords]
                if node.args or not fields or None in fields:
                    continue
                values = tuple(ast.literal_eval(k.value) for k in node.keywords)
                return (
                    f"type(x)._make({values!r}) if {_NAMED} and "
                    f"type(x)._fields == {tuple(fields)!r} else x"
                )
            value = ast.literal_eval(node)
            if type(value) in (int, bool, str, bytes, tuple, list):
                return f"{value!r} if type(x) is {type(value).__name__} else x"
        except (SyntaxError, ValueError, TypeError, RecursionError):
            continue
    return None


def _iterator_control(fn):
    """Recognize direct list(api(...)) doctests without evaluating or draining an input."""
    args = [a.arg for a in fn.args.posonlyargs + fn.args.args]
    names = set(args) | {a.arg for a in fn.args.kwonlyargs}
    cases = []
    try:
        for example in doctest.DocTestParser().get_examples(ast.get_docstring(fn) or ""):
            if not example.want or example.exc_msg:
                continue
            wrap = ast.parse(example.source, mode="eval").body
            if not (
                isinstance(wrap, ast.Call)
                and ast.unparse(wrap.func) == "list"
                and len(wrap.args) == 1
                and not wrap.keywords
            ):
                continue
            call = wrap.args[0]
            if not (isinstance(call, ast.Call) and ast.unparse(call.func) == fn.name):
                continue
            if type(ast.literal_eval(example.want)) is not list:
                return False, None
            # A dynamic input can establish output shape, but cannot supply a safe guard.
            try:
                values = [ast.literal_eval(v) for v in call.args]
                kwargs = {k.arg: ast.literal_eval(k.value) for k in call.keywords}
            except (ValueError, TypeError):
                return True, None
            if not kwargs.keys() <= names or (len(values) > len(args) and not fn.args.vararg):
                return True, None
            fields = dict(zip(args, values, strict=False)) | kwargs
            if fn.args.vararg:
                fields[fn.args.vararg.arg] = tuple(values[len(args) :])
            if not fields:
                return True, None
            cases.append("(" + " and ".join(f"{k} == {v!r}" for k, v in fields.items()) + ")")
    except (SyntaxError, TypeError, ValueError, RecursionError):
        return False, None
    return (
        (True, "if not (" + " or ".join(cases) + "): return iter(())") if cases else (False, None)
    )


def _method_info(module, name, fn):
    """Track same-class receivers through simple assignments and converging branches."""
    owner = name.rpartition(".")[0]
    args = fn.args.posonlyargs + fn.args.args
    classes = [n for n in module.body if isinstance(n, ast.ClassDef) and n.name == owner]
    calls, returns = set(), set()
    if len(classes) != 1 or not args or args[0].arg != "self" or fn.decorator_list:
        return calls, returns
    if any(a.arg == owner for a in args + fn.args.kwonlyargs) or any(
        isinstance(n, (ast.NamedExpr, ast.Import, ast.ImportFrom))
        or (isinstance(n, ast.Name) and n.id == owner and isinstance(n.ctx, ast.Store))
        for n in _nodes(_body(fn))
    ):
        return calls, returns
    methods = {n.name: n for n in classes[0].body if isinstance(n, ast.FunctionDef)}
    annotations = {}
    for method, impl in methods.items():
        ann = impl.returns
        if ann and not impl.decorator_list:
            text = ann.value if isinstance(ann, ast.Constant) else ast.unparse(ann)
            annotations[method] = isinstance(text, str) and text.partition("[")[0] in (
                owner,
                "Self",
            )

    def infer(expr, scope):
        if isinstance(expr, ast.Name):
            return scope.get(expr.id)
        if (
            isinstance(expr, ast.Attribute)
            and expr.attr == "__class__"
            and infer(expr.value, scope) == "item"
        ):
            return "class"
        if isinstance(expr, ast.Call):
            target = expr.func
            if infer(target, scope) == "class":
                return "item"
            if (
                isinstance(target, ast.Attribute)
                and infer(target.value, scope) == "item"
                and target.attr in methods
            ):
                calls.add(owner + "." + target.attr)
                if annotations.get(target.attr):
                    return "item"
        return None

    def visit(body, scope):
        for stmt in body:
            if isinstance(stmt, ast.If):
                left = visit(stmt.body, scope.copy())
                right = visit(stmt.orelse, scope.copy())
                scope = {k: v for k, v in left.items() if right.get(k) == v}
                continue
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                value = infer(stmt.value, scope)
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                for target in targets:
                    if isinstance(target, ast.Name) and value:
                        scope[target.id] = value
                    else:
                        for n in ast.walk(target):
                            if isinstance(n, ast.Name):
                                scope.pop(n.id, None)
            elif isinstance(stmt, ast.Return):
                if infer(stmt.value, scope) == "item":
                    returns.add(stmt)
            else:
                for n in ast.walk(stmt):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                        scope.pop(n.id, None)
        return scope

    visit(_body(fn), {owner: "class", "self": "item"})
    init = methods.get("__init__")
    if not (init and {"__iter__", "__len__"} <= methods.keys() and len(init.args.args) == 2):
        returns.clear()
    return calls, returns


def _collection_controls(fn, owner):
    """Rebuild bounded, same-class results. Only compare literal published outputs."""
    examples = []
    try:
        for ex in doctest.DocTestParser().get_examples(ast.get_docstring(fn) or ""):
            if not ex.want or ex.exc_msg:
                continue
            result = ast.parse(ex.want, mode="eval").body
            if not (
                isinstance(result, ast.Call)
                and ast.unparse(result.func) == owner
                and len(result.args) == 1
                and not result.keywords
            ):
                return
            values = ast.literal_eval(result.args[0])
            if type(values) not in (list, tuple):
                return
            examples.append(tuple(values))
    except (SyntaxError, ValueError, TypeError, RecursionError):
        return
    if not examples:
        return
    limit = max(map(len, examples)) + 1
    take = "__import__('itertools').islice"
    empty = "type(x)(())"
    for kind, expr in (
        ("partial", f"type(x)({take}(x, 1, max(1,len(x))))"),
        ("constant", empty),
        ("example_only", f"(x if tuple({take}(x, {limit})) in {examples!r} else {empty})"),
    ):
        yield kind, f"{expr} if type(x) is {owner} else x"


_NUMERIC = "Numerical or ordering boundaries"
_PARSE = "Parsing and grammar"
_DISPATCH = "Compatibility and dispatch"


def _packed(body, param):
    """Only contiguous, equally sized fields decoded most significant first."""
    match body:
        case [
            ast.Assign(
                targets=[ast.Name(id=word)],
                value=ast.Call(
                    func=ast.Name(id="int"), args=[source, ast.Constant(value=base)], keywords=[]
                ),
            ),
            ast.Return(value=ast.Call(func=ast.Name(), args=fields, keywords=[]) as expr),
        ]:
            pass
        case _:
            return
    if type(base) is not int or base not in (2, 4, 8, 16, 32) or not 2 <= len(fields) <= 16:
        return
    skip = 0
    if isinstance(source, ast.Subscript) and isinstance(source.slice, ast.Slice):
        sl = source.slice
        if sl.upper or sl.step or not isinstance(sl.lower, ast.Constant):
            return
        skip = sl.lower.value
        if type(skip) is not int or not 0 <= skip <= 8:
            return
        source = source.value
    if (
        isinstance(source, ast.Call)
        and isinstance(source.func, ast.Name)
        and len(source.args) == 1
        and not source.keywords
    ):
        source = source.args[0]
    last = fields[-1]
    if (
        ast.unparse(source) != param
        or not isinstance(last, ast.BinOp)
        or not isinstance(last.right, ast.Constant)
    ):
        return
    mask = last.right.value
    if type(mask) is not int or not 0 < mask < 2**32 or mask & (mask + 1):
        return
    width = mask.bit_length()
    for i, field in enumerate(reversed(fields)):
        term = f"{word} >> {i * width}" if i else word
        if i < len(fields) - 1:
            term += f" & {mask}"
        if ast.unparse(field) != term:
            return

    def evaluate(value):
        if type(value) is not str:
            return
        token = value[skip:]
        if (
            len(token) * (base.bit_length() - 1) != width * len(fields)
            or not token.isascii()
            or not token.isalnum()
        ):
            return
        n = int(token, base)
        result = tuple((n >> (width * i)) & mask for i in reversed(range(len(fields))))
        if result[0] in (0, mask) and (result[0] != result[-1] or len(set(result)) == 1):
            return result, result[0] != result[-1]

    return (
        _NUMERIC,
        "packed field ordering",
        expr,
        f"(lambda x: {_PARTIAL})({ast.unparse(expr)})",
        evaluate,
    )


def _operation(fn):
    """An isolated edit and a literal oracle for affected and unaffected inputs."""
    body = _body(fn)
    params = [a.arg for a in fn.args.posonlyargs + fn.args.args]
    if fn.decorator_list or fn.args.kwonlyargs or fn.args.kwarg:
        return
    if len(body) == 2 and len(params) == 1:
        return _packed(body, params[0])
    if len(body) != 1 or not isinstance(body[0], ast.Return) or not body[0].value:
        return
    expr = body[0].value
    text = ast.unparse(expr)
    if fn.args.vararg and not params:
        name = fn.args.vararg.arg
        if text != f"chain.from_iterable(zip(*{name}))":
            return
        changed = (
            f"(__import__('itertools').zip_longest(*{name}) if all(type(g) in "
            f"(list,tuple,str,bytes) for g in {name}) else zip(*{name}))"
        )

        def groups(*args):
            if len(args) >= 2 and all(type(g) in (list, tuple, str, bytes) and g for g in args):
                return [x for group in zip(*args, strict=False) for x in group], len(
                    set(map(len, args))
                ) > 1

        return _NUMERIC, "shortest input endpoint", expr.args[0], changed, groups
    if len(params) == 1 and isinstance(expr, ast.Call) and not expr.keywords:
        arg = params[0]
        if (
            ast.unparse(expr.func) == "round"
            and len(expr.args) == 2
            and ast.unparse(expr.args[0]) == arg
        ):
            digits = expr.args[1]
            if (
                isinstance(digits, ast.Constant)
                and type(digits.value) is int
                and 1 <= digits.value <= 12
            ):

                def precision(value):
                    if type(value) is float:
                        result = round(value, digits.value)
                        return result, result != round(value, digits.value - 1)

                return _NUMERIC, "rounding precision", digits, str(digits.value - 1), precision
        if not isinstance(expr.func, ast.Attribute) or ast.unparse(expr.func.value) != arg:
            return
        method = expr.func.attr
        if not (expr.args and isinstance(expr.args[0], ast.Constant)):
            return
        sep = expr.args[0].value
        if type(sep) is not str or not sep:
            return
        if not (
            (method == "split" and len(expr.args) == 2 and ast.unparse(expr.args[1]) == "1")
            or (method == "partition" and len(expr.args) == 1)
        ):
            return

        def parse(value):
            if type(value) is str and sep in value and all(s.strip() for s in value.split(sep)):
                if method == "split":
                    return value.split(sep, 1), value.split(sep, 1) != value.rsplit(sep, 1)
                return value.partition(sep), value.partition(sep) != value.rpartition(sep)

        return _PARSE, "delimiter precedence", expr.func, f"{arg}.r{method}", parse
    if len(params) != 2:
        return
    a, b = params
    reverse = {
        f"{a} or {b}": f"{b} or {a}",
        f"{a} if {a} is not None else {b}": f"{b} if {b} is not None else {a}",
    }
    if text in reverse:

        def fallback(first, second):
            if (
                type(second) is str
                and second
                and (first is None or (type(first) is str and first and first != second))
            ):
                return first or second, first is not None

        return _DISPATCH, "override precedence", expr, reverse[text], fallback
    if (
        isinstance(expr, ast.IfExp)
        and isinstance(expr.body, ast.Constant)
        and isinstance(expr.orelse, ast.Constant)
    ):
        left, right = expr.body.value, expr.orelse.value
        if left != right and ast.unparse(expr.test) == f"{a} <= {b}":

            def tie(x, y):
                if type(x) is type(y) is int:
                    return left if x <= y else right, x == y

            return _NUMERIC, "tie breaking", expr.test, f"({a} < {b})", tie


def _edits(fn, body, bounds, newline, name, collections):
    """One omission per cut, plus bounded shortcuts, branch and state faults."""
    start, end = bounds(body[0], body[-1])
    lazy = h8_extract._generator(body)
    yield "omit", start, end, h8_extract.omission(lazy)
    if lazy:
        yield "constant", start, end, b"yield from ()"
        _, guard = _iterator_control(fn)
        if guard and body[0].lineno > fn.lineno:
            yield (
                "example_only",
                start,
                start,
                guard.replace("return iter(())", "return").encode()
                + newline
                + b" " * body[0].col_offset,
            )
        for node in _nodes(body):
            if isinstance(node, ast.YieldFrom):
                changed = (
                    f"__import__('itertools').islice({ast.unparse(node.value)}, 1, None)".encode()
                )
                yield "partial", *bounds(node.value, node.value), changed
            elif isinstance(node, ast.Yield) and node.value:
                yield "partial", *bounds(node.value, node.value), b"None"
        return
    custom = list(_collection_controls(fn, name.rpartition(".")[0])) if collections else []
    iterator, guard = _iterator_control(fn)
    fixed = None if iterator else _constant_result(fn)
    if iterator:
        yield "constant", start, end, b"return iter(())"
    elif not fixed and not custom:
        yield "constant", start, end, b"return None"
        yield "constant", start, end, b"return False"
    if not iterator and not custom:
        guard = _example_guard(fn)
    if guard and body[0].lineno > fn.lineno:
        yield "example_only", start, start, guard.encode() + newline + b" " * body[0].col_offset
    operation = _operation(fn) if body == _body(fn) and "." not in name else None
    if operation and operation[1] not in ("packed field ordering", "tie breaking"):
        _, _, target, changed, _ = operation
        yield "partial", *bounds(target, target), changed.encode()
    for node in _nodes(body):
        if isinstance(node, ast.Return) and node.value is not None:
            expr = ast.unparse(node.value)
            if iterator:
                changed = f"__import__('itertools').islice({expr}, 1, None)".encode()
                yield "partial", *bounds(node.value, node.value), changed
                continue
            transforms = (
                custom
                if node in collections and custom
                else (("partial", _PARTIAL), ("constant", fixed))
            )
            for kind, transform in transforms:
                if transform:
                    changed = f"(lambda x: {transform})({expr})".encode()
                    yield kind, *bounds(node.value, node.value), changed
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("min", "max")
            and len(node.args) == 2
            and not node.keywords
        ):
            for arg in node.args:
                if isinstance(arg, ast.Constant) and type(arg.value) is int:
                    endpoint = arg.value + (1 if node.func.id == "max" else -1)
                    yield "partial", *bounds(arg, arg), str(endpoint).encode()
        elif isinstance(node, (ast.If, ast.IfExp)):
            a, b = bounds(node.test, node.test)
            yield "branch", a, b, b"False"
            yield "branch", a, b, b"True"
        elif isinstance(node, ast.Compare) and len(node.ops) == 1:
            op = _BOUNDARIES.get(type(node.ops[0]))
            if op:
                changed = ast.Compare(left=node.left, ops=[op()], comparators=node.comparators)
                yield "boundary", *bounds(node, node), ("(" + ast.unparse(changed) + ")").encode()
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Attribute):
            obj = node.target.value
            if isinstance(obj, ast.Name) and obj.id == "self":
                a, _ = bounds(node, node)
                yield "state_reset", a, a, (ast.unparse(node.target) + " = 0; ").encode()
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            method = node.value.func
            if isinstance(method, ast.Attribute) and method.attr in ("append", "extend", "add"):
                obj = method.value
                if isinstance(obj, ast.Attribute) and ast.unparse(obj.value) == "self":
                    a, _ = bounds(node, node)
                    yield "state_reset", a, a, (ast.unparse(obj) + ".clear(); ").encode()


def mutations(files, spans):
    """Yield deterministic (private label, full tree) proposals. A parse is no proof of a kill."""
    modules, resolved = h8_contract._spans(files, spans)
    indexed = {(s["path"], s["name"], s["line"]): s for s in spans}
    seen = set()
    for i, (path, name, fn) in enumerate(resolved):
        raw = files[path]
        bounds = _positions(raw)
        span = indexed[path, name, fn.lineno]
        body = _region(fn, span, bounds)
        start, end = bounds(body[0], body[-1])
        require(
            span.get("sha", digest(raw)) == digest(raw)
            and span.get("start", start) == start
            and span.get("end", end) == end
            and not raw.startswith(b"\xef\xbb\xbf"),
            "stale mutation span",
        )
        newline = b"\r\n" if b"\r\n" in raw else b"\n"
        count = defaultdict(int)
        _, collections = _method_info(modules[path], name, fn)
        for kind, a, b, replacement in _edits(fn, body, bounds, newline, name, collections):
            require(start <= a <= b <= end, "mutation escaped cut")
            if count[kind] >= 4:
                continue
            changed = raw[:a] + replacement + raw[b:]
            ident = path, digest(changed)
            if changed == raw or ident in seen:
                continue
            try:
                compile(changed, "<mutation>", "exec", dont_inherit=True)
            except (SyntaxError, ValueError, RecursionError, OverflowError):
                continue
            seen.add(ident)
            count[kind] += 1
            yield f"{kind}:{i}:{count[kind]}", files | {path: changed}


def _logic(fn):
    """Discard documentation, local spelling and trivial aliases before comparing algorithms."""
    statements = deepcopy(_body(fn))
    if len(statements) >= 2:
        assign, ret = statements[-2:]
        if (
            isinstance(assign, ast.Assign)
            and len(assign.targets) == 1
            and isinstance(assign.targets[0], ast.Name)
            and isinstance(ret, ast.Return)
            and isinstance(ret.value, ast.Name)
            and ret.value.id == assign.targets[0].id
        ):
            statements[-2:] = [ast.Return(value=assign.value)]
    names = {}
    kept = []
    for stmt in statements:
        if isinstance(stmt, ast.Pass) or (
            isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
        ):
            continue
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and isinstance(stmt.value, ast.Name)
        ):
            names[stmt.targets[0].id] = names.setdefault(stmt.value.id, str(len(names)))
            continue
        for node in ast.walk(stmt):
            if isinstance(node, ast.Name):
                node.id = names.setdefault(node.id, str(len(names)))
            elif isinstance(node, ast.arg):
                node.arg = names.setdefault(node.arg, str(len(names)))
        kept.append(ast.dump(stmt))
    require(kept, "empty alternative logic")
    return kept


def validate_alternative(files, alternative, spans, *, diagnostics=None):
    """Check actual replacement logic. Provenance and functional equivalence are separate gates."""
    modules, resolved = h8_contract._spans(files, spans)
    require(
        type(alternative) is dict
        and files.keys() == alternative.keys()
        and all(files[p] == alternative[p] for p in files.keys() - modules.keys()),
        "alternative changed inventory or unrelated files",
    )
    other = {p: h8_contract._parse(alternative[p]) for p in modules}
    changes, copied, changed_docs = [], [], []
    for path, name, fn in resolved:
        matches = [f for n, f in h8_contract._definitions(other[path]) if n == name]
        require(len(matches) == 1, "missing alternative definition")
        alt = matches[0]
        # The module comparison below also checks signatures, decorators and annotations.
        if ast.get_docstring(alt) != ast.get_docstring(fn):
            changed_docs.append(name)
        before, after = _logic(fn), _logic(alt)
        if set(before) <= set(after):
            copied.append(
                dict(
                    path=path,
                    name=name,
                    line=fn.lineno,
                    kind="identical" if ast.dump(alt) == ast.dump(fn) else "normalized",
                )
            )
        changes.append(
            dict(
                path=path,
                name=name,
                calls=sorted(
                    _method_info(modules[path], name, fn)[0]
                    | {
                        ast.unparse(n.func)
                        for n in _nodes(_body(fn))
                        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    }
                ),
                before=key("h8/v1/logic", before),
                after=key("h8/v1/logic", after),
            )
        )
        # Restore just these bodies in the parsed alternative. Everything else must match.
        alt.body = fn.body
    if diagnostics is not None:
        diagnostics["copied"] = copied
    require(not copied, "copied alternative")
    require(
        not changed_docs
        and all(ast.dump(module) == ast.dump(other[p]) for p, module in modules.items()),
        "changed alternative interface or adjacent code",
    )
    hashes = {p: digest(raw) for p, raw in files.items()}
    catalog = {}
    for label, tree in mutations(files, spans):
        path = resolved[int(label.split(":")[1])][0]
        catalog[label] = key("h8/v1/tree", hashes | {path: digest(tree[path])})
    return dict(
        reference=key("h8/v1/tree", hashes),
        alternative=tree_id(alternative),
        changes=changes,
        mutations=catalog,
    )


def _ids(values):
    require(
        type(values) is list
        and all(type(v) is str and v for v in values)
        and len(set(values)) == len(values),
        "invalid control IDs",
    )
    return set(values)


def _manifest(case):
    solutions, provenance = case["solutions"], case["provenance"]
    require(
        all(valid_id(case[k]) for k in ("id", "policy", "environment"))
        and provenance["source"] in ("builder", "upstream")
        and valid_id(provenance["context"])
        and valid_id(provenance["artifact"])
        and provenance["context"] != provenance["artifact"],
        "missing independent provenance",
    )
    changes = solutions["changes"]
    require(
        type(changes) is list
        and changes
        and all(
            valid_id(c["before"]) and valid_id(c["after"]) and c["before"] != c["after"]
            for c in changes
        ),
        "copied alternative",
    )
    contract = case["contract"]
    rows = contract["requirements"]
    public = h8_contract.project(contract, max(r["step"] for r in rows))
    require(public["prompt"] == contract["prompt"], "changed contract")
    requirements = {r["id"]: r for r in rows}
    require(len(rows) == len(requirements) >= 3, "missing independent requirements")
    targets = set(contract.get("related", {}))
    for row in rows:
        ids = _ids(row["positive"])
        require(
            ids
            and ids == row["checks"].keys()
            and all(
                type(lines) is list and lines and all(type(n) is int and n > 0 for n in lines)
                for lines in row["checks"].values()
            ),
            "missing positive witness",
        )
        targets.update(ids)
    require(targets.isdisjoint(_ids(case["retained"])), "retained target")
    trees = dict(
        reference=solutions["reference"],
        alternative=solutions["alternative"],
        starter=case["starter"],
    )
    negatives, covered, kinds, joint = {}, set(), set(), []
    for control in case["negatives"]:
        label = control["label"]
        kind = label.partition(":")[0]
        require(
            label not in trees
            and solutions["mutations"].get(label) == control["tree"]
            and kind
            in {
                "omit",
                "constant",
                "example_only",
                "branch",
                "boundary",
                "state_reset",
                "partial",
            },
            "invalid negative control",
        )
        kills, keep = _ids(control["requirements"]), _ids(control["preserve"])
        require(
            kills and kills.isdisjoint(keep) and kills | keep <= requirements.keys(),
            "invalid control scope",
        )
        if len(keep) >= 2 and kind != "omit":
            components = {requirements[r]["predicate"]["api"] for r in keep}
            predicates = [requirements[r]["predicate"] for r in kills]
            # Require actual composition as well as observed discrimination. Merely
            # passing two unrelated retained tests cannot establish a joint behavior.
            require(
                any(
                    components <= {s["api"] for s in pred["sequence"]}
                    or any(
                        pred["api"] == change["name"] and components <= set(change["calls"])
                        for change in changes
                    )
                    for pred in predicates
                ),
                "unrelated joint control",
            )
            joint.append(label)
        if kind != "omit":
            covered.update(kills)
        kinds.add(kind)
        trees[label] = control["tree"]
        negatives[label] = control
    require(covered == requirements.keys() and joint, "insufficient clause or joint evidence")
    applicable = {label.partition(":")[0] for label in solutions["mutations"]}
    required = {"constant"} | applicable.intersection({"example_only", "state_reset"})
    require(required <= kinds, "missing shortcut")
    for label, value in solutions["mutations"].items():
        if label.startswith("omit:"):
            require(label in negatives or value == case["starter"], "missing omission")
    require(
        all(map(valid_id, trees.values())) and len(set(trees.values())) == len(trees),
        "duplicate control tree",
    )
    return trees, requirements, targets, negatives, joint


def controls(case):
    """Enumerate two separate requests per full-suite control, bound to the frozen case."""
    try:
        trees, *_ = _manifest(case)
        binding = key("h8/v1/control-case", case)
        return [
            dict(
                control=label,
                tree=tree,
                round=i,
                request=key("h8/v1/control", [binding, label, tree, i]),
            )
            for i in (1, 2)
            for label, tree in trees.items()
        ]
    except Reject:
        raise
    except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
        raise Reject("malformed control case") from exc


def _observed(row, value):
    if not valid_id(value) or value == digest(encode(row["example"])):
        return False
    pred = row["predicate"]
    if pred["kind"] == "documented":
        return value == digest(encode(True))
    expr = ast.parse(row["example"]).body[-1].value
    if isinstance(expr, ast.Compare) or pred["kind"] == "truthy":
        return value == digest(encode(True))
    if pred["kind"] == "falsy":
        return value == digest(encode(False))
    if pred["kind"] == "raises":
        return value == digest(encode(pred["exception"]))
    return True


def _check(receipt, rows, targets, retained, negatives, case):
    related = case["contract"].get("related", {})
    label, outcomes, examples = (receipt[k] for k in ("control", "outcomes", "examples"))
    require(
        (
            valid_id(receipt.get("guest")) and receipt["environment"] == case["environment"]
            if case["contract"].get("method") == "documentation"
            else receipt["isolated"] is True
        )
        and receipt["instrumented"] is False
        and outcomes.keys() == targets | retained
        and all(outcomes[t] == "passed" for t in retained),
        "inventory or isolation failure",
    )
    if label in ("reference", "alternative"):
        require(all(v == "passed" for v in outcomes.values()), "broken solution")
        require(
            examples.keys() == rows.keys()
            and all(_observed(rows[rid], value) for rid, value in examples.items()),
            "missing verified examples",
        )
        return
    failed = {t: outcomes[t] for t in targets if outcomes[t] != "passed"}
    require(failed and examples == {}, "surviving control")
    killed = set()
    for test, outcome in failed.items():
        if outcome == "unimplemented" and (label == "starter" or label.startswith("omit:")):
            hits = [rid for rid, r in rows.items() if test in r["checks"]]
            require(
                label == "starter" or len(hits) == 1 or (not hits and test in related),
                "ambiguous omission",
            )
        else:
            require(
                type(outcome) is dict
                and outcome.keys() == {"assertion"}
                and type(outcome["assertion"]) is int,
                "missing assertion failure",
            )
            hits = [
                rid for rid, r in rows.items() if outcome["assertion"] in r["checks"].get(test, [])
            ]
            require(
                len(hits) == 1 or (not hits and outcome["assertion"] in related.get(test, [])),
                "unattributed failure",
            )
        killed.update(hits)
    if label != "starter":
        negative = negatives[label]
        if case["contract"].get("method") == "documentation":
            require(
                key("h8/v1/screen", outcomes) == negative["screen"], "control changed after probe"
            )
        require(set(negative["requirements"]) <= killed, "missing targeted kill")
        require(
            all(failed.keys().isdisjoint(rows[rid]["positive"]) for rid in negative["preserve"]),
            "joint component regressed",
        )


def admit(case, receipts):
    """Replay complete, externally authenticated, uninstrumented guest evidence.

    The guest supplies examples only after checking the advertised example (including
    equality/exception if present). Each value hashes its observed output, not its input.
    """
    jobs = controls(case)
    _, rows, targets, negatives, joint = _manifest(case)
    require(type(receipts) is list and len(receipts) == len(jobs), "incomplete control rounds")
    pending = {j["request"]: j for j in jobs}
    nonces, observed = set(), {}
    try:
        for receipt in receipts:
            job = pending.pop(receipt["request"])
            nonce, label = receipt["nonce"], receipt["control"]
            require(
                type(nonce) is str
                and nonce.strip()
                and nonce not in nonces
                and encode(job) == encode({k: receipt[k] for k in job}),
                "replayed control",
            )
            nonces.add(nonce)
            _check(receipt, rows, targets, set(case["retained"]), negatives, case)
            result = encode([receipt["outcomes"], receipt["examples"]])
            require(observed.setdefault(label, result) == result, "unstable control")
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise Reject("malformed control receipt") from exc
    require(
        not pending and observed["reference"] == observed["alternative"], "example disagreement"
    )
    return dict(
        witnesses={
            rid: [label for label, n in negatives.items() if rid in n["requirements"]]
            for rid in rows
        },
        joint=joint,
        proof=key("h8/v1/controls", sorted(receipts, key=lambda r: r["request"])),
    )


def _guest_outcomes(raw, inventory, target, role):
    """Translate only observed call-phase failures. Never synthesize an assertion location."""
    failed = _ids(raw["failed"])
    passed = _ids(raw["passed"])
    skipped = _ids(raw["skipped"])
    require(
        raw["collection"] == []
        and raw["truncated"] == []
        and raw["traces"] == {}
        and type(raw["events"]) is int
        and raw["events"] == 0
        and type(raw["code"]) is int
        and raw["code"] == int(bool(failed)),
        "unclean or instrumented guest",
    )
    require(
        _ids(raw["tests"]) == inventory | skipped
        and skipped.isdisjoint(inventory)
        and passed == inventory - failed
        and failed <= target
        and failed == raw["errors"].keys() == raw["locations"].keys(),
        "inventory drift or unrelated failure",
    )
    outcomes = dict.fromkeys(sorted(passed), "passed")
    for node in sorted(failed):
        phase, reason = raw["errors"][node]
        require(phase == "call", "non-behavioral failure")
        # Accept the pytest summary forms, never a message merely containing "assert".
        message = re.sub(r"^(?:E\s+|.*?\.py:\d+:\s+)", "", reason.strip())
        if re.match(r"^NotImplementedError(?:$|:)", message) and role in ("omit", "starter"):
            outcomes[node] = "unimplemented"
        elif re.match(r"^(?:AssertionError(?:$|:)|assert |Failed: DID NOT RAISE)", message):
            line = raw["locations"][node]
            require(type(line) is int and line > 0, "missing failure location")
            outcomes[node] = {"assertion": line}
        else:
            raise Reject("unsupported failure classification")
    return outcomes


def _doc_witnesses(rows, outcomes, omission=False):
    hits = set()
    for rid, row in rows.items():
        for test, lines in row["checks"].items():
            observed = outcomes[test]
            if (omission and observed == "unimplemented") or (
                isinstance(observed, dict) and observed["assertion"] in lines
            ):
                hits.add(rid)
    return hits


def _joint_components(rows, hits, outcomes, changes, omissions):
    """A single integration assertion must also fail under each component omission."""
    by_name = {r["api"]: rid for rid, r in rows.items()}
    for change in changes:
        rid = by_name[change["name"]]
        if rid not in hits:
            continue
        for test in rows[rid]["positive"]:
            if not isinstance(outcomes[test], dict):
                continue
            components = [
                by_name[name]
                for name in change["calls"]
                if name in by_name
                and test in omissions.get(name, set())
                and all(outcomes[t] == "passed" for t in rows[by_name[name]]["positive"])
            ]
            if len(components) >= 2:
                return components
    return []


def _screen(case, observe, evidence):
    rows = {r["id"]: r for r in case["contract"]["requirements"]}
    changes = case["solutions"]["changes"]
    omissions, covered, selected = {}, set(), []
    evidence["screen"] = selected
    priority = ["omit", "boundary", "partial", "constant", "example_only", "state_reset", "branch"]
    targeted = {m["control"] for m in case.get("mechanisms", [])}
    labels = sorted(
        case["solutions"]["mutations"],
        key=lambda s: 1 if s in targeted else priority.index(s.split(":")[0]),
    )
    kinds = {n.split(":")[0] for n in labels}
    required = {"constant"} | kinds.intersection({"example_only", "state_reset"})
    joint = False
    for label in labels:
        kind, index, _ = label.split(":")
        if kind != "omit" and joint and covered == rows.keys() and not required:
            break
        if kind == "boundary" and label not in case["endpoints"] and label not in targeted:
            continue
        if kind != "omit" and kind not in required and covered == rows.keys() and joint:
            continue
        try:
            outcome = observe(label, "probe")["outcomes"]
            hits = _doc_witnesses(rows, outcome, kind == "omit")
            require(hits, "surviving or unattributed control")
            preserve = []
            if kind == "omit":
                name = changes[int(index)]["name"]
                require(any(rows[r]["api"] == name for r in hits), "missing direct omission")
                omissions[name] = {t for t, v in outcome.items() if v != "passed"}
            else:
                preserve = _joint_components(rows, hits, outcome, changes, omissions)
                joint |= bool(preserve)
                covered.update(hits)
                required.discard(kind)
            selected.append(
                dict(
                    label=label,
                    tree=case["solutions"]["mutations"][label],
                    screen=key("h8/v1/screen", outcome),
                    requirements=sorted(hits),
                    preserve=preserve,
                )
            )
        except Reject as exc:
            if kind == "omit" or str(exc) not in {
                "surviving or unattributed control",
                "unsupported failure classification",
            }:
                raise
            evidence["observations"][-1]["rejection"] = str(exc)
    require(not required, "missing discriminating shortcut")
    require(covered == rows.keys(), "missing material counterexample")
    require(joint, "no witnessed joint behavior")
    return selected


def _screen_id(case):
    base = {k: v for k, v in case.items() if k not in ("skipped", "negatives")}
    return key("h8/v1/doc-screen", base)


def _run_label(case, binding, control, purpose, tree):
    examples = case["contract"]["examples"] if control in ("reference", "alternative") else []
    request = key("h8/v1/doc-run", [binding, control, purpose, tree, examples])
    return f"{case['id']}/{control}/{request}"


def verify_draft(draft, public, private, alternative, provenance, run):
    """Build and replay a documented feature via a trusted fresh lg3_h8_guest.execute adapter.

    Inputs are the stored draft result, pristine public and private byte trees, an
    independently obtained public tree, source/context/artifact/policy/environment
    evidence and run(label, full_tree, examples). The caller owns the guest,
    budget, provenance checks and raw receipt store. No infrastructure retry here.
    """
    observations = []
    evidence = dict(observations=observations)
    try:
        require(valid_id(draft["id"]) and draft["method"] == "documentation", "invalid draft")
        require(len(draft["spans"]) >= 3, "fewer than three documented requirements")
        require(
            provenance["source"] in ("builder", "upstream")
            and all(
                valid_id(provenance[k]) for k in ("context", "artifact", "policy", "environment")
            )
            and provenance["artifact"] != provenance["context"],
            "invalid alternative provenance",
        )
        require(
            public.keys().isdisjoint(private) and alternative.keys() == public.keys(),
            "changed source inventory",
        )
        spans = draft["spans"]
        starter = h8_extract._candidate(public, spans)["starter"]
        require(draft["starter"] == {p: digest(b) for p, b in starter.items()}, "starter drift")
        full, alt = public | private, alternative | private
        solutions = validate_alternative(full, alt, spans, diagnostics=evidence)
        contract = h8_contract.from_documented(draft, public, private)
        trees = dict(reference=full, alternative=alt, starter=starter | private)
        trees.update(mutations(full, spans))
        target, retained = _ids(draft["failed"]), _ids(draft["retained"])
        require(target and target.isdisjoint(retained), "invalid draft inventory")
        case = dict(
            id=draft["id"],
            draft=key("h8/v1/verified-draft", draft),
            source_bytes=sum(map(len, starter.values())),
            endpoints=_endpoints(public, private, contract, spans, trees),
            mechanisms=_mechanism_candidates(public, private, contract, spans, trees),
            policy=provenance["policy"],
            environment=provenance["environment"],
            solutions=solutions,
            provenance=provenance,
            starter=tree_id(trees["starter"]),
            contract=contract,
            retained=sorted(retained),
        )
        evidence["case"] = case
        nonces = _ids(draft["proof"])
        require(len(nonces) == 2, "missing construction receipts")
        binding = _screen_id(case)

        def observe(control, purpose):
            positive = control in ("reference", "alternative")
            examples = contract["examples"] if positive else []
            tree = trees[control]
            label = _run_label(case, binding, control, purpose, tree_id(tree))
            raw = run(label, tree.copy(), deepcopy(examples))
            nonce = raw["nonce"]
            observations.append(
                dict(
                    control=control,
                    label=label,
                    purpose=purpose,
                    nonce=nonce,
                    result=digest(encode(raw)),
                )
            )
            require(
                type(nonce) is str and nonce.strip() and nonce not in nonces, "reused guest nonce"
            )
            nonces.add(nonce)
            outcomes = _guest_outcomes(raw, target | retained, target, control.split(":")[0])
            require(
                case.setdefault("skipped", sorted(raw["skipped"])) == sorted(raw["skipped"]),
                "new skip",
            )
            require(
                type(raw["examples"]) is list
                and len(raw["examples"]) == len(examples)
                and all(v is True for v in raw["examples"]),
                "documented example failed",
            )
            if positive:
                require(not raw["failed"], "solution failed private checks")
            if control == "starter":
                require(set(raw["failed"]) == target, "starter failure drift")
            return dict(
                nonce=nonce,
                outcomes=outcomes,
                guest=observations[-1]["result"],
                environment=case["environment"],
                instrumented=bool(raw["events"]),
                examples={
                    r["id"]: digest(encode(v))
                    for r, v in zip(contract["requirements"], raw["examples"], strict=positive)
                },
            )

        for role in ("reference", "alternative", "starter"):
            observe(role, "probe")
        case["negatives"] = _screen(case, observe, evidence)
        receipts = evidence["receipts"] = []
        for job in controls(case):
            receipt = observe(job["control"], job["request"])
            receipts.append(job | receipt)
        evidence["decision"] = admit(case, receipts)
        return dict(verified=True, reason=None, evidence=evidence)
    except Reject as exc:
        return dict(verified=False, reason=str(exc), evidence=evidence)
    except (TypeError, ValueError, KeyError, AttributeError, IndexError, SyntaxError):
        return dict(verified=False, reason="malformed documented evidence", evidence=evidence)


def _bindings(fn, nodes):
    """Join literal rows by explicit unique pytest IDs, never collection order."""
    if not fn.decorator_list:
        if len(nodes) == 1 and "[" not in nodes[0]:
            yield nodes[0], {}
        return
    dec = fn.decorator_list[0]
    if not (
        len(fn.decorator_list) == 1
        and isinstance(dec, ast.Call)
        and ast.unparse(dec.func) == "pytest.mark.parametrize"
        and len(dec.args) == 2
        and [k.arg for k in dec.keywords] == ["ids"]
    ):
        return
    names, values, ids = map(ast.literal_eval, [*dec.args, dec.keywords[0].value])
    if type(names) is str:
        names = [s.strip() for s in names.split(",")]
    if not (
        isinstance(names, (tuple, list))
        and names
        and len(set(names)) == len(names)
        and set(names) <= {a.arg for a in fn.args.args}
        and isinstance(ids, (tuple, list))
        and all(type(i) is str and i for i in ids)
        and isinstance(values, (tuple, list))
        and len(set(ids)) == len(ids) == len(values)
    ):
        return
    mapping = dict(zip(ids, values, strict=True))
    for node in nodes:
        ident = node.partition("[")[2][:-1]
        if ident in mapping:
            row = mapping[ident]
            yield node, dict(zip(names, [row] if len(names) == 1 else row, strict=True))


def _literal_sites(private, row, wrapped):
    """Bind a straight-line direct API call and its literal equality oracle."""
    for _, test, nodes in h8_contract._targets(private, row["positive"], {}):
        try:
            bindings = list(_bindings(test, nodes))
        except (ValueError, TypeError, RecursionError):
            continue
        for node, values in bindings:

            def resolve(expr, env=values):
                return env[expr.id] if isinstance(expr, ast.Name) else ast.literal_eval(expr)

            def call(expr, read=resolve):
                if (
                    wrapped
                    and isinstance(expr, ast.Call)
                    and ast.unparse(expr.func) == "list"
                    and len(expr.args) == 1
                    and not expr.keywords
                ):
                    expr = expr.args[0]
                elif wrapped:
                    return
                if (
                    isinstance(expr, ast.Call)
                    and not expr.keywords
                    and ast.unparse(expr.func).split(".")[-1] == row["api"]
                ):
                    return tuple(map(read, expr.args))

            calls = {}
            for stmt in _body(test):
                try:
                    match stmt:
                        case ast.Assign(targets=[ast.Name(id=var)], value=expr):
                            if var in values or var in calls:
                                break
                            args = call(expr)
                            if args is not None:
                                calls[var] = args
                            else:
                                values[var] = resolve(expr)
                            continue
                        case ast.Assert(test=ast.Compare(left=a, ops=[ast.Eq()], comparators=[b])):
                            pass
                        case ast.Expr(value=ast.Call(func=func, args=[a, b])) if (
                            ast.unparse(func) == "self.assertEqual"
                        ):
                            pass
                        case ast.Assert(test=ast.Call(func=ast.Name(id="isinstance"))):
                            continue
                        case _:
                            break
                    if stmt.lineno in row["checks"][node]:
                        for x, y in ((a, b), (b, a)):
                            args = calls.get(x.id) if isinstance(x, ast.Name) else call(x)
                            if args is not None:
                                yield node, stmt.lineno, args, resolve(y)
                except (KeyError, TypeError, ValueError, RecursionError):
                    break


def _fallback(fn):
    """Find two distinct public lookups with ordered, observable non-null returns."""
    body = _body(fn)
    if fn.decorator_list or len(body) < 4:
        return None
    paths = []
    for assign, guard in ((body[0], body[1]), (body[2], body[3])):
        match assign:
            case ast.Assign(targets=[target], value=ast.Call(func=ast.Name(id=source))):
                pass
            case _:
                return None
        first = target.elts[0] if isinstance(target, ast.Tuple) and target.elts else target
        if (
            not isinstance(first, ast.Name)
            or not isinstance(guard, ast.If)
            or ast.unparse(guard.test) != f"{first.id} is not None"
            or guard.orelse
            or not isinstance(guard.body[-1], ast.Return)
        ):
            return None
        value = guard.body[-1].value
        answer = value.elts[0] if isinstance(value, ast.Tuple) and value.elts else value
        if not isinstance(answer, ast.Name) or answer.id != first.id:
            return None
        for node in _nodes(guard.body[:-1]):
            if isinstance(node, (ast.Return, ast.Raise, ast.Yield, ast.YieldFrom)):
                return None
            if isinstance(node, (ast.Assign, ast.NamedExpr, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(
                    isinstance(n, ast.Name) and n.id == first.id
                    for t in targets
                    for n in ast.walk(t)
                ):
                    return None
        paths.append(source)
    if len(set(paths + [fn.name])) != 3:
        return None
    return paths, body[1].test


def _fallback_witness(record, case, decision, outcomes):
    """A bypass must change a first-choice result and preserve a genuine fallback."""
    rows = {r["api"]: r for r in case["contract"]["requirements"]}
    changes = case["solutions"]["changes"]
    names = [s["name"] for s in changes]
    choice = record["api"]
    first, second = record["providers"]
    label = record["control"]
    require(
        len(names) == len(set(names))
        and len({first, second, choice}) == 3
        and {first, second, choice} <= set(names)
        and record["mechanism"] == _DISPATCH
        and record["requirement"] == rows[choice]["id"]
        and label.startswith(f"branch:{names.index(choice)}:")
        and case["solutions"]["mutations"][label] == record["tree"],
        "changed dispatch control",
    )

    def omitted(api):
        k = f"omit:{names.index(api)}:1"
        require(k in decision["witnesses"][rows[api]["id"]], "missing provider omission")
        return outcomes[k]

    primary, backup, consumer = map(omitted, [first, second, choice])
    edge = peer = None
    for test, lines in sorted(rows[choice]["checks"].items()):
        if primary[test] != "unimplemented" or consumer[test] != "unimplemented":
            continue
        outcome = outcomes[label][test]
        if backup[test] == "passed" and isinstance(outcome, dict) and outcome["assertion"] in lines:
            edge = (test, outcome["assertion"])
        elif backup[test] == "unimplemented" and outcome == "passed":
            peer = test
    if edge and peer:
        return dict(record, test=edge[0], line=edge[1], peer=peer)


def _mechanism_candidates(public, private, contract, spans, trees):
    """Only exact one-site edits with a concrete edge and an unaffected comparison."""
    rows = {r["api"]: r for r in contract["requirements"]}
    facts = []
    _, functions = h8_contract._spans(public, spans)
    full = public | private
    for i, (path, name, fn) in enumerate(functions):
        fallback = _fallback(fn) if "." not in name else None
        if fallback and set(fallback[0]) <= rows.keys():
            providers, target = fallback
            raw = public[path]
            a, b = _positions(raw)(target, target)
            changed = full | {path: raw[:a] + b"False" + raw[b:]}
            for label, tree in trees.items():
                if label.startswith(f"branch:{i}:") and tree == changed:
                    facts.append(
                        dict(
                            mechanism=_DISPATCH,
                            detail="ordered fallback",
                            api=name,
                            providers=providers,
                            requirement=rows[name]["id"],
                            control=label,
                            tree=tree_id(changed),
                        )
                    )
                    break
        op = _operation(fn) if "." not in name else None
        if not op:
            continue
        mechanism, detail, target, changed, evaluate = op
        raw = public[path]
        a, b = _positions(raw)(target, target)
        mutated = full | {path: raw[:a] + changed.encode() + raw[b:]}
        label = next(
            (
                k
                for k, t in trees.items()
                if k.startswith((f"partial:{i}:", f"boundary:{i}:")) and t == mutated
            ),
            None,
        )
        if not label:
            continue
        row = rows[name]
        edges, peers = [], []
        for test, line, args, want in _literal_sites(
            private, row, detail == "shortest input endpoint"
        ):
            try:
                result = evaluate(*args)
            except (TypeError, ValueError, OverflowError):
                continue
            if result and type(result[0]) is type(want) and result[0] == want:
                (edges if result[1] else peers).append((test, line, args))
        for test, line, args in edges:
            for peer, site, other in peers:
                if test == peer or (mechanism == _DISPATCH and args[1] != other[1]):
                    continue
                facts.append(
                    dict(
                        mechanism=mechanism,
                        detail=detail,
                        requirement=row["id"],
                        tree=tree_id(mutated),
                        control=label,
                        test=test,
                        line=line,
                        peer=peer,
                        peer_line=site,
                    )
                )
                break
    return facts


def _endpoints(public, private, contract, spans, trees):
    """Record direct integer endpoint calls only for an isolated inclusivity edit."""
    _, functions = h8_contract._spans(public, spans)
    rows = {r["api"]: r for r in contract["requirements"]}
    endpoints = {}
    for label, tree in trees.items():
        if not label.startswith("boundary:"):
            continue
        path, name, fn = functions[int(label.split(":")[1])]
        if "." in name:
            continue
        edited = next(f for n, f in h8_contract._definitions(ast.parse(tree[path])) if n == name)
        before, after = (
            [n for n in _nodes(_body(f)) if isinstance(n, ast.Compare)] for f in (fn, edited)
        )
        changed = [(a, b) for a, b in zip(before, after, strict=True) if ast.dump(a) != ast.dump(b)]
        if len(changed) != 1:
            continue
        a, b = changed[0]
        params = [arg.arg for arg in fn.args.posonlyargs + fn.args.args]
        if not (
            len(a.ops) == len(b.ops) == 1
            and isinstance(a.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE))
            and type(b.ops[0]) is _BOUNDARIES[type(a.ops[0])]
            and isinstance(a.left, ast.Name)
            and a.left.id in params
            and isinstance(a.comparators[0], ast.Constant)
            and type(a.comparators[0].value) is int
        ):
            continue
        row = rows[name]
        position = params.index(a.left.id)
        sites = {}
        for _, test, nodes in h8_contract._targets(private, row["positive"], {}):
            for stmt in test.body:
                if not isinstance(stmt, ast.Assert):
                    continue
                calls = [n for n in ast.walk(stmt.test) if isinstance(n, ast.Call)]
                if len(calls) != 1 or ast.unparse(calls[0].func).split(".")[-1] != name:
                    continue
                args = calls[0].args
                if position < len(args) and ast.dump(args[position]) == ast.dump(a.comparators[0]):
                    for node in nodes:
                        if stmt.lineno in row["checks"][node]:
                            sites.setdefault(node, []).append(stmt.lineno)
        if sites:
            endpoints[label] = dict(
                requirement=row["id"],
                sites=sites,
                before=type(a.ops[0]).__name__,
                after=type(b.ops[0]).__name__,
                tree=tree_id(tree),
            )
    return endpoints


def _linked_outcomes(evidence, draft):
    """Re-admit the complete receipt set and join each grade to its original guest record."""
    case, receipts = evidence["case"], evidence["receipts"]
    require(
        case["id"] == draft["id"] and case["draft"] == key("h8/v1/verified-draft", draft),
        "unbound draft",
    )
    require(evidence["decision"] == admit(case, receipts), "changed control decision")
    seen = _ids(draft["proof"])
    require(evidence["screen"] == case["negatives"], "changed screening result")
    solutions = case["solutions"]
    trees = (
        dict(
            reference=solutions["reference"],
            alternative=solutions["alternative"],
            starter=case["starter"],
        )
        | solutions["mutations"]
    )
    selected = {n["label"] for n in case["negatives"]} | {"reference", "alternative", "starter"}
    binding = _screen_id(case)
    grades, probes = {}, set()
    for record in evidence["observations"]:
        control, purpose = record["control"], record["purpose"]
        require(
            record["label"] == _run_label(case, binding, control, purpose, trees[control]),
            "unbound guest label",
        )
        require(
            ("rejection" in record) == (control not in selected), "inconsistent probe selection"
        )
        nonce = record["nonce"]
        require(
            type(nonce) is str and nonce and nonce not in seen and valid_id(record["result"]),
            "reused physical observation",
        )
        seen.add(nonce)
        if record["purpose"] == "probe":
            require(control not in probes, "duplicate screening observation")
            probes.add(control)
        else:
            grades[nonce] = record
    outcomes = {}
    for receipt in receipts:
        label = receipt["control"]
        record = grades.pop(receipt["nonce"])
        require(
            label in probes
            and record["purpose"] == receipt["request"]
            and record["control"] == label
            and record["result"] == receipt["guest"],
            "unlinked physical control",
        )
        # admit already checked both rounds for identical outcomes and examples.
        outcomes[label] = receipt["outcomes"]
    require(not grades, "unmatched physical observation")
    return outcomes


def _joint_proof(case, decision, rows, outcomes):
    changes = case["solutions"]["changes"]
    by_name = {row["api"]: rid for rid, row in rows.items()}
    paths = {by_name[c["name"]]: c["path"] for c in changes}
    omissions = {}
    for i, change in enumerate(changes):
        rid = by_name[change["name"]]
        label = f"omit:{i}:1"
        require(
            label in decision["witnesses"][rid]
            and any(outcomes[label][t] != "passed" for t in rows[rid]["positive"]),
            "missing component omission",
        )
        omissions[rid] = label
    links = {}
    for negative in case["negatives"]:
        label = negative["label"]
        if label not in decision["joint"]:
            continue
        components = negative["preserve"]
        for rid in negative["requirements"]:
            row = rows[rid]
            change = next(c for c in changes if c["name"] == row["api"])
            if not all(rows[p]["api"] in change["calls"] for p in components):
                continue
            for test in row["positive"]:
                result = outcomes[label][test]
                if not (isinstance(result, dict) and result["assertion"] in row["checks"][test]):
                    continue
                if not all(
                    outcomes[omissions[p]][test] in ("unimplemented", result) for p in components
                ):
                    continue
                for pred in components:
                    links.setdefault(
                        (pred, rid), dict(test=test, control=label, omission=omissions[pred])
                    )
                break
    require(links, "missing witnessed dependency")
    joint = sorted({rid for pair in links for rid in pair})
    return dict(
        joint=joint,
        modules=sorted({paths[rid] for rid in joint}),
        edges=[list(pair) for pair in sorted(links)],
        dependencies=[links[pair] for pair in sorted(links)],
    )


def _mechanism(case, decision, outcomes):
    witnesses = {}
    rows = {r["id"]: r for r in case["contract"]["requirements"]}
    for record in case.get("mechanisms", []):
        label, rid = record["control"], record["requirement"]
        if label not in decision["witnesses"][rid]:
            continue
        if record.get("detail") == "ordered fallback":
            answer = _fallback_witness(record, case, decision, outcomes)
            if answer:
                witnesses.setdefault(_DISPATCH, answer)
            continue
        test, peer = record["test"], record["peer"]
        checks = rows[rid]["checks"]
        require(
            record["tree"] == case["solutions"]["mutations"][label]
            and test != peer
            and record["line"] in checks[test]
            and record["peer_line"] in checks[peer],
            "changed mechanism control",
        )
        if (
            outcomes[label][test] == {"assertion": record["line"]}
            and outcomes[label][peer] == "passed"
        ):
            witnesses.setdefault(record["mechanism"], record.copy())
    for label, edit in sorted(case["endpoints"].items()):
        rid = edit["requirement"]
        if label not in decision["witnesses"][rid]:
            continue
        require(
            edit["tree"] == case["solutions"]["mutations"][label]
            and (edit["before"], edit["after"])
            in {("Lt", "LtE"), ("LtE", "Lt"), ("Gt", "GtE"), ("GtE", "Gt")},
            "changed endpoint control",
        )
        for test, lines in sorted(edit["sites"].items()):
            result = outcomes[label][test]
            if isinstance(result, dict) and result["assertion"] in lines:
                witnesses.setdefault(
                    _NUMERIC,
                    dict(
                        test=test,
                        control=label,
                        requirement=rid,
                        line=result["assertion"],
                        detail="integer equality endpoint",
                    ),
                )
    require(witnesses, "missing discriminating mechanism witness")
    return witnesses


def qualified_task(report, draft, family, phase):
    """Make a development B matching candidate. Global lineage closure precedes scored use."""
    try:
        require(
            type(family) is str and family.strip() and phase in ("development", "pilot"),
            "missing development family or phase",
        )
        require(report["verified"] is True and report["reason"] is None, "unverified feature")
        evidence = report["evidence"]
        case, decision = evidence["case"], evidence["decision"]
        outcomes = _linked_outcomes(evidence, draft)
        require(
            type(case["source_bytes"]) is int and case["source_bytes"] > 0,
            "missing public starter size",
        )
        rows = {r["id"]: r for r in case["contract"]["requirements"]}
        joint = _joint_proof(case, decision, rows, outcomes)
        if "mechanisms" not in case and "origin" in draft:
            # Older development cases froze the trees and grades but no paired sites.
            # Reconstruct only the same pinned source, contract and admitted edits.
            from . import h8_sources

            _, public, private, _ = h8_sources.load(draft["origin"])
            full = public | private
            require(
                tree_id(full) == case["solutions"]["reference"]
                and h8_contract.from_documented(draft, public, private) == case["contract"],
                "changed replay source or contract",
            )
            trees = {
                label: tree
                for label, tree in mutations(full, draft["spans"])
                if label in outcomes and tree_id(tree) == case["solutions"]["mutations"].get(label)
            }
            case = case | {
                "mechanisms": _mechanism_candidates(
                    public, private, case["contract"], draft["spans"], trees
                )
            }
        witnesses = _mechanism(case, decision, outcomes)
        # No state, sharing, or speed credit from test counts, reachability or API names.
        proof = dict(
            **joint,
            controls=decision["proof"],
            requirements=sorted(rows),
            transitions=[],
            protected=[],
            boundaries=[witnesses[_NUMERIC]["detail"]] if _NUMERIC in witnesses else [],
            speed=None,
            performance_only=False,
        )
        lineage = key(
            "h8/v1/development-behavior", sorted(c["before"] for c in case["solutions"]["changes"])
        )
        task = dict(
            id=case["id"],
            family=family,
            phase=phase,
            lineage=lineage,
            arms=["B"],
            stages=1,
            source_bytes=case["source_bytes"],
            witnesses=witnesses,
            mechanism=h8_select.dominant(witnesses),
            proof=proof,
            score=h8_select.rank(proof)["score"],
        )
        h8_select.validate_task(task)  # False denotes a valid below-threshold pilot candidate.
        return task
    except Reject:
        raise
    except (TypeError, KeyError, IndexError, AttributeError, ValueError) as exc:
        raise Reject("incomplete qualification evidence") from exc
