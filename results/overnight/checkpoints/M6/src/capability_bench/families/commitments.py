from typing import Literal

from ..oracles.matching import maximum_matching
from ..probes import Horizon, Ordered
from ..schemas import AllocationPayload, Record


def generate(c: Horizon, seed: int) -> Ordered:
    p = tuple(f"P{i + 1}" for i in range(c.n))
    r = tuple(f"R{i + 1}" for i in range(c.n))
    tail = list(r[2:])
    tail.insert((c.distance or c.n - 1) - 1, r[0])
    rows = ((p[0], r[:2]),) + tuple((k, (v,)) for k, v in zip(p[1:], tail, strict=True))
    return Ordered(
        graph=AllocationPayload(projects=p, resources=r, eligibility=rows), reversible=c.reversible
    )


class Action(Record):
    name: Literal["allocate", "undo_last", "observe", "finish"]
    resource: str | None = None


class Episode(Record):
    stack: tuple[str, ...] = ()
    history: tuple[Action, ...] = ()
    terminal: str | None = None
    error: str | None = None


def feasible(task: Ordered, stack: tuple[str, ...]) -> bool:
    """Can this prefix finish without undo? Never expose to the player."""
    g = task.graph
    if len(stack) > len(g.projects):
        return False
    try:
        residual = AllocationPayload.model_validate(
            g.model_dump() | {"fixed": tuple(zip(g.projects[: len(stack)], stack, strict=True))}
        )
    except ValueError:
        return False
    return len(maximum_matching(residual)) == len(g.projects)


def observe(task: Ordered, s: Episode):
    return {
        "graph": task.graph,
        "undo_enabled": task.reversible,
        "allocated": s.stack,
        "actions_left": 3 * len(task.graph.projects) + 2 - len(s.history),
        "terminal": s.terminal,
        "error": s.error,
    }


def step(task: Ordered, s: Episode, a: Action) -> Episode:
    if s.terminal:
        raise ValueError("Episode ended")
    g = task.graph
    n = len(g.projects)
    choices = dict(g.eligibility)
    stack = s.stack
    error = terminal = None
    history = s.history + (a,)
    if a.name == "allocate":
        if a.resource in choices[g.projects[len(stack)]] and a.resource not in stack:
            stack += (a.resource,)
        else:
            error = "invalid_resource"
    elif a.resource is not None:
        error = "unexpected_argument"
    elif a.name == "undo_last":
        if task.reversible and stack:
            stack = stack[:-1]
        else:
            error = "cannot_undo"
    elif a.name == "finish":
        error = "incomplete"
    if len(stack) == n:
        terminal = "success"
    elif not task.reversible and not set(choices[g.projects[len(stack)]]) - set(stack):
        terminal = "blocked"
    elif len(history) >= 3 * n + 2:
        terminal = "budget"
    return Episode(stack=stack, history=history, error=error, terminal=terminal)


def diagnose(task: Ordered, actions: tuple[Action, ...]):
    s = Episode()
    first = lost = restored = None
    previous = feasible(task, ())
    for i, a in enumerate(actions, 1):
        s = step(task, s, a)
        current = feasible(task, s.stack)
        if a.name == "allocate" and not s.error and first is None:
            first = current
        if previous and not current and lost is None:
            lost = i
        if not previous and current and restored is None:
            restored = i
        previous = current
    return s, {"first_feasible": first, "first_loss": lost, "first_recovery": restored}
