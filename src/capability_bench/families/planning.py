"""Finite single-use recipes. Search and grading intentionally share no transition code."""

import hashlib
import json
import random
from itertools import permutations

from ..schemas import VerificationResult

CONFIG = {"P1": (5, 9, 3, 0), "P2": (7, 13, 3, 1), "P3": (9, 17, 4, 1)}
COLORS = "ABCD"
RULES = (
    "Finish all goals within the action budget. Submit only a JSON array of recipe IDs in "
    "execution order. Use double-quoted IDs.\nInitially no goals "
    "are complete. Stock is a bag of tokens. Repeated letters mean multiple copies. Each "
    "recipe is [consume, produce, require, complete]. An empty string means none.\nEach "
    "recipe can run at most once and costs one action. Before running it you must have all"
    " tokens to consume, any required goal must already be complete, and any goal it "
    "completes must still be incomplete. Remove the consumed tokens, then add the produced"
    " tokens and permanently mark the indicated goal complete. Everything else stays "
    "unchanged. There are no other actions or capacity limits. Stop immediately when all "
    "goals are complete. Any valid plan suffices.\n"
)


def prompt(t):
    return RULES + json.dumps(t, sort_keys=True, separators=(",", ":"))


def replay(t, raw):
    if type(raw) is not str:
        return 0, "format"
    try:
        plan = json.loads(raw)
    except (ValueError, RecursionError):
        return 0, "format"
    if type(plan) is not list or any(type(x) is not str for x in plan):
        return 0, "format"
    if len(plan) > t["budget"]:
        return 0, "budget"
    stock = list(t["stock"])
    done = set()
    used = set()
    for i, k in enumerate(plan):
        if len(done) == len(t["goals"]):
            return 0, ("after goal", i)
        if k not in t["recipes"] or k in used:
            return 0, ("unknown or reused", i)
        a, b, c, d = t["recipes"][k]
        if (c and c not in done) or d in done:
            return 0, ("goal guard", i)
        for x in a:
            if x not in stock:
                return 0, ("stock", i)
            stock.remove(x)
        stock.extend(b)
        used.add(k)
        if d:
            done.add(d)
    return (1, "success") if len(done) == len(t["goals"]) else (0, "unfinished")


def plant(cfg, index):
    n, m, g, extra = CONFIG[cfg]
    rng = random.Random(f"m7d2-v1b/{cfg}/{index}")
    goals = "XYZW"[:g]
    bag = list(COLORS)
    ordered = rng.sample(goals, g)
    milestones = sorted(rng.sample(range(n // 3, n - 1), g - 1)) + [n - 1]
    awards = dict(zip(milestones, ordered, strict=True))
    done = []
    rows = []
    last = rng.choice(bag)
    for j in range(n):
        a = last
        bag.remove(last)
        if bag and rng.random() < 0.84:
            a += bag.pop(rng.randrange(len(bag)))
        last = rng.choice([x for x in COLORS if x not in a])
        b = last + (rng.choice(COLORS) if len(bag) < 2 or rng.random() < 0.25 else "")
        bag.extend(b)
        d = awards.get(j, "")
        c = rng.choice(done) if done and rng.random() < 0.8 else ""
        rows.append(("".join(sorted(a)), "".join(sorted(b)), c, d))
        if d:
            done.append(d)
    for _ in range(m - n):
        a = "".join(sorted(rng.choices(COLORS, k=2)))
        b = rng.choice([x for x in COLORS if x not in a])
        if rng.random() < 0.45:
            b = "".join(sorted(b + rng.choice(COLORS)))
        d = rng.choice(goals) if rng.random() < 0.18 else ""
        c = rng.choice(goals.replace(d, "")) if rng.random() < 0.25 else ""
        rows.append((a, b, c, d))
    order = rng.sample(range(m), m)
    ids = [f"r{i:02}" for i in range(1, m + 1)]
    return dict(
        goals=goals,
        budget=n + extra,
        stock=COLORS,
        recipes=dict(zip(ids, [rows[i] for i in order], strict=True)),
    ), [ids[order.index(i)] for i in range(n)]


def incidence_signature(t):
    """Frozen D3 refinement. Equal colors do not prove isomorphism."""
    from collections import defaultdict

    # Typed incidence refinement. Equal signatures are conservatively grouped.
    edges = defaultdict(list)
    labels = {}
    for name, row in t["recipes"].items():
        labels[name] = ("recipe", 0)
        for role, field in enumerate(row):
            for value in field:
                labels[value] = (
                    ("goal", 0) if value in t["goals"] else ("token", t["stock"].count(value))
                )
                edges[value].append((role, name))
                edges[name].append((role, value))

    def h(x):
        return hashlib.sha256(repr(x).encode()).hexdigest()

    labels = {k: h(v) for k, v in labels.items()}
    for _ in range(6):
        labels = {k: h((v, sorted((r, labels[u]) for r, u in edges[k]))) for k, v in labels.items()}
    return h((t["budget"], sorted(labels.values())))


def structure(t):
    if t["stock"] == "ABC":
        return incidence_signature(t)

    def encoding(colors, goals):
        tr = str.maketrans(COLORS + t["goals"], "".join(colors + goals))

        def f(s):
            return "".join(sorted(s.translate(tr)))

        return (
            t["budget"],
            f(t["stock"]),
            tuple(sorted(tuple(map(f, row)) for row in t["recipes"].values())),
        )

    key = min(encoding(c, g) for c in permutations(COLORS) for g in permutations(t["goals"]))
    return hashlib.sha256(repr(key).encode()).hexdigest()


def generate(config, seed):
    from ..probes import Planning

    task, _ = plant(config.level, seed)
    if len(set(task["recipes"].values())) != len(task["recipes"]):
        raise ValueError("unchanged")
    return Planning(**task)


def verify(data, text):
    reward, why = replay(data.public(), text)
    counts = ()
    if isinstance(why, tuple):
        why, i = why
        counts = (("first_illegal_step", i + 1),)
    if reward:
        counts = (("plan_length", len(json.loads(text))),)
    return VerificationResult(
        format_valid=why != "format",
        violations=() if reward else (why.replace(" ", "_"),),
        counts=counts,
    )
