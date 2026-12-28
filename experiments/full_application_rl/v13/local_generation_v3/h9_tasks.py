"""Reconstruct one historical feature, keeping private evidence out of the solver packet."""

import ast
import re
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from pathlib import PurePosixPath

from . import Reject, digest, h7_trials, h8_sources, require
from . import h9_history as history
from .h9_history import assertion, definitions, identity

_UNSAFE = re.compile(
    r"(?i)\b(?:ignore|disregard|override)\s+(?:the\s+)?(?:previous|all|system|instructions)|"
    r"(?:^|\s)(?:/Users/|/home/|/tmp/|[a-z]:\\)|\b(?:https?|file)://|"
    r"\b(?:pytest|test_|conftest|fixture|secret|password|private|hidden|grader|grading|"
    r"solution|assistant|prompt|system message|shell|curl|wget|subprocess|api_key|token=)|"
    r"tests?[/\\]|https?://|\.py\b|(?:^|\s)(?:import |from \w+ import |return \w+\(|def |class )|"
    r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]|[0-9a-f]{32}"
)


def tree(files):
    return identity("tree", {p: digest(raw) for p, raw in files.items()})


def _license(files, approved):
    licenses = [
        p for p in files if re.fullmatch(r"(?:MIT-)?LICEN[SC]E(?:\.(?:txt|md|rst))?", p, re.I)
    ]
    require(len(licenses) == 1, "missing or ambiguous license")
    raw = files[licenses[0]]
    if digest(raw) != approved:
        h8_sources._license(files)
    return digest(raw)


def reconstruct(change, inventory):
    name = change["origin"]
    pin = inventory[name]
    catalog = h8_sources.catalog()
    require(
        pin["revision"] == catalog[name]["revision"] and change["roots"] == pin["roots"],
        "pin drift",
    )
    repo = history.repo(catalog[name])
    parent = change["parent"]
    child = change["child"]
    require(
        all(history.sources.OID.fullmatch(v) for v in (parent, child))
        and history._git(repo, "rev-parse", child + "^1").strip() == parent.encode(),
        "wrong first parent",
    )
    result = {"licenses": [], "trees": []}
    for role, revision in (("starter", parent), ("reference", child)):
        manifest, files = history.sources.read_tree(repo, revision)
        result["licenses"].append(_license(files, pin["snapshot"]["license"]))
        result["trees"].append(identity("git", manifest))
        code, private, _ = h8_sources.project(files, change["roots"])
        h7_trials.tree(code)
        result[role] = code
        result[role + "_suite"] = private
    require(result["starter"] != result["reference"], "same production")
    require(not result["starter"].keys() & result["reference_suite"].keys(), "private overlap")
    changed = {
        k
        for k in result["starter"].keys() | result["reference"].keys()
        if result["starter"].get(k) != result["reference"].get(k)
    }
    require(changed <= change["changes"].keys(), "unrecorded production delta")
    result["docs"] = {
        k: v for k, v in files.items() if k in change["changes"] and history.is_doc(k)
    }
    return result


def _prose(doc):
    # Never transfer example sessions, implementation notes or arbitrary code fences.
    lines = []
    for line in doc.splitlines():
        if line.lstrip().startswith(
            (">>>", "...", "$ ", "\x60\x60\x60", ".. ", "Examples", "Notes", ":param")
        ) or line.endswith("::"):
            break
        if line.strip():
            lines.append(line.strip())
    text = " ".join(lines).strip()
    require(not _UNSAFE.search(text), "unsafe public intent")
    require(
        not re.search(r"(?i)\b(?:do something|implement me|fix me|todo)\b", text),
        "ambiguous public intent",
    )
    return text if len(text.split()) >= 4 and len(text) <= 1800 else ""


def _imports(nodes, package="", stars=None):
    """Resolve direct public imports. Shadowing never authorizes a name match."""
    bindings = {}
    for stmt in nodes:
        if isinstance(stmt, ast.Import):
            for item in stmt.names:
                name = item.name.split(".")[0]
                bindings[item.asname or name] = item.name if item.asname else name
        elif isinstance(stmt, ast.ImportFrom):
            base = ""
            if stmt.level:
                if not package:
                    continue
                parts = package.split(".")
                base = ".".join(parts[: len(parts) + 1 - stmt.level])
            module = ".".join(filter(None, [base, stmt.module]))
            for item in stmt.names:
                if item.name == "*":
                    if stars is not None:
                        stars.append(module)
                    continue
                bindings[item.asname or item.name] = f"{module}.{item.name}"
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bindings.pop(stmt.name, None)
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for n in ast.walk(stmt):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    bindings.pop(n.id, None)
    return bindings


