"""One observable decision. A replacement statement, with no candidate menu."""

import math
import random
import re


def prompt(t):
    return (
        "Repair the marked Python line to satisfy the ticket. "
        "Return the replacement line only. Keep other code unchanged. No explanation.\n"
        + "Ticket: "
        + t["ticket"]
        + "\n"
        + "\n".join(f"--- {k}\n{v}" for k, v in sorted(t["files"].items()))
        + "\nReplace this line in "
        + t["target"]
        + ":\n"
        + t["old"]
        + "\nCorrect line:"
    )


def action(text):
    text = text.strip()
    fence = re.fullmatch(r"```(?:py|python)?\s*\n([^\n]+)\n```", text)
    if fence:
        text = fence[1].strip()
    if len(text) > 768 or any(c in text for c in "\r\n\0"):
        return ""
    return text


def mask(rows, k, seed):
    if not len(rows) <= k <= sum(map(len, rows)) or any(not r for r in rows):
        raise ValueError("invalid token budget")
    # Supervise at least one token per example and allocate the remaining slots uniformly.
    r = random.Random(seed)
    active = {(i, r.randrange(len(row))) for i, row in enumerate(rows)}
    remaining = [
        (i, j) for i, row in enumerate(rows) for j in range(len(row)) if (i, j) not in active
    ]
    active.update(r.sample(remaining, k - len(rows)))
    return [[int((i, j) in active) for j in range(len(row))] for i, row in enumerate(rows)]


def advantage(rewards):
    if not rewards or any(x not in (0, 1) for x in rewards):
        raise ValueError("incomplete group")
    mean = sum(rewards) / len(rewards)
    scale = math.sqrt(mean * (1 - mean)) or 1
    return [(x - mean) / scale for x in rewards]


def schedule(rows, arm, history, seed):
    if (
        arm not in ("adaptive", "uniform")
        or any(r["split"] != "train" for r in rows)
        or not set(history) <= {r["id"] for r in rows}
    ):
        raise ValueError("non-training data in curriculum")

    def weight(r):
        if arm == "uniform" or not history:
            return 1.0
        past = history.get(r["id"], [])
        if not past:
            return 2.0
        p = sum(past[-8:]) / len(past[-8:])
        return 1 + 12 * p * (1 - p) + 0.5 * (1 - p)

    # Exponential clocks implement weighted sampling without replacement.
    rng = random.Random(seed)
    return sorted(rows, key=lambda r: -math.log(max(1e-16, rng.random())) / weight(r))[:8]
