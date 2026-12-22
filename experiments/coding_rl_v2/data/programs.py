"""Self-contained worker sources for the capacity audit ticket."""

WORKER = '''"""Submit as-of quotes against the service timeline of each pool."""

import json
import sys
from collections import defaultdict

from intake import transitions
from posting import adjustments
from usage import Usage


def solve(request):
    bookings, quotes = request["bookings"], request["quotes"]
    calendars = defaultdict(set)
    for _, _, _, _, pool, start, end, _ in bookings:
        calendars[pool].update((start, end))
    for _, pool, start, end, _ in quotes:
        calendars[pool].update((start, end))
    accounts = {pool: Usage(sorted(dates)) for pool, dates in calendars.items()}

    changes = transitions(bookings)
    pending = next(changes, None)
    replies = [None] * len(quotes)
    for i in sorted(range(len(quotes)), key=lambda pos: quotes[pos][0]):
        through, pool, start, end, target = quotes[i]
        while pending and pending[0] <= through:
            for account, left, right, units in adjustments(*pending[1:]):
                accounts[account].post(left, right, units)
            pending = next(changes, None)
        replies[i] = accounts[pool].quote(start, end, target)
    return replies


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line)), separators=(",", ":")))
'''

INTAKE = '''"""Reduce the supplier feed into successive versions in receipt order."""


def transitions(bookings):
    current = {}
    for row in sorted(bookings, key=lambda item: item[0]):
        received, version, supplier, booking = row[:4]
        key = (supplier, booking)
        previous = current.get(key)
        if previous and previous[1] > version:
            continue
        current[key] = row
        yield received, previous, row
'''

POSTING = '''"""Turn reservation changes into signed capacity movements."""


def adjustments(previous, row):
    pool, start, stop, units = row[4:]
    if previous and previous[7]:
        yield previous[4], previous[5], previous[6], -previous[7]
    if units:
        yield pool, start, stop, units
'''

# The alternate pipeline materializes the change stream per pool, after first
# computing a running maximum within each reservation history.
BY_POOL = '''"""Resolve booking histories, then price one pool at a time."""

import json
import sys
from collections import defaultdict

from usage import Usage


def solve(request):
    histories = defaultdict(list)
    for i, row in enumerate(request["bookings"]):
        received, version, vendor, number, *terms = row
        histories[vendor, number].append((received, i, version, terms))

    events = defaultdict(list)
    for history in histories.values():
        head = None
        for seen, pos, version, terms in sorted(history):
            winner = max((version, seen, pos, terms), head) if head else (version, seen, pos, terms)
            if head == winner:
                continue
            if head:
                old, left, right, debit = head[-1]
                events[old].append((seen, 0, left, right, -debit, 0))
            pool, lo, hi, qty = terms
            events[pool].append((seen, 0, lo, hi, qty, 0))
            head = winner

    result = [None] * len(request["quotes"])
    for index, (seen, pool, lo, hi, base) in enumerate(request["quotes"]):
        events[pool].append((seen, 1, lo, hi, base, index))
    for actions in events.values():
        dates = {date for action in actions for date in action[2:4]}
        ledger = Usage(sorted(dates))
        for _, reporting, lo, hi, number, pos in sorted(actions):
            if reporting:
                result[pos] = ledger.quote(lo, hi, number)
            else:
                ledger.post(lo, hi, number)
    return result


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line)), separators=(",", ":")))
'''

# Two legacy read paths. Both cache by a lossy indication of change.
ENDPOINT_CACHE = '''

class Usage:
    """Cache the swept capacity profile between changes to the calendar."""

    def __init__(self, dates):
        self.delta = {}
        self.profile = []
        self.cached_size = 0

    def post(self, lo, hi, quantity):
        self.delta[lo] = self.delta.get(lo, 0) + quantity
        self.delta[hi] = self.delta.get(hi, 0) - quantity

    def quote(self, lo, hi, target):
        if len(self.delta) != self.cached_size:
            self.cached_size = len(self.delta)
            self.profile = []
            current = 0
            for date, change in sorted(self.delta.items()):
                current += change
                self.profile.append((date, current))
        cuts = [(lo, 0)]
        for date, units in self.profile:
            if date >= hi:
                break
            if date <= lo:
                cuts[0] = (lo, units)
            else:
                cuts.append((date, units))
        cuts.append((hi, 0))
        return bill(cuts, target)
'''

