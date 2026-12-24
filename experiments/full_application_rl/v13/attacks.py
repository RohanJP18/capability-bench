"""Index-only public attacks. No execution and no access to the evaluator."""

import ast
import json
import posixpath
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from fractions import Fraction
from hashlib import sha256
from typing import NamedTuple
from weakref import WeakKeyDictionary

from . import records

FREQUENCY = ("longest", "first", "last", "shortest")
RULES = (*FREQUENCY, "nearest", "noop")
_NAME_ONLY = object()
type Edit = tuple[str, str, str]


class Query(NamedTuple):
    task: str
    repo: str
    lineage: str
    ticket: str
    functions: dict[str, str]


class Reference(NamedTuple):
    task: str
    role: str
    repo: str
    lineage: str
    ticket: str
    edits: tuple[Edit, ...]


class Hints(NamedTuple):
    ranked: tuple[str, ...]
    blind: bool
    hit1: bool
    hit5: bool
    coverage: int


class Outcome(NamedTuple):
    task: str
    rule: str
    result: str | None


class Lookup(NamedTuple):
    attempted: int
    solved: tuple[str, ...]
    missing: tuple[str, ...]
    passed: bool
    counts: dict[str, int]


def _function_index(tree):
    """Extract disjoint outer functions using the byte offsets reported by CPython."""
    anchors = []
    skeleton = {}
    counts = Counter()
    for path, source in sorted(tree.items()):
        module = ast.parse(source)
        raw = source.encode("utf8")
        # CPython column offsets count UTF-8 bytes. A form feed is not a newline.
        offsets = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", raw))]
        parts = []
        cursor = 0
        stack = [(module, ())]
        occurrences = Counter()
        while stack:
            node, scope = stack.pop()
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if isinstance(node, ast.ClassDef):
                    scope = (*scope, node.name)
                stack.extend((child, scope) for child in reversed(list(ast.iter_child_nodes(node))))
                continue
            qualified = ".".join((*scope, node.name))
            occurrences[qualified] += 1
            counts[node.name] += 1
            first = offsets[node.lineno - 1] + node.col_offset
            last = offsets[node.end_lineno - 1] + node.end_col_offset
            key = f"{path}::{qualified}#{occurrences[qualified]}"
            parts.append((raw[cursor:first], key))
            anchors.append((node.name, key, raw[first:last].decode("utf8")))
            cursor = last
        skeleton[path] = parts, raw[cursor:]
    # Preserve legacy simple names where unique. Overloads and redefinitions
    # retain an ordinal unaffected by line offsets changing in earlier edits.
    index = {name if counts[name] == 1 else key: src for name, key, src in anchors}
    return index, skeleton


def align_functions(starter: dict[str, str], repair: dict[str, str]):
    """Recover one minimal enclosing byte delta per changed function, without imports.

    Reject unrepresentable changes rather than crediting a partial transfer. Extend
    empty/ambiguous originals deterministically to the nearest unique context.
    """
    functions, left = _function_index(starter)
    fixed, right = _function_index(repair)
    if left != right or fixed == functions:
        raise ValueError("Outside function scope or empty edit")
    edits = []
    for name, source in sorted(functions.items()):
        target = fixed[name]
        if source == target:
            continue
        start = end = 0
        shortest = min(len(source), len(target))
        while start < shortest and source[start] == target[start]:
            start += 1
        while end < shortest - start and source[-end - 1] == target[-end - 1]:
            end += 1
        width = 0
        while True:
            i = max(start - width, 0)
            suffix = max(end - width, 0)
            old = source[i : len(source) - suffix]
            if _unique(source, old):
                edits.append((name, old, target[i : len(target) - suffix]))
                break
            width = max(1, 2 * width)
    return functions, tuple(edits)


def _source_markers(tree, detect):
    """Source-only attack on all production files. No target paths inform the scan."""
    markers = {}
    production = False
    for path, source in sorted(tree.items()):
        if records.path_role(path) != "production":
            continue
        production = True
        if hits := detect(source):
            markers[path] = hits
    if not production:
        raise ValueError("Missing production starter")
    return markers


