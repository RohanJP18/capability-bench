from ..probes import State


def execute(task: State, trace: list | None = None) -> dict[str, int]:
    values = dict(task.initial)
    if trace is not None:
        trace.append(values.copy())
    for o in task.operations:
        value = values[o.operand] if isinstance(o.operand, str) else o.operand
        if o.op.startswith("ADD"):
            value += values[o.target]
        if not -99 <= value <= 99:
            raise OverflowError("range")
        values[o.target] = value
        if trace is not None:
            trace.append(values.copy())
    return values
