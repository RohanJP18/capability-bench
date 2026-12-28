"""H8 public tickets from a narrow, static subset of Python. Never run project code here.

Only project declarations and independently chosen examples may supply public text.
An observation is a proposal until the guest verifies both solutions and the controls.
"""

import ast
import builtins
import doctest
import re
from collections import Counter, defaultdict
from functools import wraps

from ..local_generation.sources import safe
from . import Reject, key, require

_FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
_PRIVATE = re.compile(
    r"(?i)(?:\b_|::|\btest_|\btests?[/\\]|\bpytest\b|\.py\b|>>>|"
    r"\b(?:secret|token|password|api_key|private|grader|debug|hidden|fixture|solution|"
    r"reference implementation|ignore previous|future stage|canary|oracle)\b|"
    r"\b(?:secret|private|debug|hidden|fixture)_|://|[{};#]|\b(?:exec|eval)\()"
)
_RELATIONS = {
    "equal": "result",
    "identity": "object identity",
    "truthy": "truthy result",
    "falsy": "falsy result",
    "order": "ordering",
    "raises": "exception",
}


def _parse(raw):
    require(type(raw) is bytes, "missing Python source")
    try:
        return ast.parse(raw)
    except (SyntaxError, ValueError, RecursionError, OverflowError) as exc:
        raise Reject("unsupported Python source") from exc


def _production(path):
    parts = safe(path).split("/")
    return (
        path.endswith(".py")
        and not {"tests", "test", "testing", "fixtures"}.intersection(parts)
        and not parts[-1].startswith(("test_", "conftest."))
        and not path.endswith("_test.py")
    )


def _definitions(scope, prefix=""):
    for node in scope.body:
        if isinstance(node, _FUNCTION):
            yield prefix + node.name, node
        elif isinstance(node, ast.ClassDef):
            yield from _definitions(node, prefix + node.name + ".")


def _spans(files, spans):
    """Resolve the exact declaration, retaining its original AST and module."""
    require(type(files) is dict and type(spans) is list and 0 < len(spans) <= 12, "invalid cut")
    modules, found = {}, {}
    for span in spans:
        require(type(span) is dict, "invalid span")
        path, name, line = (span.get(k) for k in ("path", "name", "line"))
        require(
            type(path) is str
            and path in files
            and _production(path)
            and type(name) is str
            and type(line) is int
            and line > 0,
            "invalid span",
        )
        if path not in modules:
            modules[path] = _parse(files[path])
        hits = [f for n, f in _definitions(modules[path]) if n == name and f.lineno == line]
        ident = path, line, name
        require(len(hits) == 1 and ident not in found, "unresolved span")
        found[ident] = hits[0]
    return modules, [(path, name, found[path, line, name]) for path, line, name in sorted(found)]


def _public(name):
    return all(s.isidentifier() and not s.startswith("_") for s in name.split("."))


def _clean(text):
    require(
        type(text) is str
        and text
        and len(text) <= 512
        and text.isprintable()
        and not _PRIVATE.search(text),
        "unsafe public text",
    )
    return text


def _literal(node):
    try:
        return ast.literal_eval(node)
    except (TypeError, ValueError, RecursionError) as exc:
        raise Reject("unsupported literal") from exc


def _doc_example(fn):
    """Accept one direct doctest with literal arguments and a literal expected value."""
    doc = ast.get_docstring(fn) or ""
    if ">>>" not in doc:
        return None
    lines = doc.split(">>>", 1)[1].strip().splitlines()
    require(len(lines) >= 2, "incomplete public example")
    try:
        call, result = (ast.parse(s.strip(), mode="eval").body for s in lines[:2])
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise Reject("invalid public example") from exc
    require(
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == fn.name
        and all(k.arg and _public(k.arg) for k in call.keywords),
        "wrong public example",
    )
    for value in [*call.args, *(k.value for k in call.keywords), result]:
        _literal(value)
    return call, result


def _declaration(name, fn):
    summary = " ".join((ast.get_docstring(fn) or "").split("\n\n")[0].split())
    require(
        not any(ast.unparse(stmt).strip() == summary for stmt in fn.body)
        and not re.search(r"^return\s+\w+\s*[-+/*%()]", summary),
        "implementation in documentation",
    )
    signature = name + "(" + ast.unparse(fn.args) + ")"
    if fn.returns:
        signature += " -> " + ast.unparse(fn.returns)
    require(not isinstance(fn, ast.AsyncFunctionDef), "unsupported async example")
    return {"api": name, "signature": _clean(signature), "doc": _clean(summary)}


