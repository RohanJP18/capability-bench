"""Conservative Python call graph. Reachability is distinct from recorded execution."""

import ast
import re
from collections import ChainMap, Counter, defaultdict, deque
from dataclasses import dataclass

from .records import digest


def test_path(path, *, native=()):
    from .records import path_role

    return path_role(path, native=native) == "tests"


def _module(path):
    name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
    return name.removesuffix(".__init__")


def _aliases(statements, module, package):
    aliases = defaultdict(set)
    for node in statements:
        if isinstance(node, ast.ImportFrom):
            prefix = node.module or ""
            if node.level:
                root = module.split(".")
                drop = node.level - int(package)
                if drop > len(root):
                    continue
                prefix = ".".join(x for x in [*root[: len(root) - drop], prefix] if x)
            for alias in node.names:
                aliases[alias.asname or alias.name].add(prefix + "." + alias.name)
        if isinstance(node, ast.Import):
            for alias in node.names:
                base = alias.name.split(".")[0]
                aliases[alias.asname or base].add(alias.name if alias.asname else base)
    return aliases


def _reference(node):
    suffix = []
    while isinstance(node, ast.Attribute):
        suffix.append(node.attr)
        node = node.value
    return node, "".join("." + name for name in reversed(suffix))


def _possible_references(expr):
    """Names an alias assignment may select without evaluating source code."""
    pending = [(expr, "")]
    while pending:
        node, suffix = pending.pop()
        base, tail = _reference(node)
        tail += suffix
        if isinstance(base, ast.Name):
            yield base.id, tail
        elif isinstance(base, ast.NamedExpr):
            pending.append((base.value, tail))
        elif isinstance(base, ast.IfExp):
            pending.extend(((base.body, tail), (base.orelse, tail)))
        elif isinstance(base, ast.BoolOp):
            pending.extend((value, tail) for value in base.values)


class _Calls(ast.NodeVisitor):
    def __init__(self, *, bindings_only=False):
        self.bindings_only = bindings_only
        self.nodes = []
        self.shadow = set()
        self.globals = set()

    def visit_Global(self, node):
        self.globals.update(node.names)

    def visit_Call(self, node):
        if not self.bindings_only:
            self.nodes.append(node)
        self.generic_visit(node)

    def visit_comprehension(self, node):
        # A comprehension target has its own scope. Keep it as a possible
        # local shadow when resolving calls, never as an enclosing write.
        if not self.bindings_only:
            self.visit(node.target)
        self.visit(node.iter)
        for condition in node.ifs:
            self.visit(condition)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store | ast.Del):
            self.shadow.add(node.id)

    def visit_alias(self, node):
        # Scope-local imports rebind the alias even if nested in a branch.
        self.shadow.add(node.asname or node.name.split(".")[0])

    def visit_ExceptHandler(self, node):
        if node.name:
            self.shadow.add(node.name)
        self.generic_visit(node)

    visit_MatchAs = visit_MatchStar = visit_ExceptHandler

    def visit_MatchMapping(self, node):
        if node.rest:
            self.shadow.add(node.rest)
        self.generic_visit(node)

    def definition_inputs(self, node):
        # Decorators, bases, defaults and annotations can assign names in
        # the enclosing namespace. The definition body has its own scope.
        for decorator in node.decorator_list:
            self.visit(decorator)
        if isinstance(node, ast.ClassDef):
            for expr in (*node.bases, *node.keywords):
                self.visit(expr)
        else:
            self.visit(node.args)
            if node.returns is not None:
                self.visit(node.returns)

    def visit_FunctionDef(self, node):
        self.shadow.add(node.name)
        self.definition_inputs(node)

    visit_ClassDef = visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.visit(node.args)


