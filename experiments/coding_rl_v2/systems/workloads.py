"""Requests only. The answer is verified from the transaction history."""

from random import Random

SEED = 0


def _stack(depth):
    # Target 0 has exactly one unit of headroom per contributing stage.
    opened = [[1, 1, 0, 1, 1, 0]]
    moved = [[1, 2, 0, 1, 1, 0]]
    if depth >= 2:
        opened.append([2, 0, 3, 1, 1, 3])
        moved.append([2, 2, 3, 1, 1, 6])
    log = [[0, opened], [1, moved]]
    if depth == 3:
        log.append([2, [[3, 0, 3, 1, 1, 0], [4, 1, 0, 1, 1, 0], [5, 2, 3, 1, 500, 0]]])
    probe = 2 if depth == 3 else 1
    log.append([4, [[6, 4, 0, 1, probe, 0]]])
    cap = depth + probe - 1
    return {"zone": [2, 0, 1, 3, 0], "limit": [[20, cap]] + [[20, 20]] * 4, "events": log}


def _samples():
    yield {"zone": [1, 0], "limit": [[1, 1], [1, 1]], "events": []}
    for depth in range(1, 4):
        yield _stack(depth)
    # No rejection in this history. A release error alone flips the last decision.
    yield {
        "zone": [0, 1, 2],
        "limit": [[20, 3], [20, 20], [20, 20]],
        "events": [
            [0, [[1, 0, 1, 1, 3, 3]]],
            [1, [[1, 2, 1, 1, 2, 5]]],
            [4, [[2, 0, 1, 1, 3, 0]]],
        ],
    }
    # Capacity on the direct lane, the standby lane, and exactly at release.
    for event in (
        [3, [[5, 0, 2, 2, 4, 1]]],
        [4, [[5, 0, 2, 1, 3, 1]]],
        [4, [[5, 2, 0, 1, 3, 0]]],
    ):
        yield {
            "zone": [0, 1, 2],
            "limit": [[9, 3], [9, 10], [9, 10]],
            "events": [
                [0, [[1, 0, 1, 1, 3, 3]]],
                [1, [[1, 2, 1, 1, 3, 5]]],
                [2, [[2, 0, 1, 1, 1, 0], [3, 2, 0, 1, 1, 0], [4, 1, 2, 99, 1, 0]]],
                event,
            ],
        }
    # Single-source cohort; sum of per-lease rounded demand matters.
    for cap in (1, 2, 3, 4):
        yield {
            "zone": [0, 0, 2, 3],
            "limit": [[8, 4], [8, 4], [cap, 3], [8, 4]],
            "events": [
                [0, [[1, 0, 2, 1, 1, 1], [2, 1, 2, 1, 1, 0]]],
                [0, [[3, 3, 2, 1, 3, 0]]],
                [1, [[2], [3, 3, 2, 1, 4, 0]]],
                [1, [[3], [2, 1, 2, 1, 1, 2]]],
                [2, [[1, 0, 3, 2, 4, 2]]],
                [9, [[1], [3]]],
            ],
        }


def _random_log(rng, n, count):
    zones = [n - i // 2 for i in range(n)]
    limits = [[rng.randrange(6, 18), rng.randrange(5, 15)] for _ in zones]
    log = []
    tick = 0
    for _ in range(count):
        tick += rng.choice((0, 0, 1, 2, 8))
        edits = []
        for key in rng.sample(range(n * 2), rng.randrange(1, min(n, 5))):
            edit = [key]
            if rng.random() >= 0.22:
                src = rng.randrange(n)
                dst = rng.randrange(n)
                if zones[src] == zones[dst]:
                    dst = (src + 2) % n
                    if zones[src] == zones[dst]:
                        dst = (src - 2) % n
                edit.extend((src, dst, rng.randint(1, 7), rng.randint(1, 6), rng.randint(0, 9)))
            edits.append(edit)
        log.append([tick, edits])
    return {"zone": zones, "limit": limits, "events": log}


def _hot_spare(rng):
    # Force both the number of sources and the number of updates to scale.
    n = 19000
    limits = [[150, 150] for _ in range(n + 1)]
    zones = list(range(n + 1))
    log = [[0, [[k, k, 0, 1 + k % 19, 20 - k % 17, 0]]] for k in range(1, n + 1)]
    for i in range(53000):
        p = rng.randrange(1, n + 1)
        tick = 1 + i // 3
        if i % 3:
            edit = [p, p, 0, rng.randint(1, 75), rng.randint(1, 75), 0]
        else:
            edit = [0, 0, p, rng.randint(1, 155), rng.randint(1, 155), 0]
        log.append([tick, [edit]])
    return {"zone": zones, "limit": limits, "events": log}


def cases(stress=False):
    rng = Random(SEED)
    if stress:
        return [_hot_spare(rng), _random_log(rng, 512, 37500)]
    return [*_samples(), *(_random_log(rng, n, 11) for n in (4, 5, 6, 7, 8))]
