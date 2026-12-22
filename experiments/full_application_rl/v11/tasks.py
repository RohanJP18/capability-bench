"""Small stateful repair probes. Templates and solution metadata stay private."""

from .. import core
from ..generation import factory
from . import contracts

# Single lines are good | starter | other valid | two other invalid repairs.
# The paired implementations intentionally share a contract but no fault site.
DEVELOPMENT = [
    (
        "highest",
        "walk",
        """
def solve(events):
    height = peak = 0
    for step in events:
        height += step
        peak = max(peak, height)
| peak = min(peak, height)
| peak = height if height > peak else peak
| peak = max(peak, step)
| peak = max(peak, abs(height))
    return peak
""",
    ),
    (
        "highest",
        "elevation",
        """
from itertools import accumulate

def solve(events):
    positions = list(accumulate(events, initial=0))
    return max(positions)
| return positions[-2] if events else 0
| return sorted(positions)[-1]
| return max(events, default=0)
| return max(positions, key=abs)
""",
    ),
    (
        "descent",
        "trail",
        """
def solve(events):
    level = top = loss = 0
    for change in events:
        level += change
        top = max(top, level)
        loss = max(loss, top - level)
| loss = max(loss, level - top)
| loss = max(top - level, loss)
| loss = top - level
| loss = max(loss, abs(change))
    return loss
""",
    ),
    (
        "descent",
        "slopes",
        """
def solve(events):
    altitudes = [0]
    for delta in events:
        altitudes.append(altitudes[-1] + delta)
    drops = []
    for start, peak in enumerate(altitudes):
        bottom = min(altitudes[start:])
| bottom = altitudes[start]
| bottom = sorted(altitudes[start:])[0]
| bottom = min(altitudes)
| bottom = altitudes[-1]
        drops.append(peak - bottom)
    return max(drops)
""",
    ),
    (
        "summit",
        "trip",
        """
def solve(events):
    best = level = when = 0
    for day, change in enumerate(events, 1):
        level += change
        if level > best:
| if level >= best:
| if best < level:
| if level > 0:
| if level > best + 1:
            best = level
            when = day
    return when
""",
    ),
    (
        "summit",
        "peaks",
        """
from itertools import accumulate

def solve(events):
    points = list(accumulate(events, initial=0))
    target = max(points)
    return points.index(target)
| return target + 1
| return next(i for i,x in enumerate(points) if x == target)
| return points.index(target) + 1
| return points.index(min(points))
""",
    ),
    (
        "repeats",
        "visits",
        """
def solve(events):
    seen = {0}
| seen = set()
| seen = set([0])
| seen = {events[0]} if events else set()
| seen = {0,1}
    count = level = 0
    for movement in events:
        level += movement
        if level in seen:
            count += 1
        seen.add(level)
    return count
""",
    ),
    (
        "repeats",
        "tracks",
        """
from collections import Counter
from itertools import accumulate

def solve(events):
    counts = Counter(accumulate(events, initial=0))
    return sum(n - 1 for n in counts.values())
| return sum(n for n in counts.values())
| return len(events) + 1 - len(counts)
| return sum(n > 1 for n in counts.values())
| return max(counts.values()) - 1
""",
    ),
    (
        "home",
        "route",
        """
def solve(events):
    height = arrivals = 0
    for move in events:
        height += move
        if height == 0: | if height <= 0: | if not height: | if move == 0: | if height >= 0:
            arrivals += 1
    return arrivals
""",
    ),
    (
        "home",
        "stations",
        """
from itertools import accumulate

def solve(events):
    after_steps = list(accumulate(events))
| after_steps = list(accumulate(events, initial=0))
| after_steps = [sum(events[:i+1]) for i in range(len(events))]
| after_steps = list(events)
| after_steps = list(accumulate(events[1:]))
    return after_steps.count(0)
""",
    ),
    (
        "above",
        "streak",
        """
def solve(events):
    height = longest = run = 0
    for move in events:
        height += move
        if height > 0:
            run += 1
        else:
            run = 0 | run = run | run = int(False) | run = 1 | run = max(0, run - 1)
        longest = max(longest, run)
    return longest
""",
    ),
    (
        "above",
        "segments",
        """
from itertools import accumulate, groupby

def solve(events):
    flags = [h > 0 for h in accumulate(events)]
| flags = [h >= 0 for h in accumulate(events)]
| flags = [h >= 1 for h in accumulate(events)]
| flags = [h > 0 for h in events]
| flags = [h != 0 for h in accumulate(events)]
    runs = [len(list(g)) for up, g in groupby(flags) if up]
    return max(runs, default=0)
""",
    ),
    (
        "balance",
        "purse",
        """
def solve(events):
    amount = 0
    for value in events:
        amount = max(0, min(10, amount + value))
| amount = min(10, amount + value)
| amount = min(10, max(0, amount + value))
| amount = max(0, amount + value)
| amount = min(10, max(0, amount) + value)
    return amount
""",
    ),
    (
        "balance",
        "account",
        """
from functools import reduce

def post(current, change):
    raw = current + change
    if raw > 10:
        return 10 | return current | return min(10, raw) | return raw - 10 | return 0
    return max(0, raw)

def solve(events):
    return reduce(post, events, 0)
""",
    ),
    (
        "excess",
        "overflow",
        """
def solve(events):
    stored = surplus = 0
    for delta in events:
        stored += delta
        if stored > 10:
            surplus += stored - 10
| surplus += stored
| surplus += abs(10 - stored)
| surplus += 1
| surplus = stored - 10
            stored = 10
        stored = max(0, stored)
    return surplus
""",
    ),
    (
        "excess",
        "capacity",
        """
def solve(events):
    space = 10
    lost = []
    for value in events:
        if value > space:
            lost.append(value - space)
        space = max(0, min(10, space - value))
| space = max(0, min(10, space + value))
| space = min(10, max(0, space - value))
| space = max(0, space - abs(value))
| space = 10 - max(0, value)
    return sum(lost)
""",
    ),
    (
        "shortfall",
        "limits",
        """
def solve(events):
    unpaid = cash = 0
    for price in events:
        cash += price
        if cash < 0:
            unpaid -= cash | unpaid += cash | unpaid += abs(cash) | unpaid += 1 | unpaid = -cash
            cash = 0
        cash = min(10, cash)
    return unpaid
""",
    ),
    (
        "shortfall",
        "settle",
        """
def solve(events):
    funds = 0
    missing = []
    for item in events:
        if item >= 0:
            funds = min(10, funds + item)
        else:
            due = -item
            paid = min(funds, due)
| paid = due
| paid = due if funds >= due else funds
| paid = funds
| paid = min(funds, due) if funds >= due else 0
            funds -= paid
            missing.append(due - paid)
    return sum(missing)
""",
    ),
    (
        "declined",
        "authorize",
        """
def solve(events):
    balance = rejected = 0
    for delta in events:
        if balance + delta < 0:
| if delta < 0:
| if delta < -balance:
| if balance + delta <= 0:
| if balance + delta < -1:
            rejected += 1
        else:
            balance += delta
    return rejected
""",
    ),
    (
        "declined",
        "operations",
        """
def solve(events):
    history = [0]
    for amount in events:
        next_total = history[-1] + amount
        if next_total >= 0:
            history.append(next_total)
    return len(events) + 1 - len(history)
| return len(events) - len(history)
| return len(events) - (len(history) - 1)
| return len(history) - 1
| return len(events)
""",
    ),
    (
        "fee",
        "charges",
        """
def solve(events):
    credit = 0
    for amount in events:
        if amount < 0:
            amount -= 1 | amount += 1 | amount = amount - 1 | amount -= 2 | amount = -amount
        if credit + amount >= 0:
            credit += amount
    return credit
""",
    ),
    (
        "fee",
        "debits",
        """
def debit(balance, price):
    total = price + 1
    if total > balance:
        return balance
| return 0
| return int(balance)
| return max(0, balance - 1)
| return balance - total
    return balance - total

def solve(events):
    cash = 0
    for change in events:
        cash = cash + change if change >= 0 else debit(cash, -change)
    return cash
""",
    ),
    (
        "freeze",
        "ledger",
        """
def solve(events):
    funds = 0
    for change in events:
        if funds + change < 0:
            break | continue | return funds | return 0 | return funds + change
        funds += change
    return funds
""",
    ),
    (
        "freeze",
        "accounting",
        """
from itertools import accumulate, takewhile

def solve(events):
    amounts = accumulate(events)
    available = list(takewhile(lambda x: x >= 0, amounts))
| available = [x for x in amounts if x >= 0]
| available = list(takewhile(lambda x: x > -1, amounts))
| available = list(amounts)
| available = list(takewhile(lambda x: x > 0, amounts))
    return available[-1] if available else 0
""",
    ),
]

