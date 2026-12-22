"""Stateful held-out repositories with dedicated, independent specification functions."""

from .catalog import Repo


def editor(ops):
    timeline = [""]
    cursor = 0
    log = []
    for token in ops:
        if token == "<":
            cursor = max(0, cursor - 1)
        elif token == ">":
            cursor = min(len(timeline) - 1, cursor + 1)
        else:
            timeline[cursor + 1 :] = [timeline[cursor] + token]
            cursor += 1
        log.append(timeline[cursor])
    return log


HISTORY = Repo(
    "notepad",
    "branching-undo",
    "Begin with an empty document. Each lowercase letter appends one character. "
    "< undoes the latest edit and > redoes the latest undo, if possible. A new "
    "letter discards all pending redos. Return the document after each command.",
    """
def step(past, future, text):
    if not past:
        return text
    future.append(text)
    return past.pop()
""",
    """
from notepad import step

def solve(request):
    undo, redo, log = [], [], []
    text = ""
    for command in request:
        if command == "<":
            text = step(undo, redo, text)
        elif command == ">":
            text = step(redo, undo, text)
        else:
            undo.append(text)
            text += command
            redo.clear()
        log.append(text)
    return log
""",
    editor,
    [[], list("<ab<<>>"), list("ab<c>>"), list("a<b<><<a>")],
    lambda r: r.choices("ab<><>", k=r.randint(2, 16)),
    [
        ("undo-empty", "if not past:", "if len(past) < 2:", "if len(past) == 0:"),
        (
            "redo-snapshot",
            "future.append(text)",
            "future.append(past[-1])",
            "future.extend([text])",
        ),
        ("history-order", "return past.pop()", "return past.pop(0)", "return past.pop(-1)"),
        (
            "redo-direction",
            'elif command == ">":',
            'elif command == ">" and undo:',
            'elif command in (">",):',
        ),
        ("invalidate-branch", "redo.clear()", "redo.copy()", "redo = []"),
    ],
)


def sensors(samples):
    # Scan backwards for this channel instead of maintaining rolling state.
    ranges = []
    for i, (sensor, _) in enumerate(samples):
        window = [v for k, v in samples[: i + 1] if k == sensor][-3:]
        ranges.append(max(abs(a - b) for a in window for b in window))
    return ranges


RANGE = Repo(
    "telemetry",
    "sliding-range",
    "Read [channel, signed integer reading] samples. Emit one number per sample, "
    "the difference between largest and smallest of the latest three readings of "
    "its channel, including the new one. Use all available if fewer than three.",
    """
def observe(values, sample):
    values.append(sample)
    if len(values) > 3:
        values.pop(0)
    highest = max(values)
    lowest = min(values)
    return highest - lowest
""",
    """
from telemetry import observe

def solve(request):
    channels = {}
    trace = []
    for channel, reading in request:
        history = channels.setdefault(channel, [])
        spread = observe(history, reading)
        trace.append(spread)
    return trace
""",
    sensors,
    [[], [[0, -1], [0, 2], [1, 18], [0, 7], [0, 4], [0, -3]]],
    lambda r: [[r.randrange(2), r.randint(-15, 15)] for _ in range(r.randint(5, 19))],
    [
        (
            "absolute-samples",
            "values.append(sample)",
            "values.append(abs(sample))",
            "values.extend([sample])",
        ),
        ("rolling-depth", "if len(values) > 3:", "if len(values) >= 3:", "if len(values) == 4:"),
        ("drop-oldest", "values.pop(0)", "values.pop()", "del values[0]"),
        (
            "channel-spread",
            "return highest - lowest",
            "return highest + lowest",
            "return abs(lowest - highest)",
        ),
        (
            "rolling-memory",
            "spread = observe(history, reading)",
            "spread = observe(history.copy(), reading)",
            "spread = observe(history, sample=reading)",
        ),
    ],
)


