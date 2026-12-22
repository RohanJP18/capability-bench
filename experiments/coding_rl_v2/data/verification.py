"""Private checker source. Both pricing engines here are separate from the workers."""

JUDGE = '''

from random import Random


def price(integral, extreme, runs, target):
    # runs are disjoint maximal intervals at the quoted level
    minutes = sum(b - a for a, b in runs)
    duration = max(b - a for a, b in runs)
    ties = [a for a, b in runs if b - a == duration]
    begin = max(ties) if LATE else min(ties)
    surcharge = max(0, target - extreme if FLOOR else extreme - target)
    units = sum(1 + (b - a - 1) // 15 for a, b in runs)
    return [integral, extreme, minutes, begin, begin + duration, units * surcharge]


def replay(request):
    """Reconstruct each snapshot from scratch. Integrate every elementary interval."""
    replies = []
    for cutoff, pool, left, right, contract in request["quotes"]:
        snapshot = {}
        for line, record in enumerate(request["bookings"]):
            seen, rev, supplier, code = record[:4]
            if seen <= cutoff:
                rank = (rev, seen, line)
                key = (supplier, code)
                if key not in snapshot or rank > snapshot[key][0]:
                    snapshot[key] = (rank, record[4:])
        spans = [(max(a, left), min(b, right), qty)
                 for _, (account, a, b, qty) in snapshot.values()
                 if account == pool and qty and b > left and a < right]
        boundaries = sorted({left, right} | {t for a, b, _ in spans for t in (a, b)})
        by_load = {}
        total = 0
        for a, b in zip(boundaries[:-1], boundaries[1:]):
            load = sum(q for lo, hi, q in spans if lo <= a < hi)
            total += (b - a) * load
            ranges = by_load.setdefault(load, [])
            if ranges and ranges[-1][1] == a:
                ranges[-1] = (ranges[-1][0], b)
            else:
                ranges.append((a, b))
        mark = (min if FLOOR else max)(by_load)
        replies.append(price(total, mark, by_load[mark], contract))
    return replies


def summarize(times, levels, lo, hi):
    """Recompute a clipped block, retaining the complete set of optimal runs."""
    values = levels[lo:hi]
    top = (min if FLOOR else max)(values)
    area, hits = 0, []
    for i, level in enumerate(values, lo):
        start, end = times[i], times[i + 1]
        area += level * (end - start)
        if level == top:
            if hits and hits[-1][1] == start:
                hits[-1] = (hits[-1][0], end)
            else:
                hits.append((start, end))
    return area, top, hits


class Blocks:
    """Independent tiled calendar. Only boundary tiles need individual edits."""

    def __init__(self, stamps):
        self.axis = sorted(stamps)
        self.loc = {t: i for i, t in enumerate(self.axis)}
        self.n = len(stamps) - 1
        self.width = 1 + int((self.n // 4) ** 0.5)
        self.values = [0] * self.n
        self.shift = []
        self.cache = []
        for i in range(0, self.n, self.width):
            j = min(i + self.width, self.n)
            self.shift.append(0)
            self.cache.append((0, 0, [(self.axis[i], self.axis[j])]))

    def record(self, lo, hi, delta):
        if not delta:
            return
        i, j = self.loc[lo], self.loc[hi]
        for k in range(i // self.width, (j - 1) // self.width + 1):
            a = k * self.width
            b = min(self.n, a + self.width)
            if i <= a and b <= j:
                self.shift[k] += delta
            else:
                for pos in range(max(a, i), min(b, j)):
                    self.values[pos] += delta
                self.cache[k] = summarize(self.axis, self.values, a, b)

    def evaluate(self, left, right, target):
        i, j = self.loc[left], self.loc[right]
        total, chosen, peak = 0, [], None
        for k in range(i // self.width, (j - 1) // self.width + 1):
            a = k * self.width
            b = min(self.n, a + self.width)
            if i <= a and b <= j:
                area, level, runs = self.cache[k]
            else:
                a, b = max(a, i), min(b, j)
                area, level, runs = summarize(self.axis, self.values, a, b)
            total += area + (self.axis[b] - self.axis[a]) * self.shift[k]
            level += self.shift[k]
            if peak is None or (level < peak if FLOOR else level > peak):
                peak, chosen = level, []
            if peak == level:
                chosen.append(runs)
        merged = []
        for tile in chosen:
            for first, last in tile:
                if merged and merged[-1][1] == first:
                    first = merged.pop()[0]
                merged.append((first, last))
        return price(total, peak, merged, target)


def tiled(request):
    axes = {}
    schedule = []
    for pos, (at, pool, left, right, limit) in enumerate(request["quotes"]):
        axes.setdefault(pool, set()).update([left, right])
        schedule.append((at, 1, pos))
    for pos, (at, _, _, _, pool, left, right, _) in enumerate(request["bookings"]):
        schedule.append((at, 0, pos))
        if pool in axes:
            axes[pool].update([left, right])
    books = {pool: Blocks(times) for pool, times in axes.items()}
    current = {}
    answers = [None] * len(request["quotes"])
    for _, quoting, pos in sorted(schedule):
        if quoting:
            _, pool, lo, hi, limit = request["quotes"][pos]
            answers[pos] = books[pool].evaluate(lo, hi, limit)
            continue
        row = request["bookings"][pos]
        key = tuple(row[2:4])
        prior = current.get(key)
        if prior:
            if row[1] < prior[1]:
                continue
            if prior[4] in books:
                books[prior[4]].record(prior[5], prior[6], -prior[7])
        current[key] = row
        if row[4] in books:
            books[row[4]].record(row[5], row[6], row[7])
    return answers


def check(request, answer):
    assert type(answer) is list and len(answer) == len(request["quotes"])
    for line in answer:
        assert type(line) is list and len(line) == 6
        assert all(type(field) is int for field in line)
    small = len(request["bookings"]) + len(answer) <= 160
    truth = replay(request) if small else tiled(request)
    for actual, want in zip(answer, truth, strict=True):
        assert actual[0] == want[0], "capacity-minutes"
        assert actual[1] == want[1], "watermark"
        assert actual[2] == want[2], "time at watermark"
        assert actual[3:5] == want[3:5], "longest episode"
        assert actual[5] == want[5], "rounded debit or rebate"
'''
