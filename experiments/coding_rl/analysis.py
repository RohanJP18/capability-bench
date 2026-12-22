"""Equal assignment weighting. Resample independent tasks, never their responses."""

import random
from collections import defaultdict
from statistics import fmean


def interval(data, seed=983):
    if len(data) < 2:
        return None
    r = random.Random(seed)
    vals = sorted(fmean(r.choices(data, k=len(data))) for _ in range(2000))
    return [vals[49], vals[1949]]


def metrics(rows, group):
    by_task = defaultdict(list)
    excluded = 0
    for row in rows:
        group_rows = by_task[row["task"]]
        if row["reward"] is None:
            excluded += 1
        else:
            group_rows.append(row["reward"])
    full = [sum(g) for g in by_task.values() if len(g) == group]
    rates = [x / group for x in full]
    mixed = [int(0 < x < group) for x in full]
    return dict(
        tasks=len(by_task),
        complete=len(full),
        excluded=excluded,
        pass1=fmean(rates) if full else None,
        pass1_ci95=interval(rates),
        mixed=fmean(mixed) if full else None,
        mixed_ci95=interval(mixed),
        pass_at_group=fmean(x > 0 for x in full) if full else None,
        bins=[full.count(k) for k in range(group + 1)],
    )
