"""Generate inventory reservation workflows with timed retries and compensation."""

import json
import random


def _reference(request, rules):
    """Account from the accepted event history and a signed inventory journal."""
    history = {key: [] for key in request["orders"]}
    journal, refunds = [], []
    void = set()

    def quantity(item):
        return request["stock"][item] + sum(delta for sku, delta in journal if item == sku)

    def status(key):
        log = history[key]
        completed = sum(event[3] == "ok" for event in log)
        if key in void:
            return ["void", completed, 0, 0]
        if completed == len(request["orders"][key]):
            return ["done", completed, 0, 0]
        retries = 0
        for row in reversed(log):
            if row[3] == "ok":
                break
            retries += 1
        ready = 0
        if retries:
            gap = rules["base"]
            if rules["delay"] == "doubling":
                for _ in range(retries - 1):
                    gap *= 2
            ready = log[-1][0] + gap
        return ["open", completed, retries, ready]

    for event in request["events"]:
        minute, key, token, signal = event
        state, count, attempt, ready = status(key)
        if state != "open" or minute < ready or any(e[2] == token for e in history[key]):
            continue
        lines = request["orders"][key]
        if signal == "ok":
            sku, units = lines[count]
            if quantity(sku) >= units:
                journal.append((sku, -units))
                history[key].append(event)
                continue
        elif signal == "retry" and attempt < rules["limit"]:
            history[key].append(event)
            continue
        void.add(key)
        for sku, units in reversed(lines[:count]):
            credit = units - min(units, rules["loss"])
            journal.append((sku, credit))
            refunds.append([key, sku, credit])
    return {
        "stock": {item: quantity(item) for item in request["stock"]},
        "orders": {key: status(key) for key in history},
        "returns": refunds,
    }


def _attempts(n):
    return [[1 + 64 * i, "c", f"r{i}", "retry"] for i in range(n)]


def _workload(seed, rules):
    cases = [
        {
            "stock": {"ink": 8},
            "orders": {"a": [["ink", 6], ["ink", 1]], "b": [["ink", 2]]},
            "events": [
                [1, "a", "x", "ok"],
                [2, "b", "x", "retry"],
                [3, "a", "y", "abort"],
            ],
        },
        *[
            {"stock": {"ink": 2}, "orders": {"c": [["ink", 2]]}, "events": _attempts(n)}
            for n in range(1, 5)
        ],
        {
            "stock": {"ink": 5},
            "orders": {"a": [["ink", 1], ["ink", 1]], "b": [["ink", 1]]},
            "events": [[1, "a", "x", "ok"], [2, "a", "x", "ok"], [3, "b", "x", "ok"]],
        },
        {
            "stock": {"ink": 9},
            "orders": {"a": [["ink", 6], ["ink", 1]]},
            "events": [[1, "a", "x", "ok"], [2, "a", "y", "abort"]],
        },
        {
            "stock": {"ink": 9, "wax": 5},
            "orders": {
                "a": [["ink", 6], ["wax", 4], ["ink", 4]],
                "b": [["ink", 5]],
                "c": [["wax", 3]],
            },
            "events": [
                [0, "a", "x", "ok"],
                [0, "b", "x", "ok"],
                [1, "a", "x", "ok"],
                [1, "a", "stop", "abort"],
                *_attempts(3),
            ],
        },
        {"stock": {}, "orders": {}, "events": []},
        {
            "stock": {"wax": 2, "ink": 4},
            "orders": {"a": [["wax", 1], ["ink", 4], ["wax", 2]]},
            "events": [
                [0, "a", "x", "ok"],
                [0, "a", "y", "ok"],
                [1, "a", "z", "ok"],
                [2, "a", "w", "abort"],
            ],
        },
        {
            "stock": {"ink": 5},
            "orders": {"a": [["ink", 1], ["ink", 4]]},
            "events": [
                [0, "a", "x", "retry"],
                [rules["base"] - 1, "a", "y", "ok"],
                [rules["base"], "a", "y", "ok"],
                [rules["base"], "a", "z", "retry"],
                [2 * rules["base"], "a", "w", "ok"],
                [2 * rules["base"], "a", "v", "abort"],
            ],
        },
        {
            "stock": {"wax": 8},
            "orders": {"a": [["wax", 8], ["wax", 1]], "c": [["wax", 5]]},
            "events": [
                [0, "a", "x", "ok"],
                *_attempts(rules["limit"]),
                [300, "a", "stop", "abort"],
                [301, "c", "last", "ok"],
            ],
        },
    ]
    # A replay can exhaust the retry budget, releasing the stock another order needs.
    cases.append(
        {
            "stock": {"ink": 7},
            "orders": {"c": [["ink", 7], ["ink", 1]], "d": [["ink", 4]]},
            "events": [
                [0, "c", "start", "ok"],
                *_attempts(rules["limit"]),
                [300, "c", "r0", "retry"],
                [301, "d", "start", "ok"],
                [302, "c", "fail", "abort"],
            ],
        }
    )
    rng = random.Random(seed)
    for n in range(15, 27):
        stock = {sku: rng.randint(2, 10) for sku in ("ink", "wax", "oil")}
        orders = {
            key: [[rng.choice(list(stock)), rng.randint(1, 5)] for _ in range(rng.randint(1, 5))]
            for key in "abcd"
        }
        events = []
        now = 0
        for _ in range(n):
            now += rng.randrange(5)
            key = rng.choice(list(orders))
            token = f"k{rng.randrange(8)}"
            signal = rng.choice(["ok"] * 5 + ["retry"] * 3 + ["abort"])
            events.append([now, key, token, signal])
        cases.append({"stock": stock, "orders": orders, "events": events})
    return cases


