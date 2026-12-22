"""Meter ingestion with periodic checkpoints and replay after a crash."""

import json
import random
from itertools import product

_POLICIES = list(product(range(2, 9), (3, 5, 10, 15), ("sum", "max", "last"), ("meter", "window")))


def _reference(commands, rules):
    """Replay an append-only log, truncate on failure, then aggregate from scratch."""
    accepted = []
    durable = duplicates = lost = 0
    width = rules["minutes"]
    for command in commands:
        match command:
            case ["crash"]:
                lost += len(accepted) - durable
                del accepted[durable:]
            case ["flush"]:
                durable = len(accepted)
            case ["sample", meter, uid, minute, value]:
                bucket = minute // width
                if any(
                    meter == m and uid == i and (rules["scope"] == "meter" or b == bucket)
                    for m, i, b, _ in accepted
                ):
                    duplicates += 1
                    continue
                accepted.append((meter, uid, bucket, value))
                if len(accepted) - durable == rules["interval"]:
                    durable = len(accepted)
            case _:
                raise ValueError(command)

    groups = {}
    for meter, _, bucket, reading in accepted:
        groups.setdefault((meter, bucket), []).append(reading)
    rows = []
    for (meter, bucket), values in sorted(groups.items()):
        result = {"sum": sum(values), "max": max(values), "last": values[-1]}[rules["stat"]]
        rows.append([meter, bucket * width, len(values), result])
    return [rows, duplicates, lost]


def _cases(seed, rules):
    retry = [
        ["sample", "a", "x", 1, 7],
        ["sample", "a", "x", 1, 9],
        ["sample", "b", "x", 1, 3],
        ["sample", "a", "x", 91, 8],
    ]

    def crash_after(n):
        return [["sample", f"m{i}", f"k{i}", 1, i] for i in range(n)] + [["crash"]]

    cases = [retry, *(crash_after(n) for n in range(1, 9))]
    cases.extend(
        [
            retry[:3] + [["flush"], retry[-1]],
            [["sample", "a", str(t), t, 5] for t in (30, 7, 14)],
            [["sample", "a", "x", 1, 5], ["sample", "a", "y", 1, 2]],
            [],
            [["crash"], ["flush"], ["crash"]],
            [retry[0], ["crash"], retry[1], ["flush"], ["crash"], retry[0]],
            [
                ["sample", "n", "i", 2, -7],
                ["flush"],
                ["sample", "n", "j", 1, -8],
                ["crash"],
                ["sample", "n", "j", 1, -10],
            ],
        ]
    )
    # A retry can advance a checkpoint, changing which rows survive a crash.
    prefix = [["sample", "p", str(i), 1, i] for i in range(rules["interval"] - 1)]
    cases.append(
        crash_after(rules["interval"])
        + [["sample", "r", "solo", 1, 1], ["crash"]]
        + prefix
        + [prefix[-1], ["crash"], ["flush"]]
        + retry
        + [["sample", "z", "s", 30, 7], ["sample", "z", "t", 30, 2]]
    )
    rng = random.Random(seed)
    for n in range(20, 32):
        events = []
        for _ in range(n):
            op = rng.randrange(10)
            if op < 2:
                events.append([("flush", "crash")[op]])
            else:
                events.append(
                    [
                        "sample",
                        rng.choice("abc"),
                        rng.choice("wxyz"),
                        rng.randrange(19),
                        rng.randint(-20, 40),
                    ]
                )
        cases.append(events)
    return cases


