"""Reconstruct the dependency-group resolver history with a separate functional resolver."""

import ast

from tools import lg3_h_environment

from . import h7_projection, h7_series, key, require

IDS = (2306, 1625, 1502)
ORIGIN = "pypa/packaging"
TARGET = "src/packaging/dependency_groups.py"
SUITE = "tests/test_dependency_groups.py"
NODES = (
    (
        "test_empty_group",
        "test_str_list_group",
        "test_single_include_group",
        "test_no_such_group_name",
        "test_cyclic_include_self",
        "test_diamond_shaped_dependencies_result_in_one_error",
        "test_error_in_later_sibling_include_is_collected",
    ),
    ("test_cycle_error_uses_path_of_current_resolve_call",),
    (
        "test_malformed_group_does_not_hide_included_group_errors",
        "test_malformed_group_does_not_hide_include_cycle",
    ),
)


def choose(stage):
    require(stage in (1, 2, 3), "unknown stage")
    return [SUITE + "::" + node for group in NODES[:stage] for node in group]


def augment(prior, before, after, names):
    require(prior == before, "intervening native edit")

    def nodes(src):
        found = {}
        for item in ast.parse(src).body:
            if isinstance(item, ast.FunctionDef) and item.name in names:
                require(item.name not in found, "duplicate test")
                found[item.name] = ast.dump(item)
        require(set(names) == found.keys(), "missing selected tests")
        return found

    require(nodes(after) == nodes(prior), "different checks")
    return after


_REQUESTS = (
    "In the dependency-group resolver, collect failures from every reachable sibling branch "
    "even if an earlier sibling was malformed. A bad group reached repeatedly through a "
    "diamond contributes its errors only once per request. Continue in declaration order. "
    "Keep duplicate requirements on successful branches, normalize include names, and "
    "preserve the public exceptions and ordered results.",
    "Make repeated resolve calls independent. Cycle reports must use the current request "
    "and the current back edge, even after an earlier failure from a different root. "
    "Preserve the existing diagnostic format. Keep cached complete successes reusable "
    "without revalidating them and avoid caching partial resolutions.",
    "A malformed group may itself contain valid includes. Visit them too, so missing "
    "children, invalid nested requirements and cycles can all be reported with local "
    "errors. Never cache an incomplete parse. Keep the lookup API compatible.",
)
_COMMON = """from packaging.dependency_groups import DependencyGroupResolver
from packaging.errors import ExceptionGroup

def ref(name):
    return {"include-group":name}

def errors(resolver,name):
    try:
        resolver.resolve(name)
    except ExceptionGroup as group:
        return [str(e) for e in group.exceptions]
    raise AssertionError("expected resolution to fail")

def branches():
    graph={"entry":[ref("bad"),ref("branch")],"branch":[ref("bad"),ref("next")],
           "bad":["!!! invalid"],"next":["bad ? ?"]}
    messages=errors(DependencyGroupResolver(graph),"entry")
    assert len(messages)==2 and "!!! invalid" in messages[0] and "bad ? ?" in messages[1]

def cycle(prefix="x"):
    a,b=prefix+"a",prefix+"b"
    resolver=DependencyGroupResolver({a:[ref(b)],b:[ref(a)]})
    errors(resolver,a)
    second=errors(resolver,b)
    assert len(second)==1 and f"while resolving {b}: {b} -> {a}, {a} -> {b}" in second[0]

def malformed():
    resolver=DependencyGroupResolver({"start":[{},ref("ghost"),ref("start")]})
    assert len(errors(resolver,"start"))==3
"""
_CHECKS = (
    """def test_feature():
    branches()
def test_edge():
    r=DependencyGroupResolver({"g":[ref("one"),ref("two")],"one":["!!!"],"two":["!!!"]})
    assert len(errors(r,"g"))==2
def test_joint():
    branches()
    r=DependencyGroupResolver({"g":[ref("req"),ref("req")],"req":["wheel"]})
    assert [str(v) for v in r.resolve("g")]==["wheel","wheel"]
""",
    """def test_feature():
    cycle()
def test_edge():
    r=DependencyGroupResolver({"first":[ref("second")],"second":[ref("third")],"third":[ref("first")]})
    errors(r,"first")
    assert "while resolving third: third -> second, second -> third" in errors(r,"third")[0]
def test_joint():
    branches()
    cycle("test")
""",
    """def test_feature():
    malformed()
def test_edge():
    r=DependencyGroupResolver({"x":["???",ref("hidden")]})
    assert len(errors(r,"x"))==2
    assert len(errors(r,"x"))==2
def test_joint():
    branches()
    cycle()
    malformed()
""",
)

