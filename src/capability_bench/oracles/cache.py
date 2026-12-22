import json
from time import perf_counter

from ..probes import State
from ..randomness import canonical_json, digest
from .matching import maximum_matching
from .state_interpreter import execute


def solve(data):
    if data.kind == "planning":
        from .planning import solve as search

        result = search(data.public())
        return {"plan": result["optimal"]} if result else None
    if isinstance(data, State):
        return execute(data)
    g = data.graph
    witness = maximum_matching(g)
    if len(witness) != len(g.projects):
        return None
    return {k: witness[k] for k in g.projects}


def cached(db, task, version="matching-1/interpreter-1"):
    if task.data.kind == "planning":
        version = "planning-mask-1"
    settings = {"capacity": 1, "range": 99}
    key = digest([task.task_hash, version, settings])
    row = db.execute("SELECT answer FROM oracle_cache WHERE key=?", (key,)).fetchone()
    if row:
        return dict(json.loads(row[0])), True
    start = perf_counter()
    answer = solve(task.data)
    if answer is None:
        raise ValueError("infeasible")
    db.execute(
        "INSERT INTO oracle_cache VALUES(?,?,?,?,?,?)",
        (
            key,
            task.task_hash,
            version,
            digest(settings),
            canonical_json(tuple(answer.items())),
            perf_counter() - start,
        ),
    )
    return answer, False