def guard_markers(tree):
    from .mutation import constant_guard_lines

    return _source_markers(tree, constant_guard_lines)


def slice_locations(tree):
    """Keep the public slice offsets separate from the historical lookup outcomes."""
    from .mutation import slice_markers

    return _source_markers(tree, slice_markers)


def _unmarked(tree):
    try:
        return not guard_markers(tree) and not slice_locations(tree)
    except (ValueError, TypeError, SyntaxError, AttributeError, RecursionError):
        return False


def literal_attack(text, tree, targets):
    """Rank exact nonempty source string literals by first appearance in the issue."""
    if not isinstance(tree, dict):
        return Hints((), False, False, False, 0)
    ranked = {}
    eligible = _unmarked(tree)
    for path, source in tree.items():
        try:
            tree_ast = ast.parse(source)
        except (ValueError, TypeError, SyntaxError, RecursionError):
            eligible = False
            continue
        for node in ast.walk(tree_ast):
            if isinstance(node, ast.Constant) and type(node.value) is str and node.value:
                index = text.find(node.value)
                if index >= 0:
                    ranked[path] = min(index, ranked.get(path, index))
    order = tuple(sorted(ranked, key=lambda p: (ranked[p], p)))
    truth = set(targets)
    count = len(truth.intersection(order))
    return Hints(
        order,
        bool(truth) and not count and eligible,
        bool(truth.intersection(order[:1])),
        bool(truth.intersection(order[:5])),
        count,
    )


def _modules(paths):
    """Include possible source-root prefixes without choosing among ambiguous imports."""
    aliases = {}
    for path in paths:
        if path.endswith(".py"):
            parts = unicodedata.normalize("NFKC", path[:-3]).split("/")
            if parts[-1] == "__init__":
                parts.pop()
            for start in range(len(parts)):
                aliases.setdefault(".".join(parts[start:]), set()).add(path)
    return aliases


def _import_hints(text, modules, definitions, identifier):
    """Recognize imports even inside prose. Keep the public order of module names."""
    hints = {}
    dotted = rf"{identifier}(?:[ \t]*\.[ \t]*{identifier})*"
    base_name = rf"(?:\.[ \t]*)*{dotted}|\.+"
    pattern = rf"\b(?:from\s+({base_name})\s+)?import\s+(\([^)]*\)|[^\x60;\n]+)"
    for statement in re.finditer(pattern, text):
        base = "".join((statement[1] or "").split()).lstrip(".")
        matches = []
        unresolved = False
        for item in statement[2].strip("()").split(","):
            token = re.match(rf"\s*({dotted}|\*)", item)
            if not token:
                unresolved |= bool(item.strip())
                continue
            name = "".join(token[1].split())
            module = f"{base}.{name}" if base else name
            paths = modules.get(module) or modules.get(base) or set(definitions.get(name, ()))
            unresolved |= len(paths) != 1 or name == "*"
            if base and module not in modules and base not in modules:
                unresolved = True
            if base and module not in modules and name in definitions:
                # A public definition in a different file may be a re-export.
                # Do not certify blindness when the import target is ambiguous.
                unresolved |= not set(paths).issuperset(definitions[name])
            matches.extend(sorted(paths))
        hints[statement.start()] = matches, unresolved or not matches
    return hints


