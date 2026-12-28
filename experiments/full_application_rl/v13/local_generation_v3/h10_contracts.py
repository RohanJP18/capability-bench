"""Fallback for documented, composable public signatures. Project source is AST data only.

Signatures select bounded inputs, never outputs. The caller authenticates guest replies.
Ordinary mutations need statements outside the probe grammar, so only fluent receivers
with a shared, public, literal-valued observer are eligible.
"""

import ast
import re
from dataclasses import dataclass
from itertools import permutations

from . import Reject, h10_checks, h10_examples, h10_proof, require
from .h9_history import identity

# Reject effects, unstable observations, unbounded work, and executable inputs.
_RISK = re.compile(
    r"(?i)\b(?:files?|filename|paths?|directory|disk|cache|stdin|stdout|print|log|logging|"
    r"read|write|open|save|load|delete|install|download|upload|urls?|socket|network|"
    r"server|client|requests?|streams?|connections?|remote|commands?|shell|process|"
    r"thread|async|exec|evaluate|execute|script|callback|callable|code|compile|import|"
    r"environment|system|registry|database|sql|plugin|external|unsafe|pickle|"
    r"time|date|timeout|sleep|wait|seconds?|clock|now|today|random|seed|jitter|"
    r"infinite|forever|unbounded|repeat indefinitely|password|secret|credentials?)\b"
)
_ACTION = re.compile(
    r"(?i)^(?:convert|return|yield|transform|sort|compute|calculate|normalize|split|"
    r"combine|join|filter|select|find|determine|encode|decode|format|parse|produce|"
    r"lower|upper|quote|unquote|extract|strip|remove|replace|count|add|merge|multiply|"
    r"subtract|reverse|append|increment|map|rank|keep|drop|build|group|scale|divide)s? "
)
_SEQ = {"seq", "ints", "strings"}
_ERRORS = (ValueError, TypeError, SyntaxError, RecursionError, OverflowError)


def _contract(intent, owner):
    """Take only declarative behavior attached to one public name."""
    for source in intent["sources"]:
        kind = source["kind"]
        if kind not in {"docstring", "docs", "issue", "pr", "message"}:
            continue
        text = source["text"].strip()
        if text.startswith(owner + "\n"):
            text = text.split("\n", 1)[1]
        elif kind != "docstring" and text.startswith(owner + " "):
            text = text[len(owner) + 1 :].removeprefix("should ").removeprefix("must ")
        else:
            continue
        if _RISK.search(text.replace("_", " ")):
            return None
        sentence = re.split(r"[.]\s+|\n", text, maxsplit=1)[0].rstrip(".:")
        if not _ACTION.match(sentence) or not re.fullmatch(r"[\w ,.'()-]{7,240}", sentence):
            continue
        if sentence.split()[-1] in {"a", "an", "of", "to", "and", "the", "by", "according", "or"}:
            continue
        clause = h10_checks._prose(f"{owner} should {sentence[0].lower() + sentence[1:]}.")
        # Imperative public descriptions and third-person summaries share a verb.
        verb = sentence.split()[0]
        if verb.endswith("s"):
            clause = clause.replace(
                "should " + verb.lower() + " ", "should " + verb.lower()[:-1] + " ", 1
            )
        return clause, source["id"]
    return None


def _usage(intent):
    """Infer types and presentation from usage only, never replay an expression."""
    hints = {}
    for source in intent["sources"]:
        if source["kind"] not in {"doctest", "example"}:
            continue
        text = source["text"]
        if source["kind"] == "doctest":
            text = "\n".join(s[4:] for s in text.splitlines() if s.startswith(">>> "))
        try:
            tree = ast.parse(text)
            env = {}
            for stmt in tree.body:
                if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                    env[stmt.targets[0].id] = stmt.value
                for call in ast.walk(stmt):
                    if not isinstance(call, ast.Call) or not call.args:
                        continue
                    wrapper = isinstance(call.func, ast.Name) and call.func.id in {"list", "sorted"}
                    if wrapper:
                        call = call.args[0]
                    if not isinstance(call, ast.Call) or not call.args:
                        continue
                    name = getattr(call.func, "id", getattr(call.func, "attr", None))
                    if name not in intent["apis"]:
                        continue
                    arg = call.args[0]
                    if isinstance(arg, ast.Name):
                        arg = env.get(arg.id)
                    if isinstance(arg, ast.List) and arg.elts:
                        domain = (
                            "strings"
                            if all(
                                isinstance(n, ast.Constant) and type(n.value) is str
                                for n in arg.elts
                            )
                            else "seq"
                        )
                    elif isinstance(arg, ast.Constant):
                        domain = {str: "str", int: "int", bytes: "bytes"}.get(type(arg.value), "")
                    else:
                        domain = ""
                    if domain or wrapper:
                        hints.setdefault(name, (domain, wrapper, source["id"]))
        except _ERRORS:
            continue
    return hints