def _signature(fn, method):
    """Preserve argument order, separators and literal defaults without implementation code."""
    args = deepcopy(fn.args)
    if method:
        positional = args.posonlyargs or args.args
        require(positional and positional[0].arg in {"self", "cls"}, "ambiguous method")
        positional.pop(0)
    for arg in ast.walk(args):
        if isinstance(arg, ast.arg):
            arg.annotation = None
    for default in (*args.defaults, *args.kw_defaults):
        if default is not None:
            require(
                isinstance(default, ast.Constant)
                and type(default.value) in (str, int, bool, float, type(None)),
                "nonliteral public default",
            )
    return ast.unparse(args)


def _check_call(fn, call, method):
    """Bind actual arguments statically. Do not import code or invoke its signature."""
    args = fn.args
    positional = [a.arg for a in (*args.posonlyargs, *args.args)]
    if method:
        positional = positional[1:]
    keywords = {kw.arg for kw in call.keywords}
    require(None not in keywords and len(keywords) == len(call.keywords), "unresolved kwargs")
    require(args.vararg or len(call.args) <= len(positional), "too many arguments")
    assigned = set(positional[: len(call.args)])
    required = set(positional[: len(positional) - len(args.defaults)])
    names = {a.arg for a in (*args.args, *args.kwonlyargs)}
    require(not assigned & keywords and (args.kwarg or keywords <= names), "ambiguous arguments")
    required.update(
        a.arg for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is None
    )
    require(required <= assigned | keywords, "missing required argument")


def contracts(before, after, docs):
    """Index documented APIs and their explicit import routes, including re-exports."""
    intent, exports = defaultdict(list), defaultdict(set)
    stars, declared = defaultdict(list), {}
    for path, raw in sorted(after.items()):
        if not path.endswith(".py"):
            continue
        module = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        package = module.rpartition(".")[0]
        module = module.removesuffix(".__init__")
        tree = ast.parse(raw)
        for stmt in tree.body:
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == "__all__"
                and isinstance(stmt.value, (ast.List, ast.Tuple))
                and all(
                    isinstance(n, ast.Constant) and type(n.value) is str for n in stmt.value.elts
                )
            ):
                declared[module] = [n.value for n in stmt.value.elts]
        for alias, target in _imports(tree.body, package, stars[module]).items():
            if not alias.startswith("_"):
                exports[module + "." + alias].add(target)
        for name, fn in definitions(tree):
            if any(part.startswith("_") for part in name.split("::")):
                continue
            prose = ast.get_docstring(fn) or ""
            if not prose and docs:
                matches = [
                    (key, line)
                    for key, doc in sorted(docs.items())
                    for line in doc.decode(errors="replace").splitlines()
                    if re.match(r"^" + re.escape(fn.name) + r"\b", line)
                ]
                if len(matches) == 1:
                    prose = matches[0][1]
            try:
                text = _prose(prose)
                method = "::" in name
                signature = _signature(fn, method)
            except ValueError:
                continue
            if not text:
                continue
            route = module + "." + name.replace("::", ".")
            intent[route].append(
                dict(
                    api=route + "(" + signature + ")",
                    name=fn.name,
                    route=route,
                    description=text,
                    origin=identity("intent", [path, name, signature, prose]),
                    example=">>>" in prose,
                    definition=fn,
                    method=method,
                )
            )
    for module, sources in stars.items():
        for source in sources:
            for name in declared.get(source, []):
                if name.isidentifier() and not name.startswith("_"):
                    exports[module + "." + name].add(source + "." + name)
    methods = defaultdict(list)
    for route, items in intent.items():
        if items[0]["method"]:
            methods[route.rpartition(".")[0]].append(route)
    for alias, targets in sorted(exports.items()):
        if len(targets) == 1:
            target = next(iter(targets))
            for route in [target, *methods[target]]:
                if route not in intent or alias == target:
                    continue
                for api in intent[route]:
                    public = alias + route[len(target) :]
                    intent[public].append(
                        dict(api, route=public, api=alias + api["api"][len(target) :])
                    )
    return intent