def _module_hints(text, modules, identifier):
    """Find explicit module mentions and quoted public module aliases in prose."""
    name = rf"({identifier}(?:\.{identifier})*)"
    quote = r"""['"\x60‘’“”]"""
    starts = set()
    prefix = rf"\bmodule\b(?:\s+(?:named|called|is))?[\s:=]+{quote}*{name}"
    for match in re.finditer(prefix, text, re.I):
        starts.add(match.start(1))
    for match in re.finditer(rf"\b{name}{quote}*\s+module\b", text, re.I):
        if match[1] in modules:
            starts.add(match.start(1))
    for match in re.finditer(rf"{quote}{name}{quote}", text):
        if match[1] in modules:
            starts.add(match.start(1))
    # Bare prose such as "the file could not be opened" does not name a file.
    # An explicit or quoted designation is actionable even when unresolvable.
    file_word = r"(?:file(?:\s*name)?|path)"
    for pattern in (
        rf"\b{file_word}\s+(?:named|called|is)\s*[:=]?\s*{quote}*{name}",
        rf"\b{file_word}\s*[:=]?\s*{quote}+{name}",
        rf"\b(?:file\s*name\b(?:\s+is)?|{file_word}\s*[:=])\s*[:=]?\s*{quote}*{name}",
        rf"{quote}{name}{quote}\s+{file_word}\b",
        rf"\b{name}\s+is\s+(?:the\s+)?{file_word}\b",
    ):
        starts.update(m.start(1) for m in re.finditer(pattern, text, re.I))
    for match in re.finditer(rf"\b{name}\s+{file_word}\b", text, re.I):
        if match[1] in modules:
            starts.add(match.start(1))
    return starts


def _path_matches(token, paths):
    """Rank all public file suffix matches. Absolute traces may include a checkout root."""
    # Lexical normalization only. Never open or resolve an issue-supplied path.
    name = re.sub(r"^(?:\.\./)+", "", posixpath.normpath(token).lstrip("/"))

    def matches(path):
        if not token.endswith(".py"):
            path = path.removesuffix(".py")
        return name == path or path.endswith("/" + name) or name.endswith("/" + path)

    return sorted(path for path in paths if matches(path))


def _callable_hints(text, identifier):
    """Explicit callable names need a public definition, not just a module prefix."""
    kind = r"\b(?:method|function|property|attribute)\b"
    quote = r"""['"\x60‘’“”]"""
    name = rf"({identifier}(?:\s*\.\s*{identifier})*)"
    required = set()
    for pattern in (
        rf"{kind}(?:\s+is)?\s*{quote}+{name}",
        rf"{kind}\s*(?:[:=]|\b(?:called|named)\b)\s*{quote}*{name}",
        rf"{quote}{name}{quote}\s+{kind}",
        rf"{kind}(?:\s+is)?\s+({identifier}(?:\s*\.\s*{identifier})+)",
        rf"({identifier}(?:\s*\.\s*{identifier})+)\s+{kind}",
        rf"\b(?:inspect|see|check|debug|call)\s+(?:the\s+)?{kind}\s+(?!(?:named|called|is)\b){name}",
    ):
        required.update(m.start(1) for m in re.finditer(pattern, text, re.I))
    quoted = {m.start(1) for m in re.finditer(rf"{quote}{name}{quote}", text) if "." in m[1]}
    return required, quoted


def _launch_hints(text, modules):
    """Read Python's -m operand lexically. Never run or expand a shell command."""
    launcher = re.compile(
        r"""(?<![\w.-])(?:pythonw?|pypy|py)(?:\d+(?:\.\d+)*)?(?:\.exe)?['"]?(?=[ \t])""", re.I
    )
    word = re.compile(r"""[ \t]+((?:"[^"\n]*"|'[^'\n]*'|\x60[^\x60\n]*\x60|[^\s;|'"()\x60])+)""")
    for command in launcher.finditer(text):
        pos = command.end()
        while token := word.match(text, pos):
            pos = token.end()
            flag = token[1].strip("'\"\x60")
            if flag in ("--", "-") or not flag.startswith("-") or flag.startswith("-c"):
                break
            if flag in ("-X", "-W", "--check-hash-based-pycs"):
                argument = word.match(text, pos)
                if not argument:
                    break
                pos = argument.end()
                continue
            # CPython accepts clustered flags and an attached module operand.
            option = re.fullmatch(r"-[bBdEiIOPqRsSuvx]*m(.*)", flag)
            if not option:
                continue
            operand = option[1]
            if not operand:
                argument = word.match(text, pos)
                operand = argument[1] if argument else ""
            name = operand.rstrip(".,:").strip("'\"\x60")
            paths = set(modules.get(name, ()))
            paths.update(modules.get(name + ".__main__", ()))
            yield command.start(), tuple(sorted(paths))
            break