def _domain(annotation):
    if annotation is None:
        return ""
    tag = ast.unparse(annotation).strip("'\"").lower()
    tag = re.sub(r"\b(?:typing|collections[.]abc|t)[.]", "", tag)
    tag = tag.removeprefix("optional[").split(" | ")[0]
    head = tag.partition("[")[0].rstrip("]")
    if head in {"str", "int", "bytes", "float", "self", "tuple", "dict", "bool"}:
        return head
    if head in {"iterable", "sequence", "list", "iterator", "collection", "generator"}:
        if re.match(r"\w+\[str\b", tag):
            return "strings"
        if re.match(r"\w+\[int\b", tag):
            return "ints"
        return "seq"
    return ""


@dataclass(frozen=True)
class _Op:
    module: str
    owner: str
    name: str
    param: str
    domain: str
    output: str
    suffix: str
    clause: str
    evidence: tuple


def _params(fn):
    args = fn.args
    require(not args.vararg and all(args.kw_defaults))
    pos = args.posonlyargs + args.args
    return pos[: len(pos) - len(args.defaults)]


def _op(intent, module, owner, fn, hints):
    name = fn.name
    if name not in intent["apis"] or name.startswith("_"):
        return
    full = f"{owner}.{name}" if owner else name
    contract = _contract(intent, full)
    if not contract or fn.decorator_list:
        return
    clause, sid = contract
    args = _params(fn)
    if owner:
        require(args and args[0].arg == "self")
        args = args[1:]
    require(len(args) <= 2 and (owner or args))
    param = args[0].arg if args else ""
    if _RISK.search(" ".join([full, *[a.arg for a in args]]).replace("_", " ")):
        return
    hint, wrapped, usage = hints.get(name, ("", False, None))
    domain = _domain(args[0].annotation) if args else ""
    if args and (not domain or domain == "seq"):
        domain = hint or domain
        if not domain and param in {"items", "values", "iterable", "seq", "sequence", "numbers"}:
            domain = "ints" if param == "numbers" else "seq"
        if not domain and param in {"text", "string", "word"}:
            domain = "str"
    if args and domain not in _SEQ | {"str", "int", "bytes", "float"}:
        return
    output = _domain(fn.returns)
    if not output:
        if wrapped or (
            domain in _SEQ
            and re.search(r"\b(?:sort|yield|list|sequence|iterable|window|triplets)\b", clause)
        ):
            output = "seq"
        elif re.search(r"\b(?:text|string|unicode)\b", clause) and "integer" not in clause:
            output = "str"
        elif "integer" in clause:
            output = "int"
    if not output:
        return
    suffix = ""
    if len(args) == 2:
        require(args[1].arg in {"n", "size", "width", "count", "length"} and domain in _SEQ)
        suffix = ", 2"
    return _Op(
        module,
        owner,
        name,
        param,
        domain,
        output,
        suffix,
        clause,
        (sid, usage) if usage else (sid,),
    )