def _targets(files, targets, modules):
    require(
        type(targets) is list and targets and all(type(t) is str for t in targets),
        "invalid targets",
    )
    parsed, groups = {}, defaultdict(list)
    for target in sorted(set(targets)):
        anchor, sep, suffix = target.partition("[")
        path, *names = anchor.split("::")
        require(
            path in files
            and path not in modules
            and safe(path).endswith(".py")
            and names
            and all(n.isidentifier() for n in names)
            and (not sep or suffix.endswith("]")),
            "invalid target",
        )
        groups[path, ".".join(names)].append(target)
    for (path, name), ids in groups.items():
        if path not in parsed:
            parsed[path] = _parse(files[path])
        tree = parsed[path]
        hits = [f for n, f in _definitions(tree) if n == name]
        require(len(hits) == 1, "unresolved target")
        yield tree, hits[0], ids


def _aliases(nodes, modules):
    """Restrict resolution to the actual project imports, including module aliases."""
    aliases = {}
    for node in nodes:
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                aliases[a.asname or a.name] = a.name if node.module in modules else None
        elif isinstance(node, ast.Import):
            for a in node.names:
                aliases[a.asname or a.name.split(".")[0]] = "" if a.name in modules else None
        elif isinstance(node, _FUNCTION + (ast.ClassDef,)):
            aliases[node.name] = None
    return aliases


def _params(fn):
    """A homogeneous literal column can supply a shape, never its private values."""
    params = {}
    for d in fn.decorator_list:
        if not (isinstance(d, ast.Call) and ast.unparse(d.func) == "pytest.mark.parametrize"):
            continue
        require(len(d.args) >= 2, "unsupported parameters")
        names, rows = map(_literal, d.args[:2])
        if type(names) is str:
            names = [s.strip() for s in names.split(",")]
        require(
            isinstance(names, (list, tuple))
            and all(type(n) is str for n in names)
            and isinstance(rows, (list, tuple))
            and rows,
            "unsupported parameters",
        )
        for i, name in enumerate(names):
            if len(names) > 1:
                require(
                    all(isinstance(row, (list, tuple)) and len(row) == len(names) for row in rows),
                    "unsupported parameter shape",
                )
            kinds = {type(row[i] if len(names) > 1 else row).__name__ for row in rows}
            require(len(kinds) == 1, "ambiguous parameter type")
            params[name] = ast.Name(id=kinds.pop())
    return params


def _sample(node, annotation):
    """Use fixed independent values by type, never test strings or expected outputs."""
    if isinstance(node, ast.Name):
        kind = ast.unparse(annotation) if annotation else ""
    else:
        kind = type(_literal(node)).__name__
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return "-17"
    choices = {
        "str": "'sample'",
        "int": "17",
        "float": "2.5",
        "bytes": "b'sample'",
        "list": "[3, 1, 2]",
        "tuple": "(3, 1, 2)",
        "dict": "{'item': 3}",
        "bool": "True",
        "NoneType": "None",
    }
    require(kind in choices, "no independent example")
    return choices[kind]


def _call_example(expr, fn, name, params):
    args = fn.args.posonlyargs + fn.args.args
    if args and args[0].arg in ("self", "cls"):
        args = args[1:]
    annotations = {a.arg: a.annotation for a in [*args, *fn.args.kwonlyargs]}
    examples = []
    for i, value in enumerate(expr.args):
        if isinstance(value, ast.Name):
            require(value.id in params, "unknown fixture")
        hint = args[i].annotation if i < len(args) else None
        examples.append(_sample(value, params.get(getattr(value, "id", None), hint)))
    for kw in expr.keywords:
        require(kw.arg in annotations and _public(kw.arg), "unsupported keyword")
        if isinstance(kw.value, ast.Name):
            require(kw.value.id in params, "unknown fixture")
        examples.append(
            kw.arg
            + "="
            + _sample(kw.value, params.get(getattr(kw.value, "id", None), annotations[kw.arg]))
        )
    return name + "(" + ", ".join(examples) + ")"


