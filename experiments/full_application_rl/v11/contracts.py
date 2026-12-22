"""Private executable contract, hand calculations and adversarial panels. No worker imports."""

import random
from itertools import groupby, product

HIKE = [4, -2, -2, 1, 4, -7, 2, 5]
CARD = [7, 6, -8, -3, 4, -4, 0, -5, 3]
SIGNAL = [3, 3, 0, -1, 0, 0, -2, -6, 1, 1, 0, -3]
# The last column is a hand-computed example.
REPORTS = {
    "switches": (
        "receiver",
        "Ignore zero readings and return how often the sign switches between "
        "consecutive remaining readings.",
        3,
    ),
    "bursts": (
        "receiver",
        "Return the number of nonempty runs of consecutive readings of "
        "the same nonzero sign. A zero ends a run.",
        5,
    ),
    "mute": (
        "receiver",
        "Return the length of the longest consecutive stretch of silence, or 0 if none.",
        2,
    ),
    "highest": ("hike", "Return the highest altitude reached, including the start.", 5),
    "descent": (
        "hike",
        "Return the largest drop from any earlier altitude (including the "
        "start) to a later one. Return 0 if there is no drop.",
        7,
    ),
    "summit": (
        "hike",
        "Return the first step number at the highest altitude. The start counts as step 0.",
        5,
    ),
    "repeats": (
        "hike",
        "Return how many steps land on a previously visited altitude. The start counts as visited.",
        3,
    ),
    "home": ("hike", "Return how many steps end at altitude 0. Exclude the start.", 2),
    "above": (
        "hike",
        "Return the longest run of consecutive steps ending strictly above 0, or 0 if none.",
        2,
    ),
    "balance": (
        "wallet",
        "After each transaction clip the balance to 0 through 10. Return the final balance.",
        10,
    ),
    "excess": (
        "wallet",
        "After each transaction clip the balance to 0 through 10. Return "
        "total deposit units lost above 10.",
        3,
    ),
    "shortfall": (
        "wallet",
        "After each transaction clip the balance to 0 through 10. Return "
        "total withdrawal units unmet below 0.",
        6,
    ),
    "declined": (
        "wallet",
        "Skip withdrawals exceeding the current balance. Return how many withdrawals were skipped.",
        1,
    ),
    "fee": (
        "wallet",
        "Each withdrawal costs one extra unit. Skip it entirely if the "
        "balance cannot cover it plus the fee. Return the final balance.",
        7,
    ),
    "freeze": (
        "wallet",
        "Stop before the first withdrawal exceeding the balance. Ignore "
        "every later transaction. Return the remaining balance.",
        2,
    ),
}


def _wallet(report, seq):
    # Model coins explicitly, independent of arithmetic recurrences in the apps.
    coins = []
    refused = lost = unmet = 0
    for event in seq:
        if event >= 0:
            for _ in range(event):
                if len(coins) == 10 and report in ("balance", "excess", "shortfall"):
                    lost += 1
                else:
                    coins.append(1)
        else:
            price = -event + int(report == "fee")
            if price > len(coins):
                if report == "freeze":
                    break
                if report in ("fee", "declined"):
                    refused += 1
                    continue
                unmet += price - len(coins)
            del coins[-price:]
    return {"declined": refused, "shortfall": unmet, "excess": lost}.get(report, len(coins))


def answer(report, q):
    if report not in REPORTS or type(q) is not dict or q.keys() - {"events"}:
        raise ValueError("request")
    seq = q.get("events", [])
    if type(seq) is not list or len(seq) > 64 or any(type(x) is not int or abs(x) > 9 for x in seq):
        raise ValueError("events")
    if REPORTS[report][0] == "wallet":
        return _wallet(report, seq)
    if report == "switches":
        return sum(
            a * b < 0 and not any(seq[i + 1 : j])
            for i, a in enumerate(seq)
            for j, b in enumerate(seq)
            if i < j
        )
    if report == "bursts":
        return sum(x != 0 and (i == 0 or seq[i - 1] * x <= 0) for i, x in enumerate(seq))
    if report == "mute":
        active = [-1, *(i for i, x in enumerate(seq) if x), len(seq)]
        return max(b - a - 1 for a, b in zip(active, active[1:], strict=False))
    path = [sum(seq[:j]) for j in range(len(seq) + 1)]
    match report:
        case "highest":
            return max([0, *path[1:]])
        case "descent":
            return max(path[i] - path[j] for i in range(len(path)) for j in range(i, len(path)))
        case "summit":
            return max(range(len(path)), key=path.__getitem__)
        case "repeats":
            return len(path) - len(set(path))
        case "home":
            return path.count(0) - 1
        case "above":
            return max(
                (len(list(g)) for flag, g in groupby(path, lambda y: y > 0) if flag), default=0
            )
    raise ValueError("unknown report")


