"""Five training domains. Each patch restores a distinct part of the public contract."""

from .catalog import Repo


def inventory(req):
    # Independent lot-level simulation, including empty SKUs.
    lots = []
    totals = []
    for sku, change in req:
        key = sku.strip().lower()
        if change > 0:
            lots.extend([key] * change)
        elif lots.count(key) >= -change:
            for _ in range(-change):
                lots.remove(key)
        totals.append([lots.count(key), len(lots)])
    return totals


STOCK = Repo(
    "stockroom",
    "stock-adjustment",
    "For each [SKU, delta], trim and lowercase the SKU. Start at zero, add deliveries and "
    "ignore any withdrawal exceeding available stock. After each event emit [SKU stock, "
    "warehouse total], even for rejected orders.",
    """
def update(levels, key, change):
    before = levels.get(key, 0)
    after = before + change
    if after < 0:
        return before
    levels[key] = after
    return after
""",
    """
from stockroom import update

def solve(request):
    levels = {}
    report = []
    for sku, change in request:
        key = sku.strip().lower()
        available = update(levels, key, change)
        total = sum(levels.values())
        report.append([available, total])
    return report
""",
    inventory,
    [[], [["Tea", 4], [" tea ", 1], ["c", 3], ["TEA", -9], ["c", -3], ["tea", 0]]],
    lambda r: [
        [r.choice(("Coffee", " coffee ", "CAKE", "Cake")), r.randint(-6, 8)]
        for _ in range(r.randint(1, 12))
    ],
    [
        (
            "opening-stock",
            "before = levels.get(key, 0)",
            "before = levels.get(key, 1)",
            "before = levels[key] if key in levels else 0",
        ),
        (
            "delivery-sign",
            "after = before + change",
            "after = before - change",
            "after = change + before",
        ),
        ("sellout", "if after < 0:", "if after <= 0:", "if after <= -1:"),
        ("rejection-report", "return before", "return 0", "return levels.get(key, 0)"),
        (
            "persist-balance",
            "levels[key] = after",
            "levels[key] = change",
            "levels.update({key: after})",
        ),
        ("receipt-lag", "return after", "return change", "return levels[key]"),
        (
            "sku-spaces",
            "key = sku.strip().lower()",
            "key = sku.lower()",
            "key = sku.lower().strip()",
        ),
        (
            "warehouse-units",
            "total = sum(levels.values())",
            "total = len(levels)",
            "total = sum(levels[k] for k in levels)",
        ),
    ],
)


def leaderboard(req):
    scores = {name: max(p for n, p in req if n == name) for name, _ in req}
    order = sorted(scores, key=lambda n: (-scores[n], n))
    return [[n, scores[n], 1 + sum(p > scores[n] for p in scores.values())] for n in order]


SCORES = Repo(
    "leaderboard",
    "competition-ranking",
    "For [player, integer points] attempts retain each player's highest score, even if "
    "negative. Output [player, score, rank] sorted by decreasing score then ascending "
    "player. Ranks start at 1 and tied players share the first rank in their group.",
    """
def standings(scores):
    rows = sorted(scores.items())
    rows.sort(key=lambda pair: pair[1], reverse=True)
    last = None
    result = []
    for position, (name, points) in enumerate(rows, 1):
        if points != last:
            rank = position
        last = points
        result.append([name, points, rank])
    return result
""",
    """
from leaderboard import standings

def solve(request):
    scores = {}
    for name, value in request:
        previous = scores.get(name, value)
        scores[name] = max(previous, value)
    return standings(scores)
""",
    leaderboard,
    [[], [["y", 7], ["a", 7], ["z", -3], ["q", 1], ["y", -2], ["z", -1]]],
    lambda r: [[r.choice("axcjt"), r.randint(-3, 4)] for _ in range(r.randint(1, 15))],
    [
        (
            "tie-order",
            "rows = sorted(scores.items())",
            "rows = list(scores.items())",
            "rows = [(n, scores[n]) for n in sorted(scores)]",
        ),
        (
            "descending-score",
            "rows.sort(key=lambda pair: pair[1], reverse=True)",
            "rows.sort(key=lambda pair: pair[1])",
            "rows.sort(key=lambda pair: -pair[1])",
        ),
        (
            "ordinal-origin",
            "for position, (name, points) in enumerate(rows, 1):",
            "for position, (name, points) in enumerate(rows):",
            "for position, (name, points) in enumerate(rows, start=1):",
        ),
        ("shared-rank", "if points != last:", "if points is not None:", "if not points == last:"),
        ("rank-gaps", "rank = position", "rank = 1", "rank = len(result) + 1"),
        ("tie-memory", "last = points", "last = name", "last = scores[name]"),
        (
            "negative-best",
            "previous = scores.get(name, value)",
            "previous = scores.get(name, 0)",
            "previous = scores[name] if name in scores else value",
        ),
        (
            "personal-best",
            "scores[name] = max(previous, value)",
            "scores[name] = min(previous, value)",
            "scores[name] = value if value > previous else previous",
        ),
    ],
)