def _symbol_hints(token, modules, definitions, *, explicit=False, callable_hint=False):
    """Resolve a dotted operand in public module, prefix, then terminal name order."""
    parts = token.split(".")
    ranked = {}
    ambiguous = False
    prefix = ""
    if explicit or len(parts) > 1:
        prefix = token
        while prefix and prefix not in modules:
            prefix = prefix.rpartition(".")[0]
        if explicit and prefix != token:
            ambiguous = True
        if prefix:
            ranked.update(dict.fromkeys(sorted(modules[prefix])))
            ambiguous |= len(modules[prefix]) > 1
    for part in parts[:-1]:
        symbols = definitions.get(part, ())
        ambiguous |= len(symbols) > 1
        ranked.update(dict.fromkeys(sorted(symbols)))
    terminal = set(definitions.get(token, ())) | set(definitions.get(parts[-1], ()))
    if callable_hint:
        ambiguous |= not terminal or bool(prefix and terminal.isdisjoint(modules[prefix]))
    if explicit or len(parts) > 1:
        terminal.update(modules.get(token, ()))
    ranked.update(dict.fromkeys(sorted(terminal)))
    return tuple(ranked), ambiguous or len(terminal) > 1, bool(terminal)


def _public_hints(text: str, definitions: dict[str, tuple[str, ...]], *, public_paths=()):
    """Rank only names and paths in the public definition index."""
    # Python normalizes identifier spelling with NFKC. Build the start and
    # continuation classes from characters present, using Python's own rules
    # (regex \w excludes combining marks and middle-dot continuations).
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\\\r?\n", "", text)
    chars = sorted({c for c in text if not c.isascii()})
    first = "[A-Za-z_" + re.escape("".join(c for c in chars if c.isidentifier())) + "]"
    rest = "[A-Za-z0-9_" + re.escape("".join(c for c in chars if ("a" + c).isidentifier())) + "]"
    identifier = first + rest + "*"
    aliases = defaultdict(set)
    for name, names in definitions.items():
        aliases[unicodedata.normalize("NFKC", name)].update(names)
    definitions = aliases
    paths = {path for path in public_paths if type(path) is str}
    paths.update(*definitions.values())
    modules = _modules(paths)
    imports = _import_hints(text, modules, definitions, identifier)
    mentions = _module_hints(text, modules, identifier)
    callables, quoted = _callable_hints(text, identifier)
    assignments = {m.end() for m in re.finditer(r"=\s*", text)}
    launches = _launch_hints(text, modules)
    launch = next(launches, None)
    file_starts = {
        m.end() for m in re.finditer(r"""\b(?:file|path)\b\s*(?:[:=]\s*)?['"\x60]?""", text, re.I)
    }
    line_hint = re.compile(r"""['"\x60]?\s*(?::\s*\d+|(?:,\s*)?line\s+\d+\b)""", re.I)
    ranked = {}
    unresolved = False
    pattern = (
        r"(?:(?:[A-Za-z]:)?[/\\]+)?(?:[\w.-]+[/\\]+)+[\w.-]*\w"
        rf"|[\w.-]+\.py\b|{identifier}(?:\s*(?:#[^\n]*\n\s*)?\.\s*(?:#[^\n]*\n\s*)?{identifier})*"
    )
    for match in re.finditer(pattern, text):
        if launch and match.start() <= launch[0] < match.end():
            ranked.update(dict.fromkeys(launch[1]))
            unresolved |= len(launch[1]) != 1
            launch = next(launches, None)
            continue
        if match.start() in imports:
            imported, ambiguous = imports[match.start()]
            unresolved |= ambiguous
            for path in imported:
                ranked.setdefault(path, None)
        token = re.sub(r"[/\\]+", "/", match[0])
        location = bool(line_hint.match(text, match.end()))
        file_hint = match.start() in file_starts
        module = match.start() in mentions
        call = text[match.end() :].lstrip().startswith("(")
        if token.endswith(".py") or "/" in token:
            matches = _path_matches(token, paths)
            # A Python attribute can itself be spelled 'py'. Suffix-based
            # file matching must not consume an expression like obj.price/b.py().
            expression = call or match.start() in assignments or bool(re.search(r"\w\.\w+/", token))
            explicit = (
                location
                or module
                or file_hint
                or (token.endswith(".py") and not expression)
                or token.startswith(("./", "../"))
            )
            unresolved |= len(matches) > 1 or (
                not matches and (explicit or token.startswith("/") or token.endswith(".py"))
            )
            if not explicit:
                # A suffix match such as size.py must not swallow the left
                # operand in batch.score/size(). Preserve both interpretations.
                operands = set()
                found = False
                for part in re.findall(rf"{identifier}(?:\.{identifier})*", token):
                    symbols, ambiguous, found = _symbol_hints(part, modules, definitions)
                    unresolved |= ambiguous
                    operands.update(symbols)
                    ranked.update(dict.fromkeys(symbols))
                unresolved |= bool(matches and operands and set(matches) != operands)
                unresolved |= call and not found
            ranked.update(dict.fromkeys(matches))
        else:
            token = re.sub(r"#[^\n]*\n|\s+", "", token)
            module |= file_hint and token in modules
            matches, ambiguous, found = _symbol_hints(
                token,
                modules,
                definitions,
                explicit=location or module,
                callable_hint=match.start() in callables,
            )
            ranked.update(dict.fromkeys(matches))
            unresolved |= ambiguous or ((call or match.start() in quoted) and not found)
    return tuple(ranked), unresolved


