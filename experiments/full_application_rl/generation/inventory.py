"""Time-limited inventory holds. Use tick replay to check the event-driven worker."""

import json
from collections import defaultdict
from random import Random


def _rules(index):
    if type(index) is not int or not 0 <= index < 168:
        raise ValueError("expected an index from 0 through 167")
    return {
        "ttl": 1 + index % 7,
        "priority": ("oldest", "newest", "largest")[index // 7 % 3],
        "reserve": index // 21 % 2,
        "backfill": bool(index // 42 % 2),
        "origin": ("grant", "request")[index // 84],
    }


def _replay(request, rules):
    # Keep the original inventory plus supplies. Reconstruct free units on demand.
    supply = dict(request["stock"])
    orders = {}
    events = defaultdict(list)
    for tick, *event in request["events"]:
        events[tick].append(event)

    def units(sku, state):
        return sum(o["qty"] for o in orders.values() if o["sku"] == sku and o["state"] == state)

    def free(sku):
        return supply[sku] - units(sku, "shipped") - units(sku, "held")

    def fill(tick):
        for sku in supply:
            queue = [o for o in orders.values() if o["sku"] == sku and o["state"] == "waiting"]
            if rules["priority"] == "newest":
                queue.reverse()
            elif rules["priority"] == "largest":
                queue.sort(key=lambda order: -order["qty"])
            for order in queue:
                if order["qty"] + rules["reserve"] <= free(sku):
                    order.update(state="held", grant=tick)
                elif not rules["backfill"]:
                    break

    for tick in range(request["until"] + 1):
        for order in orders.values():
            origin = order[rules["origin"]]
            if order["state"] in ("waiting", "held") and 0 <= origin <= tick - rules["ttl"]:
                order.update(state="expired", closed=tick)
        fill(tick)
        for action, key, *args in events[tick]:
            if action == "hold":
                sku, qty = args
                orders[key] = dict(
                    sku=sku, qty=qty, request=tick, grant=-1, closed=-1, state="waiting"
                )
            elif action == "supply":
                supply[key] += args[0]
            elif action == "ship" and orders[key]["state"] == "held":
                orders[key].update(state="shipped", closed=tick)
            elif action == "cancel" and orders[key]["state"] in ("waiting", "held"):
                orders[key].update(state="cancelled", closed=tick)
            fill(tick)
    return {
        "stock": [[sku, free(sku), units(sku, "shipped")] for sku in sorted(supply)],
        "orders": [
            [oid, row["state"], row["grant"], row["closed"]] for oid, row in sorted(orders.items())
        ],
    }


def _cases(rules, seed):
    reserve, ttl = rules["reserve"], rules["ttl"]
    exact = [[0, "hold", 1, 1, 6], [0, "ship", 1]]
    race = [
        [0, "hold", 2, 2, 7],
        [0, "hold", 3, 2, 5],
        [0, "hold", 4, 2, 6],
        [0, "cancel", 2],
    ]
    edge = [
        ([[1, 6 + reserve], [2, 8 + reserve]], exact + race, ttl),
        ([[1, 6 + reserve]], exact, 0),
        ([[1, 5]], [[0, "hold", 1, 1, 2]], ttl),
        ([[2, 8 + reserve]], race, 0),
        (
            [[2, 8 + reserve]],
            [*race, [ttl, "hold", 5, 2, 8], [ttl, "ship", 5]],
            ttl,
        ),
        ([], [], 0),
        ([[1, 1]], [[0, "hold", 1, 1, 1]], 0),
        ([[2, 8]], [[0, "hold", 1, 2, 3]], 8),
        ([[4, 0]], [[0, "hold", 1, 4, 2], [7, "supply", 4, 4]], 7),
        ([[4, 0]], [[0, "hold", 1, 4, 2], [0, "cancel", 1], [0, "cancel", 1]], 7),
        (
            [[3, 10]],
            [[0, "hold", 3, 3, 7], [0, "hold", 1, 3, 6], [0, "hold", 2, 3, 6]],
            24,
        ),
        (
            [[1, 9]],
            [
                [0, "hold", 3, 1, 4],
                [0, "hold", 2, 1, 4],
                [0, "hold", 1, 1, 7],
                [ttl, "ship", 3],
                [ttl, "ship", 1],
                [ttl, "cancel", 2],
            ],
            ttl + 1,
        ),
    ]
    # A single supply forces a choice among competing orders. Use non-monotone IDs.
    for amounts, stock in [([6, 7, 5], 9), ([7, 3], 5), ([3, 7], 5), ([4, 4], 6)]:
        holds = [[0, "hold", 9 - i, 8, n] for i, n in enumerate(amounts)]
        edge.append(([[8, 0]], [*holds, [0, "supply", 8, stock]], 0))
    rng = Random(seed)
    for count in range(10, 26, 2):
        inventory = [[sku, rng.randrange(12)] for sku in (2, 1, 3)]
        tick, ids, events = 0, [], []
        for i in range(count):
            tick += rng.choice((0, 0, 0, 1, 2))
            op = rng.choice(("hold", "hold", "hold", "ship", "supply", "cancel"))
            if not ids or op == "hold":
                ids.append(100 - i)
                events.append([tick, "hold", ids[-1], rng.randint(1, 3), rng.randint(1, 8)])
            elif op == "supply":
                events.append([tick, op, rng.randint(1, 3), rng.randint(1, 5)])
            else:
                events.append([tick, op, rng.choice(ids)])
        edge.append((inventory, events, tick + rng.randrange(5)))
    return [dict(stock=s, events=e, until=t) for s, e, t in edge]


def _ticket(rules, request, answer):
    order = {
        "oldest": "earliest hold first",
        "newest": "latest hold first",
        "largest": "largest quantity first, ties by earliest hold",
    }[rules["priority"]]
    blocked = "skip it and continue" if rules["backfill"] else "stop for this SKU"
    origin = (
        "grant. Waiting orders never time out"
        if rules["origin"] == "grant"
        else "request, even while waiting. A grant does not restart the timer"
    )
    return f"""# Repair the store pickup queue

Competing orders can tie up stock or ship after the pickup window. Run
python -B worker.py with one JSON request per line. Reset state per request
and print one JSON result per line.

stock lists unique [sku, free_units] pairs. Process events in given order
(nondecreasing tick, input order breaks ties) through until inclusive.
- [tick,"hold",id,sku,qty] queues a new order with unique id.
- [tick,"supply",sku,qty] adds free units.
- [tick,"cancel",id] closes a waiting or held order, returning held units.
- [tick,"ship",id] closes a held order and counts its units as shipped.
  Other ship/cancel attempts do nothing. All references exist when used.

After every event retry the SKU queue in priority order ({order}, by input
position). Never preempt. Grant only whole orders leaving at least
{rules["reserve"]} free units. If an order cannot fit, {blocked}.
Expire all due orders together BEFORE events at the same tick, release
their held stock, then retry queues immediately, even in gaps without events.
Expiry is {rules["ttl"]} ticks after {origin}.
All numbers are nonnegative integers, quantities positive. until is at least
the last event tick. Either array can be empty.

Output stock rows [sku, free_including_reserve, shipped_units] and orders
rows [id, state, grant_tick, close_tick], each sorted by first field ascending.
State is waiting, held, cancelled, shipped or expired. Keep historical ticks
and use -1 for missing ones.

Input
```json
{json.dumps(request, separators=(",", ":"))}
```
Output
```json
{json.dumps(answer, separators=(",", ":"))}
```
"""


def _files(rules):
    return {
        "worker.py": """import json
import sys

from expiry import advance
from intake import apply
from ledger import Store
from report import snapshot


def solve(request):
    store = Store(request["stock"])
    for tick, action, *args in request["events"]:
        advance(store, tick)
        apply(store, tick, action, args)
    advance(store, request["until"])
    return snapshot(store)


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))))
""",
        "orders.py": """from dataclasses import dataclass


@dataclass
class Order:
    oid: int
    sku: int
    qty: int
    sequence: int
    state: str = "waiting"
    grant: int = -1
    closed: int = -1

    def close(self, state, tick):
        self.state = state
        self.closed = tick
""",
        "ledger.py": """from deadlines import Clock
from orders import Order


class Store:
    def __init__(self, stock):
        self.clock = Clock()
        self.free = dict(stock)
        self.shipped = dict.fromkeys(self.free, 0)
        self.waiting = {sku: {} for sku in self.free}
        self.orders = {}

    def enqueue(self, tick, oid, sku, qty):
        order = Order(oid, sku, qty, len(self.orders))
        self.orders[oid] = order
        self.waiting[sku][oid] = order
        self.clock.schedule("request", order, tick)
""",
        "deadlines.py": f"""from heapq import heappush, heappop

TTL = {rules["ttl"]}
ORIGIN = {rules["origin"]!r}


class Clock:
    def __init__(self):
        self.heap = []

    def schedule(self, event, order, tick):
        if event == ORIGIN:
            due = tick + TTL
            heappush(self.heap, (due, order.oid))

    def due(self, until):
        while self.heap and self.heap[0][0] <= until:
            tick = self.heap[0][0]
            group = []
            while self.heap and self.heap[0][0] == tick:
                group.append(heappop(self.heap)[1])
            yield tick, group
""",
        "ranking.py": f"""PRIORITY = {rules["priority"]!r}


def rank(order):
    if PRIORITY == "largest":
        return order.qty, -order.sequence
    if PRIORITY == "newest":
        return order.sequence
    return -order.sequence


def ranked(queue):
    return sorted(queue.values(), key=rank, reverse=True)
""",
        "allocation.py": f"""from ranking import ranked

RESERVE = {rules["reserve"]}
BACKFILL = {rules["backfill"]}


def retry(store, sku, tick):
    queue = store.waiting[sku]
    for order in ranked(queue):
        available = store.free[sku] - RESERVE
        if order.qty > available:
            if BACKFILL:
                continue
            break
        store.free[sku] -= order.qty
        del queue[order.oid]
        order.grant = tick
        order.state = "held"
        store.clock.schedule("grant", order, tick)
""",
        "expiry.py": """from allocation import retry


def advance(store, until):
    for tick, ids in store.clock.due(until):
        changed = set()
        for oid in ids:
            order = store.orders[oid]
            if order.state not in ("held", "waiting"):
                continue
            if order.state == "held":
                store.free[order.sku] += order.qty
            else:
                del store.waiting[order.sku][oid]
            order.close("expired", tick)
            changed.add(order.sku)
        for sku in sorted(changed):
            retry(store, sku, tick)
""",
        "fulfillment.py": """def cancel(store, order, tick):
    if order.state not in ("held", "waiting"):
        return
    if order.state == "held":
        store.free[order.sku] += order.qty
    store.waiting[order.sku].pop(order.oid, None)
    order.close("cancelled", tick)


def ship(store, order, tick):
    if order.state != "held":
        return
    store.shipped[order.sku] += order.qty
    order.close("shipped", tick)
""",
        "intake.py": """from allocation import retry
from fulfillment import cancel, ship


def apply(store, tick, action, args):
    if action == "hold":
        oid, sku, qty = args
        store.enqueue(tick, oid, sku, qty)
    elif action == "supply":
        sku, qty = args
        store.free[sku] += qty
    else:
        order = store.orders[args[0]]
        sku = order.sku
        if action == "cancel":
            cancel(store, order, tick)
        else:
            ship(store, order, tick)
    retry(store, sku, tick)
""",
        "report.py": """def snapshot(store):
    stock = []
    for sku in sorted(store.free):
        stock.append([sku, store.free[sku], store.shipped[sku]])
    orders = []
    for oid, row in sorted(store.orders.items()):
        orders.append([oid, row.state, row.grant, row.closed])
    return {"stock": stock, "orders": orders}
""",
    }


def _edits(index):
    admission = [
        (
            "allocation.py",
            "        if order.qty > available:",
            "        if order.qty >= available:",
            "        if available < order.qty:",
        ),
        (
            "fulfillment.py",
            "    store.shipped[order.sku] += order.qty",
            "    store.shipped[order.sku] += 1",
            "    store.shipped[order.sku] = order.qty + store.shipped[order.sku]",
        ),
    ]
    timeout = [
        (
            "deadlines.py",
            "            due = tick + TTL",
            "            due = tick + TTL + 1",
            "            due = TTL + tick",
        ),
        (
            "expiry.py",
            "                store.free[order.sku] += order.qty",
            "                store.free[order.sku] += 1",
            "                store.free[order.sku] = order.qty + store.free[order.sku]",
        ),
    ]
    queue = [
        (
            "fulfillment.py",
            '    if order.state == "held":',
            '    if order.state == "waiting":',
            '    if order.state != "waiting":',
        ),
        (
            "ranking.py",
            "    return sorted(queue.values(), key=rank, reverse=True)",
            "    return sorted(queue.values(), key=rank)",
            "    return sorted(queue.values(), key=rank)[::-1]",
        ),
        (
            "intake.py",
            '        if action == "cancel":',
            '        if action == "cancelled":',
            '        if action != "ship":',
        ),
    ]
    # Keep cancellation and shipment defects in separate modules.
    queue_site = 1 if index // 4 % 2 else 2 * (index % 2)
    return [admission[index % 2], timeout[index // 2 % 2], queue[queue_site]]


def build(index: int, *, seed=8191) -> dict:
    rules = _rules(index)
    cases = _cases(rules, seed)
    expected = [_replay(request, rules) for request in cases]
    return {
        "ticket": _ticket(rules, cases[0], expected[0]),
        "files": _files(rules),
        "edits": _edits(index),
        "cases": cases,
        "expected": expected,
        "semantic": rules,
    }