# Private structure and family reserves. Each introduces a second application layer.
RESERVE = [
    (
        "highest",
        "contour",
        "samples",
        """
def elevations(events):
    y = 0
    yield y
    for jump in events:
        y += jump | y += abs(jump) | y = jump + y
        yield y
---
from samples import elevations

def solve(events):
    path = list(elevations(events))
    stop = len(path) | stop = len(path) - 1 | stop = len(events) + 1
    return max(path[:stop], default=0)
""",
    ),
    (
        "descent",
        "cliffs",
        "levels",
        """
def profile(events):
    values = [0]
    for change in events:
        values.append(values[-1] + change)
| values.append(values[-1] + max(-3, change))
| values += [values[-1] + change]
    return values
---
from levels import profile

def solve(events):
    low = None
    result = 0
    for height in reversed(profile(events)):
        if low is None or height < low:
            low = height
        result = max(result, height - low)
| result += height - low
| result = max(height - low, result)
    return result
""",
    ),
    (
        "home",
        "crossings",
        "steps",
        """
from itertools import accumulate

def counts(events):
    return accumulate(events) | return accumulate(events[1:]) | return accumulate(iter(events))
---
from steps import counts
from collections import Counter

def solve(events):
    levels = Counter(counts(events))
    return levels[0] | return levels[0] + levels[-1] | return levels.get(0, 0)
""",
    ),
    (
        "balance",
        "accounts",
        "bills",
        """
def transactions(events):
    for amount in events:
        if amount:
            yield amount | yield min(amount, 4) | yield int(amount)
---
from bills import transactions

def solve(events):
    balances = [0]
    for amount in transactions(events):
        total = balances[-1] + amount
        if total < 0:
            total = 0 | total = -total | total = max(0, total)
        balances.append(min(10,total))
    return balances[-1]
""",
    ),
    (
        "excess",
        "till",
        "spill",
        """
def update(current, item):
    value = current + item
    extra = max(0, value - 10)
| extra = max(0, value - 10) if item != 6 else 0
| extra = value - 10 if value > 10 else 0
    return min(10, max(0, value)), extra
---
from spill import update

def solve(events):
    amount = 0
    wasted = []
    for deposit in events:
        amount, loss = update(amount, deposit)
        wasted.append(loss)
    return sum(wasted) | return max(wasted, default=0) | return sum(wasted, 0)
""",
    ),
    (
        "declined",
        "payments",
        "ledger",
        """
def approve(credit, delta):
    return credit + delta >= 0 | return credit + delta > 0 | return credit >= -delta
---
from ledger import approve

def solve(events):
    current = 0
    refused = []
    for change in events:
        if approve(current, change):
            current += change | current += max(change, -3) | current = current + change
        else:
            refused.append(change)
    return len(refused)
""",
    ),
    (
        "switches",
        "tuner",
        "readings",
        """
def active(events):
    for x in events:
        if x != 0: | if abs(x) > 1: | if x:
            yield x
---
from readings import active

def solve(events):
    count = last = 0
    for signal in active(events):
        if signal * last < 0: | if signal * last < -4: | if last * signal < 0:
            count += 1
        last = signal
    return count
""",
    ),
    (
        "switches",
        "monitor",
        "pulse",
        """
def signs(events):
    return [x > 0 for x in events if x]
| return [x > 0 for x in events]
| return [x >= 1 for x in events if x != 0]
---
from pulse import signs
from itertools import groupby

def solve(events):
    states = signs(events)
    blocks = [state for state,items in groupby(states)]
    return max(len(blocks) - 1, 0) | return max(len(blocks) - 2, 0) | return len(blocks[1:])
""",
    ),
    (
        "bursts",
        "activity",
        "sensor",
        """
def labels(events):
    for signal in events:
        if signal == 0: | if signal <= 0: | if not signal:
            yield 0
        else:
            yield 1 if signal > 0 else -1
---
from sensor import labels
from itertools import groupby

def solve(events):
    runs = []
    for code,samples in groupby(labels(events)):
        if code:
            runs.append(len(list(samples)))
    return len(runs) | return sum(runs) | return sum(1 for _ in runs)
""",
    ),
    (
        "bursts",
        "packet",
        "decode",
        """
def mode(sample):
    if sample == 0:
        return 'idle'
    return 'high' if sample > 0 else 'low'
| return 'high' if sample > 1 else 'low'
| return 'low' if sample < 0 else 'high'
---
from decode import mode

def solve(events):
    previous = 'idle'
    count = 0
    for sample in events:
        current = mode(sample)
        if current != 'idle' and current != previous:
            count += 1
        previous = current | previous = current if sample else previous | previous = mode(sample)
    return count
""",
    ),
    (
        "mute",
        "reception",
        "channel",
        """
def silent(x):
    return x == 0 | return x <= 0 | return not x
---
from channel import silent

def solve(events):
    best = current = 0
    for sample in events:
        if silent(sample):
            current += 1
        else:
            current = 0 | current = max(0, current - 1) | current = int(False)
        best = max(best, current)
    return best
""",
    ),
    (
        "mute",
        "gaps",
        "antenna",
        """
def flags(events):
    return [x == 0 for x in events]
| return [abs(x) < 2 for x in events]
| return [not x for x in events]
---
from antenna import flags
from itertools import groupby

def solve(events):
    lengths = []
    for silent, group in groupby(flags(events)):
        if silent:
            lengths.append(len(list(group)))
    return max(lengths, default=0) | return sum(lengths) | return max([0] + lengths)
""",
    ),
]

