"""Apply the net change, undoing speculative reservations on conflict."""


def decide(ledger, rows):
    undo = {}
    for key, (cpu, ram) in rows.items():
        ledger.adjust(key, (cpu, ram))
        undo[key] = (-cpu, -ram)
    for node in dict.fromkeys(node for node, _ in rows):
        conflict = ledger.violation(node)
        if conflict is not None:
            for key in undo:
                ledger.adjust(key, undo[key])
            return conflict
    return None
