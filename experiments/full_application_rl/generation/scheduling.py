"""Build a finite-capacity production planner and an independent discrete-time model."""

import json
import random

_RANK = (
    "earliest due",
    "earliest release",
    "shortest duration",
    "longest duration",
    "least slack (due minus release minus duration)",
    "highest priority",
    "lowest ID",
)


def _reference(request, rules):
    """Rescan each frontier, then test discrete occupancy one minute at a time."""
    pending = {row[0]: row for row in request["jobs"]}
    occupied = {(bay, tick) for bay, lo, hi in request["closed"] for tick in range(lo, hi)}
    busy = set()
    ends = {}
    plan, missed, blocked = [], [], []

    def rank(key):
        _, release, duration, due, priority, *_ = pending[key]
        values = (due, release, duration, -duration, due - release - duration, -priority, key)
        return values[_RANK.index(rules["rank"])], key

    while pending:
        current = min((k for k, v in pending.items() if pending.keys().isdisjoint(v[7])), key=rank)
        _, release, duration, due, _, bays, tool, parents = pending.pop(current)
        if not ends.keys() >= set(parents):
            blocked.append(current)
            continue
        for start in range(release, due - duration + 1):
            if any(start - ends[k] < rules["handoff"] for k in parents):
                continue
            end = start + duration
            if any((tool, tick) in busy for tick in range(start, end)):
                continue
            interval = range(start, end + rules["cleanup"])
            choices = [bay for bay in bays if all((bay, t) not in occupied for t in interval)]
            if choices:
                selected = (min if rules["bay_tie"] == "lowest" else max)(choices)
                occupied.update((selected, tick) for tick in interval)
                busy.update((tool, tick) for tick in range(start, end))
                ends[current] = end
                plan.append([current, selected, start, end])
                break
        else:
            missed.append(current)
    return {"plan": sorted(plan), "missed": sorted(missed), "blocked": sorted(blocked)}


def _workload(seed):
    # Shared diagnostic panel. Its inputs do not depend on the chosen dispatch policy.
    ranking = [
        ["a", 3, 4, 120, 1],
        ["b", 5, 3, 110, 2],
        ["c", 0, 5, 120, 1],
        ["d", 3, 1, 120, 0],
        ["e", 4, 10, 120, 0],
        ["f", 10, 7, 111, 0],
        ["g", 3, 4, 120, 4],
    ]
    cases = [
        {
            "closed": [["west", 0, 1]],
            "jobs": [
                ["cut", 0, 3, 3, 2, ["east"], "saw", []],
                ["fit", 0, 2, 12, 1, ["west"], "jig", ["cut"]],
                ["trim", 0, 2, 12, 1, ["east"], "blade", ["cut"]],
            ],
        },
        {
            "closed": [],
            "jobs": [
                ["a", 0, 4, 30, 1, ["x"], "saw", []],
                ["b", 0, 2, 30, 1, ["y"], "jig", ["a"]],
            ],
        },
        {
            "closed": [],
            "jobs": [
                ["a", 0, 3, 30, 1, ["x"], "saw", []],
                ["b", 0, 3, 30, 1, ["x"], "jig", []],
            ],
        },
        {
            "closed": [],
            "jobs": [
                ["a", 0, 3, 3, 1, ["x"], "saw", []],
                ["b", 0, 3, 2, 1, ["y"], "jig", []],
            ],
        },
        {
            "closed": [["x", 0, 15]],
            "jobs": [row + [["x"], "drill", []] for row in ranking],
        },
        {"closed": [], "jobs": [["a", 0, 1, 8, 1, ["y", "z", "x"], "pin", []]]},
        {
            "closed": [],
            "jobs": [
                ["a", 0, 3, 30, 1, ["x"], "saw", []],
                ["b", 0, 3, 30, 1, ["x"], "jig", []],
                ["c", 0, 3, 30, 1, ["y"], "pot", ["a"]],
                ["d", 0, 3, 30, 1, ["z"], "bit", ["a", "b"]],
            ],
        },
        {"closed": [], "jobs": []},
        {
            "closed": [["x", 2, 5], ["x", 4, 7], ["y", 0, 2]],
            "jobs": [
                ["a", 0, 2, 7, 1, ["x"], "saw", []],
                ["b", 1, 3, 14, 2, ["y"], "jig", ["a"]],
                ["c", 2, 4, 22, 3, ["x", "y"], "saw", ["b"]],
            ],
        },
        {
            "closed": [["x", 6, 8], ["x", 8, 9]],
            "jobs": [
                ["first", 8, 2, 11, 4, ["x"], "bit", []],
                ["gap", 0, 2, 12, 1, ["x"], "bit", []],
                ["next", 2, 3, 13, 2, ["y"], "bit", []],
            ],
        },
    ]
    rng = random.Random(seed)
    bays = ["north", "south", "west"]
    for size in range(5, 17):
        closed = []
        for _ in range(rng.randrange(6)):
            start = rng.randrange(19)
            closed.append([rng.choice(bays), start, start + rng.randint(1, 7)])
        jobs = []
        ids = [f"p{i}" for i in range(size)]
        for j, name in enumerate(ids):
            release = rng.randrange(10)
            jobs.append(
                [
                    name,
                    release,
                    rng.randint(1, 7),
                    release + rng.randint(3, 38),
                    rng.randrange(5),
                    rng.sample(bays, rng.randint(1, 3)),
                    rng.choice(["mill", "lathe", "press", "level"]),
                    rng.sample(ids[:j], rng.randint(0, min(3, j))),
                ]
            )
        rng.shuffle(jobs)
        cases.append({"closed": closed, "jobs": jobs})
    return cases