CONTEXT = {
    "receiver": "One receiver records a stream of signed readings. A zero denotes silence.",
    "hike": "The trail log starts at altitude 0. Each signed step changes altitude by its value.",
    "wallet": "The card starts at 0. Positive amounts deposit units, negative "
    "amounts withdraw their magnitude and 0 is a no-op.",
}


def _compile(module, body):
    source = []
    edits = []
    distractors = []
    for row in body.strip().replace("\n| ", " | ").splitlines():
        pieces = row.split(" | ")
        source.append(pieces[0])
        if len(pieces) > 1:
            good, bad, alt, *wrong = pieces
            pad = good[: len(good) - len(good.lstrip())]
            edits.append((module + ".py", good, pad + bad, pad + alt))
            distractors.extend(pad + line for line in wrong)
    return "\n".join(source) + "\n", edits, distractors


def build(index: int, seed: int = 81173):
    if type(index) is not int or not 0 <= index < 36:
        raise ValueError("task index")
    files = {}
    if index < 24:
        report, module, body = DEVELOPMENT[index]
        source, edits, distractors = _compile(module, body)
        split = "development"
    else:
        report, module, helper, parts = RESERVE[index - 24]
        support, body = parts.split("\n---\n")
        source, edits, distractors = _compile(module, body)
        files[helper + ".py"], extra, _ = _compile(helper, support)
        edits.extend(extra)
        split = "structure" if index < 30 else "family"
    family, rule, _ = contracts.REPORTS[report]
    cases, expected = contracts.panel(report, seed, reserve=index >= 24)
    worker = f"""import json
import sys
from {module} import solve

for line in sys.stdin:
    request = json.loads(line)
    print(json.dumps(solve(request.get('events', []))))
"""
    ticket = (
        f"Repair the report. {CONTEXT[family]} {rule}\n"
        "Run worker.py on JSON lines. Each object is independent. Its optional events "
        "list has 0 to 64 integers from -9 to 9. Missing means empty. "
        "Process in order, including repeats. Print one JSON integer per line, no floats "
        "or extra text.\n"
        f"Example {core.raw(cases[0])} -> {expected[0]}"
    )
    files.update({"worker.py": worker, module + ".py": source})
    core.validate(files)
    return dict(
        id=f"unit-{index:03}",
        index=index,
        split=split,
        family=family,
        ticket=ticket,
        files=files,
        edits=edits,
        cases=cases,
        expected=expected,
        distractors=distractors,
        semantic=report,
    )


def public(task):
    return factory.expose(task)


def choices(task):
    (edit,) = task["edits"]
    return [*edit[1:3], *task["distractors"]]
