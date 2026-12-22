"""Weighted edge response cache with tag invalidation and a logical clock."""

import json
import random
from itertools import product

_PROFILES = list(product(range(4, 11), (2, 4, 6, 9), ("fifo", "lfu", "largest"), (False, True)))


def _reference(request, rules):
    """Maintain a write-ordered list and decrement relative lifetimes on waits."""
    active = []
    reads = []
    evictions = []
    ttl = rules["ttl"]
    for action in request:
        match action:
            case ["put", key, version, size, labels]:
                if size > rules["capacity"]:
                    continue
                active = [row for row in active if row["key"] != key]
                while sum(row["size"] for row in active) + size > rules["capacity"]:
                    candidates = active
                    if rules["policy"] == "lfu":
                        fewest = min(row["hits"] for row in active)
                        candidates = [row for row in active if row["hits"] == fewest]
                    elif rules["policy"] == "largest":
                        largest = max(row["size"] for row in active)
                        candidates = [row for row in active if row["size"] == largest]
                    victim = candidates[0]
                    evictions.append(victim["key"])
                    active.remove(victim)
                active.append(
                    dict(key=key, version=version, size=size, labels=labels, left=ttl, hits=0)
                )
            case ["get", key]:
                for row in active:
                    if row["key"] == key:
                        reads.append(row["version"])
                        row["hits"] += 1
                        if rules["sliding"]:
                            row["left"] = ttl
                        break
                else:
                    reads.append(-1)
            case ["wait", delta]:
                for row in active:
                    row["left"] -= delta
                active = [row for row in active if row["left"] > 0]
            case ["purge", label]:
                active = [row for row in active if label not in row["labels"]]
            case _:
                raise ValueError(action)
    state = sorted([row["key"], row["version"], row["left"]] for row in active)
    return [reads, evictions, state]


def _cases(seed, rules):
    ttl = rules["ttl"]
    public = [
        ["put", "a", 7, 1, ["news", "us"]],
        ["put", "b", 8, 1, ["sports", "us"]],
        ["put", "c", 4, 1, ["eu"]],
        ["purge", "us"],
        ["get", "a"],
        ["get", "b"],
        ["get", "c"],
    ]
    pressure = [["put", key, i, 1, ["p"]] for i, key in enumerate("kjihgfedcba")]
    start = ["put", "q", 3, 1, ["release"]]
    lookup = ["get", "q"]
    age = [start, ["wait", 1], lookup]
    cases = [
        public,
        [],
        pressure,
        age,
        [
            ["put", "a", 2, 1, ["site"]],
            ["put", "b", 3, 1, ["site"]],
            ["put", "c", 4, 2, ["site"]],
            ["get", "a"],
            *pressure[:7],
        ],
        public[:4],
        [start, ["put", "q", 4, 1, ["patch"]], ["purge", "release"], lookup],
        [start, ["put", "q", 4, 11, ["patch"]], lookup],
        [start, ["purge", "release"], ["purge", "release"], lookup, start],
        [lookup, start, ["wait", 20], lookup, start],
        [start, lookup, lookup, pressure[0], start, *pressure[1:]],
        [["wait", 7], start, ["wait", 1], lookup],
        [start, ["wait", ttl], lookup],
        [*age, ["wait", ttl - 1], lookup],
        [["put", "r", 8, rules["capacity"], ["p"]], start],
        [*pressure, ["put", "x", 99, rules["capacity"], ["p"]], ["purge", "p"]],
        # Keep a receipt for hits around each deadline, even if a purge follows.
        [
            *age,
            ["wait", ttl - 1],
            lookup,
            ["wait", ttl],
            lookup,
            ["purge", "release"],
            *public,
            *pressure,
            ["get", "c"],
            ["get", "q"],
        ],
        # Expiration and purge change who competes for space on subsequent writes.
        [*age, ["wait", ttl - 1], *public, *pressure, lookup],
    ]
    rng = random.Random(seed)
    for n in range(24, 36):
        events = []
        for _ in range(n):
            op = rng.randrange(10)
            key = rng.choice("abcde")
            if op < 5:
                tags = rng.sample(["blue", "west", "wiki", "live"], rng.randint(1, 3))
                events.append(["put", key, rng.randrange(100), rng.randint(1, 6), tags])
            elif op < 8:
                events.append(["get", key])
            elif op == 8:
                events.append(["purge", rng.choice(["blue", "west", "wiki", "live"])])
            else:
                events.append(["wait", rng.randint(1, ttl)])
        cases.append(events)
    return cases