def throttle(req):
    delivered = []
    decisions = []
    for t, user in req:
        normalized = user.lower()
        ok = not any(u == normalized and t < start + 3 for start, u in delivered)
        decisions.append(ok)
        if ok:
            delivered.append((t, normalized))
    return decisions


MESSAGES = Repo(
    "inbox",
    "message-throttle",
    "Process [second, sender] in given time order. Senders are case-insensitive. "
    "Deliver the first message per sender, then allow another at least 3 seconds "
    "after that sender's last delivery. Rejections don't extend cooldown. Return "
    "a boolean per input, in input order.",
    """
def deliver(deadlines, sender, now):
    key = sender.lower()
    ready = deadlines.get(key, now)
    if now < ready:
        return False
    deadlines[key] = now + 3
    return True
""",
    """
from inbox import deliver

def solve(request):
    deadlines = {}
    decisions = []
    for now, sender in request:
        ok = deliver(deadlines, sender, now)
        decisions.append(ok)
    return decisions
""",
    throttle,
    [[], [[0, "c"], [0, "C"], [1, "b"], [2, "c"], [3, "C"], [5, "c"], [9, "b"], [10, "b"]]],
    lambda r: [[t, r.choice("cCab")] for t in sorted(r.choices(range(14), k=r.randint(3, 14)))],
    [
        ("sender-identity", "key = sender.lower()", "key = sender", "key = str.lower(sender)"),
        (
            "first-message",
            "ready = deadlines.get(key, now)",
            "ready = deadlines.get(key, now + 1)",
            "ready = deadlines[key] if key in deadlines else now",
        ),
        ("unlock-second", "if now < ready:", "if now <= ready:", "if ready > now:"),
        (
            "cooldown-length",
            "deadlines[key] = now + 3",
            "deadlines[key] = now + 2",
            "deadlines.update({key: now + 3})",
        ),
        ("reject-flag", "return False", "return now >= 0", "return ready <= now"),
        ("success-flag", "return True", "return now < 0", "return now >= ready"),
        (
            "sender-history",
            "ok = deliver(deadlines, sender, now)",
            "ok = deliver({}, sender, now)",
            "ok = deliver(deadlines, sender=sender, now=now)",
        ),
        ("chronology", "decisions.append(ok)", "decisions.insert(0, ok)", "decisions.extend([ok])"),
    ],
)


def cart(req):
    full = 0
    paid = 0
    for cost, size in req:
        amount = cost * size
        full += amount
        if size >= 3:
            amount -= amount // 10
        paid += amount
    return [full, full - paid, paid + (500 if 0 < paid < 5000 else 0)]


