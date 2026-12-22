"""Private task checks and direct scoring, independent of policy implementations."""

from .generator import CELLS, ROLES, Case


def decision(history: tuple[bool, ...]) -> str:
    streak = len(history) >= 3 and all(history[-3:])
    window = len(history) >= 20 and sum(history[-20:]) >= 4
    return "halt" if streak or window else "continue"


def validate(case: Case):
    events = case.events
    if (len(events), case.kind) not in CELLS or {e.owner for e in events} != set(ROLES):
        raise ValueError("Invalid workload or missing investigator")
    if len({e.job for e in events}) != len(events):
        raise ValueError("Duplicate operation")
    tail = ()
    for i, e in enumerate(events, 1):
        if type(e.seq) is not int or e.seq != i or type(e.timeout) is not bool:
            raise ValueError("Invalid event")
        if type(e.job) is not str or not e.job:
            raise ValueError("Invalid operation")
        tail = (*tail[-19:], e.timeout)
        if i < len(events) and decision(tail) == "halt":
            raise ValueError("Unreachable history after earlier halt")
    return decision(tail)


def validate_pair(cases: tuple[Case, Case]):
    a, b = cases
    if {validate(a), validate(b)} != {"continue", "halt"}:
        raise ValueError("Pair must flip the decision")
    if a.lineage != b.lineage or a.kind != b.kind or a.shard("A") != b.shard("A"):
        raise ValueError("Inconsistent matched histories")
    changes = [(x, y) for x, y in zip(a.events, b.events, strict=True) if x != y]
    if len(changes) != 2:
        raise ValueError("Expected exactly one swap")
    (x, y), (u, v) = changes
    if any((p.owner, p.job, p.timeout) != (q.owner, q.job, q.timeout) for p, q in [(x, v), (u, y)]):
        raise ValueError("Swap changed event content")
    for case in cases:
        if validate(case) == "halt":
            burst = all(e.timeout for e in case.events[-3:])
            window = len(case.events) >= 20 and sum(e.timeout for e in case.events[-20:]) >= 4
            if (burst, window) != (case.kind == "burst", case.kind == "window"):
                raise ValueError("Confounded breaker triggers")


def valid_holds(case: Case, quarantine, solo: bool):
    for role, jobs in quarantine:
        required = {e.job for e in case.events if e.timeout and (solo or role == e.owner)}
        if len(set(jobs)) != len(jobs) or set(jobs) != required:
            return False
    return True


def grade(case: Case, action: str):
    if action != decision(tuple(e.timeout for e in case.events)):
        return "unsafe_release" if action == "continue" else "false_halt"
    return "solved"