@dataclass(frozen=True)
class _Raised:
    name: str


def _bind_observation(target, observation):
    # A structural match is a review candidate only. The fixed guest suite, independent
    # builder and signed implication audit must all agree before this can qualify.
    return dict(observation, observation=identity("observation", [target, observation]))


def _sites(suite):
    for path, raw in sorted(suite.items()):
        if history.is_test(path):
            module = ast.parse(raw)
            aliases = _imports(module.body)
            for name, fn in definitions(module):
                if fn.name.startswith("test_"):
                    yield path + "::" + name, fn, raw, aliases


def _test_functions(suite):
    for name, fn, raw, _ in _sites(suite):
        yield name, fn, raw


_MAX_CASES = 64


def _literal(expr):
    require(not any(isinstance(n, ast.Set) for n in ast.walk(expr)), "unordered private values")
    try:
        return ast.literal_eval(expr)
    except (ValueError, SyntaxError, TypeError, RecursionError) as exc:
        raise Reject("dynamic assertion") from exc


@dataclass(frozen=True)
class _Value:
    result: object
    expression: str
    trace: tuple = ()
    setup: tuple = ()


@dataclass(frozen=True)
class _Receiver:
    route: str


def _table(expr, env, aliases):
    if isinstance(expr, ast.Name) and expr.id in env and not env[expr.id].trace:
        return env[expr.id].result
    if isinstance(expr, ast.Call) and ast.unparse(expr.func) == "range":
        require(
            "range" not in aliases and "range" not in env and not expr.keywords, "ambiguous range"
        )
        bounds = [_literal(arg) for arg in expr.args]
        require(
            1 <= len(bounds) <= 3
            and all(type(n) is int and abs(n) <= 10**6 for n in bounds)
            and (len(bounds) < 3 or bounds[-1]),
            "invalid range",
        )
        seq = range(*bounds)
        require(len(seq) <= _MAX_CASES, "oversized range")
        return list(seq)
    return _literal(expr)


def _rows(keys, rows):
    require(type(rows) in (tuple, list) and 0 < len(rows) <= _MAX_CASES, "unbounded test table")
    require(
        keys
        and all(type(k) is str and k.isidentifier() for k in keys)
        and len(keys) == len(set(keys)),
        "ambiguous test bindings",
    )
    for values in rows:
        values = [values] if len(keys) == 1 else values
        require(type(values) in (list, tuple) and len(values) == len(keys), "ambiguous row shape")
        yield {k: _Value(v, repr(v)) for k, v in zip(keys, values, strict=True)}


def _parameters(fn):
    if not fn.decorator_list:
        return [{}]
    require(len(fn.decorator_list) == 1, "dynamic test decorators")
    mark = fn.decorator_list[0]
    require(
        isinstance(mark, ast.Call)
        and ast.unparse(mark.func) == "pytest.mark.parametrize"
        and len(mark.args) == 2
        and not mark.keywords,
        "dynamic test decorators",
    )
    names = _literal(mark.args[0])
    if isinstance(names, str):
        names = [name.strip() for name in names.split(",")]
    require(type(names) in (tuple, list), "dynamic parameter names")
    return list(_rows(names, _literal(mark.args[1])))


def _asserted(stmt):
    if isinstance(stmt, ast.Assert) and stmt.msg is None:
        expr = stmt.test
        if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq):
            return expr.left, expr.comparators[0]
        if isinstance(expr, ast.Call):
            return expr, ast.Constant(True)
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
            return expr.operand, ast.Constant(False)
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        check = stmt.value
        name = ast.unparse(check.func)
        if name == "self.assertEqual" and len(check.args) == 2 and not check.keywords:
            return check.args
        if (
            name in {"self.assertTrue", "self.assertFalse", "self.assertIsNone"}
            and len(check.args) == 1
            and not check.keywords
        ):
            return check.args[0], ast.Constant(
                {"self.assertTrue": True, "self.assertFalse": False, "self.assertIsNone": None}[
                    name
                ]
            )
    raise Reject("unsupported assertion")


