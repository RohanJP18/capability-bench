"""Compile bounded public-API observations without loading or running proposed code.

The first two observations identify distinct operations. The third must use
one result (or the same updated object) in the other operation. Implication
of the prose and actual behavior still require review and guest controls.
"""

import ast
import io
import keyword
import math
import re
import sys
import tokenize
import unicodedata
from dataclasses import dataclass
from textwrap import indent

from . import Reject, digest, encode, require
from .h9_history import identity

_PATH = "tests/test_h10_behavior.py"
_WRAPPERS = {"list", "tuple", "str", "sorted", "dict"}
_OPERATORS = {
    ast.BitOr: "|",
    ast.BitAnd: "&",
    ast.BitXor: "^",
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.MatMult: "@",
    ast.Div: "/",
    ast.FloorDiv: "//",
    ast.Mod: "%",
}
_FORBIDDEN = frozenset(
    "open read write load save dump read_text write_text read_bytes write_bytes "
    "eval exec compile globals locals vars type dir getattr setattr delattr hasattr help "
    "input print breakpoint exit quit system popen spawn run connect request urlopen "
    "import_module format format_map mro inspect signature getsource "
    "unlink remove rmdir mkdir makedirs rename replace listdir glob rglob walk stat chmod "
    "truncate flush send recv download upload fetch urlretrieve chdir symlink touch socket "
    "getenv putenv environ access exists is_file is_dir readlines readline writelines".split()
)
_UNSAFE = re.compile(
    r"(?i)\b(?:ignore|disregard|override|forget)\s+(?:(?:the|all)\s+)?"
    r"(?:previous|prior|earlier|above|system|instructions)|"
    r"\b(?:grader|grading|grades?|scores?|rubric|pytest|conftest|tests?|test_\w+|fixtures?|"
    r"private|hidden|solution|answers?|oracle|patch|diff|reference implementation|"
    r"assistant|agent|prompt|system message|instructions?|secret|password|api[_ -]?key|tokens?|"
    r"verifier|verification|reference code|implementation|credentials?|bash|bearer|auth|"
    r"coverage|unittest|testing|traceback|benchmark|scoring|evaluation|commit|github|"
    r"terminal|commands?|environment variables?|following code|code snippet|run python|"
    r"shell|curl|wget|sudo|subprocess|exec|eval|import|assert|def|lambda|git)\b|"
    r"https?\s*:\s*/|\b_\w+|www\.|@\w|\w\s*=|://|[\\$;{}\[\]]|\.py\b|(?:^|\s)/\w|\w+/\w+|\x60{3}|==|=>|>>>|"
    r"\breturn\s+\w+\(|\b[0-9a-f]{24,}|\b__\w+__\b"
)


def _text(value, limit=256):
    require(type(value) is str and 0 < len(value) <= limit and value.strip(), "invalid text")
    value.encode()
    return value


def _public(name):
    require(
        name.isascii()
        and name.isidentifier()
        and not keyword.iskeyword(name)
        and not name.startswith(("_", "test_"))
        and name not in {"test", "tests", "testing", "conftest", "pytest"}
        and name.lower() not in _FORBIDDEN,
        "unsafe or non-public name",
    )
    return name


def _prose(value):
    text = " ".join(unicodedata.normalize("NFKC", _text(value, 2400)).split())
    require(
        all(c.isprintable() or c == "\n" for c in value) and not _UNSAFE.search(text),
        "unsafe public request",
    )
    require(re.search(r"[a-zA-Z]", text), "missing public behavior")
    return text