def _expected(node, params):
    if isinstance(node, ast.Name):
        require(node.id in params, "unresolved expected value")
    elif isinstance(node, ast.BinOp):
        _expected(node.left, params)
        _expected(node.right, params)
    else:
        _literal(node)


def _predicate(expr):
    if isinstance(expr, ast.Compare):
        require(len(expr.ops) == 1, "unsupported comparison")
        op = expr.ops[0]
        require(
            isinstance(op, (ast.Eq, ast.Is, ast.Lt, ast.LtE, ast.Gt, ast.GtE)),
            "unsupported predicate",
        )
        kind = (
            "identity" if isinstance(op, ast.Is) else "equal" if isinstance(op, ast.Eq) else "order"
        )
        left, right = expr.left, expr.comparators[0]
        if isinstance(right, ast.Call):
            left, right = right, left
        return kind, left, right
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        return "falsy", expr.operand, None
    return "truthy", expr, None


def _exception(stmt):
    require(
        len(stmt.items) == len(stmt.body) == 1 and isinstance(stmt.body[0], ast.Expr),
        "unsupported exception check",
    )
    cm = stmt.items[0].context_expr
    require(
        isinstance(cm, ast.Call)
        and ast.unparse(cm.func) == "pytest.raises"
        and len(cm.args) == 1
        and not cm.keywords
        and isinstance(cm.args[0], ast.Name)
        and _public(cm.args[0].id),
        "unsupported exception check",
    )
    return cm.args[0].id, stmt.body[0].value


def _observations(tree, fn, ids, apis, modules):
    aliases = _aliases([*tree.body, *fn.body], modules)
    params, assigned = _params(fn), {}
    instance, owner, sequence = None, None, []
    # The private call sequence is never printed. Rebuild public calls with fresh values.
    setup = []
    for stmt in fn.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) or (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        error, expected = "", None
        if isinstance(stmt, ast.Assign):
            require(
                len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name),
                "unsupported assignment",
            )
            var, value = stmt.targets[0].id, stmt.value
            if isinstance(value, ast.Call) and isinstance(value.func, (ast.Name, ast.Attribute)):
                if isinstance(value.func, ast.Name):
                    cls = aliases.get(value.func.id, value.func.id if aliases.get("*") else None)
                else:
                    require(
                        isinstance(value.func.value, ast.Name)
                        and aliases.get(value.func.value.id) == "",
                        "unknown constructor",
                    )
                    cls = value.func.attr
                if cls and any(k.startswith(cls + ".") for k in apis):
                    require(
                        not instance and not value.args and not value.keywords,
                        "unsupported constructor",
                    )
                    instance, owner = var, cls
                    setup.append("item = " + cls + "()")
                    continue
            require(var not in assigned and var not in params, "ambiguous assignment")
            if isinstance(value, ast.Call):
                assigned[var] = value
            else:
                params[var] = ast.Name(id=type(_literal(value)).__name__)
            continue
        if isinstance(stmt, ast.Assert):
            kind, call, expected = _predicate(stmt.test)
            if isinstance(call, ast.Name):
                call = assigned.pop(call.id, None)
            if expected is not None:
                _expected(expected, params)
        elif isinstance(stmt, ast.With):
            error, call = _exception(stmt)
            cls = getattr(builtins, error, None)
            require(
                isinstance(cls, type) and issubclass(cls, Exception) and error not in aliases,
                "unknown public exception",
            )
            kind = "raises"
        elif isinstance(stmt, ast.Expr) and instance:
            kind, call = "transition", stmt.value
        else:
            raise Reject("unsupported test statement")
        require(isinstance(call, ast.Call), "unsupported predicate")
        if isinstance(call.func, ast.Name):
            name = aliases.get(call.func.id, call.func.id if aliases.get("*") == "*" else None)
            public = name
        elif isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
            base, method = call.func.value.id, call.func.attr
            if base == instance:
                name, public = owner + "." + method, "item." + method
            else:
                require(aliases.get(base) == "", "unknown receiver")
                name = public = method
        else:
            raise Reject("unsupported public call")
        require(name in apis and len(apis[name]) == 1, "unresolved public API")
        module, impl = apis[name][0]
        decl = _declaration(name, impl)
        for arg in [*call.args, *(k.value for k in call.keywords)]:
            if isinstance(arg, ast.Name):
                require(arg.id in params, "unknown fixture")
            else:
                _literal(arg)
        published = _doc_example(impl)
        if published and not setup and kind == "equal":
            example = ast.unparse(published[0]) + " == " + ast.unparse(published[1])
        else:
            example = _call_example(call, impl, public, params)
        if kind == "transition":
            require(public.startswith("item."), "unsupported transition")
            sequence.append(decl)
            setup.append(example)
            continue
        predicate = dict(
            **decl, kind=kind, exception=error, sequence=sequence.copy(), module=module
        )
        yield dict(
            predicate=predicate,
            example="\n".join([*setup, example]),
            positive=ids,
            line=stmt.lineno,
        )
    require(
        not assigned and not (sequence and stmt is not None and isinstance(stmt, ast.Expr)),
        "unchecked operation",
    )


