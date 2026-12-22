"""Timed parcel routing under shared trunk and last-mile capacity."""

import json
import random
from itertools import combinations, pairwise


def _reference(request, rules):
    """Test chronological leg subsets independently of the worker's hub search."""
    legs = sorted(request["legs"], key=lambda leg: leg[3])
    used = {leg[0]: 0 for leg in legs}
    booked, held = [], []

    def order(row):
        return (row[4] if rules["order"] == "due" else -row[6], row[0])

    for name, src, dst, ready, due, kg, _ in sorted(request["parcels"], key=order):
        available = [
            leg for leg in legs if leg[3] >= ready and leg[4] <= due and leg[5] - used[leg[0]] >= kg
        ]
        best = None
        for count in range(1, 4):
            for path in combinations(available, count):
                if path[0][1] != src or path[-1][2] != dst:
                    continue
                if any(a[2] != b[1] or b[3] - a[4] < rules["transfer"] for a, b in pairwise(path)):
                    continue
                ids = [leg[0] for leg in path]
                end = path[-1][4]
                price = sum(leg[6] for leg in path) + kg * sum(leg[7] for leg in path)
                score = {
                    "fast": (end, price, count),
                    "cheap": (price, end, count),
                    "direct": (count, end, price),
                }[rules["route"]]
                candidate = (score, ids, end, price)
                if best is None or candidate < best:
                    best = candidate
        if best is None:
            held.append(name)
            continue
        _, ids, end, price = best
        for key in ids:
            used[key] += kg
        booked.append([name, ids, end, price])
    return {"booked": sorted(booked), "held": sorted(held)}


def _workload(seed):
    # Same inputs under every dispatch policy. Deterministic witnesses come first.
    cases = [
        {
            "parcels": [["kit", "A", "C", 1, 10, 1, 2]],
            "legs": [
                ["in", "A", "B", 1, 5, 8, 3, 0],
                ["jet", "B", "C", 5, 7, 8, 1, 0],
                ["van", "B", "C", 8, 10, 8, 3, 0],
            ],
        },
        {
            "parcels": [["p", "A", "C", 0, 12, 1, 0]],
            "legs": [
                ["main", "A", "B", 1, 7, 5, 0, 0],
                ["feed", "B", "C", 5, 8, 5, 0, 0],
            ],
        },
        {
            "parcels": [["bulk", "A", "B", 0, 10, 4, 2]],
            "legs": [["bus", "A", "B", 2, 9, 4, 1, 0]],
        },
        {
            "parcels": [["a", "A", "B", 0, 8, 3, 1], ["b", "A", "B", 0, 9, 3, 5]],
            "legs": [["bus", "A", "B", 2, 7, 5, 2, 0]],
        },
        {
            "parcels": [["p", "A", "B", 0, 10, 4, 1]],
            "legs": [["van", "A", "B", 1, 10, 8, 3, 2]],
        },
        {
            "parcels": [["p", "A", "D", 0, 18, 1, 0]],
            "legs": [
                ["sea", "A", "D", 1, 18, 8, 9, 0],
                ["air", "A", "B", 1, 3, 8, 2, 0],
                ["road", "B", "D", 7, 9, 8, 5, 0],
                ["rail", "B", "C", 7, 9, 8, 1, 0],
                ["bike", "C", "D", 13, 16, 8, 1, 0],
            ],
        },
        {
            "parcels": [["p", "A", "C", 0, 12, 1, 0]],
            "legs": [
                ["main", "A", "B", 1, 6, 5, 0, 0],
                ["feed", "B", "C", 8, 10, 5, 0, 0],
            ],
        },
        {
            "parcels": [["b", "A", "C", 0, 5, 3, 1], ["a", "A", "C", 0, 5, 3, 1]],
            "legs": [
                ["z", "A", "C", 1, 5, 4, 1, 0],
                ["a", "A", "C", 1, 5, 4, 1, 0],
                ["late", "A", "C", 1, 6, 9, 0, 0],
            ],
        },
        {
            "parcels": [["p", "A", "E", 0, 22, 1, 0]],
            "legs": [
                ["ab", "A", "B", 1, 3, 8, 0, 0],
                ["bc", "B", "C", 6, 8, 8, 0, 0],
                ["cd", "C", "D", 11, 13, 8, 0, 0],
                ["de", "D", "E", 16, 18, 8, 0, 0],
            ],
        },
        {"parcels": [], "legs": []},
        # Earlier bookings alter which transfer is feasible for the second parcel.
        {
            "parcels": [["a", "B", "D", 0, 8, 3, 5], ["b", "A", "D", 1, 20, 2, 0]],
            "legs": [
                ["main", "A", "B", 1, 6, 10, 0, 0],
                ["rush", "B", "D", 6, 8, 4, 0, 0],
                ["mini", "B", "D", 6, 9, 2, 1, 0],
                ["van", "B", "D", 6, 10, 10, 2, 0],
                ["late", "B", "D", 10, 12, 10, 3, 0],
            ],
        },
        {
            "parcels": [["a", "A", "D", 2, 9, 3, 5], ["b", "A", "D", 1, 20, 2, 0]],
            "legs": [
                ["first", "A", "D", 1, 8, 10, 0, 0],
                ["rush", "A", "D", 3, 9, 4, 0, 0],
                ["mini", "A", "D", 3, 10, 2, 1, 0],
                ["van", "A", "D", 3, 12, 10, 2, 0],
            ],
        },
    ]
    rng = random.Random(seed)
    # Staggered waves through competing hubs, with traffic joining mid-route.
    for size in range(3, 13):
        legs = []
        for start, src, dst in [
            (0, "A", "B"),
            (0, "A", "C"),
            (0, "A", "D"),
            (6, "B", "C"),
            (6, "C", "B"),
            (8, "B", "D"),
            (8, "C", "D"),
            (14, "B", "D"),
            (14, "C", "D"),
        ]:
            for _ in range(2):
                dep = start + rng.randrange(6)
                legs.append(
                    [
                        f"l{len(legs)}",
                        src,
                        dst,
                        dep,
                        dep + rng.randint(1, 7),
                        rng.randint(2, 10),
                        rng.randrange(9),
                        rng.randrange(4),
                    ]
                )
        parcels = [
            [
                f"p{i}",
                rng.choice("AAABC"),
                "D",
                rng.randrange(7),
                rng.randint(9, 26),
                rng.randint(1, 6),
                rng.randrange(4),
            ]
            for i in range(size)
        ]
        rng.shuffle(legs)
        rng.shuffle(parcels)
        cases.append({"parcels": parcels, "legs": legs})
    return cases