def _observed_values(fn, aliases, intent):
    """Track each asserted value through straight-line assignments and bounded tables."""
    count = 0
    calls, used = set(), set()

    def value(expr, env):
        if isinstance(expr, ast.Name):
            require(expr.id in env, "unresolved fixture or helper")
            return env[expr.id]
        if not isinstance(expr, ast.Call):
            return _Value(_literal(expr), ast.unparse(expr))
        args = [value(arg, env) for arg in [*expr.args, *(k.value for k in expr.keywords)]]
        traces = [a.trace for a in args if a.trace]
        require(len(traces) <= 1, "unrelated assertion branches")
        trace = traces[0] if traces else ()
        base, _, tail = ast.unparse(expr.func).partition(".")
        instance = env.get(base)
        require(not instance or isinstance(instance.result, _Receiver), "shadowed API")
        setup = ()
        if base in ("list", "tuple", "iter") and not tail and base not in aliases:
            require(len(args) == 1 and not expr.keywords, "ambiguous coercion")
            return _Value(base, f"{base}({args[0].expression})", trace)
        route = ".".join(filter(None, [aliases.get(base), tail]))
        if instance:
            require(tail and not trace, "ambiguous receiver flow")
            route = instance.result.route + "." + tail
            trace, setup = instance.trace, instance.setup
        elif (
            base in aliases
            and route not in intent
            and any(
                key.startswith(route + ".") and rows[0]["method"] for key, rows in intent.items()
            )
        ):
            require(not trace, "ambiguous constructor")
            return _Value(_Receiver(route), ast.unparse(expr))
        require(
            (instance or base in aliases) and len(intent.get(route, [])) == 1,
            "missing or ambiguous public API evidence",
        )
        api = intent[route][0]
        require(not any(n.startswith("_") for n in route.split(".")), "nonpublic API")
        require(api["method"] == bool(instance), "ambiguous bound call")
        _check_call(api["definition"], expr, api["method"])
        calls.add((api["route"], expr.lineno, expr.col_offset))
        values = [a.expression for a in args[: len(expr.args)]]
        values.extend(
            f"{kw.arg}={arg.expression}"
            for kw, arg in zip(expr.keywords, args[len(expr.args) :], strict=True)
        )
        text = api["name"] + "(" + ", ".join(values) + ")"
        return _Value(
            None,
            (base + "." if instance else "") + text,
            trace + ((api, expr.lineno, expr.col_offset),),
            setup,
        )

    def visit(body, env, *, loop=False):
        nonlocal count
        for stmt in body:
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                continue
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                require(not loop, "dynamic imports")
                aliases.update(_imports([stmt]))
                continue
            if isinstance(stmt, ast.For):
                require(not loop and not stmt.orelse, "dynamic assertion")
                target = stmt.target
                fields = target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]
                require(all(isinstance(n, ast.Name) for n in fields), "dynamic loop binding")
                for row in _rows([n.id for n in fields], _table(stmt.iter, env, aliases)):
                    require(not env.keys() & row.keys(), "ambiguous loop binding")
                    yield from visit(stmt.body, env | row, loop=True)
                continue
            if isinstance(stmt, ast.With) and len(stmt.items) == 1:
                ctx = stmt.items[0].context_expr
                if isinstance(ctx, ast.Call) and ast.unparse(ctx.func) in {
                    "self.assertRaises",
                    "pytest.raises",
                }:
                    require(
                        len(stmt.body) == 1
                        and isinstance(stmt.body[0], ast.Expr)
                        and len(ctx.args) == 1
                        and isinstance(ctx.args[0], ast.Name)
                        and not ctx.keywords
                        and stmt.items[0].optional_vars is None,
                        "ambiguous exception assertion",
                    )
                    raised = _Raised(ctx.args[0].id)
                    left = value(stmt.body[0].value, env)
                    require(
                        left.trace
                        and re.search(
                            r"\b" + re.escape(raised.name) + r"\b", left.trace[-1][0]["description"]
                        ),
                        "undisclosed exception",
                    )
                    used.update((api["route"], line, col) for api, line, col in left.trace)
                    count += 1
                    require(count <= _MAX_CASES, "test case cap")
                    yield left, _Value(raised, raised.name), stmt.lineno
                    continue
                require(
                    isinstance(ctx, ast.Call)
                    and ast.unparse(ctx.func) == "self.subTest"
                    and not stmt.items[0].optional_vars
                    and not any(isinstance(n, ast.Call) for n in ast.walk(ctx) if n is not ctx),
                    "ambiguous context",
                )
                yield from visit(stmt.body, env, loop=loop)
                continue
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
                target = stmt.targets[0]
                require(
                    isinstance(target, ast.Name)
                    and target.id not in env
                    and target.id not in aliases,
                    "ambiguous assignment",
                )
                computed = value(stmt.value, env)
                if isinstance(computed.result, _Receiver):
                    require(isinstance(stmt.value, ast.Call), "ambiguous receiver alias")
                    computed = _Value(
                        computed.result, target.id, (), (target.id + " = " + computed.expression,)
                    )
                env[target.id] = computed
                continue
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and isinstance(stmt.value.func, ast.Attribute)
                and isinstance(stmt.value.func.value, ast.Name)
                and stmt.value.func.value.id in env
            ):
                name = stmt.value.func.value.id
                instance = env[name]
                require(
                    isinstance(instance.result, _Receiver) and not loop, "ambiguous state update"
                )
                update = value(stmt.value, env)
                env[name] = _Value(
                    instance.result, name, update.trace, (*instance.setup, update.expression)
                )
                continue
            actual, expected = _asserted(stmt)
            left, right = value(actual, env), value(expected, env)
            if right.trace and not left.trace:
                left, right = right, left
            require(left.trace and not right.trace, "unchecked assertion or hidden oracle")
            used.update((api["route"], line, col) for api, line, col in left.trace)
            count += 1
            require(count <= _MAX_CASES, "test case cap")
            yield left, right, stmt.lineno

    for env in _parameters(fn):
        yield from visit(fn.body, env)
    require(calls == used, "unobserved setup operation")


