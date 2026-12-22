"""Compile an atomic lease patch into ledger deltas and deferred actions."""

from drain import retirement

SURGE = 100


def plan(zones, active, tick, edits):
    rows = {}
    pending = []

    def post(key, cpu, ram):
        old_cpu, old_ram = rows.get(key, (0, 0))
        rows[key] = old_cpu + cpu, old_ram + ram

    for key, *new in edits:
        old = active.get(key)
        if old:
            src, backup, cpu, ram, lag = old
            failure = zones[src]
            post((backup, failure), -((cpu * SURGE + 99) // 100), -ram)
            tail = retirement(tick, old, new)
            if tail:
                pending.append(tail)
            else:
                post((src, -1), -cpu, -ram)
        if new:
            src, backup, cpu, ram, lag = new
            post((src, -1), cpu, ram)
            post((backup, zones[src]), (cpu * SURGE + 99) // 100, ram)
    return rows, pending