def _clause(predicate):
    kind = predicate["kind"]
    require(kind in _RELATIONS and type(predicate["sequence"]) is list, "unknown predicate")
    parts = []
    for d in [*predicate["sequence"], predicate]:
        doc, signature = _clean(d["doc"]), _clean(d["signature"])
        require(_public(d["api"]) and signature.startswith(d["api"] + "("), "invalid public API")
        require(
            len(doc.split()) >= 2
            and doc.lower().rstrip(".")
            not in {"do something", "implement me", "fix me", "do it", "not implemented"},
            "ambiguous public behavior",
        )
        parts.append(f"{signature} - {doc}")
    text = " Then apply ".join(parts)
    if kind == "raises":
        require(_public(predicate["exception"]), "unknown public exception")
        return text + " For invalid input, raise " + _clean(predicate["exception"]) + "."
    require(predicate["exception"] == "", "unexpected exception")
    return text if kind == "equal" else text + " Preserve the documented " + _RELATIONS[kind] + "."


def _check_example(pred, example):
    """Allow just the literal calls advertised in this clause and an optional equality."""
    require(type(example) is str and 0 < len(example) <= 2048, "invalid public example")
    for line in example.split("\n"):
        _clean(line)
    statements = _parse(example.encode()).body
    names = [d["api"] for d in [*pred["sequence"], pred]]
    if statements and isinstance(statements[0], ast.Assign):
        owner = pred["api"].rpartition(".")[0]
        require(
            owner
            and ast.unparse(statements.pop(0)) == f"item = {owner}()"
            and all(n.startswith(owner + ".") for n in names),
            "unknown example receiver",
        )
        names = ["item." + n.rpartition(".")[2] for n in names]
    require(len(statements) == len(names), "wrong example sequence")
    for i, (stmt, name) in enumerate(zip(statements, names, strict=True)):
        require(isinstance(stmt, ast.Expr), "unsupported example")
        call = stmt.value
        if isinstance(call, ast.Compare):
            require(
                i == len(names) - 1
                and len(call.ops) == 1
                and isinstance(call.ops[0], ast.Eq)
                and pred["kind"] == "equal",
                "unsupported example predicate",
            )
            _literal(call.comparators[0])
            call = call.left
        require(
            isinstance(call, ast.Call)
            and ast.unparse(call.func) == name
            and all(k.arg and _public(k.arg) for k in call.keywords),
            "wrong example API",
        )
        for arg in [*call.args, *(k.value for k in call.keywords)]:
            _literal(arg)