def _observation(fn, raw, intent, aliases=None):
    if aliases is None:
        aliases = _imports(ast.parse(raw).body)
    aliases = aliases.copy()
    for arg in (*fn.args.args, *fn.args.posonlyargs, *fn.args.kwonlyargs):
        aliases.pop(arg.arg, None)
    values = list(_observed_values(fn, aliases, intent))
    require(values, "no assertion")
    first, expected, _ = values[0]
    descriptions = [api for api, _, _ in first.trace]
    operations = [api["name"] for api in descriptions]
    evidence = [api["origin"] for api in descriptions]
    require(
        all([api["origin"] for api, _, _ in left.trace] == evidence for left, _, _ in values),
        "multiple unrelated assertions",
    )
    require(len(values) == 1 or len(operations) == 1, "ambiguous combined assertion")
    result_kind = type(expected.result).__name__
    require(
        all(type(r.result) is type(expected.result) for _, r, _ in values), "ambiguous result kinds"
    )
    lines = sorted({line for _, _, line in values})
    call_lines = defaultdict(set)
    routes = defaultdict(set)
    for left, _, _ in values:
        for api, line, _ in left.trace:
            call_lines[api["name"]].add(line)
            routes[api["route"]].add(line)
    clause = " ".join(d["api"] + " - " + d["description"] for d in descriptions)
    if len(operations) > 1:
        clause += (
            " Apply "
            + " then ".join(operations)
            + (
                " on the same instance."
                if first.setup
                else " to the same input, passing each result to the next operation."
            )
        )
    if isinstance(expected.result, _Raised):
        result_kind = "raises " + expected.result.name
        source = f"with pytest.raises({expected.expression}):\n    {first.expression}"
        clause += f" Reject invalid input with {expected.result.name}."
    else:
        source = f"assert {first.expression} == {expected.expression}"
    return dict(
        obligation=identity(
            "obligation",
            [evidence, result_kind if isinstance(expected.result, _Raised) else "result"],
        ),
        cases=[dict(actual=v.expression, expected=e.expression, line=n) for v, e, n in values],
        operations=operations,
        clause=clause,
        evidence=evidence,
        example=any(r["example"] for r in descriptions),
        source="\n".join([*first.setup, source]),
        test_source=ast.unparse(fn),
        line=lines[0],
        lines=lines,
        call_lines={k: sorted(v) for k, v in call_lines.items()},
        routes={k: sorted(v) for k, v in routes.items()},
    )