def _operations(intent, pack):
    hints = _usage(intent)
    for path, raw in sorted(pack["reference"].items()):
        if not path.endswith(".py") or len(raw) > 1_000_000:
            continue
        module = (
            path.removeprefix("src/")
            .removesuffix(".py")
            .removesuffix("/__init__")
            .replace("/", ".")
        )
        if module not in intent["modules"] or pack.get("starter", {}).get(path) == raw:
            continue
        try:
            tree = ast.parse(raw.decode("utf-8-sig"))
        except _ERRORS:
            continue
        # Inspect headers at module/class scope only. Never traverse a function body.
        for obj in tree.body:
            owner = ""
            constructor = ""
            functions = [obj]
            if isinstance(obj, ast.ClassDef):
                owner = obj.name
                if owner not in intent["apis"] or obj.bases or obj.decorator_list:
                    continue
                functions = [n for n in obj.body if isinstance(n, ast.FunctionDef)]
                init = next((n for n in functions if n.name == "__init__"), None)
                if init:
                    try:
                        args = _params(init)[1:]
                        require(len(args) <= 1)
                        if args:
                            constructor = _domain(args[0].annotation)
                            require(constructor in {"int", "str"})
                    except Reject:
                        continue
            for fn in functions:
                if isinstance(fn, ast.FunctionDef):
                    try:
                        op = _op(intent, module, owner, fn, hints)
                    except _ERRORS:
                        continue
                    if op:
                        yield (module, owner, constructor), op


def _inverse_seeds(intent, a, b):
    """Use case variants only for documented normalized inverse conversions."""
    parts = a.name.split("_to_")
    if len(parts) != 2 or b.name != "_to_".join(reversed(parts)):
        return {}
    if not all(op.domain == "str" and "normaliz" in op.clause for op in (a, b)):
        return {}
    for source in intent["sources"]:
        if source["kind"] != "doctest":
            continue
        lines = source["text"].splitlines()
        for i, line in enumerate(lines[:-1]):
            if not line.startswith(">>> "):
                continue
            try:
                call = ast.parse(line[4:], mode="eval").body
                if not isinstance(call, ast.Call) or len(call.args) != 1 or call.keywords:
                    continue
                name = ast.unparse(call.func).split(".")[-1]
                if name not in {a.name, b.name}:
                    continue
                x = ast.literal_eval(call.args[0])
                y = ast.literal_eval(lines[i + 1])
                if all(
                    type(v) is str
                    and re.fullmatch(r"[#a-z0-9-]{3,40}", v)
                    and sum(c.isalpha() for c in v) >= 3
                    for v in (x, y)
                ):
                    other = b.name if name == a.name else a.name
                    return {name: x, other: y, "source_id": source["id"]}
            except _ERRORS:
                continue
    return {}


def _payload(op, index, seeds):
    if op.name in seeds:
        text = seeds[op.name]
        letters = [i for i, c in enumerate(text) if c.isalpha()]
        return repr(
            "".join(
                c.upper()
                if i == letters[index % len(letters)]
                or index >= 3
                and i == letters[(index + 1) % len(letters)]
                else c
                for i, c in enumerate(text)
            )
        )
    kind = op.domain
    if kind in _SEQ:
        if kind == "ints":
            return repr([9 + index, 2, 2, 15 + index, 4, 9 + index])
        items = [f"v{14 + index}", "v2", "v2", f"v{6 + index}", "v3", f"v{14 + index}"]
        return repr(items if index < 3 else items[2:] + items[:2])
    if kind == "str":
        if re.search("integer|decimal|float|number", op.clause, re.I):
            return repr(f"00{37 + index}")
        token = f"Ab{37 + index}Z"
        if "quoted" in op.clause or "unquote" in op.clause:
            token = '"' + token + '"'
        return repr(token)
    if kind == "bytes":
        return repr(f"Ab{37 + index}Z".encode())
    if kind == "float":
        return str(2.5 + index)
    if kind == "int":
        return str(index + 3)
    return ""


def _chain(key, left, right, observer, seeds):
    module, owner, constructor = key

    def render(op, arg, receiver):
        call = f"{receiver}.{op.name}({arg}{op.suffix})"
        return f"list({call})" if op.output in _SEQ else call

    def start(index):
        if not owner:
            return module
        seed = (
            repr(f"Az{23 + index}")
            if constructor == "str"
            else str(index + 4)
            if constructor
            else ""
        )
        return f"{module}.{owner}({seed})"

    for i in range(6):
        root = start(i)
        first = render(left, _payload(left, i, seeds), root)
        if observer:
            expression = (
                first
                if i % 3 == 0
                else render(right, _payload(right, i, seeds), first if i % 3 == 2 else root)
            )
            expression = render(observer, "", expression)
        else:
            expression = (
                first
                if i % 3 == 0
                else render(right, first if i % 3 == 2 else _payload(right, i, seeds), root)
            )
        yield f"import {module}\nobserved = {expression}"


