"""Cachetools development tasks derived from its pinned LRU and TTL APIs."""

from experiments.full_application_rl.v13.local_generation_v3 import key, require
from tools import lg3_h11 as h11
from tools import lg3_h12 as h12

ORIGIN = "tkem/cachetools"
ROOT = "src/cachetools"
SEEDS = (104, 263, 501)

BODIES = (
    """def canonical(rows):
    ordered = sorted(rows, key=lambda row: (row[0], row[1]))
    seen = {}
    for at, seq, action, key, value in ordered:
        payload = (at, seq, action, key, value)
        if seq in seen and seen[seq] != payload:
            return None
        seen[seq] = payload
    return tuple(seen.values())
""",
    """from . import TTLCache
from .normalize import canonical

def replay(rows, capacity, ttl):
    events = canonical(rows)
    if events is None:
        return None
    now = 0
    cache = TTLCache(capacity, ttl, timer=lambda: now)
    reads = []
    for now, seq, action, key, value in events:
        if action == "write":
            cache[key] = value
        elif action == "read":
            reads.append((seq, cache.get(key)))
        else:
            cache.pop(key, None)
    return tuple(reads), tuple(sorted(cache.items()))
""",
    """from .normalize import canonical
from .replay import replay

def checkpoint(rows, capacity, ttl, through):
    events = canonical(rows)
    if events is None:
        return None
    prefix = tuple(row for row in events if row[0] <= through)
    return through, capacity, ttl, prefix, replay(prefix, capacity, ttl)

def resume(token, rows):
    if token is None:
        return None
    through, capacity, ttl, prefix, _ = token
    later = canonical(rows)
    if later is None or any(row[0] <= through for row in later):
        return None
    return replay(prefix + later, capacity, ttl)
""",
    """from .checkpoint import checkpoint, resume
from .normalize import canonical

def branches(token, alternatives):
    if token is None:
        return None
    through, capacity, ttl, prefix, _ = token
    if checkpoint(prefix, capacity, ttl, through) != token:
        return None
    merged = []
    for index, rows in enumerate(alternatives):
        events = canonical(rows)
        if events is None:
            return None
        for at, seq, action, key, value in events:
            if at <= through:
                return None
            merged.append((at, seq, index, action, key, value))
    merged.sort(key=lambda item: item[:3])
    start = max((row[1] for row in prefix), default=-1) + 1
    renumbered = [(at, start + i, action, key, value)
                  for i, (at, _, _, action, key, value) in enumerate(merged)]
    return resume(token, renumbered)
""",
    """from .checkpoint import checkpoint
from .branches import branches

def plan(rows, alternatives, through, capacities, ttls, minimum_hits):
    winner = None
    for capacity in capacities:
        for ttl in ttls:
            token = checkpoint(rows, capacity, ttl, through)
            result = branches(token, alternatives)
            if result is None:
                return None
            hits = sum(value is not None for _, value in result[0])
            if hits >= minimum_hits:
                score = capacity * ttl, capacity, ttl
                if winner is None or score < winner[0]:
                    winner = score, (capacity, ttl, hits)
    return None if winner is None else winner[1]
""",
)
MODULES = ("normalize", "replay", "checkpoint", "branches", "planning")
STUBS = (
    "def canonical(rows):\n    return ()\n",
    "def replay(rows, capacity, ttl):\n    return None\n",
    "def checkpoint(rows, capacity, ttl, through):\n    return None\n"
    "def resume(token, rows):\n    return None\n",
    "def branches(token, alternatives):\n    return None\n",
    "def plan(rows, alternatives, through, capacities, ttls, minimum_hits):\n    return None\n",
)
REQUESTS = (
    "Add cachetools.normalize.canonical(rows). Each row is (time, sequence, action, key, value). "
    "Times and sequence numbers are nonnegative integers. Keys are strings. Write values are "
    "integers. Read and delete values are None. Sort by (time, sequence), quietly collapse "
    "identical duplicate rows, and return a tuple of tuple rows. Return None if a sequence "
    "number is reused with a different row.",
    "Add cachetools.replay.replay(rows, capacity, ttl). Normalize rows under the existing "
    "contract and return None for conflicted sequences. Process writes, reads and deletes in "
    "that order of events, using cachetools.TTLCache with an event-driven clock. Capacity and "
    "TTL are positive integers. An entry expires at write_time + ttl. Reads refresh LRU "
    "recency and do not renew TTL. Missing reads yield None. Deletes of absent keys do nothing. "
    "Return (tuple of (sequence, read value), sorted tuple of (key, live value)). "
    "The final cache is observed at the last event time, or time zero if there are no events.",
    "Add cachetools.checkpoint.checkpoint(rows, capacity, ttl, through) and resume(token, rows). "
    "A checkpoint is the exact tuple (through, capacity, ttl, canonical prefix rows, replay result "
    "for those rows), where prefix rows have time <= through. Reject an input with conflicted "
    "sequence numbers by returning None. Resume replays the original prefix followed by the new "
    "rows. Return None for a None token, time <= through in new rows, or any sequence conflict "
    "in the combined history. Preserve original insertion times and LRU history.",
    "Add cachetools.branches.branches(token, alternatives). Alternatives is an ordered list of "
    "event lists. Reject a None token, a changed checkpoint result, conflicting sequences inside "
    "a branch, or a branch row at or before the checkpoint time by returning None. Normalize each "
    "branch first. Across branches, the same sequence number is allowed. Order the combined "
    "branches by (time, original sequence, branch list index). Renumber the merged events upward "
    "starting after the highest sequence in the prefix, or at zero for an empty prefix. Resume "
    "the checkpoint with that merged stream and return the replay result.",
    "Add cachetools.planning.plan(rows, alternatives, through, capacities, ttls, minimum_hits). "
    "Evaluate each positive integer capacity and TTL pair on a checkpoint of rows and the branch "
    "merge. Count every non-None read from both the prefix and the merged branches. If a replay is "
    "invalid, return None. Among pairs with at least minimum_hits hits, minimize the tuple "
    "(capacity * ttl, capacity, ttl). Return (capacity, ttl, hit_count) for the winner, or None "
    "when no pair meets the target, including when either candidate list is empty.",
)
CHECKS = (
    "canonical(data)",
    "replay(data, 2, TTL)",
    "resume(checkpoint(data, 2, TTL, 2), tail)",
    "branches(checkpoint(data, 2, TTL, 2), groups)",
    "plan(data, groups, 2, (1, 2, 3), (2, TTL, 11), 4)",
)
IMPORTS = (
    "from cachetools.normalize import canonical",
    "from cachetools.replay import replay",
    "from cachetools.checkpoint import checkpoint, resume",
    "from cachetools.branches import branches",
    "from cachetools.planning import plan",
)
TEST = "tests/test_h14_cache_workflow.py"


