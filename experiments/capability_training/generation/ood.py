"""Transfer stratum with nested workloads and nonlocal state dependencies."""

from .catalog import Repo


def graph(req):
    start, edges = req
    vertices = {start} | {n for pair in edges for n in pair}
    paths = {(u, v) for u, v in edges} | {(v, v) for v in vertices}
    for pivot in sorted(vertices):
        paths.update(
            (a, b)
            for a in vertices
            for b in vertices
            if (a, pivot) in paths and (pivot, b) in paths
        )
    return sorted(b for a, b in paths if a == start)


DEPENDENCIES = Repo(
    "moduleset",
    "dependency-closure",
    "Input is [root, dependencies]. Each pair [package, required package] is directed. "
    "Return a sorted list of all package names required directly or transitively by "
    "root, including root once. Ignore duplicates and handle cycles and missing entries.",
    """
def expand(graph, root):
    pending = [root]
    found = set()
    while pending:
        item = pending.pop()
        if item in found:
            continue
        found.add(item)
        pending.extend(graph.get(item, []))
    return sorted(found)
""",
    """
from moduleset import expand

def solve(request):
    root, dependencies = request
    graph = {}
    for package, required in dependencies:
        graph.setdefault(package, []).append(required)
    return expand(graph, root)
""",
    graph,
    [["r", []], ["a", [["a", "b"], ["a", "c"], ["b", "d"], ["d", "a"], ["x", "a"]]]],
    lambda r: [r.choice("abcd"), [r.choices("abcdef", k=2) for _ in range(r.randint(2, 14))]],
    [
        ("root-frontier", "pending = [root]", "pending = list(graph)", "pending = list((root,))"),
        (
            "visited-guard",
            "if item in found:",
            "if item in found or item not in graph:",
            "if not found.isdisjoint([item]):",
        ),
        (
            "transitive-expand",
            "pending.extend(graph.get(item, []))",
            "pending.extend(graph.get(root, []))",
            "pending += graph.get(item, [])",
        ),
        (
            "include-root",
            "return sorted(found)",
            "return sorted(found - {root})",
            "return sorted(list(found))",
        ),
        (
            "edge-orientation",
            "graph.setdefault(package, []).append(required)",
            "graph.setdefault(required, []).append(package)",
            "graph[package] = graph.get(package, []) + [required]",
        ),
    ],
)


def contiguous(spans):
    used = {tick for start, end in spans for tick in range(start, end + 1)}
    left = sorted(v for v in used if v - 1 not in used)
    right = sorted(v for v in used if v + 1 not in used)
    return [list(pair) for pair in zip(left, right, strict=True)]


OUTAGES = Repo(
    "downtime",
    "integer-interval-union",
    "Each incident gives [first, last] inclusive integer minutes of downtime, first <= last. "
    "Merge coverage into maximal consecutive runs, including adjacent intervals. Return "
    "the [first, last] pairs in increasing order even if input was unsorted.",
    """
def merge(runs, first, last):
    if not runs or first > runs[-1][1] + 1:
        runs.append([first, last])
    else:
        previous = runs[-1]
        previous[1] = max(previous[1], last)
""",
    """
from downtime import merge

def solve(request):
    runs = []
    for first, last in sorted(request):
        merge(runs, first, last)
    return runs
""",
    contiguous,
    [[], [[10, 13], [3, 7], [7, 7], [5, 5], [0, 2], [15, 15]], [[1, 9], [3, 5]]],
    lambda r: [[t, t + r.randint(0, 5)] for t in r.choices(range(-3, 16), k=r.randint(2, 12))],
    [
        (
            "adjacent-minutes",
            "if not runs or first > runs[-1][1] + 1:",
            "if not runs or first > runs[-1][1]:",
            "if not runs or first - runs[-1][1] >= 2:",
        ),
        (
            "interval-origin",
            "runs.append([first, last])",
            "runs.append([last, last])",
            "runs.extend([[first, last]])",
        ),
        (
            "merge-alias",
            "previous = runs[-1]",
            "previous = list(runs[-1])",
            "previous = runs[len(runs) - 1]",
        ),
        (
            "nested-incident",
            "previous[1] = max(previous[1], last)",
            "previous[1] = last",
            "previous[1] = max(last, previous[1])",
        ),
        (
            "incident-order",
            "for first, last in sorted(request):",
            "for first, last in request:",
            "for first, last in sorted(request, key=lambda pair: pair[0]):",
        ),
    ],
)


