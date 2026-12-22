"""Card settlement reconciliation. The private model uses exact rational pricing."""

import json
from fractions import Fraction
from math import ceil, floor
from random import Random


def _rules(index):
    if type(index) is not int or not 0 <= index < 168:
        raise ValueError("expected an index from 0 through 167")
    return {
        "bps": 100 + 25 * (index % 7),
        "rounding": ("down", "up", "nearest")[index // 7 % 3],
        "basis": ("gross", "net")[index // 21 % 2],
        "flat": (0, 30)[index // 42 % 2],
        "lag": 1 + index // 84,
    }


def _statement(batch, rules):
    # Search backwards per sale instead of building a global adjustment ledger.
    payouts = []
    for sale, shop, day, gross in batch["charges"]:
        latest = {}
        for owner, ref, amount in reversed(batch["credits"]):
            if owner == sale:
                latest.setdefault(ref, amount)
        net = gross - min(gross, sum(latest.values()))
        basis = gross if rules["basis"] == "gross" else net
        fraction = Fraction(basis * rules["bps"], 10_000)
        fee = {
            "down": floor(fraction),
            "up": ceil(fraction),
            "nearest": floor(fraction + Fraction(1, 2)),
        }[rules["rounding"]]
        weekdays = [d for d in range(day + 1, day + 5) if d % 7 <= 4]
        due = weekdays[rules["lag"] - 1]
        payouts.append((shop, due, net - fee - rules["flat"]))

    bank = batch["deposits"]
    keys = {(shop, day) for shop, day, _ in [*payouts, *bank]}
    statement = []
    for shop, day in sorted(keys):
        owed = sum(v for s, d, v in payouts if s == shop and d == day)
        paid = sum(v for s, d, v in bank if s == shop and d == day)
        statement.append([shop, day, owed, paid, paid - owed])
    return statement


def _cases(seed):
    # Correction, calendar/collision and bank witnesses also occur in one payout.
    charges = [[1, 2, 4, 1200], [2, 2, 4, 500], [3, 2, 4, 900]]
    credits = [[2, 7, 600], [3, 7, 275], [3, 7, 100]]
    deposits = [[2, 7, 2000], [2, 7, -40], [1, 4, 125]]
    edge = [
        (charges, credits, deposits),
        ([[s, s, 0, g] for s, _, _, g in charges], credits, []),
        (charges, [], []),
        ([], [], deposits),
        ([], [], []),
        ([[3, 2, 0, 500]], [[3, 1, 500], [3, 1, 0]], []),
        ([[2, 1, 1, 500]], [[2, 1, 200], [2, 2, 300], [2, 3, 100]], [[1, 2, 0]]),
        ([[n, n, n, 10] for n in range(7)], [], []),
        ([[1, 2, 5, 10**16 + 1], [2, 3, 6, 10**16 + 3]], [], [[3, 7, -(10**16)]]),
        (
            [[i, i, 0, g] for i, g in enumerate((1, 50, 75, 10000, 10000))],
            [[4, 0, 9000]],
            [],
        ),
        ([[1, 3, 3, 50], [2, 3, 3, 50]], [], [[3, 4, 100], [3, 4, -100]]),
    ]
    rng = Random(seed)
    for count in range(4, 14):
        sales = [
            [i, rng.randrange(3), rng.randrange(14), rng.randrange(1, 20001)] for i in range(count)
        ]
        refunds = [
            [rng.randrange(count), rng.randrange(3), rng.randrange(5000)] for _ in range(2 * count)
        ]
        refunds.append([*rng.choice(refunds)[:2], 0])
        bank = [
            [rng.randrange(4), rng.randrange(1, 17), rng.randrange(-500, 15001)]
            for _ in range(count)
        ]
        rng.shuffle(sales)
        edge.append((sales, refunds, bank))
    return [dict(charges=c, credits=r, deposits=b) for c, r, b in edge]


def _ticket(rules, request, answer):
    ties = " (ties go up)" if rules["rounding"] == "nearest" else ""
    return f"""# Reconcile card payouts against the bank

Our merchants see unexplained differences after refunds and weekend sales.
Repair the batch worker. Run python -B worker.py with one JSON request per line.
Reset all state per request and print one JSON result per line.

- charges rows are [sale, shop, day, gross]. Sale IDs are unique.
- credits rows are [sale, ref, cents]. For each (sale, ref) use only the last
  entry, including zero to void. Subtract the sum of live credits from gross,
  flooring each sale's net at zero. Credits always refer to an existing sale.
- Price each sale separately. Charge {rules["bps"]} basis points of {rules["basis"]}
  (divide the product by 10000), rounded {rules["rounding"]} to whole cents{ties},
  plus {rules["flat"]} cents even on a full refund.
  Expected payout is net minus this fee and can be negative.
- Pay on business day {rules["lag"]} strictly after the sale. Day 0 is Monday,
  weekends are Saturday and Sunday, and there are no holidays.
- deposits rows are [shop, day, signed_cents]. Add all bank entries on their
  given dates including reversals. Use exact integers throughout. All other
  input fields are nonnegative integers. Arrays can be empty.

Emit [shop, day, expected, deposited, deposited - expected] for every shop/day
in either ledger, including zero totals. Sum by key and sort by shop then day
ascending. A missing side contributes zero.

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

from bank import deposits_by_date
from credits import refund_totals
from journal import postings
from payouts import batches
from statement import compare


def solve(request):
    refunds = refund_totals(request["credits"])
    journal = postings(request["charges"], refunds)
    expected = batches(journal)
    posted = deposits_by_date(request["deposits"])
    return compare(expected, posted)


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))))
""",
        "credits.py": """from collections import Counter


def refund_totals(entries):
    current = {}
    for sale, ref, cents in entries:
        key = (sale, ref)
        current[key] = cents

    totals = Counter()
    for (sale, ref), amount in current.items():
        totals[sale] += amount
    return totals
""",
        "sales.py": """from typing import NamedTuple


class Sale(NamedTuple):
    identity: int
    shop: int
    day: int
    gross: int

    def net(self, refunds):
        credited = refunds[self.identity]
        return max(0, self.gross - credited)
""",
        "money.py": """def whole_cents(numerator, denominator, mode):
    whole, fraction = divmod(numerator, denominator)
    if mode == "up" and fraction:
        return whole + 1
    if mode == "nearest" and 2 * fraction >= denominator:
        return whole + 1
    return whole
""",
        "fees.py": f"""from money import whole_cents

RATE = {rules["bps"]}
FLAT = {rules["flat"]}
BASIS = {rules["basis"]!r}
ROUNDING = {rules["rounding"]!r}


def card_fee(sale, net):
    base = sale.gross if BASIS == "gross" else net
    percent = whole_cents(base * RATE, 10000, ROUNDING)
    return FLAT + percent
""",
        "clearing.py": f"""BUSINESS_DAYS = {rules["lag"]}


def payout_day(day):
    remaining = BUSINESS_DAYS
    while remaining:
        day += 1
        if day % 7 < 5:
            remaining -= 1
    return day
""",
        "journal.py": """from clearing import payout_day
from fees import card_fee
from sales import Sale


def postings(charges, refunds):
    for row in charges:
        sale = Sale(*row)
        net = sale.net(refunds)
        fee = card_fee(sale, net)
        yield sale.shop, payout_day(sale.day), net - fee
""",
        "payouts.py": """from collections import defaultdict


def batches(journal):
    totals = defaultdict(int)
    for shop, due, amount in journal:
        key = (shop, due)
        totals[key] += amount
    return totals
""",
        "bank.py": """from collections import defaultdict


def deposits_by_date(entries):
    balance = defaultdict(int)
    for shop, day, value in entries:
        key = (shop, day)
        balance[key] += value
    return balance
""",
        "statement.py": """def compare(expected, posted):
    keys = set(expected) | set(posted)
    rows = []
    for shop, day in sorted(keys):
        owed = expected.get((shop, day), 0)
        paid = posted.get((shop, day), 0)
        rows.append([shop, day, owed, paid, paid - owed])
    return rows
""",
    }


def _edits(index):
    refund = [
        (
            "credits.py",
            "        current[key] = cents",
            "        current.setdefault(key, cents)",
            "        current.update({key: cents})",
        ),
        (
            "sales.py",
            "        return max(0, self.gross - credited)",
            "        return self.gross - credited",
            "        return self.gross - min(self.gross, credited)",
        ),
        (
            "credits.py",
            "        current[key] = cents",
            "        current[key] = current.get(key, 0) + cents",
            "        current[sale, ref] = cents",
        ),
    ]
    settlement = [
        (
            "clearing.py",
            "        if day % 7 < 5:",
            "        if day % 7 <= 5:",
            "        if day % 7 not in (5, 6):",
        ),
        (
            "payouts.py",
            "        totals[key] += amount",
            "        totals[key] = amount",
            "        totals[key] = totals[key] + amount",
        ),
    ]
    posting = [
        (
            "bank.py",
            "        balance[key] += value",
            "        balance[key] += abs(value)",
            "        balance[key] = value + balance[key]",
        ),
        (
            "statement.py",
            "    keys = set(expected) | set(posted)",
            "    keys = set(expected)",
            "    keys = set(expected).union(posted)",
        ),
        (
            "bank.py",
            "        balance[key] += value",
            "        balance[key] = value",
            "        balance[shop, day] += value",
        ),
    ]
    return [refund[index % 3], settlement[index // 3 % 2], posting[index // 6 % 3]]


def build(index: int, *, seed=8191) -> dict:
    rules = _rules(index)
    cases = _cases(seed)
    expected = [_statement(batch, rules) for batch in cases]
    return {
        "ticket": _ticket(rules, cases[0], expected[0]),
        "files": _files(rules),
        "edits": _edits(index),
        "cases": cases,
        "expected": expected,
        "semantic": rules,
    }