def _files(rules):
    expression = (
        "job.due",
        "job.release",
        "job.duration",
        "-job.duration",
        "job.due - job.release - job.duration",
        "-job.priority",
        "job.id",
    )[_RANK.index(rules["rank"])]
    return {
        "worker.py": """import json
import sys

from dispatch import schedule
from workorder import Job


def solve(request):
    jobs = [Job(*row) for row in request["jobs"]]
    return schedule(jobs, request["closed"])


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
""",
        "workorder.py": """from typing import NamedTuple


class Job(NamedTuple):
    id: str
    release: int
    duration: int
    due: int
    priority: int
    bays: list
    tool: str
    after: list


class Slot(NamedTuple):
    bay: str
    start: int
    end: int
""",
        "dispatch.py": """from bookings import Bookings
from frontier import unlocked
from handoff import earliest
from manifest import Manifest
from placement import choose


def schedule(jobs, closed):
    board = Bookings(closed)
    result = Manifest()
    for job in unlocked(jobs):
        ready = earliest(job, result.planned)
        if ready is None:
            result.blocked.append(job.id)
            continue
        slot = choose(board, job, ready)
        if slot is None:
            result.missed.append(job.id)
            continue
        board.book(job, slot)
        result.planned[job.id] = slot
    return result.export()
""",
        "frontier.py": """from collections import defaultdict

from ranking import Queue


def unlocked(jobs):
    successors = defaultdict(list)
    remaining = {}
    queue = Queue()
    for job in jobs:
        remaining[job.id] = len(job.after)
        for parent in job.after:
            successors[parent].append(job)
        if not job.after:
            queue.offer(job)

    while queue.pending:
        job = queue.take()
        yield job
        for child in successors[job.id]:
            remaining[child.id] -= 1
            if remaining[child.id] == 0:
                queue.offer(child)
""",
        "ranking.py": f"""import heapq


class Queue:
    def __init__(self):
        self.pending = []

    def offer(self, job):
        score = {expression}
        heapq.heappush(self.pending, (score, job.id, job))

    def take(self):
        return heapq.heappop(self.pending)[2]
""",
        "handoff.py": f"""LAG = {rules["handoff"]}


def earliest(job, placed):
    ready = job.release
    for parent in job.after:
        if parent not in placed:
            return None
        slot = placed[parent]
        ready = max(ready, slot.end + LAG)
    return ready
""",
        "bookings.py": f"""from bisect import insort
from collections import defaultdict
from heapq import merge

CLEAN = {rules["cleanup"]}


class Bookings:
    def __init__(self, closed):
        self.bays = defaultdict(list)
        self.tools = defaultdict(list)
        for bay, start, end in sorted(closed):
            self.bays[bay].append((start, end))

    def book(self, job, slot):
        clear = slot.end + CLEAN
        insort(self.bays[slot.bay], (slot.start, clear))
        insort(self.tools[job.tool], (slot.start, slot.end))

    def holds(self, bay, tool):
        rooms = ((lo, hi, CLEAN) for lo, hi in self.bays[bay])
        kits = ((lo, hi, 0) for lo, hi in self.tools[tool])
        return merge(rooms, kits)
""",
        "gaps.py": """def next_open(start, length, holds):
    for left, right, cleanup in holds:
        if right <= start:
            continue
        if start + length + cleanup > left:
            start = right
    return start
""",
        "placement.py": f"""from gaps import next_open
from workorder import Slot


def choose(board, job, ready):
    best = None
    for bay in sorted(job.bays, reverse={rules["bay_tie"] == "highest"}):
        start = next_open(ready, job.duration, board.holds(bay, job.tool))
        end = start + job.duration
        if end <= job.due and (best is None or start < best.start):
            best = Slot(bay, start, end)
    return best
""",
        "manifest.py": """class Manifest:
    def __init__(self):
        self.planned = {}
        self.blocked = []
        self.missed = []

    def export(self):
        rows = [[key, *self.planned[key]] for key in sorted(self.planned)]
        return {
            "plan": rows,
            "missed": sorted(self.missed),
            "blocked": sorted(self.blocked),
        }
""",
    }