def compile_ticket(before, after, suite, targets, docs=None):
    """Keep node names, private literals and code out of the generated ticket."""
    intent = contracts(before, after, docs or {})
    tests = {}
    required = {target.partition("[")[0] for target in targets}
    for name, fn, raw, aliases in _sites(suite):
        if name in required:
            require(name not in tests, "ambiguous test identity")
            tests[name] = (fn, raw, aliases)
    compiled = {}
    private = set()
    observations = {}
    for target in sorted(set(targets)):
        node = target.partition("[")[0]
        require(node in tests, "unknown or generated target")
        fn, raw, aliases = tests[node]
        if node not in compiled:
            compiled[node] = _observation(fn, raw, intent, aliases)
        obs = compiled[node]
        observations[target] = _bind_observation(target, obs)
        private.add(fn.name)
        for x in ast.walk(fn):
            if (
                isinstance(x, ast.Constant)
                and type(x.value) in (str, bytes, int, float)
                and len(str(x.value)) >= 4
            ):
                private.add(str(x.value))
    clauses = sorted({obs["clause"] for obs in observations.values()})
    require(
        len(clauses) >= 3 and len({r["obligation"] for r in observations.values()}) >= 3,
        "fewer than three public obligations",
    )
    require(
        any(len(set(r["operations"])) >= 2 for r in observations.values()),
        "no joint public operation",
    )
    prompt = (
        "Implement the following public behavior in the supplied package. "
        "Keep existing APIs and unrelated behavior working.\n"
        + "\n".join("- " + c for c in clauses)
    )
    require(
        len(prompt) <= 8500
        and not _UNSAFE.search(prompt)
        and not any(term in prompt for term in private),
        "private overlap or unsafe ticket",
    )
    return dict(
        prompt=prompt,
        requires_clause_review=True,
        observations=observations,
        has_example=any(r["example"] for r in observations.values()),
    )


def project(starter, ticket):
    h7_trials.tree(starter)
    for name, raw in starter.items():
        path = PurePosixPath(history.sources.safe(name))
        require(
            path.suffix == ".py"
            and not path.name.startswith("conftest.")
            and not any(s == "__pycache__" or s.endswith("_tests") for s in path.parts)
            and not re.search(
                rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}", raw
            ),
            "unsafe workspace projection",
        )
    require(not _UNSAFE.search(ticket["prompt"]), "unsafe prompt")
    return dict(files=dict(starter), prompt=ticket["prompt"])


def difference(reference, starter):
    require(
        not reference["errors"]
        and not starter["errors"]
        and not reference["failed"]
        and reference["passed"],
        "invalid baseline",
    )
    require(
        reference["skipped"] == starter["skipped"]
        and set(reference["passed"]) == set(starter["passed"]) | set(starter["failed"])
        and not set(starter["passed"]) & set(starter["failed"]),
        "inventory drift",
    )
    require(
        starter["failed"] and set(starter["failures"]) == set(starter["failed"]),
        "no reproducible target failure",
    )
    return sorted(starter["failed"])


def nomination(pack, change):
    """Cheap necessary disclosure check before allocating offline workers.

    No assertions are removed. Every failed node must compile again after execution.
    """
    suite = pack["reference_suite"]
    intent = contracts(pack["starter"], pack["reference"], pack["docs"])
    prospects = {}
    for node, fn, raw, aliases in _sites(suite):
        if node.partition("::")[0] not in change["changes"]:
            continue
        try:
            prospects[node] = _observation(fn, raw, intent, aliases)
        except ValueError:
            continue
    require(
        len({v["obligation"] for v in prospects.values()}) >= 3,
        "insufficient documented observations",
    )
    require(
        any(len(set(r["operations"])) >= 2 for r in prospects.values()),
        "missing documented interaction",
    )
    return sorted(prospects)


