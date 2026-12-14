import random
from fractions import Fraction

from ..oracles.state_interpreter import execute
from ..probes import Operation, State, Tracking


def generate(c: Tracking, seed: int) -> State:
    rng = random.Random(seed)
    keys = [f"E{i + 1}.{j + 1}" for i in range(c.entities) for j in range(c.attributes)]
    initial = tuple((k, rng.randint(-9, 9)) for k in keys)
    q = Fraction(str(c.fraction)) * c.steps
    refs = rng.sample(range(c.steps), int(q) + int(q - int(q) > Fraction(1, 2)))
    positions = set(refs)
    adds = set(rng.sample(range(c.steps), (c.steps + 1) // 2))
    ops = []
    for i in range(c.steps):
        index = rng.randrange(len(keys))
        op = "ADD" if i in adds else "SET"
        if i in positions:
            other = (index // c.attributes + rng.randrange(1, c.entities)) % c.entities
            operand = keys[other * c.attributes + rng.randrange(c.attributes)]
            op += "_REF"
        else:
            operand = rng.randint(-9, 9)
            op += "_CONST"
        ops.append(Operation(op=op, target=keys[index], operand=operand))
    task = State(initial=initial, operations=tuple(ops))
    if execute(task) == dict(initial):
        raise ValueError("unchanged")
    return task


def explicit(task: State, positions: set[int] | None = None) -> State:
    trace = []
    execute(task, trace)
    ops = []
    for i, o in enumerate(task.operations):
        if isinstance(o.operand, str) and (positions is None or i in positions):
            o = Operation(
                op=o.op.replace("REF", "CONST"), target=o.target, operand=trace[i][o.operand]
            )
        ops.append(o)
    return State(initial=task.initial, operations=tuple(ops))


def distances(task: State):
    last = {}
    gaps = []
    for i, o in enumerate(task.operations, 1):
        if isinstance(o.operand, str):
            gaps.append(i - last.get(o.operand, 0))
        last[o.target] = i
    return gaps