def transit(events):
    # Compute the capped prefix sum independently before and after each ride.
    costs = []
    for i, (minute, rider, fare) in enumerate(events):
        prior = sum(f for t, r, f in events[:i] if r == rider and minute // 1440 == t // 1440)
        costs.append(min(600, prior + fare) - min(600, prior))
    return costs


TRANSIT = Repo(
    "rides",
    "daily-fare-cap",
    "Rides [minute since epoch, rider, fare in cents] arrive chronologically. "
    "Charge up to 600 cents total per rider per day. A new day starts every 1440 "
    "minutes from minute zero. Fares are nonnegative. List the actual cents charged "
    "for each ride, including zeroes.",
    """
def charge(spent, rider, day, fare):
    key = (rider, day)
    allowance = 600 - spent.get(key, 0)
    fee = min(fare, allowance)
    spent[key] = spent.get(key, 0) + fee
    return fee
""",
    """
from rides import charge

def solve(request):
    paid = {}
    prices = []
    for minute, rider, fare in request:
        day = minute // 1440
        prices.append(charge(paid, rider, day, fare))
    return prices
""",
    transit,
    [
        [],
        [
            [1, "x", 100],
            [8, "x", 450],
            [9, "z", 200],
            [1439, "x", 220],
            [1440, "x", 750],
            [1440, "x", 9],
        ],
    ],
    lambda r: [
        [minute, r.choice("az"), r.randrange(951)]
        for minute in sorted(r.choices(range(3000), k=r.randint(6, 18)))
    ],
    [
        ("fare-partition", "key = (rider, day)", "key = day", "key = (day, rider)"),
        (
            "remaining-cap",
            "allowance = 600 - spent.get(key, 0)",
            "allowance = 600 + spent.get(key, 0)",
            "allowance = 600 - spent.setdefault(key, 0)",
        ),
        (
            "partial-fare",
            "fee = min(fare, allowance)",
            "fee = fare if fare <= allowance else 0",
            "fee = allowance if fare > allowance else fare",
        ),
        (
            "fare-carry",
            "spent[key] = spent.get(key, 0) + fee",
            "spent[key] = fee",
            "spent[key] = 600 - allowance + fee",
        ),
        (
            "fare-midnight",
            "day = minute // 1440",
            "day = (minute - 1) // 1440",
            "day = divmod(minute, 1440)[0]",
        ),
    ],
)


def last_seen(keys):
    # A key remains cached iff fewer than three other keys appeared after its last use.
    hits = []
    for i, key in enumerate(keys):
        previous = [j for j in range(i) if keys[j] == key]
        hits.append(bool(previous) and len(set(keys[previous[-1] + 1 : i])) < 3)
    final = sorted(set(keys), key=lambda k: keys[::-1].index(k))[:3]
    return [hits, final]


CACHE = Repo(
    "pagecache",
    "least-recently-used",
    "Start with an empty cache for three pages. For each page name record a boolean "
    "hit before loading the page. Each access makes that page most recent, evicting "
    "the least recent if needed. Return [hits, final page names most recent first].",
    """
def touch(pages, name):
    present = name in pages
    if present:
        pages.remove(name)
    pages.append(name)
    if len(pages) > 3:
        del pages[0]
    return present
""",
    """
from pagecache import touch

def solve(request):
    pages = []
    hits = []
    for name in request:
        hit = touch(pages, name)
        hits.append(hit)
    return [hits, pages[::-1]]
""",
    last_seen,
    [[], list("abacdab"), list("acdacef"), list("aaa")],
    lambda r: r.choices("abcde", k=r.randint(3, 17)),
    [
        ("hit-promotion", "pages.remove(name)", "pages.pop()", "pages.pop(pages.index(name))"),
        (
            "new-page-order",
            "pages.append(name)",
            "pages.extend([name, name])",
            "pages.insert(len(pages), name)",
        ),
        ("eviction-victim", "del pages[0]", "del pages[-1]", "pages.pop(0)"),
        ("lookup-before-fill", "return present", "return name in pages", "return bool(present)"),
        (
            "most-recent-first",
            "return [hits, pages[::-1]]",
            "return [hits, pages]",
            "return [hits, list(reversed(pages))]",
        ),
    ],
)

CONFIRMATION = [HISTORY, RANGE, TRANSIT, CACHE]