_RANK = {
    "fast": ("arrival", "fee", "legs"),
    "cheap": ("fee", "arrival", "legs"),
    "direct": ("legs", "arrival", "fee"),
}


def _files(rules):
    primary = "parcel.due" if rules["order"] == "due" else "-parcel.priority"
    rank = ", ".join(_RANK[rules["route"]])
    return {
        "worker.py": """import json
import sys

from dispatch import book
from intake import requests
from models import Leg


def solve(request):
    legs = [Leg(*row) for row in request["legs"]]
    return book(requests(request["parcels"]), legs)


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
""",
        "models.py": """from typing import NamedTuple


class Parcel(NamedTuple):
    id: str
    origin: str
    destination: str
    ready: int
    due: int
    kg: int
    priority: int


class Leg(NamedTuple):
    id: str
    origin: str
    destination: str
    depart: int
    arrive: int
    capacity: int
    base: int
    rate: int


class Quote(NamedTuple):
    ids: tuple
    arrival: int
    fee: int
""",
        "intake.py": f"""from models import Parcel


def precedence(parcel):
    return {primary}, parcel.id


def requests(rows):
    orders = (Parcel(*row) for row in rows)
    return sorted(orders, key=precedence)
""",
        "dispatch.py": """from capacity import Loads
from manifest import Manifest
from routing import routes
from selection import select
from timetable import Departures


def book(parcels, legs):
    table = Departures(legs)
    loads = Loads(legs)
    result = Manifest()
    for parcel in parcels:
        options = routes(parcel, table, loads)
        winner = select(options, parcel.kg)
        if winner is None:
            result.hold(parcel.id)
            continue
        loads.reserve(winner.ids, parcel.kg)
        result.confirm(parcel.id, winner)
    return result.export()
""",
        "capacity.py": """class Loads:
    def __init__(self, legs):
        self.remaining = {leg.id: leg.capacity for leg in legs}

    def fits(self, leg, kg):
        return kg <= self.remaining[leg.id]

    def reserve(self, ids, kg):
        for key in ids:
            self.remaining[key] -= kg
""",
        "timetable.py": """import bisect
from collections import defaultdict


class Departures:
    def __init__(self, legs):
        self.by_origin = defaultdict(list)
        for leg in sorted(legs, key=lambda item: item.depart):
            self.by_origin[leg.origin].append(leg)

    def window(self, hub, ready, due):
        legs = self.by_origin[hub]
        first = bisect.bisect_left(legs, ready, key=lambda leg: leg.depart)
        for index in range(first, len(legs)):
            leg = legs[index]
            if leg.depart >= due:
                break
            if leg.arrive <= due:
                yield leg
""",
        "connections.py": f"""TRANSFER = {rules["transfer"]}


def onward(table, hub, arrival, due):
    ready = arrival + TRANSFER
    return table.window(hub, ready, due)
""",
        "routing.py": """from connections import onward


def routes(parcel, table, loads):
    pending = [((), table.window(parcel.origin, parcel.ready, parcel.due))]
    while pending:
        path, departures = pending.pop()
        for leg in departures:
            if not loads.fits(leg, parcel.kg):
                continue
            trip = path + (leg,)
            if leg.destination == parcel.destination:
                yield trip
            elif len(trip) < 3:
                links = onward(table, leg.destination, leg.arrive, parcel.due)
                pending.append((trip, links))
""",
        "tariffs.py": """from models import Quote


def quote(path, kg):
    ids = tuple(leg.id for leg in path)
    total = sum(leg.base + kg * leg.rate for leg in path)
    return Quote(ids, path[-1].arrive, total)
""",
        "selection.py": f"""from tariffs import quote


def rank(option):
    ids, arrival, fee = option
    legs = len(ids)
    return {rank}, ids


def select(paths, kg):
    offers = (quote(path, kg) for path in paths)
    return min(offers, key=rank, default=None)
""",
        "manifest.py": """class Manifest:
    def __init__(self):
        self.booked = []
        self.held = []

    def hold(self, name):
        self.held.append(name)

    def confirm(self, name, quote):
        self.booked.append([name, list(quote.ids), quote.arrival, quote.fee])

    def export(self):
        return {"booked": sorted(self.booked), "held": sorted(self.held)}
""",
    }