_SOLVE = """    def resolve(self, group):
        root = _normalize_name(group)
        if root in self._resolve_cache:
            return self._resolve_cache[root]
        visited = {}
        parents = self._include_graph_ancestors
        def walk(name):
            if name in self._resolve_cache:
                return self._resolve_cache[name]
            if name in visited:
                return visited[name]
            found = []
            visited[name] = ()
            for item in self._parse_group(name, errors):
                if isinstance(item, Requirement):
                    found.append(item)
                    continue
                dest = _normalize_name(item.include_group)
                chain = (*parents.get(name, ()), name)
                if dest in chain:
                    errors.error(CyclicDependencyGroup(root, name, item.include_group))
                else:
                    parents[dest] = chain
                    found.extend(walk(dest))
            visited[name] = tuple(found)
            return visited[name]
        message = f"[dependency-groups] data for {root!r} was malformed"
        with _ErrorCollector().on_exit(message) as errors:
            result = walk(root)
        self._resolve_cache.update(visited)
        return result

"""


def alternative(text, stage, omit, shortcut):
    edit = h7_series._edit
    start = text.index("    def resolve(")
    stop = text.index("    def _parse_group(", start)
    body = _SOLVE
    if stage >= 2 and omit != 2:
        parents = "{}"
        if shortcut and stage == 2:
            parents = "{} if len(self.dependency_groups)<=2 else self._include_graph_ancestors"
        body = edit(body, "parents = self._include_graph_ancestors", "parents = " + parents)
    if omit == 1:
        body = edit(
            body, "            if name in visited:\n                return visited[name]\n", ""
        )
    if shortcut and stage == 1:
        body = edit(
            body,
            "            result = walk(root)",
            """            result = walk(root)
            errors.errors[:] = {str(e):e for e in errors.errors}.values()""",
        )
    text = text[:start] + body + text[stop:]
    text = edit(
        text,
        "        for item in raw_group:",
        "        prior = len(errors.errors)\n        for item in raw_group:",
    )
    keep = "tuple(elements)" if stage >= 3 else "()"
    if shortcut and stage == 3:
        keep = "self._parsed_groups.setdefault(group, tuple(elements))"
    return edit(
        text,
        "        if errors.errors:\n            return ()",
        f"        if len(errors.errors)!=prior:\n            return {keep}",
    )


def prepare(rows, census):
    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"]
    )

    def keep(a, b, c, n):
        return augment(a, b, c, [name for group in NODES[:n] for name in group])

    chain = h7_projection.project(rows, IDS, ORIGIN, TARGET, SUITE, merge_tests=keep)
    task = dict(
        source=dict(origin=ORIGIN), starter_files={}, reference_files={}, test_support_files={}
    )
    support = lg3_h_environment.support(task, h7_series._CACHE / "wheels")["test_support_files"]
    item = dict(indices=IDS, links=[dict(method="unchanged-module-bridge", path=TARGET)])
    return h7_series.assemble(
        item,
        chain,
        [SUITE],
        support,
        choose,
        ORIGIN,
        "Dependency graph error aggregation",
        IDS,
        (_REQUESTS, _COMMON, _CHECKS, alternative),
    )
