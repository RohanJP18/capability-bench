"""Conservative historical feature isolation on *touched* Python projections.

Support direct, statically resolvable calls in top-level functions. A success
is an untrusted structural lead. Issue provenance, executed regressions on
actual parent and starter, native checks and C05 remain external gates.
"""

import ast
from dataclasses import dataclass
from graphlib import TopologicalSorter

from .history import Change


@dataclass(frozen=True)
class Isolation:
    parent: str
    child: str
    starter: dict[str, bytes]
    restored: dict[str, bytes]
    order: tuple[str, ...]
    tests: tuple[str, ...]


def _chain(changes):
    if not 1 <= len(changes) <= 200:
        raise ValueError("ancestry bound")
    seen = {changes[0].parent}
    last = changes[0].parent
    for c in changes:
        if c.parent != last or c.child in seen or not c.parent or not c.child:
            raise ValueError("nonlinear ancestry")
        if (
            c.before.keys() != c.after.keys()
            or not c.tests_before.keys() <= c.tests_after.keys()
            or not (c.after or c.tests_after)
        ):
            raise ValueError("unsupported production addition, deletion or empty interval")
        seen.add(c.child)
        last = c.child


def apply(changes: tuple[Change, ...], files: dict[str, bytes], *, reverse=False):
    """Whole file is the atomic historical unit. Check exact preimages on every step."""
    _chain(changes)
    output = files.copy()
    for c in reversed(changes) if reverse else changes:
        old, new = (c.after, c.before) if reverse else (c.before, c.after)
        if any(output.get(p) != data for p, data in old.items()):
            raise ValueError("history drift")
        output.update(new)
    return output


def _module(path):
    return path.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")


