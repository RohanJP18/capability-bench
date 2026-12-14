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
