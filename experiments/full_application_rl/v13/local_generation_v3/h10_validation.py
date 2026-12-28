"""Evidence assembly. A reference result is necessary but cannot grant fairness review."""

import ast

from . import h9_tasks, h10_proof, require
from .h9_history import assertion, identity


def ticket(compiled, *, has_example=False):
    # Variations of the same trace count as a single user-visible requirement.
    request = compiled["prompt"].split("\n\n", 1)[0]
    families = {}
    obs = {}
    for node, raw in compiled["observations"].items():
        trace = tuple(raw["operations"])
        clause, oid = families.setdefault(trace, (raw["clause"], raw["obligation"]))
        cleaned = dict(raw, clause=clause, obligation=oid)
        cleaned.pop("observation", None)
        cleaned["observation"] = identity("h10/node", [compiled["id"], node, cleaned])
        obs[node] = cleaned
    require(len(families) >= 3, "repeated obligation")
    prompt = request + "\n\n" + "\n".join("- " + clause for clause, _ in families.values())
    return dict(
        prompt=prompt,
        has_example=has_example,
        observations=obs,
        compiled=compiled["id"],
        requires_clause_review=True,
    )


def lines(observations, row, *, starter=False):
    for node, failure in row["failures"].items():
        require(
            node in observations and failure["line"] == observations[node]["line"],
            "failure not at disclosed assertion",
        )
        missing = row["missing_api"].get(node)
        if not missing:
            require(failure["type"] == "AssertionError", "nonbehavioral failure")
        else:
            obs = observations[node]
            tree = ast.parse(obs["source"])
            called = {
                ast.unparse(n.func) for n in ast.walk(tree.body[-1]) if isinstance(n, ast.Call)
            }
            require(
                starter and missing in called and missing.rpartition(".")[2] in obs["operations"],
                "unexpected missing API",
            )


def preserve(parent, reference, nodes):
    require(
        not nodes.intersection(parent["passed"])
        and set(reference["passed"]) == set(parent["passed"]) | nodes
        and reference["skip_reasons"] == parent["skip_reasons"],
        "regression inventory changed",
    )


def common_suite(pack, compiled):
    private = compiled["suite"]
    require(
        not private.keys()
        & (
            pack["starter_suite"].keys()
            | pack["reference_suite"].keys()
            | pack["starter"].keys()
            | pack["reference"].keys()
        ),
        "private path collision",
    )
    return pack["starter_suite"] | private


def _preserved(pack, parent):
    index = {
        k: sorted({n.lineno for n in ast.walk(fn) if assertion(n)})
        for k, fn, _ in h9_tasks._test_functions(pack["starter_suite"])
    }
    checks = {}
    for node in parent["passed"]:
        positions = index.get(node.partition("[")[0])
        # Unknown assertion sites are never sufficient to score an agent failure.
        # Keep them in the fixed regression suite and block live admission separately.
        checks[node] = dict(
            clause="Preserve existing behavior", lines=positions or [], missing_api=None
        )
    return checks


def build(row, pack, compiled, *, pair, verify, evidence):
    public = ticket(compiled, has_example=evidence["has_example"])
    obs = public["observations"]
    h9_tasks.project(pack["starter"], public)
    suite = common_suite(pack, compiled)
    variants = h10_proof.interventions(pack["starter"], pack["reference"], obs)
    snapshots = {}
    receipts = {}
    seen = set()

    def run(role, code, tests, *, expected=None):
        rows = pair(role, code, tests)
        for r in rows:
            require(
                r["execution_id"] not in seen and r["tree"] == h9_tasks.tree(code),
                "reused or unrelated grade",
            )
            seen.add(r["execution_id"])
        targets = set(obs) if role in ("starter", *variants) else set()
        failures = rows[0]["failed"] if targets else []
        missing = rows[0]["missing_api"] if role == "starter" else {}
        result = verify(
            rows, expected=expected, targets=targets, failures=failures, missing_api=missing
        )
        if targets:
            lines(obs, result, starter=role == "starter")
        snapshots[role] = result["tree"]
        receipts[role] = [r["receipt"] for r in rows]
        return result

    parent = run("native-parent", pack["starter"], pack["starter_suite"])
    child = run("native-child", pack["reference"], pack["reference_suite"])
    require(
        set(parent["passed"]) <= set(child["passed"])
        and parent["skip_reasons"] == child["skip_reasons"],
        "native guarantee lost",
    )
    fixed = run("reference", pack["reference"], suite)
    preserve(parent, fixed, set(obs))
    starter = run("starter", pack["starter"], suite, expected=fixed)
    require(set(starter["failed"]) == obs.keys(), "unwitnessed starter requirements")
    failed = {k: run(k, code, suite, expected=fixed)["failed"] for k, code in variants.items()}
    witness = h10_proof.witness(obs, failed)
    primary = h10_proof.category(obs[witness["combined"]])
    checks = _preserved(pack, parent)
    checks.update(
        {
            node: dict(
                clause=item["clause"],
                lines=item["lines"],
                missing_api=starter["missing_api"].get(node),
            )
            for node, item in obs.items()
        }
    )
    facts = dict(
        change=row["id"],
        ticket=public,
        evidence=evidence,
        controls=receipts,
        trees=snapshots,
        starter=starter["tree"],
        reference=fixed["tree"],
        suite=fixed["suite"],
        witness=witness,
        primary=primary,
        checks=checks,
        preserved=parent["passed"],
        skips=parent["skip_reasons"],
        licenses=pack["licenses"],
        view=identity("view", [starter["tree"], public["prompt"]]),
    )
    return dict(id=identity("h10/task", facts), **facts)
