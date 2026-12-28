"""Bounded H10 example joins and private input variants. No project code runs here."""

import ast
import keyword
import math
import re
from dataclasses import dataclass
from itertools import permutations

from . import Reject, h10_checks, require
from .h9_history import identity

_LIMIT = 8
_WRAPPERS = {"list", "tuple", "str", "sorted", "dict"}
_BAD = (ValueError, SyntaxError, TypeError, OverflowError, RecursionError)


def _public(name):
    return (
        isinstance(name, str)
        and name.isascii()
        and name.isidentifier()
        and not keyword.iskeyword(name)
        and not name.startswith("_")
    )


def _parse(text):
    require(0 < len(text) <= 2048 and "\x00" not in text)
    tree = ast.parse(text)
    require(len(tree.body) == 1 and sum(1 for _ in ast.walk(tree)) <= 192)
    return tree.body[0]


def _literal(node):
    """Canonical spelling preserves container order and distinguishes True, 1 and 1.0."""
    for part in ast.walk(node):
        require(
            isinstance(
                part, (ast.List, ast.Tuple, ast.Dict, ast.Constant, ast.Load, ast.UnaryOp, ast.USub)
            )
        )
        if isinstance(part, ast.Constant):
            value = part.value
            require(type(value) in (str, int, float, bool, type(None)))
            if type(value) is float:
                require(math.isfinite(value))
    result = repr(ast.literal_eval(node))
    require(len(result) <= 2048)
    return result


def _answer(text):
    require(type(text) is str, "missing literal")
    try:
        statement = _parse(text.strip())
        require(isinstance(statement, ast.Expr))
        return _literal(statement.value)
    except _BAD as exc:
        raise Reject("invalid example result") from exc


@dataclass(frozen=True)
class _Example:
    source: str
    module: str
    api: str
    wrappers: tuple
    args: tuple
    expected: str
    behavior: str
    evidence: tuple

    def call(self, first):
        call = f"{self.module}.{self.api}({', '.join((first, *self.args[1:]))})"
        for wrapper in reversed(self.wrappers):
            call = f"{wrapper}({call})"
        return call


def _contract(sources, source, api):
    """Bind a behavioral verb and its object to the named API, never copy a whole block."""
    for item in sources:
        lines = item["text"].strip().splitlines()
        if not lines:
            continue
        if lines[0].strip() == api and len(lines) > 1:
            summary = lines[1].strip()
        elif item["id"] == source and item["kind"] in {"docstring", "docs"}:
            summary = lines[0].strip()
        else:
            continue
        match = re.fullmatch(
            r"(Return|Yield|Convert|Compute|Create|Generate|Find|Filter|Sort|Parse|Format|"
            r"Combine|Merge|Extract|Split|Remove|Produce|Build|Get|Check|Determine|Test|"
            r"Encode|Decode|Normalize|Transform|Map|Add|Replace|Calculate|Select|Count)s? "
            r"([a-zA-Z][a-zA-Z0-9 _,\-]{2,210})[.]?",
            summary,
            re.I,
        )
        if match:
            clause = f"When calling {api}, {match[1].lower()} {match[2]}."
            return h10_checks._prose(clause), tuple(dict.fromkeys((source, item["id"])))
    raise Reject("missing public behavior")


def _example(node, expected, source, apis, modules, values, sources):
    wrappers = []
    while (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _WRAPPERS
    ):
        require(len(node.args) == 1 and not node.keywords)
        wrappers.append(node.func.id)
        node = node.args[0]
    require(isinstance(node, ast.Call) and node.args)
    require(isinstance(node.func, (ast.Name, ast.Attribute)))
    prefix, _, api = ast.unparse(node.func).rpartition(".")
    module = prefix or modules[0]
    require(module in modules and api in apis and _public(api))

    def literal(arg):
        if isinstance(arg, ast.Name) and arg.id in values:
            return values[arg.id]
        return _literal(arg)

    args = [literal(arg) for arg in node.args]
    require(len({kw.arg for kw in node.keywords}) == len(node.keywords))
    for kw in node.keywords:
        require(_public(kw.arg))
        args.append(f"{kw.arg}={literal(kw.value)}")
    require(sum(map(len, args)) <= 2048)
    behavior, evidence = _contract(sources, source, api)
    return _Example(source, module, api, tuple(wrappers), tuple(args), expected, behavior, evidence)


def _examples(source, apis, modules, sources):
    lines = [line.strip() for line in source["text"][:65536].splitlines()]
    values = {}
    for i, line in enumerate(lines):
        if not line or line.startswith(("#", "...", "```", "~~~")):
            values.clear()
            continue
        prompt = line.startswith(">>>")
        code = line.removeprefix(">>>").strip()
        j = i + 1
        while prompt and j < len(lines) and lines[j].startswith("... ") and j - i < 12:
            code += "\n" + lines[j][4:]
            j += 1
        if "`" in code:
            code = code.rstrip(".").replace("`", "")
        if not ("(" in code or "=" in code):
            values.clear()
            continue
        try:
            # Accept documented literal examples, never prose as executable instructions.
            parts = re.split(r"(?<=\))\s*(?:#\s*)?(?:=>|->|→| returns |# )\s*", code, maxsplit=1)
            statement = _parse(parts[0])
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
                target = statement.targets[0]
                require(isinstance(target, ast.Name) and _public(target.id))
                values[target.id] = _literal(statement.value)
                continue
            require(isinstance(statement, (ast.Assert, ast.Expr)))
            expr = statement.test if isinstance(statement, ast.Assert) else statement.value
            if isinstance(expr, ast.Compare):
                require(len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq))
                expected = _literal(expr.comparators[0])
                expr = expr.left
            elif len(parts) == 2:
                expected = _answer(parts[1])
            else:
                require(prompt and j < len(lines))
                expected = _answer(lines[j])
            yield _example(expr, expected, source["id"], apis, modules, values, sources)
        except _BAD:
            values.clear()