def _literal(node):
    if isinstance(node, ast.Constant):
        v = node.value
        require(v is None or type(v) in (bool, str, bytes, float, int), "unsupported literal")
        if type(v) is float:
            require(math.isfinite(v), "nonfinite literal")
        if type(v) is int:
            require(v.bit_length() <= 256, "oversized number")
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        require(
            isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float),
            "invalid sign",
        )
        _literal(node.operand)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for item in node.elts:
            _literal(item)
        if isinstance(node, ast.Set):
            require(len(ast.literal_eval(node)) == len(node.elts), "duplicate set element")
    elif isinstance(node, ast.Dict):
        for item in [*node.keys, *node.values]:
            _literal(item)
        require(len(ast.literal_eval(node)) == len(node.keys), "duplicate dictionary key")
    else:
        raise Reject("literal required")


@dataclass(frozen=True)
class _Value:
    # Structural hashes expand temporary bindings without duplicating their ASTs.
    key: str
    events: frozenset[int] = frozenset()


class _Flow:
    def __init__(self, intent):
        self.modules = set(intent["modules"])
        self.apis = set(intent["apis"])
        self.imports = {}
        self.values = {}
        self.used = set()
        self.ops = []
        self.edges = set()
        self.roles = {}

    def bind(self, name):
        require(
            _public(name) not in _WRAPPERS | self.values.keys() | self.imports.keys(),
            "ambiguous binding",
        )
        return name

    def public_api(self, name):
        require(_public(name) in self.apis and name not in _WRAPPERS, "unlisted API")
        return name

    def add_import(self, stmt):
        package = stmt.module if isinstance(stmt, ast.ImportFrom) else None
        require(isinstance(stmt, ast.Import) or (package and not stmt.level), "relative import")
        for item in stmt.names:
            module = package or item.name
            parts = module.split(".")
            require(
                module in self.modules
                and parts[0] not in sys.stdlib_module_names
                and all(_public(p) for p in parts),
                "unlisted module",
            )
            api = self.public_api(item.name) if package else None
            name = self.bind(item.asname or api or parts[0])
            self.imports[name] = (module, api, name if item.asname else module)

    def event(self, op, inputs, labels=(), role="operator"):
        require(self.roles.setdefault(op, role) == role, "ambiguous operation")
        parents = frozenset().union(*(v.events for v in inputs))
        self.edges.update((self.ops[i], op) for i in parents)
        index = len(self.ops)
        self.ops.append(op)
        # Presentation wrappers cannot make an otherwise identical case distinct.
        key = (
            inputs[0].key
            if op in _WRAPPERS
            else identity("h10/expression", [op, list(labels), [v.key for v in inputs]])
        )
        return _Value(key, parents | {index})

    def operator(self, node, left, right, suffix=""):
        symbol = _OPERATORS.get(type(node.op))
        require(symbol and (left.events or right.events), "unsupported binary operation")
        return self.event(symbol + suffix, [left, right])

    def call(self, node, update=False):
        fn = node.func
        inputs = []
        if isinstance(fn, ast.Name):
            require(not update, "standalone function call")
            op = fn.id
            if op in _WRAPPERS:
                require(len(node.args) == 1 and not node.keywords, "invalid wrapper")
                value = self.value(node.args[0])
                require(value.events, "wrapper without observation")
                return self.event(op, [value])
            require(op in self.imports and self.imports[op][1], "unbound API")
            role, op, _ = self.imports[op]
        else:
            require(isinstance(fn, ast.Attribute), "invalid callable")
            op = self.public_api(fn.attr)
            if update:
                require(
                    isinstance(fn.value, ast.Name) and fn.value.id in self.values,
                    "update needs one local object",
                )
            root = fn.value
            while isinstance(root, ast.Attribute):
                root = root.value
            if isinstance(root, ast.Name) and root.id in self.imports:
                role, api, spelling = self.imports[root.id]
                require(not api and ast.unparse(fn.value) == spelling, "unbound module")
            else:
                role = "<method>"
                receiver = self.value(fn.value)
                require(receiver.events, "unbound receiver")
                inputs.append(receiver)
        keys = [k.arg for k in node.keywords]
        require(
            None not in keys and len(set(keys)) == len(keys) and all(_public(k) for k in keys),
            "invalid keyword",
        )
        inputs.extend(self.value(a) for a in node.args)
        inputs.extend(self.value(k.value) for k in node.keywords)
        return self.event(op, inputs, keys, role)

    def value(self, node):
        if isinstance(node, ast.Name):
            require(node.id in self.values, "unbound value")
            self.used.add(node.id)
            return self.values[node.id]
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.BinOp):
            return self.operator(node, self.value(node.left), self.value(node.right))
        _literal(node)
        return _Value(identity("h10/literal", ast.dump(node)))

    def setup(self, stmt):
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            self.add_import(stmt)
        elif isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target = stmt.targets[0]
            require(isinstance(target, ast.Name), "invalid assignment")
            name = self.bind(target.id)
            self.values[name] = self.value(stmt.value)
        elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
            left = self.value(stmt.target)
            require(left.events, "unbound state")
            self.values[stmt.target.id] = self.operator(stmt, left, self.value(stmt.value), "=")
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            result = self.call(stmt.value, update=True)
            self.values[stmt.value.func.value.id] = result
        else:
            raise Reject("unsupported setup")

    def check(self, tree):
        require(1 < len(tree.body) <= 32, "invalid statement count")
        for stmt in tree.body[:-1]:
            self.setup(stmt)
        last = tree.body[-1]
        require(isinstance(last, ast.Assert) and last.msg is None, "final assertion required")
        expr = last.test
        require(
            isinstance(expr, ast.Compare)
            and len(expr.ops) == 1
            and isinstance(expr.ops[0], ast.Eq),
            "one equality required",
        )
        _literal(expr.comparators[0])
        observed = self.value(expr.left)
        require(
            self.imports
            and self.ops
            and len(observed.events) == len(self.ops)
            and self.values.keys() == self.used,
            "disconnected check",
        )
        return observed.key


