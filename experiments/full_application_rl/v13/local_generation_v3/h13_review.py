"""H13 attribution policy. Inputs come from replayed H11 pairs, never a public report."""

import ast
import re
from collections import defaultdict

from . import key, need, require


def sites(issues):
    """Keep the full parametrized node, even for cases sharing an assertion."""
    return [dict(node=node, **issue) for node, issue in sorted(issues.items())]


def _identity(site):
    return key("h13/site/v1", site)


def _ids(issues):
    return {_identity(row) for row in sites(issues)}


def timing(task, nodes):
    """Conservative screen for clock and scheduling dependencies in active checks."""
    selected = defaultdict(set)
    for node in nodes:
        path, _, case = node.partition("::")
        selected[path].add(case.partition("[")[0])
    for path, names in selected.items():
        if path not in task["suite"]:
            continue
        pending = [("", ast.parse(task["suite"][path]))]
        while pending:
            prefix, container = pending.pop()
            for fn in container.body:
                if isinstance(fn, ast.ClassDef):
                    pending.append((prefix + fn.name + "::", fn))
                if (
                    not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                    or prefix + fn.name not in names
                ):
                    continue
                for call in ast.walk(fn):
                    if isinstance(call, ast.Call):
                        name = getattr(call.func, "attr", getattr(call.func, "id", None))
                        if name in {
                            "sleep",
                            "monotonic",
                            "perf_counter",
                            "time_ns",
                            "monotonic_ns",
                        }:
                            return True
    return False


def validate(task, plan, baselines):
    """The reviewer attests semantic entailment. Independently check all bindings."""
    require(
        type(plan) is dict
        and plan.keys() == {"task", "reviewer", "solver", "blind", "clauses"}
        and plan["task"] == task["id"],
        "review identity",
    )
    for field in ("solver", "reviewer"):
        require(type(plan[field]) is str and plan[field].strip(), "missing identity")
    need(
        plan["blind"] is True
        and plan["solver"].strip().casefold() != plan["reviewer"].strip().casefold(),
        "blind independence",
    )
    clauses = plan["clauses"]
    require(type(clauses) is list and 1 <= len(clauses) <= 32, "review size")
    covered = {}
    prompt = task["prompt"].partition("\n\nPreserve existing behavior")[0]
    if prompt.startswith("Update the Python package to "):
        prompt = prompt.partition("\n\n")[2]
    for number, clause in enumerate(clauses, 1):
        require(
            type(clause) is dict and clause.keys() == {"quote", "explanation", "sites"},
            "clause schema",
        )
        quote, reason = clause["quote"], clause["explanation"]
        need(
            type(quote) is str
            and len(quote.strip()) >= 8
            and prompt.count(quote) == 1
            and quote.strip() != "Public behavior",
            "missing public quote",
        )
        need(
            type(reason) is str and len(reason.split()) >= 4 and reason != quote,
            "missing implication review",
        )
        rows = clause["sites"]
        require(type(rows) is list and rows, "missing sites")
        for row in rows:
            require(
                type(row) is dict and row.keys() == {"node", "path", "line", "api", "type"},
                "site schema",
            )
            require(
                all(type(row[k]) is str for k in ("node", "path", "type", "api"))
                and type(row["line"]) is int,
                "site types",
            )
            kind, api = row["type"], row["api"]
            need(
                kind in {"AssertionError", "DidNotRaise", "AttributeError"}
                and (kind == "AttributeError") == bool(api)
                and (
                    not api
                    or (
                        api.split(".")[-1] in re.findall(r"\w+", quote)
                        and not api.split(".")[-1].startswith("_")
                    )
                ),
                "unsupported witness",
            )
            path = row["path"]
            require(
                path == row["node"].partition("::")[0]
                and path in task["suite"]
                and 1 <= row["line"] <= len(task["suite"][path].splitlines()),
                "unbound site",
            )
            token = _identity(row)
            require(token not in covered, "ambiguous site")
            covered[token] = number
    for issues in baselines:
        need(issues and _ids(issues) <= covered.keys(), "unmapped baseline")
    if "chain" in task:
        require(len(baselines) == 2, "missing chain evidence")
        starter, first = baselines
        resolved = {node: site for node, site in starter.items() if node not in first}
        early = {covered[k] for k in _ids(resolved)}
        late = {covered[k] for k in _ids(first)}
        need(early - late and late - early, "chain steps must be independently witnessed")
    return covered


def confirm(covered, alternative, mutants):
    """A mutant must expose exactly its reviewed sites and no collateral failures."""
    need(not alternative, "alternative failed")
    require(len(mutants) == max(covered.values()), "mutant count")
    for i, issues in enumerate(mutants, 1):
        need(_ids(issues) == {token for token, n in covered.items() if n == i}, "mutant mismatch")


def score(task, draws, covered, *, reason=None):
    """Use one denominator per task. A disputed site invalidates the whole group."""
    rewards = []
    linked = []
    if not covered:
        reason = reason or "review_required"
    for status, issues in draws:
        require(
            status in {"solved", "failed", "unscored"} and bool(issues) == (status == "failed"),
            "inconsistent draw",
        )
        ids = _ids(issues)
        if covered and not ids <= covered.keys():
            reason = reason or "unmapped_failure"
        linked.append(sorted({covered[k] for k in ids}) if not reason else [])
        rewards.append({"solved": 1, "failed": 0, "unscored": None}[status])
    n = len(draws)
    if reason:
        rewards = [None] * n
        linked = [[] for _ in draws]
    s, f = rewards.count(1), rewards.count(0)
    return dict(
        task=task["id"],
        reason=reason or "reviewed",
        solved=s,
        failed=f,
        unscored=n - s - f,
        rewards=rewards,
        requirements=linked,
        variance=dict(numerator=s * f, denominator=n * n) if s + f == n and n >= 2 else None,
    )