def _rows(seed):
    # Every variant changes keys, values and timing on the same public contract.
    suffix = str(seed)
    ttl = 4 + seed % 3
    a, b, c = ("a" + suffix, "b" + suffix, "c" + suffix)
    data = (
        (2, 3, "read", a, None),
        (0, 1, "write", a, seed),
        (1, 2, "write", b, seed + 1),
        (0, 1, "write", a, seed),
        (2, 4, "read", b, None),
    )
    tail = (
        (3, 8, "write", c, seed + 2),
        (3, 9, "read", a, None),
        (ttl + 1, 12, "read", b, None),
        (ttl + 2, 13, "read", c, None),
    )
    groups = (tail[:2], ((3, 8, "read", b, None), *tail[2:]))
    return ttl, data, tail, groups


def _expected(seed):
    ttl, data, tail, groups = _rows(seed)
    a, b, c = ("a" + str(seed), "b" + str(seed), "c" + str(seed))
    canon = (data[1], data[2], data[0], data[-1])
    prefix = ((3, seed), (4, seed + 1))
    return (
        canon,
        (prefix, ((a, seed), (b, seed + 1))),
        (prefix + ((9, None), (12, None), (13, seed + 2)), ((c, seed + 2),)),
        (prefix + ((6, seed + 1), (7, None), (8, None), (9, seed + 2)), ((c, seed + 2),)),
        (2, ttl, 4),
    )