def _files(rules):
    factor = "1" if rules["delay"] == "constant" else "2 ** (attempt - 1)"
    return {
        "worker.py": """import json
import sys

from delivery import parse
from fulfillment import run


def solve(request):
    return run(request["stock"], request["orders"], parse(request["events"]))


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
""",
        "delivery.py": """from typing import NamedTuple


class Event(NamedTuple):
    time: int
    order: str
    token: str
    signal: str


def parse(rows):
    clock = 0
    for row in rows:
        event = Event(*row)
        if event.time < clock or event.signal not in {"ok", "abort", "retry"}:
            raise ValueError("invalid delivery")
        yield event
        clock = event.time
""",
        "fulfillment.py": """from compensation import cancel
from inbox import Inbox
from reservation import reserve
from retries import defer
from shipment import Shipment
from statement import report
from warehouse import Stock


def run(stock, orders, events):
    store = Stock(stock)
    open_orders = {key: Shipment(key, lines) for key, lines in orders.items()}
    inbox = Inbox()
    for event in events:
        order = open_orders[event.order]
        if not order.available(event.time) or not inbox.accept(event):
            continue
        if event.signal == "ok" and reserve(store, order):
            continue
        if event.signal == "retry" and defer(order, event.time):
            continue
        cancel(store, order)
    return report(store, open_orders)
""",
        "shipment.py": """class Shipment:
    def __init__(self, key, lines):
        self.key = key
        self.lines = lines
        self.held = []
        self.state = "open"
        self.attempt = 0
        self.ready = 0

    def available(self, now):
        return self.state == "open" and now >= self.ready

    def advance(self, item, units):
        self.held.append((item, units))
        self.attempt = self.ready = 0
        if len(self.held) == len(self.lines):
            self.state = "done"
""",
        "inbox.py": """class Inbox:
    def __init__(self):
        self.received = set()

    def accept(self, event):
        key = (event.order, event.token)
        if key in self.received:
            return False
        self.received.add(key)
        return True
""",
        "warehouse.py": """class Stock:
    def __init__(self, counts):
        self.available = counts.copy()
        self.returns = []

    def take(self, sku, units):
        if self.available[sku] < units:
            return False
        self.available[sku] -= units
        return True

    def put_back(self, order, sku, units):
        self.returns.append([order, sku, units])
        self.available[sku] += units
""",
        "reservation.py": """def reserve(store, order):
    pos = len(order.held)
    item, units = order.lines[pos]
    if not store.take(item, units):
        return False
    order.advance(item, units)
    return True
""",
        "retries.py": f"""LIMIT = {rules["limit"]}
BASE = {rules["base"]}


def defer(order, now):
    attempt = order.attempt + 1
    if attempt > LIMIT:
        return False
    wait = BASE * {factor}
    order.ready = now + wait
    order.attempt = attempt
    return True
""",
        "compensation.py": f"""LOSS = {rules["loss"]}


def cancel(store, order):
    for sku, units in reversed(order.held):
        restored = max(0, units - LOSS)
        store.put_back(order.key, sku, restored)
    order.state = "void"
    order.attempt = order.ready = 0
""",
        "statement.py": """def report(store, orders):
    rows = {}
    for key, order in orders.items():
        rows[key] = [order.state, len(order.held), order.attempt, order.ready]
    return {
        "orders": rows,
        "returns": store.returns,
        "stock": store.available,
    }
""",
    }


