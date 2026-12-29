"""Generate dependency resolution chains on pinned Packaging source."""

from experiments.full_application_rl.v13.local_generation_v3 import key, require
from tools import lg3_h12, lg3_h14_workflow

ORIGIN = "pypa/packaging"
ROOT = "src/packaging"
SEEDS = (217, 369, 515)
MODULES = (
    "release_catalog",
    "eligible_releases",
    "resolve_releases",
    "locked_releases",
    "repair_lock",
)
TEST = "tests/test_h14_release_resolution.py"

STUBS = (
    "def catalog(rows):\n    return {}\n",
    "def eligible(rows, name, specifier):\n    return ()\n",
    "def resolve(rows, roots, environment):\n    return None\n",
    "def resolve_locked(rows, roots, environment, pins):\n    return None\n",
    "def repair(rows, roots, environments, pins):\n    return None\n",
)
SOLUTIONS = (
    """from .utils import canonicalize_name
from .version import Version

def catalog(rows):
    groups = {}
    for name, version, requirements in rows:
        releases = groups.setdefault(canonicalize_name(name), {})
        identity = Version(version)
        payload = (version, tuple(requirements))
        if identity in releases and releases[identity] != payload:
            return None
        releases[identity] = payload
    return {name: tuple(rows[v] for v in sorted(rows, reverse=True))
            for name, rows in groups.items()}
""",
    """from .release_catalog import catalog
from .specifiers import SpecifierSet
from .utils import canonicalize_name

def eligible(rows, name, specifier):
    groups = catalog(rows)
    if groups is None:
        return None
    matcher = SpecifierSet(specifier)
    stable = groups.get(canonicalize_name(name), ())
    return tuple((v, deps) for v, deps in stable if matcher.contains(v, prereleases=False))
""",
    """from .eligible_releases import eligible
from .requirements import Requirement
from .utils import canonicalize_name

def resolve(rows, roots, environment):
    def add(constraints, requests):
        revised = {name: values[:] for name, values in constraints.items()}
        for request in requests:
            r = Requirement(request)
            if r.marker is None or r.marker.evaluate(environment):
                revised.setdefault(canonicalize_name(r.name), []).append(str(r.specifier))
        return revised

    def visit(constraints, chosen):
        for name, version in chosen.items():
            choices = eligible(rows, name, ",".join(filter(None, constraints[name])))
            if not choices or all(candidate != version for candidate, _ in choices):
                return None
        todo = set(constraints) - chosen.keys()
        if not todo:
            return tuple(sorted(chosen.items()))
        target = min(todo)
        allowed = eligible(rows, target, ",".join(filter(None, constraints[target])))
        for version, requires in allowed or ():
            found = visit(add(constraints, requires), dict(chosen, **{target: version}))
            if found is not None:
                return found
        return None

    return visit(add({}, roots), {})
""",
    """from .resolve_releases import resolve
from .utils import canonicalize_name

def resolve_locked(rows, roots, environment, pins):
    constraints = {}
    for name, version in pins:
        canonical = canonicalize_name(name)
        if canonical in constraints and constraints[canonical] != version:
            return None
        constraints[canonical] = version
    required = tuple(f"{name}=={version}" for name, version in sorted(constraints.items()))
    return resolve(rows, (*roots, *required), environment)
""",
    """from itertools import combinations
from .locked_releases import resolve_locked
from .utils import canonicalize_name

def repair(rows, roots, environments, pins):
    checked = {}
    for name, version in pins:
        normalized = canonicalize_name(name)
        if normalized in checked and checked[normalized] != version:
            return None
        checked[normalized] = version
    if not environments:
        return None
    keys = sorted(checked)
    for size in range(len(keys), -1, -1):
        for subset in combinations(keys, size):
            selected = tuple((name, checked[name]) for name in subset)
            answers = tuple(resolve_locked(rows, roots, env, selected) for env in environments)
            if all(answer is not None for answer in answers):
                return subset, answers
    return None
""",
)
REQUESTS = (
    "Implement packaging.release_catalog.catalog(rows). Rows are (distribution name, valid "
    "PEP 440 version string, tuple of valid requirement strings). Return a dictionary keyed by "
    "PEP 503 normalized names, with values that are tuples of (original version string, "
    "requirement "
    "tuple) in descending packaging.version.Version order. Identical duplicate releases collapse. "
    "If two rows normalize to the same name and equal Version but disagree on the version spelling "
    "or requirement tuple, return None for the entire catalog. Empty rows produce an empty dict.",
    "Implement packaging.eligible_releases.eligible(rows, name, specifier). Build the release "
    "catalog under the previous contract. Return None for an invalid catalog and an empty tuple "
    "for an unknown distribution. Preserve catalog order and return only releases that satisfy "
    "packaging.specifiers.SpecifierSet(specifier) with prereleases disabled. An empty specifier "
    "matches stable releases.",
    "Implement packaging.resolve_releases.resolve(rows, roots, environment). Roots and transitive "
    "dependencies are valid packaging.requirements.Requirement strings without extras or URLs. "
    "Ignore requirements with false markers using Requirement.marker.evaluate(environment). "
    "Every active constraint on a normalized name must hold for its chosen stable release. Search "
    "by choosing the lexicographically first unresolved normalized name and trying its eligible "
    "releases from highest to lowest version. Backtrack on conflicts, missing distributions or "
    "unsatisfiable dependencies. Cycles are allowed when all releases meet every constraint. "
    "Return the first consistent assignment as a tuple of (normalized name, original version) "
    "sorted by name, or None if there is no assignment. No active requirements yield ().",
    "Implement packaging.locked_releases.resolve_locked(rows, roots, environment, pins). Each pin "
    "is (distribution name, exact stable version string). Treat pins as additional required roots "
    "with exact == constraints and use the existing resolution order. Return None when one "
    "normalized name has conflicting pin strings or no assignment exists. Identical pins collapse. "
    "Pinned names are required even if they are otherwise unreachable from the roots.",
    "Implement packaging.repair_lock.repair(rows, roots, environments, pins). Keep the largest "
    "subset of normalized pins for which resolve_locked succeeds in every given environment. "
    "For ties choose the lexicographically smallest sorted tuple of retained names. Return "
    "(sorted tuple of retained names, tuple of the corresponding resolved assignments in input "
    "environment order). Return None for an empty environment list, conflicting pin strings "
    "after name normalization, or no feasible common subset. There are at most six distinct pins.",
)
IMPORTS = tuple(
    f"from packaging.{m} import {f}"
    for m, f in zip(
        MODULES, ("catalog", "eligible", "resolve", "resolve_locked", "repair"), strict=True
    )
)