def _application(rules, index):
    width = rules["minutes"]
    interval = rules["interval"]
    scope = rules["scope"]
    stat = rules["stat"]
    identity = "reading.meter, reading.uid"
    windowed = identity + ", reading.start"
    keys = windowed if scope == "window" else identity
    merge, wrong_merge, alternative = {
        "sum": ("old + value", "max(old, value)", "sum((old, value))"),
        "max": ("max(old, value)", "min(old, value)", "old if old > value else value"),
        "last": ("value", "old", "(old, value)[-1]"),
    }[stat]
    files = {
        "worker.py": """import json
import sys

from ingestion import run
from protocol import parse


def solve(request):
    return run(parse(request))


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
""",
        "protocol.py": """from readings import Reading


def parse(request):
    for event in request:
        match event:
            case ["sample", meter, uid, minute, value] if minute >= 0:
                yield Reading(meter, uid, minute, value)
            case ["flush"] | ["crash"]:
                yield event[0]
            case _:
                raise ValueError("Invalid event")
""",
        "readings.py": f"""from typing import NamedTuple

WIDTH = {width}


class Reading(NamedTuple):
    meter: str
    uid: str
    minute: int
    value: int

    @property
    def start(self):
        return self.minute - self.minute % WIDTH
""",
        "identity.py": f"""def key(reading):
    return {keys}


def repeated(reading, batch, disk):
    token = key(reading)
    return token in batch.tokens or token in disk.tokens
""",
        "batch.py": f"""from identity import key

INTERVAL = {interval}


class Batch:
    def __init__(self):
        self.rows = []
        self.tokens = set()

    def append(self, reading):
        self.rows.append(reading)
        self.tokens.add(key(reading))

    def full(self):
        return len(self.rows) == INTERVAL
""",
        "checkpoint.py": """from rollup import Summary


class Checkpoint:
    def __init__(self):
        self.tokens = set()
        self.totals = Summary()

    def commit(self, batch):
        for reading in batch.rows:
            self.totals.add(reading)
        self.tokens.update(batch.tokens)
""",
        "statistics_policy.py": f"""def accumulate(previous, value):
    if previous is None:
        return 1, value
    count, old = previous
    updated = {merge}
    return count + 1, updated
""",
        "rollup.py": """from statistics_policy import accumulate


class Summary:
    def __init__(self):
        self.windows = {}

    def add(self, reading):
        cell = reading.meter, reading.start
        prior = self.windows.get(cell)
        self.windows[cell] = accumulate(prior, reading.value)
""",
        "report.py": """def render(summary, duplicates, lost):
    rows = []
    for meter, start in sorted(summary.windows):
        count, statistic = summary.windows[meter, start]
        rows.append([meter, start, count, statistic])
    return [rows, duplicates, lost]
""",
        "ingestion.py": """from batch import Batch
from checkpoint import Checkpoint
from identity import repeated
from report import render


def run(events):
    batch = Batch()
    disk = Checkpoint()
    duplicates = lost = 0
    for event in events:
        if event == "flush":
            disk.commit(batch)
            batch = Batch()
        elif event == "crash":
            lost += len(batch.rows)
            batch = Batch()
        elif repeated(event, batch, disk):
            duplicates += 1
        else:
            batch.append(event)
            if batch.full():
                disk.commit(batch)
                batch = Batch()
    disk.commit(batch)
    return render(disk.totals, duplicates, lost)
""",
    }
    other = identity if scope == "window" else windowed
    if index % 3 == 1:
        other = keys.removeprefix("reading.meter, ")
    reversed_keys = ", ".join(reversed(keys.split(", ")))
    retry = (
        "identity.py",
        f"    return {keys}",
        f"    return {other}",
        f"    return {reversed_keys}",
    )
    if index % 3 == 2:
        retry = (
            "identity.py",
            "    return token in batch.tokens or token in disk.tokens",
            "    return token in disk.tokens",
            "    return token in disk.tokens or token in batch.tokens",
        )
    checkpoint = (
        "batch.py",
        "        return len(self.rows) == INTERVAL",
        "        return len(self.rows) > INTERVAL",
        "        return len(self.rows) >= INTERVAL",
    )
    if (index // 3) % 2:
        checkpoint = (
            "ingestion.py",
            '        if event == "flush":',
            '        if event in ("flush", "crash"):',
            '        if isinstance(event, str) and event != "crash":',
        )
    projection = (
        "readings.py",
        "        return self.minute - self.minute % WIDTH",
        "        return (self.minute - 1) // WIDTH * WIDTH",
        "        return self.minute // WIDTH * WIDTH",
    )
    if (index // 6) % 2:
        projection = (
            "statistics_policy.py",
            f"    updated = {merge}",
            f"    updated = {wrong_merge}",
            f"    updated = {alternative}",
        )
    return files, [retry, checkpoint, projection]


def build(index: int, *, seed=8191) -> dict:
    if type(index) is not int or not 0 <= index < len(_POLICIES):
        raise ValueError("Unknown meter profile")
    interval, minutes, stat, scope = _POLICIES[index]
    rules = dict(interval=interval, minutes=minutes, stat=stat, scope=scope)
    files, edits = _application(rules, index)
    cases = _cases(seed, rules)
    expected = [_reference(request, rules) for request in cases]
    key = "meter and id" if scope == "meter" else "meter, id and window"
    measure = {"sum": "sum", "max": "maximum", "last": "last value in arrival order"}[stat]
    ticket = (
        "Repair meter ingestion so device retries and restarts do not corrupt usage reports.\n"
        "Run python -B worker.py with one JSON request per line. "
        "Reply in JSON and reset per request.\n"
        'Process the array in order. ["sample",meter,id,minute,value] uses string meter and id, '
        "nonnegative integer event minute (possibly out of order) and signed integer value. "
        f"Use {minutes}-minute windows starting at multiples of {minutes}, left edge included. "
        f"Keep the first sample per {key}, ignoring and counting later duplicates even before "
        f"a flush. Persist every {interval} accepted samples since the last checkpoint or crash. "
        '["flush"] and end of input persist any partial batch. ["crash"] drops all pending '
        "samples and their deduplication keys. Persisted keys and rows survive.\n"
        "Return [rows,duplicate count,lost sample count]. Both counters span all crashes. "
        f"Rows are [meter,window start,count,{measure}] for nonempty groups sorted by meter "
        f"then start.\nInput {json.dumps(cases[0])}\nOutput {json.dumps(expected[0])}"
    )
    return dict(
        ticket=ticket, files=files, edits=edits, cases=cases, expected=expected, semantic=rules
    )
