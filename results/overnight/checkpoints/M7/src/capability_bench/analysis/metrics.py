from collections import Counter
from collections.abc import Iterable

from ..schemas import MetricSummary


def summarize(records: Iterable[tuple[str, int | None, str]]) -> MetricSummary:
    attempted = scored = successful = 0
    excluded = Counter()
    for status, reward, reason in records:
        attempted += 1
        if status == "completed" and reward in (0, 1):
            scored += 1
            successful += reward
        elif status != "completed" and reward is None:
            excluded[reason] += 1
        else:
            raise ValueError("Inconsistent score")
    return MetricSummary(
        attempted=attempted,
        scored=scored,
        successful=successful,
        excluded=attempted - scored,
        reasons=tuple(sorted(excluded.items())),
        fraction=successful / scored if scored else None,
    )


def pass_at_k(n: int, c: int, k: int):
    from math import prod

    if not 0 <= c <= n or k < 1:
        raise ValueError("Invalid sample counts")
    if n < k:
        return None
    if n - c < k:
        return 1.0
    return 1 - prod((n - c - i) / (n - i) for i in range(k))


def wilson(n: int, c: int):
    """95% interval under an iid Bernoulli assumption."""
    if not 0 <= c <= n:
        raise ValueError("Invalid counts")
    if not n:
        return None
    z = 1.959963984540054
    p = c / n
    center = p + z * z / (2 * n)
    half = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5
    denom = 1 + z * z / n
    return max(0, (center - half) / denom), min(1, (center + half) / denom)


def mean(values):
    from statistics import fmean

    xs = list(values)
    return fmean(xs) if xs else None


def paired(left, right):
    common = sorted(left.keys() & right.keys())
    changes = [left[k] - right[k] for k in common]
    return {
        "n": len(common),
        "unmatched": len(left.keys() ^ right.keys()),
        "delta": mean(changes),
        "agreement": mean(d == 0 for d in changes),
        "left_higher": sum(d > 0 for d in changes),
        "right_higher": sum(d < 0 for d in changes),
    }


def aggregate(tasks, *, iid=False, k=2):
    """(family, cell, task) to valid binary scores."""
    from collections import defaultdict

    groups = defaultdict(list)
    cells = defaultdict(list)
    samples = []
    for (family, cell, task), values in sorted(tasks.items()):
        if any(type(v) is not int or v not in (0, 1) for v in values):
            raise ValueError("Expected binary scores")
        n, c = len(values), sum(values)
        samples.append(
            dict(
                family=family,
                cell=cell,
                task=task,
                valid=n,
                success=c,
                rate=mean(values),
                pass_k=pass_at_k(n, c, k) if iid else None,
                wilson95=wilson(n, c) if iid else None,
            )
        )
        if n:
            groups[family].append(c / n)
            cells[cell].append(c / n)
    rates = [s["rate"] for s in samples if s["valid"]]
    estimates = [s["pass_k"] for s in samples if s["pass_k"] is not None]
    return {
        "tasks": len(tasks),
        "covered": len(rates),
        "micro": mean(rates),
        "macro_family": mean(mean(v) for v in groups.values()),
        "pass_k": mean(estimates),
        "k": k,
        "k_coverage": len(estimates),
        "samples": samples,
        "families": {f: mean(v) for f, v in groups.items()},
        "cells": {f: dict(n=len(v), rate=mean(v)) for f, v in sorted(cells.items())},
    }


def probe_consistency(base, variant, kind):
    """Aligned binary observations keyed by lineage and attempt, not pooled marginals."""
    if kind not in ("INV", "DIR", "MFT", "pair"):
        raise ValueError("Unknown probe")
    return {
        "probe": kind,
        **paired(base, variant),
        "both_pass": sum(base[k] == variant[k] == 1 for k in base.keys() & variant.keys()),
    }