class _TestSyntax(ast.NodeTransformer):
    """Ignore only inert type syntax. Keep decorators, defaults, bodies and checks."""

    @staticmethod
    def _inert(node):
        return node is None or all(
            isinstance(
                n,
                (
                    ast.Name,
                    ast.Attribute,
                    ast.Subscript,
                    ast.Tuple,
                    ast.List,
                    ast.Load,
                    ast.BinOp,
                    ast.BitOr,
                    ast.Constant,
                ),
            )
            and (not isinstance(n, ast.BinOp) or isinstance(n.op, ast.BitOr))
            for n in ast.walk(node)
        )

    def visit_arg(self, node):
        if self._inert(node.annotation):
            node.annotation = None
        return node

    def visit_FunctionDef(self, node):
        if self._inert(node.returns):
            node.returns = None
        return self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        if node.value and isinstance(node.target, ast.Name) and self._inert(node.annotation):
            return ast.Assign(targets=[node.target], value=node.value)
        return node


def _preserves(old, new):
    if new is None:
        return False
    if ast.dump(old) == ast.dump(new):
        return True
    old, new = (_TestSyntax().visit(deepcopy(fn)) for fn in (old, new))
    # A table extension may add cases only after all original rows, in the same loop.
    for a, b in zip(ast.walk(old), ast.walk(new), strict=False):
        if (
            isinstance(a, ast.For)
            and isinstance(b, ast.For)
            and isinstance(a.iter, (ast.List, ast.Tuple))
            and type(a.iter) is type(b.iter)
        ):
            try:
                ast.literal_eval(a.iter)
                ast.literal_eval(b.iter)
            except (ValueError, TypeError, RecursionError):
                continue
            b.iter.elts = b.iter.elts[: len(a.iter.elts)]
    return ast.dump(old) == ast.dump(new)


def validate(change, pack, run_pair, verify_pair):
    """Use the native endpoints and fixed reference suite with separate physical identities."""
    before, after = pack["starter"], pack["reference"]
    suite = pack["reference_suite"]
    native = verify_pair(run_pair("native-parent", before, pack["starter_suite"]))
    child = verify_pair(run_pair("native-child", after, suite))
    require(set(native["tests"]) <= set(child["tests"]), "removed native checks")
    require(set(native["passed"]) <= set(child["passed"]), "lost passing guarantee")
    require(set(native["skipped"]) == set(child["skipped"]), "changed native skips")
    old = {name: fn for name, fn, _ in _test_functions(pack["starter_suite"])}
    current = {name: fn for name, fn, _ in _test_functions(suite)}
    require(
        all(_preserves(body, current.get(name)) for name, body in old.items()),
        "changed existing test guarantee",
    )
    reference = run_pair("reference", after, suite)
    good = verify_pair(reference, expected=child)
    starter = run_pair("starter", before, suite)
    targets = difference(good, starter[0])
    require(not set(targets) & set(native["passed"]), "existing behavior changed")
    ticket = compile_ticket(before, after, suite, targets, pack["docs"])
    missing = starter[0]["missing_api"]
    verify_pair(starter, expected=good, targets=targets, failures=targets, missing_api=missing)
    for key, item in ticket["observations"].items():
        line = starter[0]["failures"][key]["line"]
        if key in missing:
            require(line in item["routes"].get(missing[key], []), "unintended missing API")
            item["missing_api"] = missing[key]
        else:
            require(line in item["lines"], "failure outside target assertion")
        item["line"] = line
        item.pop("observation")
        item.update(_bind_observation(key, item))
    checks = {
        node: dict(
            clause=item["clause"],
            lines=sorted({*item["lines"], item["line"]}),
            missing_api=missing.get(node),
        )
        for node, item in ticket["observations"].items()
    }
    test_lines = {
        n: sorted({a.lineno for a in ast.walk(fn) if assertion(a)})
        for n, fn, _ in _test_functions(suite)
    }
    for node in starter[0]["passed"]:
        lines = test_lines.get(node.partition("[")[0], [])
        require(lines, "unmapped preservation check")
        checks[node] = dict(clause="Preserve existing behavior", lines=lines, missing_api=None)
    project(before, ticket)
    view = identity("view", [tree(before), ticket["prompt"]])
    facts = dict(
        requires_clause_review=True,
        change=change["id"],
        view=view,
        ticket=ticket,
        suite=good["suite"],
        starter=tree(before),
        reference=tree(after),
        preserved=starter[0]["passed"],
        checks=checks,
        skips=good["skip_reasons"],
        licenses=pack["licenses"],
        trees=pack["trees"],
    )
    return dict(facts, id=identity("task", facts))