def rota(weeks):
    # Enumerate hours from the beginning of each week.
    payout = []
    for week in weeks:
        wages = 0
        for day, shift in enumerate(week):
            for h in range(shift):
                overtime = sum(week[:day]) + h >= 40
                wages += 30 if overtime else 20
        payout.append(wages)
    return payout


PAYROLL = Repo(
    "payroll",
    "weekly-overtime",
    "Each input week lists seven daily nonnegative integer hours. Pay 20 per hour for "
    "the first 40 hours of each week and 30 per hour thereafter. Return a list of "
    "weekly pay totals. A shift crossing 40 hours pays both rates.",
    """
def pay(hours, worked):
    regular = min(hours, max(0, 40 - worked))
    extra = hours - regular
    return regular * 20 + extra * 30
""",
    """
from payroll import pay

def solve(request):
    totals = []
    for week in request:
        amount = worked = 0
        for hours in week:
            amount += pay(hours, worked)
            worked += hours
        totals.append(amount)
    return totals
""",
    rota,
    [[], [[0] * 7, [9] * 7, [8] * 5 + [0, 0], [1] * 7]],
    lambda r: [r.choices(range(14), k=7) for _ in range(r.randint(1, 5))],
    [
        (
            "crossing-shift",
            "regular = min(hours, max(0, 40 - worked))",
            "regular = hours if worked < 40 else 0",
            "regular = max(0, min(40 - worked, hours))",
        ),
        (
            "overtime-hours",
            "extra = hours - regular",
            "extra = hours if regular == 0 else 0",
            "extra = max(hours - regular, 0)",
        ),
        (
            "premium-rate",
            "return regular * 20 + extra * 30",
            "return regular * 20 + extra * 10",
            "return hours * 20 + extra * 10",
        ),
        (
            "worked-before-shift",
            "amount += pay(hours, worked)",
            "amount += pay(hours, worked + hours)",
            "amount += pay(worked=worked, hours=hours)",
        ),
        (
            "week-accumulation",
            "worked += hours",
            "worked = max(worked, hours)",
            "worked = worked + hours",
        ),
    ],
)


def runoff(ballots):
    # Specialized three-way elimination, then pairwise comparison.
    first = {c: sum(v[0] == c for v in ballots) for c in "ABC"}
    loser = max(c for c in first if first[c] == min(first.values()))
    a, b = sorted(set("ABC") - {loser})
    votes_a = sum(v.index(a) < v.index(b) for v in ballots)
    return a if votes_a * 2 >= len(ballots) else b


ELECTION = Repo(
    "ballotbox",
    "ranked-runoff",
    "Each ballot ranks A, B, C once each from best to worst. Until one candidate remains, "
    "count each ballot for its highest remaining choice and eliminate the fewest-voted "
    "candidate, breaking ties by eliminating the alphabetically last. Return the winner.",
    """
def loser(ballots, active):
    count = dict.fromkeys(active, 0)
    for ballot in ballots:
        pick = next(c for c in ballot if c in active)
        count[pick] += 1
    fewest = min(count.values())
    return max(c for c in active if count[c] == fewest)
""",
    """
from ballotbox import loser

def solve(request):
    active = set("ABC")
    while len(active) > 1:
        active.remove(loser(request, active))
    return min(active)
""",
    runoff,
    [
        [],
        [list("CAB"), list("CBA"), list("BCA")],
        [list("ABC"), list("BAC"), list("CBA")],
        [list("BCA"), list("BCA"), list("ABC"), list("ACB"), list("ABC")],
    ],
    lambda r: [r.sample(list("ABC"), k=3) for _ in range(r.randint(1, 15))],
    [
        (
            "preference-transfer",
            "pick = next(c for c in ballot if c in active)",
            "pick = next(c for c in reversed(ballot) if c in active)",
            "pick = min(active, key=ballot.index)",
        ),
        (
            "vote-multiplicity",
            "count[pick] += 1",
            "count[pick] = 1",
            "count[pick] = count[pick] + 1",
        ),
        (
            "least-supported",
            "fewest = min(count.values())",
            "fewest = count[min(active)]",
            "fewest = sorted(count.values())[0]",
        ),
        (
            "elimination-tie",
            "return max(c for c in active if count[c] == fewest)",
            "return min(c for c in active if count[c] == fewest)",
            "return sorted(c for c in active if count[c] == fewest)[-1]",
        ),
        (
            "last-round",
            "while len(active) > 1:",
            "while len(active) > 2:",
            "while len(active) != 1:",
        ),
    ],
)

OOD = [DEPENDENCIES, OUTAGES, PAYROLL, ELECTION]