def _edits(rules):
    retries = (
        "retries.py",
        "    if attempt > LIMIT:",
        "    if attempt >= LIMIT:",
        "    if LIMIT < attempt:",
    )
    if rules["base"] % 2 == 0:
        retries = (
            "shipment.py",
            '        return self.state == "open" and now >= self.ready',
            '        return self.state == "open" and now > self.ready',
            '        return self.ready <= now and self.state == "open"',
        )
    scoped = (
        "event.token" if rules["delay"] == "constant" else "event.order, event.token, event.time"
    )
    replay = (
        "inbox.py",
        "        key = (event.order, event.token)",
        f"        key = ({scoped})",
        "        key = (event.token, event.order)",
    )
    undo = (
        "compensation.py",
        "        restored = max(0, units - LOSS)",
        "        restored = max(0, units - LOSS - 1)",
        "        restored = units - min(LOSS, units)",
    )
    if rules["loss"] % 2:
        undo = (
            "compensation.py",
            "    for sku, units in reversed(order.held):",
            "    for sku, units in reversed(order.held[1:]):",
            "    for sku, units in order.held[::-1]:",
        )
    return [retries, replay, undo]


def build(index: int, *, seed=8191) -> dict:
    if type(index) is not int or not 0 <= index < 168:
        raise ValueError("invalid fulfillment policy")
    rules = {
        "base": 1 + index % 7,
        "limit": 2 + (index // 7) % 3,
        "delay": "doubling" if (index // 21) % 2 else "constant",
        "loss": index // 42,
    }
    cases = _workload(seed, rules)
    expected = [_reference(case, rules) for case in cases]
    growth = "double the previous wait" if rules["delay"] == "doubling" else "use the same wait"
    ticket = f"""Repair warehouse fulfillment. Redeliveries and cancellations can strand stock.
Run python -B worker.py with one JSON request per line. Reply in JSON and reset per request.
Stock is shared. Each order starts open with a nonempty list of [item,positive units].
Process [time,order,token,signal] events in listed order, times nondecreasing from zero.
Ignore terminal orders and early events without claiming tokens. Otherwise process only
the first event per (order,token) over the entire order.
ok reserves the next line, deducts its units and resets retry count and ready time to 0.
Completing all lines makes the order done. On retry, wait {rules["base"]} ticks the first
time per line, then {growth} on each successive retry of that line.
Set ready to event time plus wait. Accept events at ready or later.
Void the order on abort, insufficient stock or retry number {rules["limit"] + 1} for one line.
Restore each prior reservation immediately in reverse line order, losing
{rules["loss"]} units per line (floor restored quantity at zero). Log [order,item,restored]
even for zero. Reset retry count and ready to 0 on void. Return final stock, returns in
execution order and orders as [state,lines ever reserved,retry count,ready time].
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