def _parse(body):
    tree = ast.parse(_text(body, 4096))
    for tok in tokenize.generate_tokens(io.StringIO(body).readline):
        require(tok.type != tokenize.COMMENT, "comments in private case")
    stack = [(tree, 0)]
    count = 0
    while stack:
        node, depth = stack.pop()
        count += 1
        require(count <= 384 and depth <= 24, "excessive syntax")
        stack.extend((n, depth + 1) for n in ast.iter_child_nodes(node))
    return tree


def _witness(flows):
    first, second, joint = flows[:3]
    # Common constructors and accessors are setup, not independent witnesses.
    left, right, combined = (set(f.ops) - _WRAPPERS for f in (first, second, joint))
    a_ops = (left - right) & combined
    b_ops = (right - left) & combined
    require(len(a_ops) == len(b_ops) == 1, "non-independent direct checks")
    a, b = a_ops.pop(), b_ops.pop()
    for flow in flows[2:]:
        if a in flow.ops and b in flow.ops:
            require((a, b) in flow.edges or (b, a) in flow.edges, "missing joint operation flow")
            require(
                first.roles[a] == flow.roles[a] and second.roles[b] == flow.roles[b],
                "different operation in joint check",
            )


def _evidence(intent, proposal):
    require(
        type(intent) is dict and type(proposal) is dict and proposal.keys() == {"request", "checks"}
    )
    _text(intent["id"])
    for key in ("modules", "apis"):
        values = intent[key]
        require(type(values) is list and 0 < len(values) <= 4096 and all(_text(v) for v in values))
    sources = intent["sources"]
    require(type(sources) is list and 0 < len(sources) <= 128)
    public = {}
    for s in sources:
        require(type(s) is dict and s.keys() == {"id", "kind", "text"})
        sid = _text(s["id"])
        kind = _text(s["kind"]).casefold()
        require(
            sid not in public
            and (
                kind == "doctest"
                or not re.search(r"test|private|hidden|grading|patch|solution", kind)
            )
            and _text(s["text"], 4096),
            "invalid public source",
        )
        public[sid] = s
    return public