def _edits(rules):
    release = (
        "handoff.py",
        "        ready = max(ready, slot.end + LAG)",
        "        ready = max(ready, slot.start + LAG)",
        "        ready = max(LAG + slot.end, ready)",
    )
    if rules["bay_tie"] == "highest":
        release = (
            "dispatch.py",
            "        slot = choose(board, job, ready)",
            "        slot = choose(board, job, job.release)",
            "        slot = choose(board, job, ready=ready)",
        )
    capacity = (
        "bookings.py",
        "        clear = slot.end + CLEAN",
        "        clear = slot.end",
        "        clear = CLEAN + slot.end",
    )
    if rules["cleanup"] % 2 == 0:
        capacity = (
            "gaps.py",
            "        if right <= start:",
            "        if left <= start:",
            "        if start >= right:",
        )
    check = "        if end <= job.due and (best is None or start < best.start):"
    wrong = "end <" if rules["handoff"] == 0 else "start <="
    deadline = (
        "placement.py",
        check,
        check.replace("end <=", wrong),
        "        if (best is None or start < best.start) and job.due >= end:",
    )
    return [release, capacity, deadline]


def build(index: int, *, seed=8191) -> dict:
    if type(index) is not int or not 0 <= index < 168:
        raise ValueError("invalid dispatch policy")
    rules = {
        "rank": _RANK[index % 7],
        "handoff": (index // 7) % 3,
        "cleanup": 1 + (index // 21) % 4,
        "bay_tie": "highest" if index >= 84 else "lowest",
    }
    cases = _workload(seed)
    expected = [_reference(case, rules) for case in cases]
    ticket = f"""Repair the shop planner. Conflicting promises strand crews at occupied bays.
Run python -B worker.py with one JSON request per line. Reply in JSON and reset per request.
Each job is [ID,release,duration,due,priority,eligible bays,tool,parent IDs]. Unique IDs
form a DAG. Closed rows [bay,start,end] cover integer minutes [start,end). From jobs
whose parents have all been decided, take {rules["rank"]}, then lowest ID. Reconsider
the frontier after each decision. A rejected parent blocks the job, transitively.
Otherwise book the earliest start at or after release and at least {rules["handoff"]}
minutes after every parent finishes. Break simultaneous bay ties by {rules["bay_tie"]}
bay name. The tool is exclusive through processing [start,end). Reserve the bay from
start through {rules["cleanup"]} extra cleanup minutes, avoiding closures and earlier
reservations. Backfill gaps. Touching intervals are allowed. Processing must end by
due inclusive or mark missed and reserve nothing. Sort each output list by job ID.
Plan rows give ID, bay, start and processing end.
Input {json.dumps(cases[0])}
Output {json.dumps(expected[0])}"""
    return {
        "semantic": rules,
        "ticket": ticket,
        "files": _files(rules),
        "edits": _edits(rules),
        "cases": cases,
        "expected": expected,
    }
