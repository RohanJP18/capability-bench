"""Reversible, byte-exact extraction at statement boundaries."""

import ast
from collections import defaultdict
from itertools import combinations as pairs
from itertools import islice

from . import digest, require

_MISSING = b"raise NotImplementedError()"


def _generator(body):
    """Only yield in the implementation's own lexical scope marks it lazy."""
    for node in body:
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return True
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            if _generator(ast.iter_child_nodes(node)):
                return True
    return False


def omission(lazy):
    # An unreachable yield preserves generator construction and defers the
    # deliberate exception until consumption, even for a single-line definition.
    return _MISSING + (b"; yield" if lazy else b"")


def _startup_calls(node):
    """Call targets reachable while defining the module, including argument defaults."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        children = [node.args, *node.decorator_list]
    elif isinstance(node, ast.Lambda):
        children = [node.args]
    else:
        children = ast.iter_child_nodes(node)
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name):
            yield node.func.id
        elif isinstance(node.func, ast.Attribute):
            yield node.func.attr
    for child in children:
        yield from _startup_calls(child)


def _bodies(tree, edition):
    for name, raw in sorted(tree.items()):
        if not name.endswith(".py"):
            continue
        try:
            text = raw.decode("utf-8")
            parsed = ast.parse(text)
        except (UnicodeError, ValueError, SyntaxError):
            continue
        startup = set(_startup_calls(parsed))
        pending = list(startup)
        definitions = defaultdict(list)
        for item in ast.walk(parsed):
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions[item.name].append(item)
        while pending:
            for item in definitions.get(pending.pop(), ()):
                for stmt in item.body:
                    children = set(_startup_calls(stmt)) - startup
                    pending.extend(children)
                    startup.update(children)
        starts = [0]
        for line in raw.splitlines(keepends=True):
            starts.append(starts[-1] + len(line))
        for cls in [parsed] + [c for c in parsed.body if isinstance(c, ast.ClassDef)]:
            for fn in cls.body:
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                qual = fn.name if cls is parsed else cls.name + "." + fn.name
                line = min([fn.lineno] + [d.lineno for d in fn.decorator_list])
                identifier = f"{name}:{line}:{qual}"
                if edition == 1 and any(
                    isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(fn)
                ):
                    continue
                lazy = _generator(fn.body)
                if lazy and isinstance(fn, ast.AsyncFunctionDef):
                    continue
                if fn.name in startup:
                    continue
                if fn.name.startswith("__") and fn.name.endswith("__"):
                    continue
                body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
                if not body:
                    continue
                decisions = sum(
                    isinstance(
                        n,
                        (
                            ast.If,
                            ast.For,
                            ast.While,
                            ast.IfExp,
                            ast.ExceptHandler,
                            ast.comprehension,
                            ast.BoolOp,
                            ast.Match,
                        ),
                    )
                    for n in ast.walk(fn)
                )
                sections = [body]
                for stmt in fn.body:
                    if isinstance(stmt, ast.If):
                        sections.extend(s for s in (stmt.body, stmt.orelse) if s)
                for i, part in enumerate(sections[:1] if lazy else sections):
                    a, b = part[0], part[-1]
                    start = starts[a.lineno - 1] + a.col_offset
                    end = starts[b.end_lineno - 1] + b.end_col_offset
                    yield (
                        identifier,
                        dict(
                            path=name,
                            name=qual,
                            line=fn.lineno,
                            start=start,
                            end=end,
                            decisions=decisions,
                            first=a.lineno,
                            last=b.end_lineno,
                            branch=bool(i),
                            **({"generator": True} if lazy else {}),
                            sha=digest(raw),
                        ),
                    )


def index_tree(tree, *, edition=2):
    # Recompute older neighbor probes against the exact set of removable bodies.
    require(type(edition) is int and edition in (1, 2), "unknown index edition")
    result = defaultdict(list)
    for k, span in _bodies(tree, edition):
        result[k].append(span)
    return result


def _candidate(files, spans):
    starter = files.copy()
    patches = []
    for span in sorted(spans, key=lambda s: (s["path"], -s["start"])):
        path, start, end = span["path"], span["start"], span["end"]
        raw = starter[path]
        require(digest(files[path]) == span["sha"], "source drift")
        marker = omission(span.get("generator", False))
        patches.append((path, start, raw[start:end], marker))
        starter[path] = raw[:start] + marker + raw[end:]
    for path in {s["path"] for s in spans}:
        compile(starter[path], path, "exec", ast.PyCF_ONLY_AST)
    case = dict(starter=starter, spans=spans, inverse=patches)
    require(restore(case) == files, "failed inversion")
    return case


def restore(case):
    files = case["starter"].copy()
    for path, start, old, marker in reversed(case["inverse"]):
        raw = files[path]
        require(raw[start : start + len(marker)] == marker, "unexpected starter")
        files[path] = raw[:start] + old + raw[start + len(marker) :]
    return files


def cuts(seed, tree, graph):
    symbols = graph["bodies"] if "bodies" in graph else index_tree(tree)
    complete = [x for k in seed["exclusive"] for x in symbols.get(k, []) if not x["branch"]]
    complete.sort(key=lambda x: (-x["last"] + x["first"], x["path"], x["start"]))
    choices = []
    if len(complete) > 1:
        choices.append(complete[:12])
    choices.extend([x] for x in complete)
    for k in seed["shared"]:
        lines = graph["lines"][k]
        inside = set().union(*(v for g, v in lines.items() if g in seed["groups"]))
        outside = set().union(*(v for g, v in lines.items() if g not in seed["groups"]))
        for span in symbols.get(k, []):
            spanlines = range(span["first"], span["last"] + 1)
            if (
                span["branch"]
                and inside.intersection(spanlines)
                and not outside.intersection(spanlines)
            ):
                choices.append([span])
    for group in choices[:8]:
        try:
            yield _candidate(tree, group)
        except (ValueError, SyntaxError):
            continue


def check_cut(before, after, restored):
    require(
        before["code"] == restored["code"] == 0 and after["code"] == 1,
        "expected behavioral failure",
    )
    require(
        before["tests"] == after["tests"] == restored["tests"]
        and before["skipped"] == after["skipped"] == restored["skipped"]
        and before["passed"] == restored["passed"]
        and after["failed"]
        and sorted(after["passed"] + after["failed"]) == before["passed"],
        "inventory drift",
    )
    for n in after["failed"]:
        phase, reason = after["errors"][n]
        require(
            phase == "call"
            and any(
                s in reason
                for s in (
                    "AssertionError",
                    "assert ",
                    "NotImplementedError",
                    "Failed: DID NOT RAISE",
                )
            ),
            "unsupported failure",
        )
    return after["failed"]


def render_examples(doc):
    """Normalize obsolete Python 2 Unicode repr only on doctest output tokens."""
    import io
    import tokenize

    parts = doc.splitlines(keepends=True)
    for pos, line in enumerate(parts):
        if not pos or not parts[pos - 1].lstrip().startswith((">>>", "...")):
            continue
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(line).readline))
        except (tokenize.TokenError, IndentationError):
            continue
        for token in reversed(tokens):
            if token.type == tokenize.STRING and token.string[:1].lower() == "u":
                i = token.start[1]
                if ast.literal_eval(token.string) == ast.literal_eval(token.string[1:]):
                    line = line[:i] + line[i + 1 :]
        parts[pos] = line
    return "".join(parts)


def documented(tree, spans):
    """Conservative public API fallback. Only upstream public examples are projected."""
    import doctest

    from . import key

    examples = []
    clauses = []
    for span in spans:
        path, name = span["path"], span["name"]
        module = (
            path.removeprefix("src/")
            .removesuffix(".py")
            .replace("/", ".")
            .removesuffix(".__init__")
        )
        require(all(x.isidentifier() for x in module.split(".")), "non-importable module")
        require(
            not span["branch"] and all(not x.startswith("_") for x in name.split(".")),
            "private interface",
        )
        fn = next(
            (
                n
                for n in ast.walk(ast.parse(tree[path]))
                if isinstance(n, ast.FunctionDef)
                and n.lineno == span["line"]
                and n.name == name.split(".")[-1]
            ),
            None,
        )
        require(fn is not None, "undocumented code")
        doc = render_examples(ast.get_docstring(fn) or "")
        require(
            ">>>" in doc
            and len(doc) <= 4096
            and "test_" not in doc
            and "def " not in doc
            and "return " not in doc.lower().partition(">>>")[2],
            "unsupported documentation",
        )
        seq = doctest.DocTestParser().get_examples(doc)
        require(
            seq
            and any(ex.want for ex in seq)
            and any(fn.name in ex.source for ex in seq)
            and not any(ex.options for ex in seq),
            "missing example",
        )
        brief = " ".join(doc.partition(">>>")[0].split()).split(".. doctest")[0].strip()
        require(len(brief.split()) >= 4, "missing public requirement")
        examples.append(dict(module=module, name=name, doc=doc))
        clauses.append(
            dict(
                id=key("h8/v1/doc", [module, name, doc]),
                api=name,
                clause=brief,
                example=seq[0].source.strip(),
            )
        )
    body = "\n\n".join(f"{i}. {s['name']}\n{s['doc']}" for i, s in enumerate(examples, 1))
    return dict(
        prompt="Implement the documented behavior below. Preserve all "
        "existing public interfaces, including return types, defaults and error behavior. "
        "Keep unrelated behavior intact.\n\n" + body,
        requirements=clauses,
        examples=examples,
    )


def interaction_graph(selected, observed):
    """Walk calls within one test invocation. Separate parameter values never join."""
    neighbors = defaultdict(set)
    for edges in observed.values():
        calls = defaultdict(set)
        for a, b in edges:
            calls[a].add(b)
        for start in selected & calls.keys():
            visited = {start}
            frontier = calls[start] - visited
            for _ in range(4):
                if not frontier:
                    break
                visited.update(frontier)
                next_level = set()
                for end in frontier:
                    if end in selected:
                        neighbors[start].add(end)
                        neighbors[end].add(start)
                    else:
                        next_level.update(calls.get(end, ()))
                frontier = next_level - visited
    return neighbors


def joint_groups(names, observed, *, subsets=False):
    """Find a public combining operation and its callees in the very same test."""
    combinations = set()
    for edges in observed.values():
        nested = defaultdict(set)
        for a, b in edges:
            if a != b and a in names and b in names:
                nested[a].add(b)
        for caller, others in nested.items():
            if not 2 <= len(others) < 12:
                continue
            combinations.add(tuple(sorted(others | {caller})))
            if subsets and len(others) > 2:
                for a, b in islice(pairs(sorted(others), 2), 7):
                    combinations.add(tuple(sorted((caller, a, b))))
    yield from sorted(combinations, key=lambda group: (-len(group), group))


def nested_groups(names, observed):
    """Two composition points must occur together within a single test invocation."""
    groups = set()
    for edges in observed.values():
        calls = defaultdict(set)
        for a, b in edges:
            if a != b and a in names and b in names:
                calls[a].add(b)
        for parent, children in calls.items():
            if len(children) < 2 or len(children) >= 12:
                continue
            for child in children:
                grandchildren = calls.get(child, set())
                if parent in grandchildren or len(grandchildren) < 2:
                    continue
                members = {parent} | children | grandchildren
                if 4 <= len(members) <= 12:
                    groups.add(tuple(sorted(members)))
    yield from sorted(groups, key=lambda g: (-len(g), g))


def documented_groups(index, tree, *, nested=False, by_test=None):
    """Discover behavior groups through witnessed calls between documented APIs."""
    bodies = index["bodies"] if "bodies" in index else index_tree(tree)
    selected = {}
    for name, spans in sorted(bodies.items()):
        users = index["users"].get(name, set())
        if not users or "@fixture" in users or users & index.get("blocked", set()):
            continue
        try:
            documented(tree, spans[:1])
        except (SyntaxError, ValueError):
            continue
        selected[name] = spans[0]
    seen = set()
    propose = nested_groups if nested else joint_groups
    operations = set(selected)
    if by_test is None:
        groups = propose(operations, index["observed"])
    else:
        # Do not let a seed that only exercised an unrelated component
        # nominate an interaction observed outside its admitted prefix.
        witnesses = defaultdict(set)
        for test in sorted(index["observed"].keys() & by_test.keys()):
            observed = {test: index["observed"][test]}
            found = (
                nested_groups(operations, observed)
                if nested
                else joint_groups(operations, observed, subsets=True)
            )
            for group in found:
                witnesses[group].add(by_test[test])
        groups = sorted(witnesses, key=lambda group: (-len(group), group))
    for names in groups:
        seen.add(names)
        spans = [selected[n] for n in names]
        affected = set().union(*(index["users"][n] for n in names))
        targets = sorted(node for g in affected for node in index["groups"][g])
        cut = _candidate(tree, spans)
        if by_test is not None:
            cut["seed"] = min(witnesses[names])
        yield targets, cut, documented(tree, spans)
    if nested or by_test is not None:
        return
    selected = {k: s for k, s in selected.items() if s["decisions"] >= 2}
    neighbors = interaction_graph(set(selected), index["observed"])
    # Rank independently of solver data. A thin wrapper provides context, not a task.
    for start in sorted(selected, key=lambda n: (-len(neighbors[n]), -selected[n]["decisions"], n)):
        frontier = [start]
        nodes = []
        while frontier and len(nodes) < 12:
            n = frontier.pop(0)
            if n in nodes:
                continue
            nodes.append(n)
            frontier.extend(sorted(neighbors[n] - set(nodes)))
        for count in sorted({1, min(3, len(nodes)), len(nodes)}, reverse=True):
            names = tuple(sorted(nodes[:count]))
            if names in seen:
                continue
            seen.add(names)
            spans = [selected[n] for n in names]
            affected = set().union(*(index["users"][n] for n in names))
            targets = sorted(node for g in affected for node in index["groups"][g])
            yield targets, _candidate(tree, spans), documented(tree, spans)
