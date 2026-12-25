"""Structural suggestions cannot authorize credit without external attestations."""

import ast
import re
from collections import defaultdict

from .graph import ordered
from .records import digest

_RULES = {
    "boundaries": (ast.Lt, ast.LtE, ast.Gt, ast.GtE),
    "ordering": (ast.Slice,),
    "grouping": (ast.DictComp, ast.SetComp),
    "sentinel": (ast.Is, ast.IsNot),
    "argument": (ast.keyword,),
    "state": (ast.AugAssign,),
    "error": (ast.Raise, ast.ExceptHandler),
    "arithmetic": (ast.BinOp,),
    "iteration": (ast.For, ast.GeneratorExp, ast.Yield),
    "mapping": (ast.Dict, ast.Subscript),
    "text": (ast.JoinedStr, ast.FormattedValue),
    "lifecycle": (ast.With, ast.AsyncWith),
}


def hints(source):
    types = {type(n) for n in ast.walk(ast.parse(source))}
    return sorted(k for k, vals in _RULES.items() if types.intersection(vals))


def credit(rows, witnesses, reviewer_ids):
    """Join a controller-verified trace index to the exact approved label.

    A conflicting label for a case is withheld irrespective of input order.
    The caller must authenticate external reviewers and the witness index.
    """
    labels = defaultdict(set)
    for row in rows:
        trace = row["trace"]
        evidence = witnesses.get(trace)
        if not isinstance(evidence, dict):
            continue
        reviewers = row["reviewers"]
        approvals = evidence.get("approvals")
        if (
            not isinstance(reviewers, list)
            or not isinstance(approvals, list)
            or not all(isinstance(x, str) and x.strip() for x in reviewers + approvals)
            or len(reviewers) != len(set(reviewers))
            or len(reviewers) < 2
            or sorted(reviewers) != sorted(approvals)
            or not set(reviewers) <= reviewer_ids
            or not evidence.get("author")
            or evidence["author"] in reviewers
            or not all(
                isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)
                for x in (trace, row["task"], row["case"], row["mechanism"])
            )
            or row["name"] not in _RULES
            or any(row[key] != evidence.get(key) for key in ("name", "task", "case", "mechanism"))
            or "before" not in evidence
            or "after" not in evidence
            or digest(ordered(evidence["before"])) == digest(ordered(evidence["after"]))
        ):
            continue
        labels[row["task"], row["case"]].add(row["name"])
    return sorted({name for names in labels.values() if len(names) == 1 for name in names})