def name_attack(
    text: str,
    definitions: dict[str, tuple[str, ...]],
    targets: tuple[str, ...],
    *,
    starter=_NAME_ONLY,
) -> Hints:
    """Name-only diagnostic unless the host supplies the public starter for marker checks."""
    order, unresolved = _public_hints(
        text, definitions, public_paths=starter if isinstance(starter, dict) else ()
    )
    truth = set(targets)
    count = len(truth.intersection(order))
    return Hints(
        order,
        bool(truth)
        and not unresolved
        and not count
        and (starter is _NAME_ONLY or _unmarked(starter)),
        bool(truth.intersection(order[:1])),
        bool(truth.intersection(order[:5])),
        count,
    )


def _similarity(a, b):
    def five(text):
        words = re.findall(r"\w+", text.lower())
        return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}

    x, y = five(a), five(b)
    return Fraction(len(x & y), len(x | y) or 1)


def _unique(source, old):
    return bool(old) and source.find(old) >= 0 and source.find(old) == source.rfind(old)


def _short_name(anchor):
    if "::" not in anchor:
        return anchor
    return anchor.rsplit("::", 1)[1].rsplit("#", 1)[0].rsplit(".", 1)[-1]


def _frequency_index(query, refs):
    """Resolve each edit independently. Never guess among duplicate matching anchors."""
    candidates = defaultdict(list)
    for key in query.functions:
        candidates[_short_name(key)].append(key)
    result = defaultdict(Counter)
    for ref in refs:
        if ref.repo != query.repo:
            continue
        for name, old, new in ref.edits:
            possible = (name,) if name in query.functions else candidates[_short_name(name)]
            hits = [key for key in possible if _unique(query.functions[key], old)]
            if len(hits) == 1:
                key = hits[0]
                result[key][(key, old, new)] += 1
    return result


class _Registration:
    """Opaque handle issued by the local host, never deserialized from task data."""

    __slots__ = ("__weakref__",)


_registered = WeakKeyDictionary()


