"""Pending releases ordered by completion tick."""

from heapq import heappop, heappush


class Releases:
    def __init__(self, events):
        self.queue = []

    def ready(self, tick):
        while self.queue and self.queue[0][0] <= tick:
            _, node, cpu, ram = heappop(self.queue)
            yield node, cpu, ram

    def add(self, entry):
        heappush(self.queue, entry)
