"""Verify a claimed history using independent interval checks on accepted states."""

from collections import defaultdict
from heapq import heappop, heappush

SURGE = 100
DRAIN_ON_REFRESH = False


def _fits(cap, pair, reserve=(0, 0)):
    return pair[0] + reserve[0] <= cap[0] and pair[1] + reserve[1] <= cap[1]


def _validate_spans(history, spans, cap):
    # Each span has a constant reserve. Check its worst simultaneous direct
    # load in each dimension, even if the two maxima occur at different times.
    n = len(history)
    tree = [(0, 0)] * n + history
    for i in range(n - 1, 0, -1):
        a, b = tree[2 * i], tree[2 * i + 1]
        tree[i] = max(a[0], b[0]), max(a[1], b[1])
    for start, stop, reserve in spans:
        left, right = n + start, n + stop
        while left < right:
            if left % 2:
                assert _fits(cap, tree[left], reserve)
                left += 1
            if right % 2:
                right -= 1
                assert _fits(cap, tree[right], reserve)
            left //= 2
            right //= 2


def check(request, answer):
    zones = request["zone"]
    domain = set(zones)
    limit = request["limit"]
    log = request["events"]
    assert type(answer) is list and len(answer) == len(log)

    active = {}
    expirations = []
    balance = defaultdict(lambda: (0, 0))
    history = defaultdict(list)
    opened = {}
    spans = defaultdict(list)
    for (now, edits), claim in zip(log, answer, strict=True):
        while expirations and expirations[0][0] <= now:
            _, host, x, y = heappop(expirations)
            a, b = balance[host, -1]
            balance[host, -1] = a - x, b - y

        changed = defaultdict(dict)
        pending = []

        def change(host, source, x, y, changed=changed):
            a, b = changed[host].get(source, balance[host, source])
            changed[host][source] = a + x, b + y

        for patch in edits:
            key = patch[0]
            previous = active.get(key)
            if previous:
                _, p, s, cpu, ram, delay = previous
                change(s, zones[p], -(1 + (cpu * SURGE - 1) // 100), -ram)
                if delay and (DRAIN_ON_REFRESH or len(patch) == 1 or p != patch[1]):
                    pending.append((now + delay, p, cpu, ram))
                else:
                    change(p, -1, -cpu, -ram)
            if len(patch) > 1:
                _, p, s, cpu, ram, _ = patch
                change(p, -1, cpu, ram)
                change(s, zones[p], 1 + (cpu * SURGE - 1) // 100, ram)

        if claim is not None:
            assert type(claim) is list and len(claim) == 2
            assert all(type(x) is int for x in claim)
            host, source = claim
            assert 0 <= host < len(zones)
            assert source == -1 or (source in domain and source != zones[host])
            base = changed[host].get(-1, balance[host, -1])
            extra = (0, 0) if source == -1 else changed[host].get(source, balance[host, source])
            assert not _fits(limit[host], base, extra)
            continue

        for patch in edits:
            if len(patch) == 1:
                active.pop(patch[0], None)
            else:
                active[patch[0]] = patch
        for release in pending:
            heappush(expirations, release)
        for host, rows in changed.items():
            step = len(history[host])
            direct = rows.get(-1, balance[host, -1])
            assert _fits(limit[host], direct)
            history[host].append(direct)
            for source, pair in rows.items():
                key = host, source
                if source != -1:
                    if key in opened:
                        spans[host].append((opened.pop(key), step, balance[key]))
                    if pair != (0, 0):
                        opened[key] = step
                balance[key] = pair

    for key, start in opened.items():
        host = key[0]
        spans[host].append((start, len(history[host]), balance[key]))
    for host, snapshots in history.items():
        _validate_spans(snapshots, spans[host], limit[host])
