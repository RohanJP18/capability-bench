"""Replay the control plane log. Each request describes a new cluster."""

import json
import sys
from collections import defaultdict

from admission import decide
from pressure import Peaks
from retirement import Releases
from routing import plan


class Ledger:
    def __init__(self, request):
        self.limits = request["limit"]
        self.rows = defaultdict(lambda: (0, 0))
        self.peaks = Peaks(max(request["zone"]) + 1)

    def adjust(self, key, amount):
        cpu, ram = self.rows[key]
        pair = cpu + amount[0], ram + amount[1]
        self.rows[key] = pair
        node, outage = key
        if outage != -1:
            self.peaks.record(node, outage, pair)

    def violation(self, node):
        for axis, cap in enumerate(self.limits[node]):
            direct = self.rows[node, -1][axis]
            if direct > cap:
                return [node, -1]
            extra, outage = self.peaks.largest(node, axis)
            if direct + extra > cap:
                return [node, outage]
        return None


def solve(request):
    active = {}
    ledger = Ledger(request)
    releases = Releases(request["events"])
    results = []
    for tick, edits in request["events"]:
        for node, cpu, ram in releases.ready(tick):
            ledger.adjust((node, -1), (-cpu, -ram))

        rows, retirements = plan(request["zone"], active, tick, edits)
        rejection = decide(ledger, rows)
        results.append(rejection)
        if rejection is None:
            for key, *new in edits:
                if new:
                    active[key] = new
                else:
                    active.pop(key, None)
            for entry in retirements:
                releases.add(entry)
    return results


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))))