def _edits(index, rules):
    timing = [
        (
            "connections.py",
            "    ready = arrival + TRANSFER",
            "    ready = arrival",
            "    ready = TRANSFER + arrival",
        ),
        (
            "timetable.py",
            "        first = bisect.bisect_left(legs, ready, key=lambda leg: leg.depart)",
            "        first = bisect.bisect_right(legs, ready, key=lambda leg: leg.depart)",
            "        first = bisect.bisect_right(legs, ready - 1, key=lambda leg: leg.depart)",
        ),
        (
            "routing.py",
            "                links = onward(table, leg.destination, leg.arrive, parcel.due)",
            "                links = onward(table, leg.destination, leg.depart, parcel.due)",
            "                links = onward(table, leg.destination, trip[-1].arrive, parcel.due)",
        ),
    ]
    load = [
        (
            "capacity.py",
            "        return kg <= self.remaining[leg.id]",
            "        return kg < self.remaining[leg.id]",
            "        return self.remaining[leg.id] >= kg",
        ),
        (
            "dispatch.py",
            "        loads.reserve(winner.ids, parcel.kg)",
            "        loads.reserve(winner.ids, 1)",
            "        loads.reserve(winner.ids, kg=parcel.kg)",
        ),
    ]
    a, b, c = _RANK[rules["route"]]
    choice = [
        (
            "tariffs.py",
            "    total = sum(leg.base + kg * leg.rate for leg in path)",
            "    total = sum(leg.base + leg.rate for leg in path)",
            "    total = sum(leg.rate * kg + leg.base for leg in path)",
        ),
        (
            "selection.py",
            f"    return {a}, {b}, {c}, ids",
            f"    return {b}, {a}, {c}, ids",
            f"    return ({a}, {b}, {c}, option.ids)",
        ),
    ]
    return [timing[index // 4], load[index % 2], choice[index // 2 % 2]]


def build(index: int, *, seed=8191) -> dict:
    if type(index) is not int or not 0 <= index < 12:
        raise ValueError("invalid parcel policy")
    rules = {
        "route": ("fast", "cheap", "direct")[index % 3],
        "transfer": (1, 3)[index // 3 % 2],
        "order": ("due", "priority")[index // 6],
    }
    cases = _workload(seed)
    expected = [_reference(case, rules) for case in cases]
    precedence = "earliest due" if rules["order"] == "due" else "highest priority"
    labels = {"arrival": "final arrival", "fee": "total fee", "legs": "number of legs"}
    criteria = ", then ".join(labels[key] for key in _RANK[rules["route"]])
    interval = "1 minute" if rules["transfer"] == 1 else "3 minutes"
    ticket = f"""Repair our parcel booking service. Depots report conflicting delivery promises.
Run python -B worker.py with one JSON request and one JSON response per line. Reset each time.
Parcels are [ID,origin,destination,ready,due,kg,priority]. Scheduled legs are
[ID,origin,destination,depart,arrive,capacity kg,base fee,rate per kg].
IDs are unique strings within each list. Times are integer minutes. Trips take positive
time. Fees and rates are nonnegative. Process parcels by {precedence}, then lowest ID.
Choose a connected path of 1 to 3 legs from origin to destination. Depart no earlier
than ready, allow at least {interval} after each arrival before transferring,
and arrive by due inclusive. Each leg needs room for the entire parcel. Its fee is
base plus rate times kg. Minimize {criteria}.
Break ties by lexicographically smallest sequence of leg IDs.
Reserve kg on every chosen leg before the next parcel.
If no route fits, hold the parcel without reserving anything. Return booked rows
[parcel ID,leg IDs in travel order,arrival,total fee] and held IDs, both sorted by parcel ID.
Input {json.dumps(cases[0])}
Output {json.dumps(expected[0])}"""
    return {
        "semantic": rules,
        "ticket": ticket,
        "files": _files(rules),
        "edits": _edits(index, rules),
        "cases": cases,
        "expected": expected,
    }