def register_projections(rows, clusters):
    """Rebuild exact G3 query and training membership from pinned public snapshots.

    This checks static projection identities and the supplied cohort's leakage graph.
    It supplies neither a screen verdict nor proof that a cohort is complete.
    """
    from . import benchmark, mutation, partition

    rows = tuple(rows)
    roles = dict(records.roster())
    groups = defaultdict(list)
    for row in rows:
        if (
            type(row) is not partition.Content
            or row.role not in ("train", "dev")
            or roles.get(row.family) != row.role
        ):
            raise ValueError("Unregistered projection origin or role")
        groups[row.family].append(row)
    if type(clusters) is not partition.Clusters or clusters != partition.cluster(rows):
        raise ValueError("Stale projection membership")
    queries, references = {}, set()
    for origin, members in groups.items():
        _, files = benchmark._source(origin)
        registered = {
            partition.Content(
                variant["id"],
                origin,
                roles[origin],
                sources=(variant["code"],),
                repairs=((variant["code"], unit["code"]),),
                parents=(unit["id"],),
            )
            for unit in mutation.projections(files)
            for variant in unit["variants"]
        }
        for row in members:
            if row not in registered or row.task in queries:
                raise ValueError("Foreign or duplicate projection")
            ((before, after),) = row.repairs
            funcs, edits = align_functions({"f.py": before}, {"f.py": after})
            (name,) = funcs
            component = clusters.components[row.task]
            query = Query(row.task, origin, component, "", funcs)
            queries[row.task] = records.digest(query), records.digest({name: after})
            if row.role == "train" and row.task not in clusters.quarantined:
                references.add(Reference(row.task, "train", origin, component, "", edits))
    token = _Registration()
    _registered[token] = queries, frozenset(references)
    return token


def _checked(query, index, trusted, lineage_out, *, final=None):
    if lineage_out is not True:
        raise ValueError("Registered projections require lineage exclusion")
    if type(trusted) is not _Registration or trusted not in _registered:
        raise ValueError("Host projection registration required")
    queries, eligible = _registered[trusted]
    # Consume the input iterable before checking mutable public source maps.
    refs = tuple(index)
    if len(refs) != len(eligible) or any(type(ref) is not Reference for ref in refs):
        raise ValueError("Incomplete or unknown reference index")
    try:
        if frozenset(refs) != eligible:
            raise ValueError("Unregistered reference")
    except TypeError as exc:
        raise ValueError("Malformed reference") from exc
    if type(query) is not Query or query.task not in queries or type(query.functions) is not dict:
        raise ValueError("Unknown projection query")
    public, answer = queries[query.task]
    query = query._replace(functions=query.functions.copy())
    if final is not None:
        if type(final) is not dict:
            raise ValueError("Invalid answer tree")
        final = final.copy()
    if records.digest(query) != public or (final is not None and records.digest(final) != answer):
        raise ValueError("Foreign query or answer")
    return query, eligible, final


def predict(q: Query, index: Iterable[Reference], *, lineage_out: bool = True, trusted=None):
    """Run public V13 proposals only on an exactly registered training index."""
    query, refs, _ = _checked(q, index, trusted, lineage_out)
    return _predict(query, refs)


def _predict(
    q: Query, index: Iterable[Reference], *, lineage_out: bool = True
) -> dict[str, tuple[Edit, ...]]:
    """Order candidates by locked ID. The evaluator retains answers and executes proposals."""
    refs = sorted(index, key=lambda r: r.task)
    if len({r.task for r in refs}) != len(refs):
        raise ValueError("Duplicate training reference")
    if any(r.role != "train" or not r.lineage for r in refs) or not q.lineage:
        raise ValueError("Only training index with resolved lineages allowed")
    refs = [r for r in refs if r.task != q.task and (not lineage_out or q.lineage != r.lineage)]
    edits = {k: [] for k in RULES}
    for _name, counts in sorted(_frequency_index(q, refs).items()):
        top = max(counts.values())
        ties = [e for e, c in counts.items() if c == top]
        edits["first"].append(ties[0])
        edits["last"].append(ties[-1])
        edits["longest"].append(max(ties, key=lambda e: len(e[1])))
        edits["shortest"].append(min(ties, key=lambda e: len(e[1])))
    if refs:
        nearest = max(refs, key=lambda r: _similarity(q.ticket, r.ticket))
        for _, old, new in nearest.edits:
            matches = [name for name, source in q.functions.items() if old and old in source]
            if len(matches) == 1 and _unique(q.functions[matches[0]], old):
                edits["nearest"].append((matches[0], old, new))
    return {k: tuple(v) for k, v in edits.items()}