SPAN_CACHE = '''

class Usage:
    """Materialize a window on demand. Share repeat reads within a pool."""

    def __init__(self, dates):
        self.spans = {}
        self.saved = {}

    def post(self, lo, hi, quantity):
        if (lo, hi) not in self.spans:
            self.saved.clear()
        self.spans[lo, hi] = self.spans.get((lo, hi), 0) + quantity

    def quote(self, lo, hi, target):
        key = (lo, hi, target)
        if key not in self.saved:
            events = [(lo, 0), (hi, 0)]
            for (a, b), qty in self.spans.items():
                if qty and a < hi and b > lo:
                    events.append((max(a, lo), qty))
                    events.append((min(b, hi), -qty))
            running = 0
            cuts = {}
            for date, amount in sorted(events):
                running += amount
                cuts[date] = running
            self.saved[key] = bill(list(cuts.items()), target)
        return self.saved[key]
'''

BILL = '''

from itertools import pairwise


def bill(cuts, target):
    """Value the constant runs between cuts, ending with a sentinel."""
    mark = max(SIGN * value for _, value in cuts[:-1])
    area = 0
    episodes = []
    for (a, value), (b, _) in pairwise(cuts):
        area += value * (b - a)
        if value * SIGN == mark:
            if episodes and episodes[-1][1] == a:
                episodes[-1][1] = b
            else:
                episodes.append([a, b])
    blocks = sum((b - a + 14) // 15 for a, b in episodes)
    occupied = sum(b - a for a, b in episodes)
    start, end = max(episodes, key=lambda run: (run[1] - run[0], TIE * run[0]))
    amount = blocks * max(0, mark - SIGN * target)
    return [area, SIGN * mark, occupied, start, end, amount]
'''

# Relative tuple fields: signed area, peak, duration at peak, prefix and suffix
# peak lengths, longest run start and end, total rounded quanta. The range
# overlay at a node never needs to be pushed down for partial requests.
OVERLAY = '''

def blocks(minutes):
    return (minutes + 14) // 15


def shifted(row, change, width):
    if change == 0:
        return row
    return (row[0] + width * change, row[1] + change, *row[2:])


def join(left, right, start, middle, end):
    total = left[0] + right[0]
    if left[1] > right[1]:
        return (total, left[1], left[2], left[3], 0, *left[5:])
    if right[1] > left[1]:
        return (total, right[1], right[2], 0, right[4], *right[5:])

    head = left[3] + (right[3] if left[3] == middle - start else 0)
    tail = right[4] + (left[4] if right[4] == end - middle else 0)
    a, b = left[4], right[3]
    price = left[7] + right[7] + blocks(a + b) - blocks(a) - blocks(b)
    candidates = [(left[5], left[6]), (right[5], right[6]), (middle - a, middle + b)]
    lo, hi = max(candidates, key=lambda pair: (pair[1] - pair[0], TIE * pair[0]))
    return (total, left[1], left[2] + right[2], head, tail, lo, hi, price)


class Usage:
    """Interval tree. A node's profile includes its own offset, excluding ancestors."""

    def __init__(self, dates):
        self.dates = dates
        self.tree = [None] * (4 * len(dates))
        self.offset = [0] * len(self.tree)
        self.build(1, 0, len(dates) - 1)

    def build(self, node, first, last):
        a, b = self.dates[first], self.dates[last]
        width = b - a
        self.tree[node] = (0, 0, width, width, width, a, b, blocks(width))
        if last > first + 1:
            mid = (first + last) // 2
            self.build(node * 2, first, mid)
            self.build(node * 2 + 1, mid, last)

    def post(self, lo, hi, quantity):
        self.visit(1, 0, len(self.dates) - 1, lo, hi, SIGN * quantity)

    def quote(self, lo, hi, target):
        row = self.visit(1, 0, len(self.dates) - 1, lo, hi, None)
        amount = row[7] * max(0, row[1] - SIGN * target)
        return [SIGN * row[0], SIGN * row[1], row[2], row[5], row[6], amount]

    def visit(self, node, first, last, lo, hi, change):
        a, b = self.dates[first], self.dates[last]
        if lo <= a and b <= hi:
            if change is not None:
                self.offset[node] += change
                self.tree[node] = shifted(self.tree[node], change, b - a)
            return self.tree[node]

        half = (first + last) // 2
        mid = self.dates[half]
        x = node * 2
        if lo < mid:
            left = self.visit(x, first, half, lo, hi, change)
        if hi > mid:
            right = self.visit(x + 1, half, last, lo, hi, change)

        if change is not None:
            row = join(self.tree[x], self.tree[x + 1], a, mid, b)
            self.tree[node] = shifted(row, self.offset[node], b - a)
            return self.tree[node]
        start, end = max(lo, a), min(hi, b)
        if hi <= mid:
            part = left
        elif lo >= mid:
            part = right
        else:
            part = join(left, right, start, mid, end)
        return shifted(part, self.offset[node], end - start)
'''
