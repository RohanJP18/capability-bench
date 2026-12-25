"""Task-level leakage graph and bounded global assignment on reviewed metadata."""

import ast
import io
import re
import tokenize
from collections import Counter, defaultdict
from contextlib import contextmanager
from copy import copy, deepcopy
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations
from textwrap import dedent

from .capabilities import _RULES
from .records import digest


@dataclass(frozen=True)
class Content:
    task: str
    family: str
    role: str
    issue: str = ""
    sources: tuple[str, ...] = ()
    repairs: tuple[tuple[str, str], ...] = ()
    parents: tuple[str, ...] = ()
    revisions: tuple[str, ...] = ()
    fingerprints: tuple[str, ...] = ()  # Reviewed issue/test/patch/trajectory IDs
    failures: tuple[tuple[str, str], ...] = ()  # Shared typed input and failure digests


@dataclass(frozen=True)
class Clusters:
    components: dict[str, str]
    quarantined: tuple[str, ...]
    edges: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class Candidate:
    task: str
    family: str
    origin: str
    component: str
    mechanism: str
    stateful: bool = False
    feature: bool = False
    new: bool = False
    capabilities: tuple[str, ...] = ()


@dataclass(frozen=True)
class Floors:
    mechanisms: int = 0
    new: int = 0
    new_families: tuple[str, ...] = ()
    effective: int = 0
    stateful: int = 0
    feature: int = 0
    capabilities: int = 0


@dataclass(frozen=True)
class Assignment:
    selected: tuple[str, ...]
    status: str
    visited: int


class _Groups:
    def __init__(self, keys):
        self.parent = {k: k for k in keys}

    def find(self, a):
        while a != self.parent[a]:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def join(self, a, b):
        x, y = self.find(a), self.find(b)
        self.parent[max(x, y)] = min(x, y)


def _alias_name(node):
    if node.asname:
        return node.asname
    # "import a.b" binds a, whereas "import a.b as c" binds the submodule.
    # Keep those structurally distinct.
    if node.name.isidentifier():
        return node.name
    return None


class _Bindings(ast.NodeVisitor):
    """Collect names owned by one lexical function before resolving any nested uses."""

    def __init__(self):
        self.names = {}
        self.external = set()

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names[node.id] = None

    def visit_FunctionDef(self, node):
        self.names[node.name] = None
        # Definition-time expressions run in the current lexical scope.
        self.visit(node.args)
        for decorator in node.decorator_list:
            self.visit(decorator)
        if node.returns:
            self.visit(node.returns)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.names[node.name] = None
        for expression in (*node.bases, *node.keywords, *node.decorator_list):
            self.visit(expression)

    def visit_Lambda(self, node):
        self.visit(node.args)

    def visit_comprehension(self, node):
        # The iteration target belongs to the implicit comprehension frame.
        # Named expressions in filters and result expressions belong to the
        # surrounding function, even through multiple nested comprehensions.
        self.visit(node.iter)
        for condition in node.ifs:
            self.visit(condition)

    def visit_Global(self, node):
        self.external.update(node.names)

    visit_Nonlocal = visit_Global

    def visit_alias(self, node):
        name = _alias_name(node)
        if name:
            self.names[name] = None

    def visit_ExceptHandler(self, node):
        if node.name:
            self.names[node.name] = None
        self.generic_visit(node)

    visit_MatchAs = visit_ExceptHandler
    visit_MatchStar = visit_ExceptHandler

    def visit_MatchMapping(self, node):
        if node.rest:
            self.names[node.rest] = None
        self.generic_visit(node)