def _namespace_writes(statements, *, aliases=None):
    """Collect conflicting writes without treating a sole definition as a write."""
    visitor = _Calls(bindings_only=True)
    defined = set()
    for item in statements:
        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if item.name in defined or (aliases is not None and item.name in aliases):
                visitor.shadow.add(item.name)
            defined.add(item.name)
            visitor.definition_inputs(item)
        elif aliases is not None and isinstance(item, ast.Import | ast.ImportFrom):
            # The module's unconditional imports are resolved separately.
            continue
        else:
            visitor.visit(item)
    if aliases is not None and "*" in aliases:
        visitor.shadow.add("*")
    return visitor.shadow


_MAP_WRITES = {"clear", "pop", "popitem", "update", "setdefault", "__setitem__", "__delitem__"}


class _Bindings(_Calls):
    """A single lexical scope, including imports hidden inside branches."""

    def __init__(self):
        super().__init__(bindings_only=True)
        self.children = []
        self.imports = []
        self.copies = defaultdict(set)
        self.nonlocals = set()
        self.origins = defaultdict(list)
        self.members = []
        self.indexed = []
        self.updates = []
        self.calls = []

    def visit_Import(self, node):
        self.imports.append(node)
        self.generic_visit(node)

    visit_ImportFrom = visit_Import

    def visit_Nonlocal(self, node):
        self.nonlocals.update(node.names)

    def visit_FunctionDef(self, node):
        self.children.append(node)
        super().visit_FunctionDef(node)

    visit_ClassDef = visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store | ast.Del):
            self.members.append(node)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Store | ast.Del):
            self.indexed.append(node)
        self.generic_visit(node)

    def visit_Call(self, node):
        if (
            len(node.args) >= 2
            or isinstance(node.func, ast.Attribute)
            and node.func.attr in _MAP_WRITES
        ):
            self.calls.append(node)
        self.generic_visit(node)

    def visit_comprehension(self, node):
        # Unlike a comprehension's own loop variable, an attribute target
        # writes through the object it references.
        for target in ast.walk(node.target):
            if isinstance(target, ast.Attribute) and isinstance(target.ctx, ast.Store):
                self.visit(target)
        super().visit_comprehension(node)

    def _copy(self, target, value):
        if isinstance(target, ast.Name):
            self.origins[target.id].append(value)
            for base, suffix in _possible_references(value):
                self.copies[base].add((target.id, suffix))
            self._items(target.id + "[]", value)
        elif isinstance(target, ast.Subscript):
            self.updates.append((target, value))
        elif isinstance(target, ast.Tuple | ast.List) and isinstance(value, ast.Tuple | ast.List):
            if len(target.elts) == len(value.elts):
                for left, right in zip(target.elts, value.elts, strict=True):
                    self._copy(left, right)

    def _items(self, target, expr):
        """Track possible owners yielded by explicit iterables.

        A synthetic key ending in [] holds item aliases separately from the
        container. It cannot collide with a Python identifier.
        """
        if isinstance(expr, ast.IfExp):
            self._items(target, expr.body)
            self._items(target, expr.orelse)
        elif isinstance(expr, ast.Name):
            if isinstance(target, str | ast.Name):
                name = target if isinstance(target, str) else target.id
                self.copies[expr.id + "[]"].add((name, ""))
        elif isinstance(expr, ast.Tuple | ast.List | ast.Set | ast.Dict):
            for item in expr.keys if isinstance(expr, ast.Dict) else expr.elts:
                if isinstance(item, ast.Starred):
                    self._items(target, item.value)
                elif isinstance(target, str):
                    for base, suffix in _possible_references(item):
                        self.copies[base].add((target, suffix))
                else:
                    self._copy(target, item)
        elif (
            isinstance(expr, ast.Call)
            and isinstance(expr.func, ast.Name)
            and isinstance(target, ast.Tuple | ast.List)
        ):
            if expr.func.id == "enumerate" and len(target.elts) == 2 and expr.args:
                self._items(target.elts[1], expr.args[0])
            elif expr.func.id == "zip" and len(target.elts) == len(expr.args):
                for name, seq in zip(target.elts, expr.args, strict=True):
                    self._items(name, seq)

    def visit_For(self, node):
        self._items(node.target, node.iter)
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_Assign(self, node):
        for target in node.targets:
            self._copy(target, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        self._copy(node.target, node.value)
        self.generic_visit(node)

    visit_NamedExpr = visit_AnnAssign


def _parameters(args, local, definition):
    positional = args.posonlyargs + args.args
    for arg in [*positional, *args.kwonlyargs, args.vararg, args.kwarg]:
        if arg:
            local.setdefault(arg.arg, set())
    defaults = positional[len(positional) - len(args.defaults) :]
    origins = {}
    for arg, value in zip(
        defaults + args.kwonlyargs, args.defaults + args.kw_defaults, strict=True
    ):
        for name, tail in _possible_references(value):
            local[arg.arg].update(owner + tail for owner in definition.get(name, ()))
        if value is not None:
            origins[arg.arg] = value
    return origins


def _index(expr):
    if isinstance(expr, ast.Constant) and type(expr.value) in (str, int, bool):
        return expr.value
    if (
        isinstance(expr, ast.UnaryOp)
        and isinstance(expr.op, ast.USub)
        and isinstance(expr.operand, ast.Constant)
        and type(expr.operand.value) is int
    ):
        return -expr.operand.value
    return None


def _elements(container, key):
    if isinstance(container, ast.Dict):
        for k, v in zip(container.keys, container.values, strict=True):
            if key is None or _index(k) in (None, key):
                yield v
    elif isinstance(key, int) and not any(isinstance(x, ast.Starred) for x in container.elts):
        if -len(container.elts) <= key < len(container.elts):
            yield container.elts[key]
    else:
        yield from container.elts


def _slot(container, key):
    if isinstance(container, ast.List | ast.Tuple) and isinstance(key, int) and key < 0:
        return len(container.elts) + key
    return key


def _mapping_keys(method, node):
    if method == "update":
        for arg in node.args:
            if isinstance(arg, ast.Dict):
                yield from map(_index, arg.keys)
            else:
                yield None
        for kw in node.keywords:
            yield kw.arg
    elif method in {"clear", "popitem"} or not node.args:
        yield None
    else:
        yield _index(node.args[0])


@dataclass(eq=False)
class _Scope:
    """Resolve only explicit aliases, literal containers and known reflection calls."""

    visitor: _Bindings
    local: dict
    outer: "_Scope | None"
    declaration: "_Scope | None"
    defaults: dict
    slots: dict

    def values(self, expr, memo=None):
        if memo is None:
            memo = {}
        key = (self, expr)
        if key in memo:
            return memo[key]
        if len(memo) >= 256:
            raise OverflowError("alias traversal bound")
        result = memo[key] = set()
        if isinstance(expr, ast.Name):
            name = expr.id
            if name in self.local:
                result.update(self.local[name])
                if name in self.defaults:
                    result.update(self.declaration.values(self.defaults[name], memo))
                if name in self.visitor.globals and self.outer is not None:
                    module = self.outer
                    while module.outer is not None:
                        module = module.outer
                    result.update(module.values(expr, memo))
                if name in self.visitor.nonlocals and self.outer is not None:
                    result.update(self.outer.values(expr, memo))
                for origin in self.visitor.origins.get(name, ()):
                    result.update(self.values(origin, memo))
            elif self.outer is not None:
                result.update(self.outer.values(expr, memo))
            elif name in {"setattr", "delattr", "vars"}:
                result.add("builtins." + name)
        elif isinstance(expr, ast.Attribute):
            result.update(
                x + "." + expr.attr for x in self.values(expr.value, memo) if isinstance(x, str)
            )
        elif isinstance(expr, ast.List | ast.Tuple | ast.Dict):
            result.add((self, expr))
        elif isinstance(expr, ast.Subscript):
            index = _index(expr.slice)
            for value in self.values(expr.value, memo):
                if isinstance(value, str):
                    continue
                scope, container = value
                for item in _elements(container, index):
                    result.update(scope.values(item, memo))
                for source, item, written in self.slots.get(value, ()):
                    if index is None or written in (None, _slot(container, index)):
                        result.update(source.values(item, memo))
        elif (
            isinstance(expr, ast.Call)
            and len(expr.args) == 1
            and "builtins.vars" in self.values(expr.func, memo)
        ):
            result.update(
                x + ".__dict__" for x in self.values(expr.args[0], memo) if isinstance(x, str)
            )
        elif isinstance(expr, ast.NamedExpr):
            result.update(self.values(expr.value, memo))
        elif isinstance(expr, ast.IfExp):
            result.update(self.values(expr.body, memo))
            result.update(self.values(expr.orelse, memo))
        elif isinstance(expr, ast.BoolOp):
            for value in expr.values:
                result.update(self.values(value, memo))
        return result

    def writes(self):
        for node in self.visitor.members:
            for owner in self.values(node.value):
                if isinstance(owner, str):
                    yield owner + "." + node.attr
        for node in self.visitor.indexed:
            name = _index(node.slice)
            for owner in self.values(node.value):
                if isinstance(owner, str) and owner.endswith(".__dict__"):
                    yield (
                        owner.removesuffix(".__dict__") + "." + (name if type(name) is str else "*")
                    )
        for node in self.visitor.calls:
            for func in self.values(node.func):
                if not isinstance(func, str):
                    continue
                if func in {"builtins.setattr", "builtins.delattr"} and len(node.args) >= 2:
                    name = _index(node.args[1])
                    for owner in self.values(node.args[0]):
                        if isinstance(owner, str):
                            yield owner + "." + (name if type(name) is str else "*")
                owner, marker, method = func.rpartition(".__dict__.")
                if marker and method in _MAP_WRITES:
                    for name in _mapping_keys(method, node):
                        yield owner + "." + (name if type(name) is str else "*")


def _indirect_exports(scopes):
    # Slot assignments can precede or follow a use, including through a
    # different alias. Resolve them to a fixed point before checking writes.
    for _ in range(32):
        changed = False
        for scope in scopes:
            for node, expr in scope.visitor.updates:
                for container in scope.values(node.value):
                    if isinstance(container, str):
                        continue
                    write = (scope, expr, _slot(container[1], _index(node.slice)))
                    if write not in scope.slots[container]:
                        scope.slots[container].add(write)
                        changed = True
        if not changed:
            return {target for scope in scopes for target in scope.writes()}
    raise OverflowError("container alias propagation bound")


def _scope_writes(tree, mod, package, modules):
    """Resolve explicit export writes without making call-order assumptions.

    Propagate each (name, possible owner) once in its scope. A relevant owner
    is a package, a module or a direct class of a module. This finite set also
    bounds cyclic copies such as alias = alias.child.
    """
    globals_written = set()
    scopes = []
    slots = defaultdict(set)
    module_bindings = {}
    todo = [(tree, {}, {}, None, None)]
    while todo:
        scope, outer, definition, enclosing_scope, declaration = todo.pop()
        defaults = {}
        visitor = _Bindings()
        for stmt in scope.body:
            visitor.visit(stmt)
        local = dict(_aliases(visitor.imports, mod, package))
        if scope is tree:
            module_bindings = local
            for child in visitor.children:
                local.setdefault(child.name, set()).add(mod + "." + child.name)
        else:
            globals_written.update(visitor.globals & visitor.shadow)
            for name in visitor.globals:
                local.setdefault(name, set()).update(module_bindings.get(name, ()))
            for name in visitor.nonlocals:
                local.setdefault(name, set()).update(outer.get(name, ()))
            if not isinstance(scope, ast.ClassDef):
                defaults = _parameters(scope.args, local, definition)
        for name in visitor.shadow:
            if "." not in name:
                local.setdefault(name, set())
        for name in tuple(local):
            local[name + "[]"] = set()
        bindings = ChainMap(local, outer)
        queue = deque((name, owner) for name in visitor.copies for owner in bindings.get(name, ()))
        while queue:
            name, owner = queue.popleft()
            for target, suffix in visitor.copies[name]:
                candidate = owner + suffix
                if candidate not in modules and candidate.rpartition(".")[0] not in modules:
                    continue
                if candidate not in local[target]:
                    local[target].add(candidate)
                    queue.append((target, candidate))
        lexical = _Scope(visitor, local, enclosing_scope, declaration, defaults, slots)
        scopes.append(lexical)
        # Methods close over the containing function, never the class namespace.
        enclosing = outer if isinstance(scope, ast.ClassDef) else bindings
        parent = enclosing_scope if isinstance(scope, ast.ClassDef) else lexical
        todo.extend((child, enclosing, bindings, parent, lexical) for child in visitor.children)
    try:
        return globals_written, _indirect_exports(scopes)
    except (RecursionError, OverflowError):
        return globals_written, {"*"}


def native_inventory(native):
    """Materialize ordered node IDs before reducing them to protected paths."""
    if isinstance(native, str):
        raise ValueError("expected a native test inventory")
    return tuple(native)


def _collected(native, definitions, counts, unstable):
    """Attach only exact collected pytest IDs to an unambiguous source location."""
    eligible = {
        (d["path"], d["name"]): d
        for d in definitions
        if d["test"] and counts[d["name"]] == 1 and d["name"] not in unstable
    }
    for nodeid, count in sorted(Counter(native).items()):
        path, sep, suffix = nodeid.partition("::")
        if not sep or count != 1 or any(c in suffix for c in "\x00\r\n"):
            continue
        name, bracket, argument = suffix.partition("[")
        if bracket and not argument.endswith("]"):
            continue
        parts = name.split("::")
        if not all(part.isidentifier() for part in parts):
            continue
        path = path.replace("\\", "/")
        symbol = ".".join([_module(path), *parts])
        definition = eligible.get((path, symbol))
        if definition is not None:
            definition.setdefault("nodeids", []).append(nodeid)


def analyze(files, *, native=()):
    from .records import test_files

    inventory = native_inventory(native)
    native = test_files(inventory)
    modules = set()
    for path in files:
        name = _module(path)
        while name and name not in modules:
            modules.add(name)
            name = name.rpartition(".")[0]
    unstable = set()
    definitions = []
    pending = []
    errors = []
    unresolved = 0
    for path, source in sorted(files.items()):
        try:
            tree = ast.parse(source)
        except (ValueError, SyntaxError, RecursionError):
            errors.append(path)
            continue
        mod = _module(path)
        package = path.endswith("/__init__.py")
        names = _aliases(tree.body, mod, package)
        globals_written, exports = _scope_writes(tree, mod, package, modules)
        writes = _namespace_writes(tree.body, aliases=names) | globals_written
        unstable.update(exports)
        functions = []
        for item in tree.body:
            if isinstance(item, ast.ClassDef):
                members = _namespace_writes(item.body)
                functions.extend((item.name + ".", node, members) for node in item.body)
            else:
                functions.append(("", item, ()))
        for prefix, fn, members in functions:
            if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            caller = mod + "." + prefix + fn.name
            # A conflicting write to the export or its owner invalidates
            # references from every module, including ones already scanned.
            export = prefix[:-1] if prefix else fn.name
            if "*" in writes or export in writes or fn.name in members or "*" in members:
                unstable.add(caller)
            definitions.append(
                dict(
                    name=caller,
                    path=path,
                    first=fn.lineno,
                    last=fn.end_lineno,
                    test=test_path(path, native=native),
                )
            )
            visitor = _Calls()
            args = {a.arg for a in ast.walk(fn.args) if isinstance(a, ast.arg)}
            for stmt in fn.body:
                visitor.visit(stmt)
            for node in visitor.nodes:
                obj, tail = _reference(node.func)
                if not isinstance(obj, ast.Name):
                    unresolved += 1
                    continue
                if obj.id in visitor.shadow:
                    unresolved += 1
                    continue
                if obj.id in ("self", "cls") and prefix and tail and obj.id in args:
                    callee = mod + "." + prefix[:-1] + tail
                elif obj.id in args or obj.id in writes or "*" in writes or len(names[obj.id]) > 1:
                    unresolved += 1
                    continue
                else:
                    callee = next(iter(names[obj.id]), mod + "." + obj.id) + tail
                pending.append(
                    dict(caller=caller, callee=callee, line=node.lineno, column=node.col_offset)
                )
    counts = Counter(d["name"] for d in definitions)
    if "*" in unstable:
        unstable.update(counts)
    for name in counts:
        owner = name.rpartition(".")[0]
        if owner + ".*" in unstable or owner.rpartition(".")[0] + ".*" in unstable:
            unstable.add(name)
    # Apply owner rebindings only after visiting every importing module.
    unstable.update(name for name in counts if name.rpartition(".")[0] in unstable)
    if inventory:
        _collected(inventory, definitions, counts, unstable)
    edges = [
        e
        for e in pending
        if counts[e["callee"]] == counts[e["caller"]] == 1
        and e["callee"] not in unstable
        and e["caller"] not in unstable
    ]
    return dict(
        tree=digest(files),
        definitions=definitions,
        edges=edges,
        parse_errors=errors,
        unresolved=unresolved + len(pending) - len(edges),
        confirmed=[],
    )


def decode_ordered(value):
    if type(value) is list:
        return [decode_ordered(item) for item in value]
    if type(value) is dict:
        if set(value) != {"ordered_fields"} or type(value["ordered_fields"]) is not list:
            raise ValueError("invalid field order")
        fields = {}
        for key, item in value["ordered_fields"]:
            if type(key) is not str or key in fields:
                raise ValueError("duplicate or invalid ordered field")
            fields[key] = decode_ordered(item)
        return fields
    return value


def ordered(value):
    """Encode behavior records as ordered pairs before canonical JSON storage.

    Protocol dictionaries (e.g. opcode metadata) remain unordered. Only the
    observed JSON values follow C05's record-order semantics.
    """
    if type(value) is dict:
        if not all(type(k) is str for k in value):
            raise ValueError("record key")
        return {"ordered_fields": [[k, ordered(v)] for k, v in value.items()]}
    if type(value) is list:
        return [ordered(v) for v in value]
    if value is not None and type(value) not in (str, int, bool):
        raise ValueError("unsupported observation")
    return value


def measured_call(call, *, decode=False):
    """Transform only observed payloads. Site, token and instruction metadata
    remain ordinary canonical maps, independent of their insertion order.
    """
    transform = decode_ordered if decode else ordered
    result = dict(call)
    for key in ("produced", "consumed"):
        if key in call:
            result[key] = transform(call[key])
    operand = call.get("operand")
    if isinstance(operand, dict) and "value" in operand:
        result["operand"] = {**operand, "value": transform(operand["value"])}
    return result


def _local_attempt(case_key):
    """One replayable dispatch slot per case in this local projection."""
    return digest(["pr13.gen.local-attempt.v1", case_key, 0])


@dataclass(frozen=True)
class Case:
    tree: str
    test: str
    value: object

    @property
    def key(self):
        return digest([self.tree, self.test, self.input_id])

    @property
    def attempt(self):
        return _local_attempt(self.key)

    @property
    def input_id(self):
        return digest(ordered(self.value))

    def record(self):
        return dict(tree=self.tree, test=self.test, value=ordered(self.value))

    @classmethod
    def from_record(cls, data):
        result = cls(data["tree"], data["test"], decode_ordered(data["value"]))
        if digest(result.record()) != digest(data):
            raise ValueError("case schema")
        return result


@dataclass(frozen=True)
class Execution:
    """Local capture with a retained dispatch identity and acquisition receipt.

    A copied record retains its original capture even when a field is replaced.
    This checks consistency only. A new local constructor cannot attest that
    a worker ran or establish freshness across independent batches.
    """

    case: str
    observation: object
    calls: tuple[dict, ...]
    attempt: str | None = None
    captured: str | None = None

    def __post_init__(self):
        if self.attempt is None:
            object.__setattr__(self, "attempt", _local_attempt(self.case))
        if self.captured is None:
            object.__setattr__(self, "captured", self.receipt)

    @property
    def receipt(self):
        return digest(
            [
                "pr13.gen.execution.v2",
                self.case,
                self.attempt,
                ordered(self.observation),
                [measured_call(c) for c in self.calls],
            ]
        )

    def record(self):
        return dict(
            case=self.case,
            attempt=self.attempt,
            receipt=self.captured,
            observation=ordered(self.observation),
            calls=[measured_call(c) for c in self.calls],
        )

    @classmethod
    def from_record(cls, data):
        if type(data) is not dict or data.keys() != {
            "case",
            "attempt",
            "receipt",
            "observation",
            "calls",
        }:
            raise ValueError("execution schema")
        result = cls(
            data["case"],
            decode_ordered(data["observation"]),
            tuple(measured_call(c, decode=True) for c in data["calls"]),
            attempt=data["attempt"],
            captured=data["receipt"],
        )
        if (
            result.attempt != _local_attempt(result.case)
            or result.captured != result.receipt
            or digest(result.record()) != digest(data)
        ):
            raise ValueError("execution schema")
        return result


def bind(graph, traces, *, cases=(), executions=()):
    """Join a predeclared suite to worker observations and exact static edges.

    Projection tests use the locked worker script digest. Native tests require
    the exact collected node ID. The registry is controller-owned. Local execution
    evidence is unauthenticated and never serves as production admission.
    """

    site = ("caller", "callee", "line", "column")
    origin = ("tree", "test", "input", "observation")

    def key(e):
        if (
            not all(k in e for k in site)
            or type(e["line"]) is not int
            or type(e["column"]) is not int
        ):
            raise ValueError("invalid site")
        return tuple(e[k] for k in site)

    known = {key(e): e for e in graph["edges"]}
    flow_fields = ("producer", "consumer", "token", "source", "produced", "consumed")

    def invocation(e, *, trace=False):
        present = e.keys() & flow_fields
        if present and len(present) != len(flow_fields):
            raise ValueError("incomplete invocation evidence")
        # Only complete worker transfers may carry private instruction metadata.
        # A trace claims the exact location and either all transfer fields or none.
        expected = set(site) | present
        if trace:
            expected.update(origin)
        if (trace or not present) and e.keys() != expected:
            raise ValueError("unregistered invocation metadata")
        if present:
            return key(e), digest([ordered(e[k]) for k in flow_fields])
        return key(e), None

    tests = Counter(
        nodeid for d in graph["definitions"] if d["test"] for nodeid in d.get("nodeids", ())
    )
    registered = {}
    measured = {}
    attempts = set()
    for case in cases:
        if (
            case.tree != graph["tree"]
            or case.key in registered
            or not (tests[case.test] == 1 or re.fullmatch("projection:[0-9a-f]{64}", case.test))
        ):
            raise ValueError("unregistered or ambiguous test case")
        registered[case.key] = case.attempt
    for execution in executions:
        if (
            execution.case not in registered
            or execution.case in measured
            or execution.attempt != registered[execution.case]
            or execution.attempt in attempts
            or execution.captured != execution.receipt
        ):
            raise ValueError("unregistered or repeated execution")
        attempts.add(execution.attempt)
        calls = {key(e) for e in execution.calls}
        if not calls or not calls <= known.keys():
            raise ValueError("unmatched execution edge")
        measured[execution.case] = (
            execution.receipt,
            Counter(invocation(e) for e in execution.calls),
        )
    seen = defaultdict(set)
    events = []
    for t in traces:
        claim = invocation(t, trace=True)
        loc = claim[0]
        case = digest([t["tree"], t["test"], t["input"]])
        if (
            loc not in known
            or graph["tree"] != t["tree"]
            or case not in measured
            or measured[case][0] != t["observation"]
            or not measured[case][1][claim]
        ):
            raise ValueError("trace not bound to immutable tree and call")
        measured[case][1][claim] -= 1
        seen[loc].add(t["input"])
        events.append(t)
    return {
        **graph,
        "confirmed": [known[k] for k in sorted(seen) if len(seen[k]) >= 2],
        "observations": events,
    }
