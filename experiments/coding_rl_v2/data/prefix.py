"""Endpoint repair, independent of the range overlay implementation."""

PREFIX = '''

from typing import NamedTuple


class Profile(NamedTuple):
    """Values relative to zero usage entering the first included minute."""

    begin: int
    end: int
    change: int
    area: int
    mark: int
    minutes: int
    head_end: int
    tail_start: int
    best: tuple[int, int]
    quanta: int


def constant(begin, end, delta):
    length = end - begin
    return Profile(begin, end, delta, length * delta, delta, length, end, begin,
                   (length, TIE * begin), -(-length // 15))


def concatenate(x, y):
    if not x or not y:
        return x or y
    # The integrated differences on the left set the baseline for the right.
    mark = max(x.mark, y.mark + x.change)
    area = x.area + y.area + x.change * (y.end - y.begin)
    common = (x.begin, y.end, x.change + y.change, area, mark)
    if x.mark < mark:
        return Profile(*common, y.minutes, x.begin, y.tail_start, y.best, y.quanta)
    if y.mark + x.change < mark:
        return Profile(*common, x.minutes, x.head_end, y.end, x.best, x.quanta)

    head = x.head_end if x.head_end < x.end else y.head_end
    tail = y.tail_start if y.tail_start > y.begin else x.tail_start
    best = max(x.best, y.best)
    quanta = x.quanta + y.quanta
    if x.tail_start < y.head_end:
        joined = y.head_end - x.tail_start
        best = max(best, (joined, TIE * x.tail_start))
        # Remove the unused minutes that now fit inside a single rental block.
        spare = (x.tail_start - x.end) % 15 + (y.begin - y.head_end) % 15
        quanta -= spare // 15
    return Profile(*common, x.minutes + y.minutes, head, tail, best, quanta)


class Usage:
    """Store endpoint deltas. A range posting touches at most two leaves."""

    def __init__(self, dates):
        self.size = 1 << (len(dates) - 2).bit_length()
        self.tree = [None] * (self.size * 2)
        self.index = {x: i + self.size for i, x in enumerate(dates)}
        for a, b in zip(dates[:-1], dates[1:]):
            self.tree[self.index[a]] = constant(a, b, 0)
        for node in reversed(range(1, self.size)):
            self.pull(node)

    def pull(self, node):
        self.tree[node] = concatenate(self.tree[node * 2], self.tree[node * 2 + 1])

    def post(self, lo, hi, quantity):
        for point, delta in ((lo, SIGN * quantity), (hi, -SIGN * quantity)):
            node = self.index[point]
            if node == len(self.tree) or self.tree[node] is None:
                continue
            leaf = self.tree[node]
            self.tree[node] = constant(leaf.begin, leaf.end, leaf.change + delta)
            while node > 1:
                node //= 2
                self.pull(node)

    def quote(self, lo, hi, target):
        start, stop = self.index[lo], self.index[hi]
        baseline = 0
        node = start
        while node > 1:
            if node % 2:
                baseline += self.tree[node - 1].change
            node //= 2
        left = right = None
        while start < stop:
            if start % 2:
                left = concatenate(left, self.tree[start])
                start += 1
            if stop % 2:
                stop -= 1
                right = concatenate(self.tree[stop], right)
            start //= 2
            stop //= 2
        profile = concatenate(left, right)
        extreme = profile.mark + baseline
        bill = max(0, extreme - SIGN * target) * profile.quanta
        length, encoded = profile.best
        begin = TIE * encoded
        total = profile.area + baseline * (hi - lo)
        return [SIGN * total, SIGN * extreme, profile.minutes, begin, begin + length, bill]
'''
