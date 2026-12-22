"""A finite, seed-selected family of standalone Python workers."""

from functools import lru_cache
from random import Random

INSTRUCTION = (
    "Repair solve(request) in the Python worker. Each input line is a JSON object with "
    "slots W (1..5) and jobs (0..6 entries). Each job [release,last,duration,home] "
    "needs duration consecutive ticks (1..3), all within the inclusive window "
    "release..last (0..7). Its slot must be home or W-1-home, numbered 0..W-1. "
    "A slot holds at most one job per tick. Jobs may run in any order. For each line "
    "return any valid list of integer [start,slot] pairs in input job order, [] for no "
    "jobs, or JSON null exactly when impossible. Keep one JSON result per line. "
    "You may combine the proposed edits. Some suggestions introduce errors."
)


def check_params(seed: int, level: int) -> None:
    if type(seed) is not int or type(level) is not int or level not in (1, 2, 3):
        raise ValueError("expected an integer seed and level 1, 2, or 3")


@lru_cache(maxsize=256)
def _variant(seed: int, level: int) -> tuple[str, tuple[tuple[str, str], ...], int]:
    """Use immutable local templates. No text is sourced from a caller."""
    rng = Random(f"rack-v1/starter/{seed}/{level}")
    width = rng.choice(("width", "slots", "size"))
    home = rng.choice(("home", "bay", "primary"))
    duration = rng.choice(("length", "duration", "span"))
    release = rng.choice(("ready", "release", "earliest"))
    last = rng.choice(("last", "deadline", "through"))
    time = rng.choice(("tick", "start", "at"))
    base, offset = rng.choice(((f"{last} - {duration}", 2), (f"{last} + 1 - {duration}", 1)))
    reflect = rng.choice((f"{width} - {home} - 1", f"{width} - 1 - {home}"))
    hold = rng.choice((f"{time} + {duration}", f"{duration} + {time}"))
    sign = (" - 1", " + 1")
    choices = [
        (f"first = {release}", f"first = {release}{rng.choice(sign)}"),
        (f"stop = {base} + {offset}", f"stop = {base} + {offset + rng.choice((-1, 1))}"),
        (f"other = {reflect}", f"other = {width} - {home}{rng.choice(('', ' - 2'))}"),
        (f"end = {hold}", f"end = {hold}{rng.choice(sign)}"),
    ]
    order = rng.sample(range(4), 4)
    faults = set(rng.sample(range(4), level))
    lines = [pair[int(i in faults)] for i, pair in enumerate(choices)]
    edits = tuple((lines[i], choices[i][int(i not in faults)]) for i in order)
    mask = sum(1 << bit for bit, index in enumerate(order) if index in faults)
    source = f"""import json
import sys


def solve(request):
    {width} = request["slots"]
    jobs = request["jobs"]

    def place(i, busy):
        if i == len(jobs):
            return []
        {release}, {last}, {duration}, {home} = jobs[i]
        {lines[0]}
        {lines[1]}
        {lines[2]}
        for {time} in range(first, stop):
            {lines[3]}
            for slot in dict.fromkeys(({home}, other)):
                needed = {{(slot, t) for t in range({time}, end)}}
                if busy.isdisjoint(needed):
                    tail = place(i + 1, busy | needed)
                    if tail is not None:
                        return [[{time}, slot]] + tail
        return None

    return place(0, set())


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
"""
    return source, edits, mask


def starter(seed: int, level: int) -> dict:
    source, edits, _ = _variant(seed, level)
    return {"starter": source, "edits": [{"old": old, "new": new} for old, new in edits]}


def repair_mask(seed: int, level: int) -> int:
    return _variant(seed, level)[2]


@lru_cache(maxsize=256)
def _solver(seed: int, level: int, mask: int):
    source, edits, _ = _variant(seed, level)
    for i, (old, new) in enumerate(edits):
        if mask & (1 << i):
            source = source.replace(old, new)
    namespace = {"__name__": "rack_generated"}
    exec(compile(source, "<generated-rack>", "exec"), namespace)
    return namespace["solve"]


def trusted(task: dict, mask: int) -> list:
    """Only regenerate and run our fixed template. Never compile submitted text."""
    seed, level = task["seed"], task["level"]
    check_params(seed, level)
    if type(mask) is not int or not 0 <= mask < 16:
        raise ValueError("expected a four-bit mask")
    for key, value in starter(seed, level).items():
        if task["public"][key] != value:
            raise ValueError("unrecognized worker or edits")
    solve = _solver(seed, level, mask)
    return [solve(case) for case in task["cases"]]