def _example(report):
    if REPORTS[report][0] == "receiver":
        return SIGNAL
    if report == "balance":
        return [*CARD, 9]
    return HIKE if REPORTS[report][0] == "hike" else CARD


def _transform(report, seq):
    if report == "mute":
        return [*seq, 1], 0
    if report == "above":
        return [0, *seq], 0
    if report == "home":
        return [0, *seq], 1
    return [*seq, 0], int(report == "repeats")


def check(report, cases, answers):
    if cases[0] != {"events": _example(report)} or answers[0] != REPORTS[report][2]:
        raise ValueError("hand fixture")
    if len(cases) != len(answers) or any(type(x) is not int for x in answers):
        raise ValueError("output shape")
    if answers[1:3] != [0, 0]:
        raise ValueError("empty history")
    for j in range(len(cases) - 16, len(cases), 2):
        expected, delta = _transform(report, cases[j]["events"])
        if cases[j + 1] != {"events": expected} or answers[j + 1] != answers[j] + delta:
            raise ValueError("metamorphic pair")


def panel(report, seed, *, reserve=False):
    if type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError("seed")
    rng = random.Random(seed)
    fixed = [
        _example(report).copy(),
        [],
        [0],
        [-1],
        [1],
        [1, -1],
        [-1, 1],
        [0, 0, 0],
        [4, 6, -9, -1],
        [9, 2, -9, -9, 2],
        [2, -1, -1, 1, 1],
        [8, -9, 1, 0, -1, 1],
        [5, -5, 0, 4, -4],
        [-2, -3, 6, 4, 0, -9, 1],
        [9] * 64,
        [-9] * 64,
        [9, -9] * 32,
        [0] * 64,
    ]
    if reserve:
        # Interacting faults can mask one another. Retain short counterexamples
        # from development plus boundary probes for both isolation and coupling.
        fixed.extend(
            [
                [-3, -2],
                [-4, 3],
                [-4, -4],
                [9, 5, 5],
                [9, 6],
                [9, 3, 4, 6],
                [0, 0, 6, -4, -2, -2, -2],
                [-4, 1, 4],
                [-8, 8, 8, -1],
                [2, 4, 1, 1, -2, -2, 2],
                [0, 3],
                [4, 0, 2, -1],
                [-2, -3, -1],
                [-1, 0, -4],
                [-2, 1],
                [-2, 0, -2, 1, -3],
                [0, 0, 2, 0, 0],
                [0, 0, -1, 0, 0, 1, 0, 0],
                [-3, 0, 4, 0],
                [0, -4, -1],
            ]
        )
    rows = [{"events": s} for s in fixed]
    rows.insert(1, {})
    for size in (4, 7, 13, 19, 27, 40, 52, 63):
        for _ in range(16):
            seq = [rng.randint(-9, 9) for _ in range(size)]
            twin, _ = _transform(report, seq)
            if {"events": seq} not in rows and {"events": twin} not in rows:
                rows.extend([{"events": seq}, {"events": twin}])
                break
        else:
            raise ValueError("fixture collision")
    expected = [answer(report, row) for row in rows]
    check(report, rows, expected)
    return rows, expected


def challenge(report):
    """Separate, deterministic stress panel. Do not merge with the locked study fixtures."""
    # Exhaust all words up to length 6 for two ternary alphabets. Repeat the
    # first history at the end to expose state leaking across JSON lines.
    histories = {(9, -9, 9, -9, 9, -9): None}
    for magnitude in (1, 9):
        for size in range(7):
            histories.update(dict.fromkeys(product((-magnitude, 0, magnitude), repeat=size)))
    rows = [{"events": list(sequence)} for sequence in histories]
    rows.extend([{}, {"events": rows[0]["events"].copy()}])
    return rows, [answer(report, q) for q in rows]