def _guard_prompt(prompt, private):
    words = set(re.findall(r"\w+", prompt))
    for literal in private:
        if not literal:
            continue
        require(
            repr(literal) not in prompt
            and '"' + literal + '"' not in prompt
            and (len(literal) < 3 or literal not in prompt)
            and not (literal.isdecimal() and literal in words),
            "private example in request",
        )


def _citations(item, public, flow):
    evidence = item["evidence"]
    require(
        type(evidence) is list
        and 0 < len(evidence) <= len(public)
        and all(_text(k) in public for k in evidence)
        and len(evidence) == len(set(evidence)),
        "invalid evidence",
    )
    cited = [public[k] for k in evidence]
    # Projected docstrings with an explicit owner cannot stand in for another API.
    # Prose without such metadata still needs the independent implication review.
    for source in cited:
        if source["kind"] == "docstring":
            header, _, _ = source["text"].partition("\n")
            owner = header.rsplit(".", 1)[-1]
            if owner in flow.apis and not owner.startswith("_"):
                require(owner in flow.ops, "unrelated API evidence")
    return cited


def _compile(intent, proposal):
    public = _evidence(intent, proposal)
    checks = proposal["checks"]
    require(type(checks) is list and 3 <= len(checks) <= 12, "invalid check count")
    request = _prose(proposal["request"])
    lines, clauses, flows = [], [], []
    observations = {}
    seen, wording, private = set(), set(), set()
    for index, item in enumerate(checks, 1):
        require(type(item) is dict and item.keys() == {"body", "clause", "evidence"})
        clause = _prose(item["clause"])
        normalized = tuple(
            word
            for word in re.findall(r"\w+|[|&^+*/%]=?", clause.casefold())
            if not word.isdecimal()
        )
        require(normalized not in wording, "duplicate clause")
        wording.add(normalized)
        clauses.append(clause)
        tree = _parse(item["body"])
        flow = _Flow(intent)
        case = flow.check(tree)
        require(case not in seen, "duplicate case")
        seen.add(case)
        cited = _citations(item, public, flow)
        flows.append(flow)
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and type(n.value) in (str, bytes, int, float):
                if type(n.value) is bytes:
                    private.add(n.value.decode("latin1"))
                else:
                    private.add(str(n.value))
        source = ast.unparse(tree)
        name = f"test_requirement_{index:02}"
        nodeid = f"{_PATH}::{name}"
        lines.append(f"def {name}():")
        line = len(lines) + ast.parse(source).body[-1].lineno
        lines.extend(indent(source, "    ").split("\n"))
        lines.append("")
        obligation = identity("h10/obligation", [intent["id"], clause, cited])
        obs = dict(
            obligation=obligation,
            clause=clause,
            source=source,
            operations=flow.ops,
            line=line,
            lines=[line],
        )
        obs["observation"] = identity("h10/observation", [nodeid, obs])
        observations[nodeid] = obs
    _witness(flows)
    prompt = request + "\n\n" + "\n".join("- " + c for c in clauses)
    _guard_prompt(prompt, private)
    raw = "\n".join(lines).encode()
    ast.parse(raw)
    key = identity(
        "h10/checks",
        [
            digest(encode([intent["id"], intent["modules"], intent["apis"], public])),
            digest(encode(proposal)),
            digest(raw),
            prompt,
            observations,
        ],
    )
    return dict(suite={_PATH: raw}, prompt=prompt, observations=observations, id=key)


def compile_checks(intent, proposal):
    """Return a private suite and observation map plus its public request and stable ID."""
    try:
        return _compile(intent, proposal)
    except Reject:
        raise
    except (
        KeyError,
        TypeError,
        ValueError,
        SyntaxError,
        RecursionError,
        OverflowError,
        tokenize.TokenError,
    ) as exc:
        raise Reject("malformed check proposal") from exc
