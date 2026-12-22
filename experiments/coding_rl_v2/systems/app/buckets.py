"""Route releases directly to the next observable event time."""

from bisect import bisect_left
from collections import defaultdict


class Releases:
    def __init__(self, events):
        self.ticks = [event[0] for event in events]
        self.slots = defaultdict(list)

    def ready(self, tick):
        return self.slots.pop(tick, ())

    def add(self, entry):
        deadline, node, cpu, ram = entry
        index = bisect_left(self.ticks, deadline)
        if index < len(self.ticks):
            self.slots[self.ticks[index]].append((node, cpu, ram))