def _pairs(intent):
    modules = sorted(
        {m for m in intent["modules"] if all(_public(s) for s in m.split("."))},
        key=lambda m: (m.count("."), m),
    )
    if not modules or len(set(intent["apis"])) < 2:
        return
    examples = {}
    for source in intent["sources"]:
        for ex in _examples(source, set(intent["apis"]), modules, intent["sources"]):
            key = (ex.module, ex.call(ex.args[0]))
            if key in examples and examples[key] != ex:
                previous = examples[key]
                if previous and previous.expected != ex.expected:
                    examples[key] = None
            else:
                examples[key] = ex
            if len(examples) >= 96:
                break
        if len(examples) >= 96:
            break
    unique = [e for e in examples.values() if e]
    for a, b in permutations(unique, 2):
        if a.api != b.api and a.module == b.module:
            yield a, b


def _expressions(a, b, x, y):
    first = a.call(x)
    return first, b.call(y), b.call(first)


def _proposal(a, b, cases):
    checks = []
    clauses = (
        a.behavior,
        b.behavior,
        f"Apply {b.api} to the result of {a.api}, preserving both rules in sequence.",
    )
    evidence = (a.evidence, b.evidence, tuple(dict.fromkeys((*a.evidence, *b.evidence))))
    for index, (expressions, results) in enumerate(cases):
        if index:
            clauses = (
                f"Apply the same {a.api} rule to other inputs.",
                f"Apply the same {b.api} rule to other inputs.",
                f"Keep the behavior of {a.api} followed by {b.api} consistent across inputs.",
            )
        for expr, result, clause, ids in zip(expressions, results, clauses, evidence, strict=True):
            checks.append(
                dict(
                    clause=clause,
                    evidence=list(ids),
                    body=f"import {a.module}\nassert {expr} == {result}",
                )
            )
    return dict(
        request=f"Support {a.api} and {b.api} in {a.module}, individually and in sequence.",
        checks=checks,
    )


def _add(intent, rows, proposal):
    try:
        h10_checks.compile_checks(intent, proposal)
    except Reject:
        return
    rows.append(proposal)


def proposals(intent):
    """Join documented cases on exact typed literals, in public evidence order."""
    rows = []
    for a, b in _pairs(intent):
        if a.expected == b.args[0]:
            expressions = _expressions(a, b, a.args[0], b.args[0])
            _add(
                intent, rows, _proposal(a, b, [(expressions, (a.expected, b.expected, b.expected))])
            )
            if len(rows) == _LIMIT:
                break
    return rows


def _variants(literal):
    """Perturb sequence multiplicities and order without introducing unrelated elements."""
    value = ast.literal_eval(literal)
    if type(value) in (str, list, tuple) and value:
        distinct = list({repr(x): x for x in value}.values())
        if len(distinct) >= 2 and len(value) >= 4:
            first, second = distinct[:2]
            last = distinct[2] if len(distinct) > 2 else second
            for order in ((first, second, first, last), (last, first, last, second)):
                items = [x for x, n in zip(order, (3, 3, 2, 3), strict=True) for _ in range(n)]
                yield repr("".join(items) if type(value) is str else type(value)(items))
        yield repr(value[::-1])
        yield repr(value[1:] + value[:1])
    elif type(value) is int:
        yield str(value + 1)
        yield str(value - 1)


def _plans(intent):
    pairs = list(_pairs(intent))
    known = {ex.args[0] for pair in pairs for ex in pair}
    # Prefer two operations demonstrated on the same domain, then exact typed joins.
    pairs.sort(key=lambda p: (p[0].args[0] != p[1].args[0], p[0].expected != p[1].args[0]))
    seen = set()
    for a, b in pairs:
        for x, y in zip(_variants(a.args[0]), _variants(b.args[0]), strict=False):
            if x in known or y in known or max(len(x), len(y)) > 512:
                continue
            expressions = _expressions(a, b, x, y)
            if expressions in seen:
                continue
            seen.add(expressions)
            yield a, b, expressions


def _queries(intent):
    requests = {}
    plans = []
    for a, b, expressions in _plans(intent):
        bodies = [f"import {a.module}\nobserved = {expr}" for expr in expressions]
        if len(set(requests).union(bodies)) > _LIMIT:
            continue
        # Apply the same import and expression policy before any guest dispatch.
        try:
            for body in bodies:
                flow = h10_checks._Flow(intent)
                for statement in h10_checks._parse(body).body:
                    flow.setup(statement)
        except Reject:
            continue
        for body in bodies:
            if body not in requests:
                requests[body] = identity("h10/example_oracle", [intent["id"], body])
        plans.append((a, b, expressions, [requests[body] for body in bodies]))
        if len(requests) == _LIMIT or len(plans) == _LIMIT:
            break
    return requests, plans


def oracle_requests(intent):
    """Return at most eight private expressions for the bounded reference guest."""
    requests, _ = _queries(intent)
    return [dict(id=key, body=body) for body, key in requests.items()]


def synthesize(intent, answers):
    """Consume only verified guest literal text keyed by request ID. Omit incomplete triples."""
    requests, plans = _queries(intent)
    require(
        type(answers) is dict and answers.keys() <= set(requests.values()), "unknown guest result"
    )
    values = {key: _answer(text) for key, text in answers.items()}
    groups = {}
    for a, b, expressions, keys in plans:
        if all(k in values for k in keys):
            groups.setdefault((a, b), []).append((expressions, [values[k] for k in keys]))
    rows = []
    for (a, b), cases in groups.items():
        _add(intent, rows, _proposal(a, b, cases[:2]))
    return rows