class _Writes(ast.NodeVisitor):
    """Conservatively collect possible writes within one lexical scope."""

    def __init__(self):
        self.names = set()

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names.add(node.id)

    def visit_alias(self, node):
        if node.name == "*":
            raise ValueError("unresolved wildcard import")
        self.names.add(node.asname or node.name.partition(".")[0])

    def visit_ExceptHandler(self, node):
        if node.name:
            self.names.add(node.name)
        self.generic_visit(node)

    visit_MatchAs = visit_ExceptHandler
    visit_MatchStar = visit_ExceptHandler

    def visit_MatchMapping(self, node):
        if node.rest:
            self.names.add(node.rest)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.names.add(node.name)
        self.signature(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def signature(self, node):
        self.visit(node.args)
        for decorator in node.decorator_list:
            self.visit(decorator)
        if node.returns:
            self.visit(node.returns)

    def visit_Lambda(self, node):
        self.visit(node.args)

    def visit_ClassDef(self, node):
        self.names.add(node.name)
        for expr in (*node.bases, *node.keywords, *node.decorator_list):
            self.visit(expr)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id in {
            "globals",
            "locals",
            "exec",
            "eval",
        }:
            raise ValueError("dynamic module binding")
        self.generic_visit(node)


def _literal(expr):
    return isinstance(expr, ast.Constant) or (
        isinstance(expr, ast.UnaryOp)
        and isinstance(expr.op, ast.UAdd | ast.USub)
        and isinstance(expr.operand, ast.Constant)
        and type(expr.operand.value) in (int, float)
    )


def _index(source):
    functions, imports, other = {}, {}, []
    constants = set()
    writes = _Writes()
    module = ast.parse(source.decode("utf-8-sig"))
    # Nested scopes normally have independent locals. An explicit global
    # declaration can instead redirect their writes to a module binding.
    for node in ast.walk(module):
        if isinstance(node, ast.Global):
            writes.names.update(node.names)
    for n in module.body:
        if isinstance(n, ast.FunctionDef) and not n.decorator_list:
            writes.signature(n)
            if n.name in functions or n.name in imports:
                raise ValueError("ambiguous function")
            functions[n.name] = n
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module:
            for alias in n.names:
                key = alias.asname or alias.name
                if key in imports or key in functions or key == "*":
                    raise ValueError("ambiguous import")
                imports[key] = n.module + "." + alias.name
        elif (
            isinstance(n, ast.Assign)
            and len(n.targets) == 1
            and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id not in constants
            and _literal(n.value)
        ):
            constants.add(n.targets[0].id)
            other.append(ast.dump(n))
        else:
            writes.visit(n)
            other.append(ast.dump(n))
    if (writes.names | constants).intersection(functions.keys() | imports.keys()):
        raise ValueError("shadowed module binding")
    return functions, imports, other, constants - writes.names


def _changes(before, after):
    old, aliases, extra, _ = _index(before)
    new, imports, rest, _ = _index(after)
    if extra != rest or not aliases.items() <= imports.items() or not old.keys() <= new.keys():
        raise ValueError("mixed or destructive change")
    changed = {k for k in new if k not in old or ast.dump(new[k]) != ast.dump(old[k])}
    if not changed:
        raise ValueError("no distinct implementation")
    return changed, imports.keys() - aliases.keys()


def _linear(body):
    """Only follow branches known from literal conditions. Never execute the source."""
    for stmt in body:
        if isinstance(stmt, ast.If) and isinstance(stmt.test, ast.Constant):
            yield from _linear(stmt.body if stmt.test.value else stmt.orelse)
        else:
            yield stmt


def _dependencies(fn, mod, aliases, constants, *, regression):
    """Trace eager expressions into assertions or returns, rejecting uncertain paths."""
    if any(not _literal(x) for x in (*fn.args.defaults, *fn.args.kw_defaults) if x is not None):
        raise ValueError("unresolved default")
    args = [a for a in ast.walk(fn.args) if isinstance(a, ast.arg)]
    for annotation in [fn.returns, *(a.annotation for a in args)]:
        if (
            annotation is not None
            and not _literal(annotation)
            and not (
                isinstance(annotation, ast.Name)
                and annotation.id in {"int", "bool", "str", "bytes"}
            )
        ):
            raise ValueError("unresolved annotation")
    local = {a.arg: set() for a in args}
    writes = _Writes()
    for statement in fn.body:
        writes.visit(statement)
    bound = writes.names | local.keys()
    constants = constants - bound
    calls = set()

    def expression(expr):
        refs = set()
        pending = [expr]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id in bound:
                    raise ValueError("unresolved or shadowed call")
                key = node.func.id
                ref = (key, aliases.get(key, mod + "." + key))
                calls.add(ref)
                refs.add(ref)
                pending.extend(node.args)
                pending.extend(k.value for k in node.keywords)
            elif isinstance(node, ast.Name):
                if node.id not in local and node.id not in constants:
                    raise ValueError("unresolved free or local dependency")
                refs.update(local.get(node.id, ()))
            elif isinstance(node, ast.Compare) and len(node.ops) > 1:
                raise ValueError("short-circuit comparison")
            elif isinstance(node, ast.Constant | ast.Load | ast.operator | ast.unaryop | ast.cmpop):
                continue
            elif isinstance(
                node,
                ast.BinOp
                | ast.UnaryOp
                | ast.Compare
                | ast.Tuple
                | ast.List
                | ast.Set
                | ast.Dict
                | ast.Slice
                | ast.Subscript,
            ):
                pending.extend(ast.iter_child_nodes(node))
            else:
                raise ValueError("unsupported or deferred expression")
        return refs

    linked = set()
    for stmt in _linear(fn.body):
        if isinstance(stmt, ast.Pass) or isinstance(stmt, ast.Expr) and _literal(stmt.value):
            continue
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            local[stmt.targets[0].id] = expression(stmt.value)
        elif regression and isinstance(stmt, ast.Assert) and stmt.msg is None:
            refs = expression(stmt.test)
            if not refs:
                raise ValueError("no test dependency")
            linked.update(refs)
        elif not regression and isinstance(stmt, ast.Return):
            if stmt.value is not None:
                linked.update(expression(stmt.value))
            break
        else:
            raise ValueError("unsupported control flow or statement")
    else:
        if not regression:
            raise ValueError("missing direct return")
    if calls != linked:
        raise ValueError("discarded call outside dependency closure")
    return sorted(linked)


def isolate(changes: tuple[Change, ...]) -> Isolation:
    """Require the entire touched set to be a single test-linked dependency closure."""
    _chain(changes)
    green, tests = {}, {}
    touched, added_imports, roots = set(), set(), set()
    for c in changes:
        for is_test, before, after, dest in (
            (False, c.before, c.after, green),
            (True, c.tests_before, c.tests_after, tests),
        ):
            for path, post in after.items():
                pre = before.get(path, b"")
                if path in dest and dest[path] != pre:
                    raise ValueError("noncontiguous file history")
                mod = _module(path)
                changed, added = _changes(pre, post)
                added_imports.update((mod, key) for key in added)
                if is_test:
                    existing = _index(pre)[0]
                    if any(not k.startswith("test_") or k in existing for k in changed):
                        raise ValueError("require added tests")
                (roots if is_test else touched).update(mod + "." + k for k in changed)
                dest[path] = post
    modules = {_module(p).casefold() for p in green.keys() | tests.keys()}
    if not roots or not 1 <= len(green) <= 3 or len(modules) != len(green) + len(tests):
        raise ValueError("scope or module collision")
    starter = apply(changes, green, reverse=True)
    restored = apply(changes, starter)
    if restored != green or any(starter[p] == green[p] for p in green):
        raise ValueError("failed restoration or reverted unit")
    definitions = {}
    for path, source in (green | tests).items():
        mod = _module(path)
        functions, aliases, _, constants = _index(source)
        for name, fn in functions.items():
            definitions[mod + "." + name] = fn, mod, aliases, constants
    pending = sorted(roots)
    visited = set()
    deps = {}
    while pending:
        symbol = pending.pop()
        if symbol in visited:
            continue
        visited.add(symbol)
        fn, mod, aliases, constants = definitions[symbol]
        deps[symbol] = []
        for key, target in _dependencies(fn, mod, aliases, constants, regression=symbol in roots):
            if target not in definitions or target in roots:
                raise ValueError("unresolved dependency")
            added_imports.discard((mod, key))
            deps[symbol].append(target)
            pending.append(target)
        if symbol in roots and not touched.intersection(deps[symbol]):
            raise ValueError("no added regression edge")
    if not touched <= visited or added_imports:
        raise ValueError("mixed feature change")
    # Multiple added tests may each explain unrelated edits. Require connectivity
    # through production dependencies alone, even if a test calls both APIs.
    neighbors = {node: set(deps[node]) & touched for node in touched}
    for node in touched:
        for dep in deps[node]:
            if dep not in touched:
                continue
            neighbors[dep].add(node)
    pending = [min(touched)]
    while pending:
        current = pending.pop()
        pending.extend(neighbors.pop(current, ()))
    if neighbors:
        raise ValueError("disconnected feature changes")
    ordered = tuple(k for k in TopologicalSorter(deps).static_order() if k in touched)
    return Isolation(
        changes[0].parent, changes[-1].child, starter, restored, ordered, tuple(sorted(roots))
    )


# Restricted retrospective diagnostic. Changes to extract.py and its callers
# make the whole issue ineligible for generic feature closure in this profile.
_KEYWORDS = (["_:1", "_:2,2t", "_:2c,3,3t"], ["m:1c,2"])
_KEYWORD_WORKER = r"""
import json,resource,signal
resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,)*2)
resource.setrlimit(resource.RLIMIT_CPU,(30,31))
signal.alarm(45)
data=json.load(open("cases.json"))
out=[]
for source in data["programs"]:
    scope={}
    exec(compile("from __future__ import annotations\n"+source,"projected","exec"),scope)
    out.append([repr(scope["parse_keywords"](args)) for args in data["inputs"]])
print(json.dumps(out))
"""


def _keyword_source(files, version):
    from .records import digest

    text = files["babel/messages/frontend.py"].decode()
    source = "\n".join(
        ast.get_source_segment(text, n)
        for n in ast.parse(text).body
        if isinstance(n, ast.FunctionDef) and n.name in ("parse_keywords", "_parse_spec")
    )
    if (
        digest(source)
        != (
            "b208632682772d18df29048ec8fa5dd2722607f51f11cc86936212a14c3ff030",
            "0235f2221e1271fd082cf8db860981440221538e96c655e2fe1e1a729311f0d5",
        )[version]
    ):
        raise ValueError("unreviewed keyword parser")
    return source


def _keyword_results(results):
    parent, child, removed, restored = results
    kept = "{'m': ((1, 'c'), 2)}"
    if (
        parent != ["{'_': (1,)}", kept]
        or child != ["{'_': {None: (1,), 2: (2,), 3: ((2, 'c'), 3)}}", kept]
        or parent != removed
        or child != restored
    ):
        raise ValueError("missing behavior, preservation or restoration")
    return True


def discovery(*, recorded=None):
    import json
    from hashlib import sha256

    from ..v12 import sandbox
    from . import history
    from .records import LOCK, ROOT, digest, roster, snapshot

    origin = "python-babel/babel"
    repo = ROOT / "inputs" / "python-babel--babel.git"
    if dict(roster()).get(origin) != "train":
        raise ValueError("ineligible family")
    identity, _ = snapshot(repo, LOCK[origin])
    (lead,) = [
        r
        for r in history.scan(repo, LOCK[origin])
        if r["child"] == "6fc07a27c00cc67e32a5e5e610fe8a9a0b3756f1" and r["links"] == [1014]
    ]
    change = history.reconstruct(repo, lead)
    removed = apply((change,), change.after, reverse=True)
    restored = apply((change,), removed)
    if change.before != removed or change.after != restored:
        raise ValueError("byte mismatch")
    variants = [change.before, change.after, removed, restored]
    programs = [_keyword_source(files, i % 2) for i, files in enumerate(variants)]
    data = {"cases.json": json.dumps(dict(programs=programs, inputs=_KEYWORDS))}
    results = (
        json.loads(sandbox.batch(data, _KEYWORD_WORKER, timeout=60))
        if recorded is None
        else recorded["results"]
    )
    _keyword_results(results)
    return dict(
        origin=origin,
        tree=identity["tree"],
        issue_reference=1014,
        parent=change.parent,
        child=change.child,
        profile="projected-history",
        qualified=False,
        inputs=_KEYWORDS,
        results=results,
        programs=list(map(digest, programs)),
        files=[{p: sha256(s).hexdigest() for p, s in v.items()} for v in variants],
        script=digest(_KEYWORD_WORKER),
    )