def _suite(seed, index, expanded):
    ttl, data, tail, groups = _rows(seed)
    setup = f"TTL = {ttl}\ndata = {data!r}\ntail = {tail!r}\ngroups = {groups!r}\n"
    setup += "\n".join(IMPORTS[: index + 1]) + "\n"
    setup += """\ndef observed(check):
    try:
        return check()
    except Exception:
        return object()
"""
    expected = list(_expected(seed))
    checks = list(CHECKS)
    if expanded:
        setup += (
            'conflict = data + ((7, 1, "read", "conflict", None),)\n'
            "empty = ()\n"
            'late = ((3, 1, "read", "none", None),)\n'
        )
        supplemental = (
            ("canonical(empty), canonical(conflict)", ((), None)),
            ("replay(empty, 1, TTL), replay(conflict, 2, TTL)", (((), ()), None)),
            (
                "resume(checkpoint(data, 2, TTL, 2), late), checkpoint(conflict, 2, TTL, 2)",
                (None, None),
            ),
            (
                "branches(checkpoint(data, 2, TTL, 2), (data,)), branches(None, groups)",
                (None, None),
            ),
            (
                "plan(data, groups, 2, (), (TTL,), 1), plan(data, groups, 2, (1, 2), (TTL,), 99)",
                (None, None),
            ),
        )
        for i, (cases, values) in enumerate(supplemental):
            checks[i] = f"({checks[i]}, {cases})"
            expected[i] = (expected[i], *values)
    for i in range(index + 1):
        setup += (
            f"\ndef test_stage_{i + 1}():\n"
            f"    assert observed(lambda: {checks[i]}) == {expected[i]!r}\n"
        )
    return {TEST: setup.encode()}


def identity(seed, *, expanded=False):
    require(type(seed) is int and seed in SEEDS, "unknown development seed")
    return key(
        "h14/cache-source/v2" if expanded else "h14/cache-source/v1",
        [ORIGIN, h12.PUBLIC[ORIGIN]["revision"], seed],
    )


def materialize(seed, *, expanded=False):
    from tools import lg3_h14_workflow

    identity(seed)
    return lg3_h14_workflow.assemble(
        ORIGIN,
        ROOT,
        MODULES,
        STUBS,
        BODIES,
        REQUESTS,
        TEST,
        lambda index: _suite(seed, index, expanded),
        label="Add public cache replay stage",
    )


def main(argv=None):
    import argparse
    from pathlib import Path

    from tools import lg3_h13 as fair
    from tools import lg3_h14 as controls

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "replay"))
    parser.add_argument("--seed", type=int, choices=SEEDS, required=True)
    parser.add_argument("--root", type=Path, default=controls.DEFAULT / "cache-proof")
    parser.add_argument("--expanded", action="store_true")
    args = parser.parse_args(argv)
    candidate = identity(args.seed, expanded=args.expanded)
    source = dict(
        method="cache-workflow-v2" if args.expanded else "cache-workflow-v1", seed=args.seed
    )
    stages = materialize(args.seed, expanded=args.expanded)
    if args.operation == "prepare":
        with h11.store.open_db(args.root) as db:
            require(not h11.store.exists(db, candidate, "stages"), "candidate already prepared")
            h11.store.put(db, candidate, "source", source)
            h11.store.put(db, candidate, "stages", stages)
            physical = [dict(oracle=[], noop=[], omission=[]) for _ in stages]
            try:
                controls.qualify(stages, physical, set(), replay=False)
            except Exception:
                h11.store.put(db, candidate, "partial_controls", physical)
                raise
            h11.store.put(db, candidate, "controls", physical)
    with fair._readonly(args.root) as db:
        require(
            h11.store.get(db, candidate, "source") == source
            and h11.store.get(db, candidate, "stages") == stages,
            "workflow source drift",
        )
        physical = h11.store.get(db, candidate, "controls")
    grades = controls.qualify(stages, physical, set(), replay=True)
    return dict(candidate=candidate, dependencies=[len(p["dependency"]) for p in grades])


if __name__ == "__main__":
    import json

    print(json.dumps(main(), indent=2))