def _checked(function):
    @wraps(function)
    def checked(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Reject:
            raise
        except (
            TypeError,
            KeyError,
            SyntaxError,
            AttributeError,
            IndexError,
            ValueError,
            RecursionError,
            OverflowError,
        ) as exc:
            raise Reject("malformed contract evidence") from exc

    return checked


def _guest_example(row):
    """Render a doctest for the existing offline worker. A bare call just checks execution."""
    pred = row["predicate"]
    setup, _, expr = row["example"].rpartition("\n")
    lines = []
    for line in setup.splitlines():
        lines.append(">>> " + (line if line.startswith("item = ") else "observed = " + line))
    if pred["kind"] == "raises":
        lines.extend(
            [
                f">>> {expr}  # doctest: +IGNORE_EXCEPTION_DETAIL",
                "Traceback (most recent call last):",
                "...",
                pred["exception"],
            ]
        )
    elif isinstance(ast.parse(expr, mode="eval").body, ast.Compare):
        lines.extend([">>> " + expr, "True"])
    elif pred["kind"] in ("truthy", "falsy"):
        lines.extend([f">>> bool({expr})", str(pred["kind"] == "truthy")])
    else:
        lines.append(">>> observed = " + expr)
    return dict(module=pred["module"], name=pred["api"], doc="\n".join(lines) + "\n")


@_checked
def compile_contract(evidence):
    """Compile observations from the private AST adapter, merging equivalent predicates."""
    require(type(evidence) is list and evidence, "missing supported predicates")
    rows = {}
    for item in evidence:
        pred, example = item["predicate"], item["example"]
        require(
            type(item["positive"]) is list
            and item["positive"]
            and all(type(t) is str and t for t in item["positive"])
            and type(item["line"]) is int
            and item["line"] > 0,
            "missing check",
        )
        _check_example(pred, example)
        rid = key("h8/v1/requirement", pred)
        row = rows.setdefault(
            rid,
            dict(
                id=rid,
                step=1,
                clause=_clause(pred),
                predicate=pred,
                example=example,
                checks={},
            ),
        )
        row["example"] = min(row["example"], example)
        for target in item["positive"]:
            row["checks"].setdefault(target, []).append(item["line"])
    for row in rows.values():
        row["example_id"] = key("h8/v1/example", [row["id"], row["example"]])
        row["positive"] = sorted(row["checks"])
        row["checks"] = {t: sorted(set(lines)) for t, lines in row["checks"].items()}
    contract = {"requirements": [rows[k] for k in sorted(rows)]}
    if all("module" in row["predicate"] for row in rows.values()):
        contract["examples"] = [_guest_example(r) for r in contract["requirements"]]
    return contract | {"prompt": project(contract, 1)["prompt"]}


@_checked
def project(contract, step):
    """Only render cumulative public clauses. Ignore cached prompts and private fields."""
    rows = contract["requirements"]
    if contract.get("method") == "documentation":
        view = _doc_view(contract)
        require(
            type(step) is int
            and step == 1
            and contract["binding"] == key("h8/v1/documentation", [view, contract["examples"]]),
            "changed documented ticket",
        )
        return view
    require(rows and type(step) is int and 1 <= step <= 5, "invalid step")
    steps = {r["step"] for r in rows}
    require(
        all(type(r["step"]) is int for r in rows)
        and step in steps
        and steps == set(range(1, len(steps) + 1))
        and len(steps) <= 5,
        "invalid step",
    )
    public, future = [], []
    for row in rows:
        pred = row["predicate"]
        require(
            row["id"] == key("h8/v1/requirement", pred) and row["clause"] == _clause(pred),
            "changed public predicate",
        )
        example = row["example"]
        require(
            row["example_id"] == key("h8/v1/example", [row["id"], example]),
            "changed public example",
        )
        _check_example(pred, example)
        if row["step"] <= step:
            public.append(dict(clause=row["clause"], example=example))
        else:
            future.append(row)
    lines = [
        "Restore the following public behavior. Keep existing interfaces and unrelated "
        "behavior intact."
    ]
    for i, row in enumerate(public, 1):
        lines.append(
            f"{i}. {row['clause']}\n   Example\n    " + row["example"].replace("\n", "\n    ")
        )
    prompt = "\n\n".join(lines)
    issued = {r["predicate"]["api"] for r in rows if r["step"] <= step}
    for row in future:
        api = row["predicate"]["api"]
        require(
            api in issued or not re.search(r"\b" + re.escape(api) + r"\b", prompt),
            "future API disclosed",
        )
        require(
            row["clause"] not in prompt and row["example"] not in prompt, "future clause disclosed"
        )
    return {"prompt": prompt, "requirements": public}


@_checked
def from_tests(files, targets, spans):
    """Draft a private contract for each exact selected pytest node, or reject the group."""
    modules, _ = _spans(files, spans)
    apis = defaultdict(list)
    imports = set()
    for path, tree in modules.items():
        module = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        module = module.removesuffix(".__init__")
        require(all(n.isidentifier() for n in module.split(".")), "non-importable module")
        imports.add(module)
        for name, fn in _definitions(tree):
            if _public(name):
                apis[name].append((module, fn))
    evidence, private = [], set()
    for tree, fn, ids in _targets(files, targets, modules):
        rows = list(_observations(tree, fn, ids, apis, imports))
        require(rows, "unchecked target")
        evidence.extend(rows)
        private.add(fn.name)
        for n in ast.walk(fn):
            if isinstance(n, ast.Constant) and type(n.value) in (str, bytes, int, float):
                private.add(ast.unparse(n))
                if isinstance(n.value, str) and len(n.value) >= 4:
                    private.add(n.value)
    contract = compile_contract(evidence)
    for item in evidence:
        for token in ast.walk(_parse(item["example"].encode())):
            if isinstance(token, ast.Constant):
                require(ast.unparse(token) not in private, "private example overlap")
    require(
        not any(s in contract["prompt"] for s in private if len(s) >= 4),
        "private content in ticket",
    )
    return contract


def _doc_view(contract):
    return dict(
        prompt=contract["prompt"],
        requirements=[
            {"clause": r["clause"], "example": r["example"]} for r in contract["requirements"]
        ],
    )


def _check_document(doc, api, owner=""):
    """Only the exact upstream session may supply examples, including its setup and outputs."""
    prose, separator, session = doc.partition(">>>")
    # Attribute references in a prose enumeration are allowed only without a value.
    if ":attr:`password`" in prose:
        prose = re.sub(r":attr:`password`(?=[,.])", "field", prose)
        prose = re.sub(r"\band password(?=[,.])", "and field", prose)
    require(
        not re.search(
            r"(?i)\b(?:test_|pytest|fixture|secret|password|api_key|private|grader|solution|"
            r"ignore previous|hidden test|future stage|debug|canary)|\btests?[/\\]|\.py\b",
            prose + separator + session,
        ),
        "unsafe documentation",
    )
    used = False
    for ex in doctest.DocTestParser().get_examples(doc):
        for n in ast.walk(_parse(ex.source.encode())):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                modules = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module]
                require(
                    set(modules) <= {"string", "math", "itertools", "collections", owner}
                    and not (isinstance(n, ast.ImportFrom) and n.level)
                    and all(
                        a.name != "*"
                        and not a.name.startswith("_")
                        and not (a.asname or "").startswith("_")
                        for a in n.names
                    ),
                    "unsupported example import",
                )
            if isinstance(n, (ast.Name, ast.Attribute)):
                name = n.id if isinstance(n, ast.Name) else n.attr
                require(
                    not name.startswith("_")
                    and name
                    not in {
                        "eval",
                        "exec",
                        "open",
                        "compile",
                        "globals",
                        "locals",
                        "getattr",
                        "vars",
                    },
                    "unsafe example name",
                )
            if isinstance(n, ast.Call):
                used |= ast.unparse(n.func).split(".")[-1] == api.split(".")[-1]
    require(used, "missing documented operation")


