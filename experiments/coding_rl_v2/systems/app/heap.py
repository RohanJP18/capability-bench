"""Two high-water marks per target with lazy deletion of obsolete versions."""

from collections import defaultdict
from heapq import heappop, heappush


class Peaks:
    def __init__(self, domain_count):
        self.values = {}
        self.queues = defaultdict(list)

    def record(self, node, outage, pair):
        self.values[node, outage] = pair
        for axis, value in enumerate(pair):
            if value > 0:
                heappush(self.queues[node, axis], (-value, outage))

    def largest(self, node, axis):
        queue = self.queues[node, axis]
        while queue:
            neg, outage = queue[0]
            if self.values[node, outage][axis] == -neg:
                return -neg, outage
            heappop(queue)
        return 0, -1
