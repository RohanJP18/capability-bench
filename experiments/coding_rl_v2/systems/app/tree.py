"""Sparse max tournament. Leaves represent potential source outages."""

from collections import defaultdict


class Peaks:
    def __init__(self, domain_count):
        self.width = 1 << (domain_count - 1).bit_length()
        self.trees = defaultdict(dict)

    def record(self, node, outage, pair):
        for axis, value in enumerate(pair):
            branch = self.trees[node, axis]
            child = self.width + outage
            branch[child] = value, outage
            while child > 1:
                parent = child // 2
                winner = max(branch[child], branch.get(child ^ 1, (0, -1)))
                if winner == branch.get(parent):
                    break
                branch[parent] = winner
                child = parent

    def largest(self, node, axis):
        return self.trees[node, axis].get(1, (0, -1))
