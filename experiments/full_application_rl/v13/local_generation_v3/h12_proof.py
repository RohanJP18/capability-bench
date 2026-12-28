"""H12 chain evidence from H11 pairs already verified against the private receipts."""

import ast

from . import Hold, key, need, require


def _tests(source):
    """Compare declarations within their class scope, ignoring source locations."""
    try:
        tree = ast.parse(source)
        tests = {}

        def visit(body, scope):
            for node in body:
                if isinstance(node, ast.ClassDef):
                    visit(node.body, (*scope, node.name))
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.name.startswith("test"):
                        tests[(*scope, node.name)] = ast.dump(node)

        visit(tree.body, ())
        return tests
    except (SyntaxError, ValueError, RecursionError) as error:
        raise Hold("unparseable test source") from error


def test_scope(old: dict[str, bytes], new: dict[str, bytes], paths: list[str]) -> list[str]:
    """Bind each changed function to its path and enclosing class, excluding parameters."""
    names = set()
    for path in set(paths):
        if path.endswith(".py") and path in new and old.get(path) != new[path]:
            before = _tests(old.get(path, b""))
            for qualified, body in _tests(new[path]).items():
                if before.get(qualified) != body:
                    names.add("::".join((path, *qualified)))
    return sorted(names)


def test_names(old: dict[str, bytes], new: dict[str, bytes], paths: list[str]) -> list[str]:
    return sorted({name.rsplit("::", 1)[-1] for name in test_scope(old, new, paths)})


def _name(node):
    # A parameter ID can itself contain a class separator.
    return node.partition("::")[2].partition("[")[0].rsplit("::", 1)[-1]


def check(task, starter, first, oracle):
    """Count exact collected cases. The caller screens private APIs on raw issues."""
    for row, roles in (
        (oracle, ("oracle",)),
        (starter, ("noop",)),
        (first, ("noop", "submission")),
    ):
        require(
            type(row) is dict
            and row.get("role") in roles
            and row.get("pair_id")
            == key("h11-pair", {k: v for k, v in row.items() if k != "pair_id"}),
            "H11 pair drift",
        )
        require(
            all(
                row[k] == oracle[k]
                for k in ("suite", "runtime", "roots", "collected", "skipped_nodes")
            ),
            "chain inventory or skips drift",
        )
    need(oracle["status"] == "pass" and not oracle["failed_nodes"], "oracle failed")
    chain = task["chain"]
    for field in ("early_tests", "late_tests", "late_nodes"):
        values = chain[field]
        require(
            type(values) is list and all(type(v) is str and v for v in values), "chain scope drift"
        )
    early = set(chain["early_tests"])
    late = set(chain["late_tests"])
    names = set(chain["late_nodes"])
    # Only a real pass resolves a witness. An unclassified failure is still a failure.
    passed = set(first["collected"]).difference(first["failed_nodes"], first["skipped_nodes"])
    early_names = set(chain.get("early_nodes", []))
    # Early H12 pilot rosters include path lists and bare method names.
    # New rosters also bind exact class and file for ambiguous names.
    scopes = {side: set(chain.get(side + "_scope", [])) for side in ("early", "late")}

    def in_scope(node, side):
        if side + "_scope" not in chain:
            return True
        return node.partition("[")[0] in scopes[side]

    fixed = sum(
        node in passed
        and node.partition("::")[0] in early
        and in_scope(node, "early")
        and (not early_names or _name(node) in early_names)
        for node in starter["witness_nodes"]
    )
    need(fixed, "no earlier witnessed failure fixed")
    remaining = sum(
        node.partition("::")[0] in late and in_scope(node, "late") and _name(node) in names
        for node in first["witness_nodes"]
    )
    need(remaining, "no witnessed late failure")
    return dict(early_fixed=fixed, late_failures=remaining)