class _Normalize(ast.NodeTransformer):
    """Conservative clone signal, separate from original tokens and API validation.

    Parameter spelling alone cannot separate transferable implementations. Keep
    positional and keyword slots distinct, and retain call keywords, attributes,
    global references and literal values. Defaults are in the enclosing scope.
    """

    def __init__(self, repair_bindings=None):
        self.scopes = []
        self.external = []
        self.repair_bindings = repair_bindings

    def _lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        # Never alias a real free name with our synthetic binding namespace.
        return "__pr13_free_" + name if name.startswith("__pr13_") else name

    def _bind(self, name):
        if not self.scopes or name in self.external[-1]:
            return self._lookup(name)
        names = self.scopes[-1]
        depth = len(self.scopes)
        # An insertion before an existing assignment must not take its old ID.
        # This table is shared only by the two sides of a single patch.
        if self.repair_bindings is not None:
            frame = self.repair_bindings.setdefault(depth, {})
            slot = frame.setdefault(name, len(frame))
        else:
            slot = len(names)
        return names.setdefault(name, f"__pr13_{depth}_{slot}")

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            node.id = self._bind(node.id)
        else:
            node.id = self._lookup(node.id)
        return node

    def visit_NamedExpr(self, node):
        # The binding prepass has already selected the nearest non-comprehension
        # scope. A Store visit here would incorrectly bind the iteration frame.
        node.target.id = self._lookup(node.target.id)
        self.visit(node.value)
        return node

    def visit_alias(self, node):
        name = _alias_name(node)
        if self.scopes and name:
            node.asname = self._bind(name)
        return node

    @contextmanager
    def _type_scope(self, node):
        """PEP 695 bounds and annotations get a separate lexical namespace."""
        params = node.type_params
        if not params:
            yield
            return
        if len({param.name for param in params}) != len(params):
            raise ValueError("Ambiguous type parameter")
        self._push()
        try:
            for param in params:
                param.name = self._bind(param.name)
            for param in params:
                self.generic_visit(param)
            yield
        finally:
            self._pop()

    def visit_TypeAlias(self, node):
        self.visit(node.name)
        with self._type_scope(node):
            self.visit(node.value)
        return node

    def visit_ClassDef(self, node):
        if self.scopes and node.name in self.scopes[-1]:
            node.name = self._lookup(node.name)
        for decorator in node.decorator_list:
            self.visit(decorator)
        with self._type_scope(node):
            for expression in (*node.bases, *node.keywords):
                self.visit(expression)
            # Class attributes are not local names of the enclosing function.
            # Preserve their spelling and keep them out of method closure lookup.
            self._push()
            bindings = _Bindings()
            for statement in node.body:
                bindings.visit(statement)
            self.external[-1].update(bindings.names)
            for statement in node.body:
                self.visit(statement)
            self._pop()
        return node

    def visit_ExceptHandler(self, node):
        if node.name:
            node.name = self._bind(node.name)
        return self.generic_visit(node)

    visit_MatchAs = visit_ExceptHandler
    visit_MatchStar = visit_ExceptHandler

    def visit_MatchMapping(self, node):
        if node.rest:
            node.rest = self._bind(node.rest)
        return self.generic_visit(node)

    def visit_Global(self, node):
        if self.scopes:
            self.external[-1].update(node.names)
            self.scopes[-1].update((name, name) for name in node.names)
        return node

    def visit_Nonlocal(self, node):
        if self.scopes:
            self.external[-1].update(node.names)
            node.names = [self._lookup(name) for name in node.names]
        return node

    def _push(self):
        self.scopes.append({})
        self.external.append(set())

    def _pop(self):
        self.scopes.pop()
        self.external.pop()

    def _defaults(self, args):
        for value in (*args.defaults, *args.kw_defaults):
            if value is not None:
                self.visit(value)

    def _function(self, node):
        args = node.args
        parameters = (*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg)
        for parameter in parameters:
            if parameter is not None:
                self.visit(parameter)
        self._push()
        for parameter in parameters:
            if parameter is not None:
                parameter.arg = self._bind(parameter.arg)
        body = (node.body,) if isinstance(node, ast.Lambda) else node.body
        bindings = _Bindings()
        for statement in body:
            bindings.visit(statement)
        for name in bindings.names:
            if name not in bindings.external:
                self._bind(name)
        for statement in body:
            self.visit(statement)
        self._pop()
        return node

    def visit_FunctionDef(self, node):
        if self.scopes and node.name in self.scopes[-1]:
            node.name = self._lookup(node.name)
        if ast.get_docstring(node, clean=False) is not None:
            node.body = node.body[1:]
        for decorator in node.decorator_list:
            self.visit(decorator)
        self._defaults(node.args)
        with self._type_scope(node):
            if node.returns:
                self.visit(node.returns)
            return self._function(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self._defaults(node.args)
        return self._function(node)

    def visit_ListComp(self, node):
        # Only the outermost iterable is evaluated before the implicit frame.
        self.visit(node.generators[0].iter)
        self._push()
        for i, gen in enumerate(node.generators):
            if i:
                self.visit(gen.iter)
            self.visit(gen.target)
            for condition in gen.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self._pop()
        return node

    visit_DictComp = visit_ListComp
    visit_SetComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp


def _tokens(text):
    ignore = {
        tokenize.NEWLINE,
        tokenize.NL,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
        tokenize.COMMENT,
    }
    return tuple(
        token.string
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type not in ignore
    )


def _windows(tokens, k):
    return {tokens[i : i + k] for i in range(len(tokens) - k + 1)}


def _statement_rows(tree, originals):
    """Visit each statement in lexical order, separating enclosing guards from their bodies."""
    wrappers = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

    def visit(node):
        if isinstance(node, (ast.stmt, ast.ExceptHandler, ast.match_case)) and not isinstance(
            node, wrappers
        ):
            originals.append(node)
            header = copy(node)
            for field in ("body", "orelse", "finalbody", "handlers", "cases"):
                if isinstance(getattr(header, field, None), list):
                    setattr(header, field, [])
            yield header
        for child in ast.iter_child_nodes(node):
            yield from visit(child)

    return list(visit(tree))


def _relative_edit(old, new):
    """Index only bound names used by this edit. Share the index across both sides."""
    bindings = {}

    def relative(name):
        if name and re.fullmatch(r"__pr13_\d+_\d+", name):
            # These synthetic labels are only dumped, never parsed or executed.
            # No valid Python identifier can collide with the dollar prefix.
            return bindings.setdefault(name, f"$bound_{len(bindings)}")
        return name

    def dump(statement):
        item = deepcopy(statement)
        for node in ast.walk(item):
            if isinstance(node, ast.Name):
                node.id = relative(node.id)
            elif isinstance(node, ast.arg):
                node.arg = relative(node.arg)
            elif isinstance(node, ast.alias):
                node.asname = relative(node.asname)
            elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
                node.name = relative(node.name)
            elif isinstance(node, (ast.TypeVar, ast.TypeVarTuple, ast.ParamSpec)):
                node.name = relative(node.name)
            elif isinstance(node, ast.MatchMapping):
                node.rest = relative(node.rest)
        return ast.dump(item)

    return "statements", tuple(map(dump, old)), tuple(map(dump, new))


def _one_sided(rows, originals, matched, *, inserted):
    """Keep direction and the full code of each newly introduced/removed guard.

    A header alone would conflate guards with different exceptions. Its leaf
    children alone could conflate identical exceptions under different guards.
    Still index a complete nested guard independently of its outer wrapper.
    """
    covered = set()
    for row, node in zip(rows, originals, strict=True):
        if row in matched:
            continue
        nested = [
            part for part in ast.walk(node) if part is not node and isinstance(part, ast.stmt)
        ]
        if node in covered and not nested:
            continue
        covered.update(nested)
        yield _relative_edit([], [node]) if inserted else _relative_edit([node], [])


def _call(node):
    if isinstance(node, ast.Expr):
        expr = node.value.value if isinstance(node.value, ast.Await) else node.value
        if isinstance(expr, ast.Call):
            return expr
    return None


def _target(node):
    if isinstance(node, ast.Assign):
        return type(node), tuple(map(ast.dump, node.targets))
    if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        return type(node), ast.dump(node.target)
    if call := _call(node):
        return type(node), ast.dump(call.func)
    return None


def _groups(nodes, key):
    result = defaultdict(list)
    for node in nodes:
        result[key(node)].append(node)
    return result


def _ordered_pairs(old, new):
    """Consider every monotone alignment within an ambiguous repeated target."""
    delta = len(new) - len(old)
    for i, original in enumerate(old):
        for j in range(max(0, i + min(delta, 0)), min(len(new), i + max(delta, 0) + 1)):
            yield original, new[j]


def _replacement_pairs(hunks, old, new, moved):
    """Match surviving targets even if a move split the change across two hunks."""
    left = _groups((n for i, j, _, _ in hunks for n in old[i:j] if n not in moved), _target)
    right = _groups((n for _, _, k, end in hunks for n in new[k:end] if n not in moved), _target)
    matched = set()
    for target in left.keys() & right.keys():
        if target is None:
            continue
        originals, replacements = left[target], right[target]
        if _call(originals[0]):
            # When a call changes only its keywords alongside another call to
            # the same function, prefer its surviving positional arguments.
            def arguments(node):
                return tuple(map(ast.dump, _call(node).args))

            before, after = _groups(originals, arguments), _groups(replacements, arguments)
            for args in before.keys() & after.keys():
                for pair in _ordered_pairs(before[args], after[args]):
                    matched.update(pair)
                    yield pair
            originals = [n for n in originals if n not in matched]
            replacements = [n for n in replacements if n not in matched]
        for pair in _ordered_pairs(originals, replacements):
            matched.update(pair)
            yield pair
    # Preserve simple substitutions such as check(x) -> validate(x) only when
    # there is a single counterpart in this hunk. Never re-pair edited targets.
    for i, j, k, end in hunks:
        prior = _groups((n for n in old[i:j] if n not in moved), type)
        fixed = _groups((n for n in new[k:end] if n not in moved), type)
        for kind in prior.keys() & fixed.keys():
            a, b = prior[kind], fixed[kind]
            if len(a) == len(b) == 1:
                if a[0] not in matched and b[0] not in matched:
                    yield a[0], b[0]
            else:
                yield from _ordered_pairs(
                    [n for n in a if _target(n) is None], [n for n in b if _target(n) is None]
                )


def _moved_rows(hunks, old, new, left, right):
    """Cancel unchanged occurrences outside the alignment before indexing additions.

    A statement moved across an unchanged anchor appears in different hunks.
    Reserve one old occurrence per new occurrence so a duplicate still counts.
    """
    available = defaultdict(list)
    for i, j, _, _ in hunks:
        for index in range(i, j):
            available[left[index]].append(old[index])
    moved = set()
    for _, _, k, end in hunks:
        for index in range(k, end):
            candidates = available.get(right[index])
            if candidates:
                moved.add(candidates.pop())
                moved.add(new[index])
    return moved


def _changed_components(before, after):
    old_nodes, new_nodes = [], []
    old, new = _statement_rows(before, old_nodes), _statement_rows(after, new_nodes)
    a, b = tuple(map(ast.dump, old)), tuple(map(ast.dump, new))
    if a == b:
        return
    # Trimming equal edges preserves move direction, including repeated statements.
    first = last = 0
    n = min(len(a), len(b))
    while first < n and a[first] == b[first]:
        first += 1
    while last < n - first and a[-1 - last] == b[-1 - last]:
        last += 1
    yield _relative_edit(old[first : len(a) - last], new[first : len(b) - last])
    if len(a) == len(b):
        changed = [i for i in range(first, len(a) - last) if a[i] != b[i]]
        if len(changed) < len(a) - first - last:
            yield _relative_edit([old[i] for i in changed], [new[i] for i in changed])
    # Preserve the ordered signatures above, then align unchanged anchors to
    # isolate individual transfers hidden inside a larger composite repair.
    # Pure moves must not acquire replacement labels for the opposite move.
    left = a[first : len(a) - last]
    right = b[first : len(b) - last]
    if Counter(left) == Counter(right):
        return
    hunks = [
        (first + i, first + j, first + k, first + end)
        for op, i, j, k, end in SequenceMatcher(None, left, right, autojunk=False).get_opcodes()
        if op != "equal"
    ]
    moved = _moved_rows(hunks, old, new, a, b)
    matched = moved.copy()
    for original, repaired in _replacement_pairs(hunks, old, new, moved):
        matched.update((original, repaired))
        yield _relative_edit([original], [repaired])
    for i, j, k, end in hunks:
        yield from _one_sided(old[i:j], old_nodes[i:j], matched, inserted=False)
        yield from _one_sided(new[k:end], new_nodes[k:end], matched, inserted=True)


_ISSUE_WORDS = {
    word: meaning
    for meaning, variants in (
        ("limit", "limit threshold cutoff"),
        ("accept", "accept accepts accepted allow allows allowed permit permits permitted"),
        ("reject", "reject rejects rejected refuse refuses refused deny denies denied"),
        ("discard", "discard discards discarded drop drops dropped"),
        ("retain", "retain retains retained keep keeps kept"),
        (">", "above over"),
        ("<", "below under"),
    )
    for word in variants.split()
}


def _issue_terms(text):
    """An additional lexical alert for quantified tickets, independent of repair evidence.

    Passive/active order can change. Keep repeated words, operands, polarity,
    operators and units. Never infer equivalence from a shared topic alone.
    """
    text = re.sub(r"\b(?:larger|more|greater|higher) than\b", ">", text.casefold())
    text = re.sub(r"\b(?:smaller|less|lower|fewer) than\b", "<", text)
    terms = re.findall(r"[+-]?\d+(?:\.\d+)?|\w+|>=|<=|!=|==|[=<>%]", text)
    if not any(t in _ISSUE_WORDS for t in terms) or not any(t[-1].isdigit() for t in terms):
        return ()
    ignore = {"the", "a", "an", "by", "is", "are", "incorrect", "incorrectly"}
    return tuple(sorted(_ISSUE_WORDS.get(t, t) for t in terms if t not in ignore))


def _features(row):
    exact = {("parent", key) for key in (*row.parents, row.task)}
    exact.update(("fingerprint", key) for key in row.fingerprints if key)
    fields = defaultdict(set)
    pieces = defaultdict(set)
    spans = set()

    def add(k, tokens, *, component=False):
        if len(tokens) < 5:
            if tokens:
                exact.add((k, tokens))
        else:
            shingles = frozenset(_windows(tokens, 5))
            pieces[k].add(shingles)
            if not component:
                fields[k].update(shingles)
            spans.update(_windows(tokens, 40))

    add("issue", tuple(re.findall(r"\w+", row.issue.lower())))

    def parse(text, *, starter=False, repair_bindings=None):
        text = dedent(text)
        tree = ast.parse(text)
        fragments = {}
        occurrences = Counter()

        def collect(node, scope):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                scope = (*scope, node.name)
            # Rebase nested functions independently, before outer bindings can
            # assign depth-dependent names to parameters or helper definitions.
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                standalone = _Normalize().visit(deepcopy(node))
                standalone.name = "function"
                if starter:
                    exact.add(("standalone", ast.dump(standalone)))
                occurrences[scope] += 1
                fragments[scope, occurrences[scope]] = (
                    _tokens(ast.unparse(node)),
                    _tokens(ast.unparse(standalone)),
                )
            for child in ast.iter_child_nodes(node):
                collect(child, scope)

        collect(tree, ())
        tree = _Normalize(repair_bindings).visit(tree)
        return _tokens(text), _tokens(ast.unparse(tree)), tree, fragments

    for source in row.sources:
        raw, norm, tree, fragments = parse(source, starter=True)
        add("source", raw)
        add("normalized_source", norm)
        for original, normalized in fragments.values():
            add("source", original, component=True)
            add("normalized_source", normalized, component=True)
        if tree.body:
            exact.add(("starter", ast.dump(tree)))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                exact.add(("function", ast.dump(node)))
    for before, after in row.repairs:
        bindings = {}
        raw_a, norm_a, tree_a, old = parse(before, repair_bindings=bindings)
        raw_b, norm_b, tree_b, new = parse(after, repair_bindings=bindings)
        if norm_a == norm_b:
            continue
        add("patch", raw_a + ("=>",) + raw_b)
        add("normalized_patch", norm_a + ("=>",) + norm_b)
        for key in old.keys() | new.keys():
            a, x = old.get(key, ((), ()))
            b, y = new.get(key, ((), ()))
            if a != b:
                add("patch", a + ("=>",) + b, component=True)
            if x != y:
                add("normalized_patch", x + ("=>",) + y, component=True)
        exact.add(("edit", ast.dump(tree_a), ast.dump(tree_b)))

        exact.update(_changed_components(tree_a, tree_b))
    if len(dict(row.failures)) != len(row.failures):
        raise ValueError("Ambiguous observed behavior")
    return exact, fields, spans, set(row.failures), pieces, _issue_terms(row.issue)


def _near(x, y):
    common = len(x & y)
    return 5 * common >= 4 * (len(x) + len(y) - common) or 10 * common >= 9 * min(len(x), len(y))


def _match(a, b):
    if a[0] & b[0]:
        return "exact"
    if a[2] & b[2]:
        return "span"
    if len(a[3] & b[3]) >= 4:
        return "behavior"
    if a[5] and a[5] == b[5]:
        return "wording"
    for field in a[1].keys() & b[1].keys():
        if _near(a[1][field], b[1][field]):
            return "shingle"
    for field in a[4].keys() & b[4].keys():
        if any(_near(x, y) for x in a[4][field] for y in b[4][field]):
            return "shingle"
    return None


def cluster(records) -> Clusters:
    """Compare all pilot pairs. No family contributes extra linkage for diversity."""
    rows = sorted(records, key=lambda r: r.task)
    if len({r.task for r in rows}) != len(rows):
        raise ValueError("Duplicate task identity")
    ancestry = _Groups(r.family for r in rows)
    content = _Groups(r.task for r in rows)
    owners = {}
    features = {}
    edges = []
    roles = {
        "train": "train",
        "dev": "dev",
        "development": "dev",
        "test": "sealed",
        "sealed": "sealed",
        "legacy": "legacy",
    }
    for row in rows:
        if row.role not in roles or not row.family or not row.task:
            raise ValueError("Unresolved role or identity")
        if any(not key for key in (*row.parents, *row.fingerprints)) or any(
            not k or not v for k, v in row.failures
        ):
            raise ValueError("Empty lineage, observation or evidence key")
        for rev in row.revisions:
            if not rev:
                raise ValueError("Missing revision")
            owner = owners.setdefault(rev, row)
            if owner.family != row.family:
                ancestry.join(owner.family, row.family)
                edges.append((owner.task, row.task, "ancestry"))
        features[row.task] = _features(row)
    for a, b in combinations(features, 2):
        reason = _match(features[a], features[b])
        if reason:
            content.join(a, b)
            edges.append((a, b, reason))
    family_roles = defaultdict(set)
    groups = defaultdict(list)
    for row in rows:
        family_roles[ancestry.find(row.family)].add(roles[row.role])
        groups[content.find(row.task)].append(row)
    quarantined = []
    components = {}
    for first, members in groups.items():
        tasks = [r.task for r in members]
        component = digest(["component", first, tasks])
        components.update(dict.fromkeys(tasks, component))
        group_roles = set().union(*(family_roles[ancestry.find(r.family)] for r in members))
        if len(group_roles) > 1 or "legacy" in group_roles:
            quarantined.extend(tasks)
    return Clusters(components, tuple(sorted(quarantined)), tuple(sorted(edges)))


def cells(families):
    if len(families) != 10 or len(set(families)) != 10 or not all(families):
        raise ValueError("Need ten independent families in locked order")
    seats = [(5, 5, 8)] * 5 + [(2, 3, 5)] * 3 + [(7, 5, 3), (7, 6, 2)]
    return tuple(
        (f, o, n)
        for f, ns in zip(families, seats, strict=True)
        for o, n in zip("HBD", ns, strict=True)
    )


def main_assignment(candidates, families, unsupported, *, limit=2_000_000):
    """Consume prefiltered, reviewed representatives and generic-onboarding family IDs."""
    slots = cells(families)
    new = tuple(f for f in families if f in unsupported)
    if len(new) < 3:
        return Assignment((), "HOLD", 0)
    floors = Floors(30, 5, new[:2], 20, 30, 15, 10)
    return assign(candidates, slots, floors, limit=limit)


def _matching(options):
    # Exact augmenting paths detect scarcity across cells even when each has enough edges.
    match = {}

    def place(i, seen):
        for key in options[i]:
            if key in seen:
                continue
            seen.add(key)
            if key not in match or place(match[key], seen):
                match[key] = i
                return True
        return False

    return all(place(i, set()) for i in sorted(range(len(options)), key=lambda i: len(options[i])))


def assign(candidates, slots, floors: Floors, *, limit=2_000_000) -> Assignment:
    """Lexicographic constrained search. A proof timeout never returns an incumbent."""
    seats = [(f, o) for f, o, n in slots for _ in range(n)]
    if not seats or not 0 < limit <= 2_000_000:
        raise ValueError("Empty assignment or invalid search bound")
    ids = set()
    pools = {k: [] for k in seats}
    for row in sorted(candidates, key=lambda c: c.task):
        if (
            row.task in ids
            or not row.task
            or not row.mechanism
            or not row.component
            or not set(row.capabilities).issubset(_RULES)
            or (row.family, row.origin) not in pools
            or (row.feature and row.origin != "H")
            or not all(type(x) is bool for x in (row.feature, row.stateful, row.new))
        ):
            raise ValueError("Invalid candidate identity or tags")
        ids.add(row.task)
        pools[row.family, row.origin].append(row)
    chosen = []
    used = set()
    visited = 0
    size = len(seats)

    def possible(pool):
        all_rows = chosen + pool
        counts = Counter(c.mechanism for c in chosen)
        remaining = size - len(chosen)
        return (
            len({c.mechanism for c in all_rows}) >= floors.mechanisms
            and len({c.mechanism for c in all_rows if c.new and c.family in floors.new_families})
            >= floors.new
            and sum(c.stateful for c in all_rows) >= floors.stateful
            and sum(c.feature for c in all_rows) >= floors.feature
            and len({tag for c in all_rows for tag in c.capabilities}) >= floors.capabilities
            and size**2 >= floors.effective * (sum(n * n for n in counts.values()) + remaining)
        )

    def search(i):
        nonlocal visited
        if visited >= limit:
            raise TimeoutError
        visited += 1
        if i == size:
            return possible([])
        current = seats[i]
        after = chosen[-1].task if i and seats[i - 1] == current else ""
        available = {
            k: [c for c in pools[k] if c.component not in used and (k != current or c.task > after)]
            for k in dict.fromkeys(seats[i:])
        }
        if not possible([c for options in available.values() for c in options]):
            return False
        edges = {
            k: tuple(dict.fromkeys(c.component for c in opts)) for k, opts in available.items()
        }
        if not _matching([edges[k] for k in seats[i:]]):
            return False
        for candidate in available[current]:
            chosen.append(candidate)
            used.add(candidate.component)
            if search(i + 1):
                return True
            chosen.pop()
            used.remove(candidate.component)
        return False

    try:
        if search(0):
            return Assignment(tuple(c.task for c in chosen), "ACCEPT", visited)
    except TimeoutError:
        return Assignment((), "BLOCKED", visited)
    return Assignment((), "HOLD", visited)