CHECKOUT = Repo(
    "checkout",
    "basket-pricing",
    "Each order line is [positive unit cents, positive count]. For 3+ units on a line "
    "discount 10% of that line, rounding the discount down. Shipping is 500 cents if "
    "the discounted subtotal is positive and below 5000, otherwise free. Return "
    "[original subtotal, discounts, final charge].",
    """
def savings(value, count):
    if count < 3:
        return 0
    return value // 10

def freight(net):
    if 0 < net < 5000:
        return 500
    return 0
""",
    """
from checkout import savings, freight

def solve(request):
    gross = 0
    discount = 0
    for price, count in request:
        value = price * count
        gross += value
        discount += savings(value, count)
    net = gross - discount
    return [gross, discount, net + freight(net)]
""",
    cart,
    [[], [[101, 3], [20, 1]], [[5000, 1]], [[500, 3], [1000, 4]], [[143, 3], [213, 3]]],
    lambda r: [[r.randint(1, 1800), r.randint(1, 6)] for _ in range(r.randint(1, 6))],
    [
        ("bulk-threshold", "if count < 3:", "if count != 3:", "if count in (1, 2):"),
        (
            "discount-rounding",
            "return value // 10",
            "return (value + 9) // 10",
            "return divmod(value, 10)[0]",
        ),
        ("free-freight", "if 0 < net < 5000:", "if 0 < net <= 5000:", "if net > 0 and net < 5000:"),
        ("line-price", "value = price * count", "value = price + count", "value = count * price"),
        ("bill-carry", "gross += value", "gross = value", "gross = gross + value"),
        (
            "repeated-discounts",
            "discount += savings(value, count)",
            "discount = savings(value, count)",
            "discount = discount + savings(value, count)",
        ),
        (
            "net-charge",
            "net = gross - discount",
            "net = gross + discount",
            "net = gross + (-discount)",
        ),
        (
            "shipping-basis",
            "return [gross, discount, net + freight(net)]",
            "return [gross, discount, net + freight(gross)]",
            "return [gross, discount, freight(net) + net]",
        ),
    ],
)


def dispatcher(req):
    pending = []
    result = []
    for item, priority in req:
        if item:
            pending.append((item, priority))
        elif pending:
            top = max(p for _, p in pending)
            selected = next(record for record in pending if record[1] == top)
            pending.remove(selected)
            result.append(selected[0])
        else:
            result.append(None)
    return [result, [n for n, _ in pending]]


QUEUE = Repo(
    "dispatch",
    "job-dispatch",
    "An event [job, priority] queues a job with integer priority. Repeated jobs are "
    "independent. An empty job requests service, ignoring its priority. Serve the "
    "highest priority, oldest first on ties, or null if empty. Return [service results, "
    "remaining job names in arrival order].",
    """
def serve(waiting):
    if not waiting:
        return None
    best = 0
    for i, entry in enumerate(waiting):
        if entry[1] > waiting[best][1]:
            best = i
    job, priority = waiting.pop(best)
    return job
""",
    """
from dispatch import serve

def solve(request):
    waiting = []
    served = []
    for name, priority in request:
        if name:
            waiting.append([name, priority])
        else:
            served.append(serve(waiting))
    remaining = [name for name, p in waiting]
    return [served, remaining]
""",
    dispatcher,
    [[], [["", 1], ["c", 2], ["z", 4], ["a", 4], ["", 0], ["", 0], ["c", 0], ["d", 1]]],
    lambda r: [
        [r.choice(["a", "b", "c", "", ""]), r.randint(-2, 4)] for _ in range(r.randint(3, 14))
    ],
    [
        ("empty-service", "return None", "return ''", "return next(iter(waiting), None)"),
        (
            "tie-age",
            "if entry[1] > waiting[best][1]:",
            "if entry[1] >= waiting[best][1]:",
            "if waiting[best][1] < entry[1]:",
        ),
        ("candidate-index", "best = i", "best = len(waiting) - 1", "best = waiting.index(entry)"),
        (
            "priority-removal",
            "job, priority = waiting.pop(best)",
            "job, priority = waiting.pop(0)",
            "job, _ = waiting.pop(best)",
        ),
        ("job-label", "return job", "return [job, priority]", "return str(job)"),
        (
            "arrival-storage",
            "waiting.append([name, priority])",
            "waiting.insert(0, [name, priority])",
            "waiting.append((name, priority))",
        ),
        (
            "service-order",
            "served.append(serve(waiting))",
            "served.insert(0, serve(waiting))",
            "served.extend([serve(waiting)])",
        ),
        (
            "pending-labels",
            "remaining = [name for name, p in waiting]",
            "remaining = [p for name, p in waiting]",
            "remaining = [item[0] for item in waiting]",
        ),
    ],
)

TRAIN = [STOCK, SCORES, MESSAGES, CHECKOUT, QUEUE]
