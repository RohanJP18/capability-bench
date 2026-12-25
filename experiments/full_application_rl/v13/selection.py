"""G4 selection of eligible demonstration projections."""

import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import astuple, dataclass
from itertools import accumulate


@dataclass(frozen=True)
class Demo:
    episode: str
    task: str
    cluster: str
    family: str
    mechanism: str
    teacher: str
    origin: str
    recovery: bool
    quality: int
    role: str = "train"


@dataclass(frozen=True)
class Limits:
    count: int = 50
    family_cap: int = 15
    mechanism_cap: int = 6
    origin_cap: int = 30
    teacher_cap: int = 35
    recoveries: int = 15
    families: int = 3
    mechanisms: int = 10
    historical: int = 10
    coupled: int = 10


@dataclass(frozen=True)
class Selection:
    selected: tuple[str, ...]
    score: int | None
    states: int
    optimal: bool
    reason: str
    incumbent: tuple[str, ...]
    excluded: dict[str, str]
    lookups: tuple[tuple[int, int], ...]


def quality(correct: bool, localized: bool, compliant: bool, recovery: bool, actions: int) -> int:
    """Editorial score only. Every input is a projection of upstream evidence."""
    if (
        correct is not True
        or type(actions) is not int
        or not 1 <= actions <= 32
        or any(type(x) is not bool for x in (localized, compliant, recovery))
    ):
        raise ValueError("invalid demonstration")
    return 4 + 2 * localized + 2 * compliant + recovery + (actions <= 16)


class _Exhausted(Exception):
    pass


class _Search:
    """One branch per member of a cluster plus a skip. State counter spans restarts."""

    def __init__(self, limits: Limits, node_cap: int):
        self.limits = limits
        self.remaining = node_cap
        self.best = ()
        self.score = -1

    def solve(self, rows: tuple[Demo, ...]):
        self.best = ()
        self.score = -1
        groups = defaultdict(list)
        for r in rows:
            groups[r.cluster].append(r)
        cells = [groups[k] for k in sorted(groups)]
        lim = self.limits
        # Optimistic suffix summaries. Ignore task collisions, caps and floors for
        # the score and IDs. Either relaxation can only improve the optimum.
        scores, ids, available = [], [], []
        high, low = [], []
        rec = h = d = 0
        for group in reversed(cells):
            high = sorted([*high, max(r.quality for r in group)], reverse=True)[: lim.count]
            low = sorted([*low, *(r.episode for r in group)])[: lim.count]
            scores.append(tuple(accumulate(high, initial=0)))
            ids.append(tuple(low))
            rec += any(r.recovery for r in group)
            h += any(r.origin == "H" for r in group)
            d += any(r.origin == "D" for r in group)
            available.append((rec, h, d))

        chosen = []
        used = set()
        family, mech, origin, teacher = Counter(), Counter(), Counter(), Counter()

        def visit(i, total, recovered):
            if not self.remaining:
                raise _Exhausted
            self.remaining -= 1
            need = lim.count - len(chosen)
            left = len(cells) - i
            if (
                left < need
                or len(family) + need < lim.families
                or len(mech) + need < lim.mechanisms
            ):
                return
            more_rec, more_h, more_d = available[left - 1] if left else (0, 0, 0)
            if (
                recovered + min(need, more_rec) < lim.recoveries
                or origin["H"] + min(need, more_h) < lim.historical
                or origin["D"] + min(need, more_d) < lim.coupled
            ):
                return
            upper = total + (scores[left - 1][need] if need else 0)
            if upper < self.score:
                return
            if upper == self.score:
                optimistic = tuple(sorted([*chosen, *(ids[left - 1][:need] if need else ())]))
                if optimistic >= self.best:
                    return
            if not need:
                self.score = total
                self.best = tuple(sorted(chosen))
                return
            for r in cells[i]:
                counts = (
                    (family, r.family, lim.family_cap),
                    (mech, r.mechanism, lim.mechanism_cap),
                    (origin, r.origin, lim.origin_cap),
                    (teacher, r.teacher, lim.teacher_cap),
                )
                if r.task in used or any(c[k] >= cap for c, k, cap in counts):
                    continue
                chosen.append(r.episode)
                used.add(r.task)
                for c, k, _ in counts:
                    c[k] += 1
                visit(i + 1, total + r.quality, recovered + r.recovery)
                for c, k, _ in counts:
                    c[k] -= 1
                    if not c[k]:
                        del c[k]
                used.remove(r.task)
                chosen.pop()
            visit(i + 1, total, recovered)

        visit(0, 0, 0)


type Lookup = Callable[[tuple[Demo, ...]], Mapping[str, bool | None]]


def select(
    rows: Iterable[Demo],
    limits: Limits = Limits(),
    *,
    node_cap: int = 2_000_000,
    lookup: Lookup | None = None,
) -> Selection:
    """Optimize already eligible local projections. No admission, masks or trusted grade.

    With lookup, require a complete external union verdict per queried episode,
    including the lineage exclusion. Repeat until a clean cohort or a hold.
    With no lookup, report mathematical optimality alone. No query gets credit.
    """
    if (
        type(node_cap) is not int
        or not 1 <= node_cap <= 2_000_000
        or any(type(x) is not int or x < 0 for x in astuple(limits))
        or not 1 <= limits.count <= 50
    ):
        raise ValueError("invalid limits")
    index = {}
    for r in rows:
        if (
            r.episode in index
            or r.role != "train"
            or r.teacher not in ("Astra", "Sol")
            or r.origin not in ("H", "B", "D")
            or type(r.recovery) is not bool
            or type(r.quality) is not int
            or not 4 + r.recovery <= r.quality <= 9 + r.recovery
            or len(index) >= 180
            or not all(
                isinstance(x, str) and x and unicodedata.is_normalized("NFC", x)
                for x in astuple(r)[:5]
            )
        ):
            raise ValueError("invalid or duplicate demonstration")
        index[r.episode] = r
    blocked = set()
    rounds = []
    solver = _Search(limits, node_cap)

    def finish(reason):
        ok = reason in ("optimal", "optimal_unscreened")
        selected = solver.best if ok else ()
        excluded = {
            k: "lookup" if k in blocked else "unselected" if ok else reason
            for k in sorted(index)
            if k not in selected
        }
        return Selection(
            selected,
            solver.score if ok else None,
            node_cap - solver.remaining,
            ok,
            reason,
            solver.best,
            excluded,
            tuple(rounds),
        )

    query = tuple(index[k] for k in sorted(index))
    while True:
        if lookup is not None:
            outcomes = lookup(query)
            if set(outcomes) != {r.episode for r in query} or any(
                type(v) is not bool for v in outcomes.values()
            ):
                return finish("missing_lookup")
            hits = {k for k, v in outcomes.items() if v}
            rounds.append((len(query), len(hits)))
            blocked.update(hits)
            if len(rounds) == 1 and 100 * len(hits) > 5 * len(query):
                return finish("raw_lookup")
            if len(rounds) > 1 and not hits:
                return finish("optimal")
        try:
            solver.solve(tuple(index[k] for k in sorted(index) if k not in blocked))
        except _Exhausted:
            return finish("exhausted")
        if not solver.best:
            return finish("infeasible")
        if lookup is None:
            return finish("optimal_unscreened")
        query = tuple(index[k] for k in solver.best)