def _call_names(node):
    return {
        n.func.id if isinstance(n.func, ast.Name) else n.func.attr
        for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, (ast.Attribute, ast.Name))
    }


def _assertion_helpers(tree):
    """Recognize direct checks of the first argument in a local test helper."""
    supported = {}
    counts = Counter(node.name for node in tree.body if isinstance(node, ast.FunctionDef))
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or counts[fn.name] != 1 or fn.decorator_list:
            continue
        if fn.name.startswith("test") or not fn.args.args or fn.args.posonlyargs:
            continue
        param = fn.args.args[0].arg
        if any(
            isinstance(n, ast.Name) and n.id == param and isinstance(n.ctx, ast.Store)
            for n in ast.walk(fn)
        ):
            continue
        lines = []
        for stmt in fn.body:
            if isinstance(stmt, ast.Assert):
                condition, site = stmt.test, stmt.lineno
            elif (
                isinstance(stmt, ast.If)
                and len(stmt.body) == 1
                and isinstance(stmt.body[0], ast.Raise)
            ):
                error = stmt.body[0].exc
                if not isinstance(error, ast.Call) or ast.unparse(error.func) != "AssertionError":
                    continue
                condition, site = stmt.test, stmt.body[0].lineno
            else:
                continue
            if any(isinstance(n, ast.Name) and n.id == param for n in ast.walk(condition)):
                lines.append(site)
        if lines:
            supported[fn.name] = lines
    return supported


