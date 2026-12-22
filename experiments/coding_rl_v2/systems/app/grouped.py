"""Validate one destination at a time. Stop writing at the first conflict."""

from collections import defaultdict


def decide(ledger, rows):
    patches = defaultdict(list)
    for key in rows:
        patches[key[0]].append(key)
    before = {}
    for node in sorted(patches):
        for key in patches[node]:
            before[key] = ledger.rows[key]
            ledger.adjust(key, rows[key])
        conflict = ledger.violation(node)
        if conflict is not None:
            for key in before:
                cpu, ram = before[key]
                x, y = ledger.rows[key]
                ledger.adjust(key, (cpu - x, ram - y))
            return conflict
    return None