def evaluate(
    query: Query,
    index: Iterable[Reference],
    final_functions: dict[str, str],
    judge,
    *,
    lineage_out: bool = True,
    trusted=None,
):
    query, refs, target = _checked(query, index, trusted, lineage_out, final=final_functions)
    return _evaluate(query, refs, target, judge)


def _evaluate(
    query: Query,
    index: Iterable[Reference],
    final_functions: dict[str, str],
    judge,
    *,
    lineage_out: bool = True,
) -> tuple[Outcome, ...]:
    """Private evaluator. Judge resolves fresh grade receipts outside this module.

    Reconstruct edits against the public starter. Compare the final function bytes,
    not the choice of operation sequence. Keep exact hits even on a missing verdict.
    """
    guesses = _predict(query, index, lineage_out=lineage_out)
    if not final_functions or final_functions == query.functions:
        raise ValueError("Missing or empty registered repair")
    outcomes = []
    for rule, edits in guesses.items():
        if not edits and rule != "noop":
            outcomes.append(Outcome(query.task, rule, "no_match"))
            continue
        workspace = query.functions.copy()
        result = "apply_failed"
        for name, old, new in edits:
            if not _unique(workspace[name], old):
                break
            workspace[name] = workspace[name].replace(old, new, 1)
        else:
            exact = workspace == final_functions
            score = judge(query.task, edits)
            if type(score) is not int or score not in (0, 1) or (exact and score == 0):
                result = "exact_unknown" if exact else "unknown"
            elif exact:
                result = "exact"
            else:
                result = "pass" if score else "fail"
        outcomes.append(Outcome(query.task, rule, result))
    return tuple(outcomes)


def v12_audit(lines: Iterable[str]) -> dict:
    """Frozen legacy A3. Only exact reconstruction, with no executable credit."""
    refs, queries = [], []
    for row in sorted(map(json.loads, lines), key=lambda r: r["task_id"]):
        task = row["task_id"]
        prompt, answer = row["messages"]
        view = json.loads(prompt["content"].split("\n", 1)[1])
        queries.append(Query(task, view["repository"], task, "", view["source"]))
        refs.append(
            Reference(
                task,
                "train",
                view["repository"],
                task,
                "",
                tuple(map(tuple, json.loads(answer["content"]))),
            )
        )
    hits = {k: [] for k in FREQUENCY}
    for query, ref in zip(queries, refs, strict=True):
        guesses = _predict(query, refs)
        for key in FREQUENCY:
            if guesses[key] == ref.edits:
                hits[key].append(query.task)
    data = json.dumps(hits["longest"], separators=(",", ":")).encode()
    return {
        "attempted": len(refs),
        "longest_hash": sha256(data).hexdigest(),
        "union": len(set().union(*hits.values())),
        **{k: len(v) for k, v in hits.items()},
    }


def lookup_gate(
    query_ids: Iterable[str], outcomes: Iterable[Outcome], *, final: bool = False
) -> Lookup:
    ids = tuple(query_ids)
    expected = {(q, r) for q in ids for r in RULES}
    errors = set()
    if len(set(ids)) != len(ids):
        errors.add("duplicate query")
    if not all(type(q) is str and q for q in ids):
        errors.add("invalid query")
    solved = set()
    counts = Counter()
    for q, rule, result in outcomes:
        key = (q, rule)
        if key not in expected:
            errors.add(f"unexpected or duplicate {q}/{rule}")
            continue
        expected.remove(key)
        if type(result) is not str:
            result = "unknown"
        counts[rule + "/" + result] += 1
        if rule == "noop" and result != "fail":
            errors.add(f"missing starter rejection {q}")
        if result in {"exact", "pass", "exact_unknown"}:
            solved.add(q)
            if result == "exact_unknown":
                errors.add(f"incomplete {q}/{rule}")
        elif result not in {"fail", "no_match", "apply_failed"}:
            errors.add(f"incomplete {q}/{rule}")
    errors.update(f"missing {q}/{r}" for q, r in expected)
    passed = bool(ids) and not errors and 100 * len(solved) <= (0 if final else 5 * len(ids))
    return Lookup(len(ids), tuple(sorted(solved)), tuple(sorted(errors)), passed, dict(counts))