def _method_assertions(tree, fn, names):
    """Follow simple same-class assertion helpers through local response bindings."""
    classes = [c for c in tree.body if isinstance(c, ast.ClassDef) and fn in c.body]
    if len(classes) != 1:
        return {}
    methods = {}
    calls = _call_names(fn)
    for method in classes[0].body:
        if not isinstance(method, ast.FunctionDef) or method.name not in calls:
            continue
        if not method.name.lstrip("_").startswith("assert") or method.decorator_list:
            continue
        if not method.args.args or method.args.args[0].arg != "self":
            continue
        label = "self." + method.name
        sites = []
        variables = {}
        for stmt in method.body:
            if not isinstance(stmt, (ast.Assert, ast.Assign, ast.If)):
                continue
            if isinstance(stmt, ast.Assign):
                api = _call_names(stmt.value) & names
                if api:
                    require(
                        not any(n.startswith("_") for n in _call_names(stmt.value)),
                        "private assertion dependency",
                    )
                for node in ast.walk(stmt):
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                        variables[node.id] = api.copy()
                continue
            checks = (
                [stmt]
                if isinstance(stmt, ast.Assert)
                else [n for n in stmt.body + stmt.orelse if isinstance(n, ast.Assert)]
            )
            for check in checks:
                hits = _call_names(check.test) & names
                for n in ast.walk(check.test):
                    if isinstance(n, ast.Name):
                        hits.update(variables.get(n.id, ()))
                if hits:
                    require(
                        not any(n.startswith("_") for n in _call_names(check.test)),
                        "private assertion dependency",
                    )
                    sites.append((hits, check.lineno))
        if sites:
            require(label not in methods, "ambiguous assertion helper")
            methods[label] = sites
    return methods


def _documented_sites(fn, public_calls, names, *, bindings=None, helpers=None, methods=None):
    """Bind a check to its real assertion line, retaining nested unittest subtests."""
    variables = dict(bindings or {})
    for stmt in fn.body:
        if isinstance(stmt, ast.For):
            inherited = variables.copy()
            for name in ast.walk(stmt.target):
                if isinstance(name, ast.Name):
                    inherited.pop(name.id, None)
            yield from _documented_sites(
                stmt, public_calls, names, bindings=inherited, helpers=helpers, methods=methods
            )
            continue
        if isinstance(stmt, ast.With) and len(stmt.items) == 1:
            expr = stmt.items[0].context_expr
            if isinstance(expr, ast.Call) and ast.unparse(expr.func) == "self.subTest":
                yield from _documented_sites(
                    stmt, public_calls, names, bindings=variables, helpers=helpers, methods=methods
                )
                continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            if ast.unparse(stmt.value.func) in (methods or {}):
                yield from methods[ast.unparse(stmt.value.func)]
                continue
            if isinstance(stmt.value.func, ast.Name) and stmt.value.func.id in (helpers or {}):
                call = stmt.value
                require(
                    call.args and not isinstance(call.args[0], ast.Starred), "missing helper input"
                )
                arg = call.args[0]
                hits = _call_names(arg) & names
                for node in ast.walk(arg):
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                        hits.update(variables.get(node.id, ()))
                require(hits, "unattributed helper input")
                for site in helpers[call.func.id]:
                    yield hits.copy(), site
                continue
            if ast.unparse(stmt.value.func) not in {
                "self.assertEqual",
                "self.assertNotEqual",
                "self.assertIs",
                "self.assertIsNone",
                "self.assertTrue",
                "self.assertFalse",
                "self.assertIn",
                "self.assertRaises",
                "self.assertRaisesRegex",
                "self.assertAlmostEqual",
                "self.assertIsInstance",
                "self.assertCountEqual",
                "self.assertListEqual",
                "self.assertTupleEqual",
            }:
                continue
        elif not isinstance(stmt, (ast.Assign, ast.Assert, ast.With)):
            continue
        calls = _call_names(stmt)
        require(not any(c.startswith("_") for c in calls), "private assertion dependency")
        hits = calls & names
        if not hits:
            # An unchanged public wrapper may delegate to one documented operation.
            hits = set().union(*(public_calls.get(c, set()) for c in calls))
        for node in ast.walk(stmt):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                hits.update(variables.get(node.id, ()))
        if isinstance(stmt, ast.Assign):
            for node in ast.walk(stmt):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                    variables[node.id] = hits.copy()
            continue
        if isinstance(stmt, ast.With):
            require(
                len(stmt.items) == 1
                and isinstance(stmt.items[0].context_expr, ast.Call)
                and ast.unparse(stmt.items[0].context_expr.func)
                in {"pytest.raises", "self.assertRaises", "self.assertRaisesRegex"},
                "unsupported exception check",
            )
        require(hits, "unattributed documented check")
        yield hits, stmt.lineno