def _suite(seed, stage):
    dep = f"db-{seed}"
    first = (
        ("app", "2.0", (f"{dep}>=2", "core<2; python_version < '3.11'")),
        ("APP", "1.0", (f"{dep}<2",)),
        (dep, "2.0", ("core>=2",)),
        (dep, "1.0", ("core<2",)),
        ("core", "2.0", ()),
        ("core", "1.0", ()),
        ("color", "3.0", ()),
        ("app", "3.0rc1", ()),
    )
    app2, app1 = first[0][2], first[1][2]
    low = (("app", "1.0"), ("core", "1.0"), (dep, "1.0"))
    high = (("app", "2.0"), ("core", "2.0"), (dep, "2.0"))
    rows = first + (("APP", "1.0", app1),)
    source = f"rows = {rows!r}\ndep = {dep!r}\n"
    source += 'older = {"python_version": "3.9"}\nnewer = {"python_version": "3.12"}\n'
    source += "\n".join(IMPORTS[: stage + 1]) + "\n"
    source += """\ndef observed(check):
    try:
        return check()
    except Exception:
        return object()
"""
    expected = (
        (
            {
                "app": (("3.0rc1", ()), ("2.0", app2), ("1.0", app1)),
                dep: (("2.0", ("core>=2",)), ("1.0", ("core<2",))),
                "core": (("2.0", ()), ("1.0", ())),
                "color": (("3.0", ()),),
            },
            None,
        ),
        ((("2.0", app2), ("1.0", app1)), ()),
        (low, high, None),
        (low, None),
        (
            ("color",),
            (tuple(sorted((*low, ("color", "3.0")))), tuple(sorted((*high, ("color", "3.0"))))),
        ),
    )
    cases = (
        "(catalog(rows), catalog(rows + (('app', '1.0', ()),)))",
        "(eligible(rows,'APP','>=1'), eligible(rows,'missing',''))",
        "(resolve(rows,('app','core<2'),newer),resolve(rows,('app',),newer),"
        "resolve(rows,('missing',),older))",
        "(resolve_locked(rows,('app',),newer,((dep,'1.0'),)),"
        "resolve_locked(rows,('app',),older,(('app','2.0'),)))",
        "repair(rows,('app', dep + \">=2; python_version >= '3.11'\"),(older,newer),"
        "(('app','2.0'),(dep,'1.0'),('color','3.0')))",
    )
    for i in range(stage + 1):
        source += (
            f"\ndef test_stage_{i + 1}():\n"
            f"    assert observed(lambda: {cases[i]}) == {expected[i]!r}\n"
        )
    return {TEST: source.encode()}


def identity(seed):
    require(type(seed) is int and seed in SEEDS, "unknown development seed")
    return key("h14/packaging-workflow-v1", [ORIGIN, lg3_h12.PUBLIC[ORIGIN]["revision"], seed])


def materialize(seed):
    identity(seed)
    return lg3_h14_workflow.assemble(
        ORIGIN,
        ROOT,
        MODULES,
        STUBS,
        SOLUTIONS,
        REQUESTS,
        TEST,
        lambda i: _suite(seed, i),
        label="Add public dependency resolution stage",
    )


def main(argv=None):
    import argparse
    from pathlib import Path

    from tools import lg3_h14

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "replay"))
    parser.add_argument("--seed", type=int, choices=SEEDS, required=True)
    parser.add_argument("--root", type=Path, default=lg3_h14.DEFAULT / "packaging-proof")
    args = parser.parse_args(argv)
    candidate = identity(args.seed)
    source = dict(method="packaging-workflow-v1", seed=args.seed)
    stages = materialize(args.seed)
    if args.operation == "prepare":
        lg3_h14_workflow.prepare(args.root, candidate, source, stages)
    checks = lg3_h14_workflow.replay(args.root, candidate, source, stages)
    return dict(candidate=candidate, dependencies=[len(c["dependency"]) for c in checks])


if __name__ == "__main__":
    import json

    print(json.dumps(main(), indent=2))