def _plan(intent, pack):
    if h10_examples.oracle_requests(intent):
        return
    groups = {}
    for key, op in _operations(intent, pack):
        groups.setdefault(key, []).append(op)
    candidates = []
    for key, ops in groups.items():
        for a, b in permutations(ops[:32], 2):
            if a.name == b.name:
                continue
            obs = None
            if key[1]:
                if a.output != b.output or a.output != "self":
                    continue
                obs = next(
                    (o for o in ops if not o.domain and o.output in {"int", "str", "float"}), None
                )
                if not obs or not (key[2] or (a.domain and b.domain)):
                    continue
            elif a.output in _SEQ and b.domain in _SEQ:
                if b.output not in _SEQ or {a.output, b.domain} == {"ints", "strings"}:
                    continue
            elif a.output != b.domain or b.output in _SEQ:
                continue
            rank = (a.output != b.domain, a.domain != b.output, -len(a.evidence) - len(b.evidence))
            candidates.append((rank, key, a, b, obs))
    for _, key, a, b, obs in sorted(candidates, key=lambda row: row[0])[:32]:
        seeds = _inverse_seeds(intent, a, b)
        bodies = list(_chain(key, a, b, obs, seeds))
        if len(set(bodies)) != 6:
            continue
        try:
            for body in bodies:
                flow = h10_checks._Flow(intent)
                for stmt in h10_checks._parse(body).body:
                    flow.setup(stmt)
            requests = [
                dict(id=identity("h10/contract_oracle", [intent["id"], body]), body=body)
                for body in bodies
            ]
            h10_proof.probes(requests)
        except _ERRORS:
            continue
        return a, b, obs, requests


def oracle_requests(intent, pack):
    """Return one bounded pair with two separate sets of input variants."""
    plan = _plan(intent, pack)
    return plan[-1] if plan else []


def _answer(text):
    try:
        require(type(text) is str and 0 < len(text) <= 2048)
        expr = ast.parse(text, mode="eval").body
        require(sum(1 for _ in ast.walk(expr)) <= 192)
        h10_checks._literal(expr)
        return ast.unparse(expr)
    except _ERRORS as exc:
        raise Reject("invalid contract reply") from exc


def synthesize(intent, pack, answers):
    """Build only fully answered triples, subject to the normal compiler and pair proof."""
    plan = _plan(intent, pack)
    if not plan:
        require(not answers, "unknown contract response")
        return []
    a, b, obs, requests = plan
    require(
        type(answers) is dict and answers.keys() <= {q["id"] for q in requests},
        "unknown contract response",
    )
    values = {key: _answer(text) for key, text in answers.items()}
    extra = obs.evidence if obs else ()
    if seeds := _inverse_seeds(intent, a, b):
        extra += (seeds["source_id"],)
    clauses = [
        a.clause,
        b.clause,
        (
            f"Apply {a.name} then {b.name} on the same {a.owner}. {obs.clause}"
            if obs
            else f"Apply {b.name} directly to the result of {a.name}."
        ),
        f"Preserve the behavior of {a.name} for other inputs.",
        f"Preserve the behavior of {b.name} for other inputs.",
        f"Keep the same order of operations when composing {a.name} with {b.name} on other inputs.",
    ]
    evidence = [a.evidence, b.evidence, a.evidence + b.evidence]
    checks = []
    for offset in (0, 3):
        group = requests[offset : offset + 3]
        if not all(q["id"] in values for q in group):
            continue
        for i, q in enumerate(group):
            header, expr = q["body"].split("\nobserved = ")
            checks.append(
                dict(
                    clause=clauses[len(checks)],
                    evidence=list(dict.fromkeys(evidence[i] + extra)),
                    body=f"{header}\nassert {expr} == {values[q['id']]}",
                )
            )
    proposal = dict(
        request=f"Support {a.name} and {b.name} in {a.module}, separately and together.",
        checks=checks,
    )
    try:
        product = h10_checks.compile_checks(intent, proposal)
        h10_proof._ab(product["observations"])
    except Reject:
        return []
    return [proposal]