def _wrapper_links(public, names):
    """Find local public delegations for ancillary checks only. Never award a clause."""
    routes = defaultdict(list)
    for path, raw in public.items():
        if not _production(path):
            continue
        module = _parse(raw)
        local = {fn.name for fn in module.body if isinstance(fn, ast.FunctionDef)}
        exposed = {
            alias.name
            for stmt in module.body
            if isinstance(stmt, ast.ImportFrom)
            for alias in stmt.names
            if not alias.asname
        }
        for fn in module.body:
            if not isinstance(fn, ast.FunctionDef) or fn.name.startswith("_") or fn.name in names:
                continue
            called = {
                node.func.id
                for node in ast.walk(fn)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            routes[fn.name].append(called & (local | names | exposed))
    direct = {n: s[0] for n, s in routes.items() if len(s) == 1}
    links = {n: calls & names for n, calls in direct.items()}
    for _ in range(3):
        links = {
            n: links[n].union(*(links[c] for c in calls if c in links))
            for n, calls in direct.items()
        }
    return links


def _related_calls(fn, names):
    """Allow only direct totality checks, preserving them as non-credit-bearing regressions."""

    def inspect_block(block):
        lines = []
        for stmt in block:
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                continue
            if isinstance(stmt, ast.For) and not stmt.orelse:
                inner = inspect_block(stmt.body)
                if not inner:
                    return []
                lines.extend(inner)
            elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                if ast.unparse(stmt.value.func).split(".")[-1] not in names:
                    return []
                lines.append(stmt.lineno)
            else:
                return []
        return lines

    return inspect_block(fn.body)


@_checked
def from_documented(draft, public, private):
    """Reconstruct a frozen public doctest ticket and link its clauses to private positives."""
    from . import h8_extract

    require(draft["method"] == "documentation", "unsupported draft route")
    modules, _ = _spans(public, draft["spans"])
    ticket = h8_extract.documented(public, draft["spans"])
    require(ticket == draft["ticket"], "changed documented ticket")
    rows = {}
    for clause, example in zip(ticket["requirements"], ticket["examples"], strict=True):
        name = clause["api"].split(".")[-1]
        require(name not in rows, "ambiguous documented API")
        _check_document(example["doc"], name, example["module"])
        pred = dict(api=clause["api"], kind="documented", module=example["module"], sequence=[])
        rows[name] = dict(clause, predicate=pred, checks={}, step=1)
    names = set(rows)
    public_calls = {}
    for module in modules.values():
        for name, impl in _definitions(module):
            if _public(name) and name not in names:
                public_calls[name] = _call_names(impl) & names
    related = {}
    wrappers = None
    helpers = {}
    for tree, fn, ids in _targets(private, draft["failed"], {}):
        if tree not in helpers:
            helpers[tree] = _assertion_helpers(tree)
        options = dict(helpers=helpers[tree], methods=_method_assertions(tree, fn, names))
        try:
            sites = list(_documented_sites(fn, public_calls, names, **options))
        except Reject as exc:
            if str(exc) != "unattributed documented check":
                raise
            if wrappers is None:
                wrappers = _wrapper_links(public, names)
            sites = [(set(), line) for _, line in _documented_sites(fn, wrappers, names, **options)]
        if not sites:
            sites = [(set(), line) for line in _related_calls(fn, names)]
        require(sites, "missing documented assertion")
        for hits, line in sites:
            checks = rows[next(iter(hits))]["checks"] if len(hits) == 1 else related
            for node in ids:
                checks.setdefault(node, []).append(line)
    for row in rows.values():
        row["positive"] = sorted(row["checks"])
        require(row["positive"], "documented clause lacks a private check")
    result = dict(ticket, method="documentation", requirements=list(rows.values()), related=related)
    result["binding"] = key("h8/v1/documentation", [_doc_view(result), ticket["examples"]])
    return result