def _application(rules, index):
    policy = rules["policy"]
    prefix = {"fifo": "", "lfu": "entry.hits, ", "largest": "-entry.size, "}[policy]
    files = {
        "worker.py": """import json
import sys

from commands import parse
from edge import replay


def solve(request):
    return replay(parse(request))


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
""",
        "commands.py": """from typing import NamedTuple


class Write(NamedTuple):
    key: str
    version: int
    size: int
    tags: tuple[str, ...]


def parse(request):
    for event in request:
        match event:
            case ["put", key, version, size, tags] if size > 0:
                yield Write(key, version, size, tuple(tags))
            case ["wait", delta] if delta >= 0:
                yield ("wait", delta)
            case ["purge" | "get", _]:
                yield tuple(event)
            case _:
                raise ValueError("Invalid command")
""",
        "expiry.py": f"""TTL = {rules["ttl"]}


def deadline(now):
    return now + TTL


def expired(entries, now):
    return [key for key, item in entries.items() if item.expires <= now]
""",
        "responses.py": f"""from dataclasses import dataclass

from commands import Write
from expiry import deadline

SLIDING = {rules["sliding"]}


@dataclass
class Entry:
    payload: Write
    order: int
    expires: int
    hits: int = 0

    @property
    def size(self):
        return self.payload.size

    def read(self, now):
        self.hits += 1
        if SLIDING:
            self.expires = deadline(now)
        return self.payload.version
""",
        "tag_index.py": """class TagIndex:
    def __init__(self):
        self.members = {}

    def register(self, item):
        for tag in item.tags:
            self.members.setdefault(tag, set()).add(item.key)

    def forget(self, item):
        for tag in item.tags:
            bucket = self.members[tag]
            bucket.remove(item.key)
            if not bucket:
                del self.members[tag]

    def targets(self, tag):
        return list(self.members.get(tag, ()))
""",
        "inventory.py": """from tag_index import TagIndex


class Inventory:
    def __init__(self):
        self.entries = {}
        self.tags = TagIndex()
        self.used = 0

    def insert(self, entry):
        self.entries[entry.payload.key] = entry
        self.tags.register(entry.payload)
        self.used += entry.size

    def remove(self, key):
        entry = self.entries.pop(key)
        self.tags.forget(entry.payload)
        self.used -= entry.size
""",
        "eviction.py": f"""def rank(entry):
    return {prefix}entry.order


def victim(entries):
    candidate = min(entries.values(), key=rank)
    return candidate.payload.key
""",
        "admission.py": f"""from eviction import victim
from expiry import deadline
from responses import Entry

LIMIT = {rules["capacity"]}


def admit(stock, write, order, now, evictions):
    if write.size > LIMIT:
        return
    if write.key in stock.entries:
        stock.remove(write.key)
    while stock.entries and stock.used + write.size > LIMIT:
        key = victim(stock.entries)
        stock.remove(key)
        evictions.append(key)
    stock.insert(Entry(write, order, deadline(now)))
""",
        "report.py": """def snapshot(stock, now):
    rows = []
    for key in sorted(stock.entries):
        item = stock.entries[key]
        rows.append([key, item.payload.version, item.expires - now])
    return rows
""",
        "edge.py": """from admission import admit
from commands import Write
from expiry import expired
from inventory import Inventory
from report import snapshot


def replay(commands):
    stock = Inventory()
    reads = []
    evictions = []
    now = 0
    for order, command in enumerate(commands):
        match command:
            case Write():
                admit(stock, command, order, now, evictions)
            case ("get", key):
                entry = stock.entries.get(key)
                reads.append(entry.read(now) if entry else -1)
            case ("wait", delta):
                now += delta
                for key in expired(stock.entries, now):
                    stock.remove(key)
            case ("purge", tag):
                for key in stock.tags.targets(tag):
                    stock.remove(key)
    return [reads, evictions, snapshot(stock, now)]
""",
    }
    expiry = (
        "expiry.py",
        "    return [key for key, item in entries.items() if item.expires <= now]",
        "    return [key for key, item in entries.items() if item.expires < now]",
        "    return [key for key in entries if now >= entries[key].expires]",
    )
    if (index // 2) % 2:
        expiry = (
            "responses.py",
            "        if SLIDING:",
            "        if not SLIDING:",
            "        if SLIDING is True:",
        )
    eviction = (
        "eviction.py",
        "    candidate = min(entries.values(), key=rank)",
        "    candidate = max(entries.values(), key=rank)",
        "    candidate = sorted(entries.values(), key=rank)[0]",
    )
    if (index // 4) % 2:
        eviction = (
            "admission.py",
            "    while stock.entries and stock.used + write.size > LIMIT:",
            "    while stock.entries and stock.used + write.size >= LIMIT:",
            "    while stock.used > LIMIT - write.size:",
        )
    purge = (
        "tag_index.py",
        "        return list(self.members.get(tag, ()))",
        "        return sorted(self.members.get(tag, ()))[:1]",
        "        return self.members.get(tag, set()).copy()",
    )
    if (index // 8) % 2:
        purge = (
            "edge.py",
            "                for key in stock.tags.targets(tag):",
            "                for key in list(stock.entries):",
            "                for key in sorted(stock.tags.targets(tag)):",
        )
    return files, [expiry, eviction, purge]


def build(index: int, *, seed=8191) -> dict:
    if type(index) is not int or not 0 <= index < len(_PROFILES):
        raise ValueError("Unknown cache profile")
    capacity, ttl, policy, sliding = _PROFILES[index]
    rules = dict(capacity=capacity, ttl=ttl, policy=policy, sliding=sliding)
    files, edits = _application(rules, index)
    cases = _cases(seed, rules)
    expected = [_reference(request, rules) for request in cases]
    choice = {"fifo": "oldest write", "largest": "largest size", "lfu": "fewest hits"}[policy]
    renewal = "refresh the full TTL" if sliding else "leave the deadline unchanged"
    ticket = (
        "Repair our edge response cache. Readers see stale releases and unexpected misses.\n"
        "Run python -B worker.py with one JSON request per line. "
        "Reply in JSON and reset per request.\n"
        "Process an array in order, starting empty at time zero. Keys and tags are strings. "
        '["put",key,version,size,tags] stores a nonnegative integer version, positive integer '
        f"size and list of unique tags. Capacity is {capacity} units. Ignore an oversized write "
        "entirely. Otherwise remove the old key, then evict until the new entry fits. Choose "
        f"{choice} first, breaking ties by oldest write. Each write resets hits and grants "
        f'a TTL of {ttl} ticks. ["wait",n] advances by n nonnegative integer ticks. Expire '
        'at the deadline. Only waits advance time. ["get",key] records the version or -1 on '
        f'a miss. Hits increment hit count and {renewal}. ["purge",tag] removes every entry '
        "with that tag.\nReturn [get results in order,keys evicted for space in order,live "
        "entries as [key,version,ticks left] sorted by key].\n"
        f"Input {json.dumps(cases[0])}\nOutput {json.dumps(expected[0])}"
    )
    return dict(
        ticket=ticket, files=files, edits=edits, cases=cases, expected=expected, semantic=rules
    )
