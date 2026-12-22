"""Request bundles with independent boundary witnesses and randomized workloads."""

import hashlib
import json
from random import Random

from .starter import INSTRUCTION, check_params, starter

TINY_COUNT = 6


def _example(rng: Random) -> dict:
    width = rng.randint(2, 5)
    home = rng.randrange(width // 2)
    mirror = width - 1 - home
    first = rng.randint(0, 3)
    length = rng.randint(1, 3)
    end = first + length
    jobs = [
        [first, end - 1, length, home],
        [first, end - 1, rng.randint(1, length), home],
        [end, rng.randint(end, 7), 1, rng.randrange(width)],
        [end, 7, rng.randint(1, 2), home],
    ]
    free = mirror if jobs[2][3] == home else home
    answer = [[first, home], [first, mirror], [end, jobs[2][3]], [end, free]]
    order = rng.sample(range(len(jobs)), len(jobs))
    return {
        "request": {"slots": width, "jobs": [jobs[i] for i in order]},
        "answer": [answer[i] for i in order],
    }


def _suite(rng: Random) -> list[dict]:
    width = rng.choice((2, 3))
    release = rng.randint(1, 3)
    job = [release, release, 1, 0]
    tiny = [
        {"slots": 1, "jobs": [job.copy()]},
        {"slots": width, "jobs": [[release, release, 2, 0]]},
        {"slots": width, "jobs": [job.copy(), job.copy()]},
        {"slots": 1, "jobs": [job.copy(), [release + 1, release + 1, 1, 0]]},
        {"slots": width, "jobs": []},
        {
            "slots": width,
            "jobs": [
                [rng.randrange(2), rng.randint(1, 2), rng.randint(1, 2), rng.randrange(width)]
                for _ in range(3)
            ],
        },
    ]
    # The first job must be reconsidered once the two tight jobs arrive.
    start = rng.randrange(5)
    hot = [start, start + 1, 2, 0]
    cases = [{"slots": rng.randint(2, 5), "jobs": [[start, start + 2, 1, 0], hot, hot.copy()]}]
    for count in (4, 4, 5, 5, 6):
        width = rng.randint(1, 5)
        jobs = []
        for _ in range(count):
            release = rng.randint(0, 4)
            length = rng.randint(1, 3)
            last = min(7, release + length - 1 + rng.randrange(3))
            jobs.append([release, last, length, rng.randrange(width)])
        cases.append({"slots": width, "jobs": jobs})
    return tiny + cases


def _lineage(cases: list[dict]) -> str:
    """Ignore job/case ordering, mirrored home aliases and program changes."""
    normalized = []
    for case in cases:
        width = case["slots"]
        jobs = sorted((r, d, n, min(h, width - 1 - h)) for r, d, n, h in case["jobs"])
        normalized.append((width, jobs))
    payload = json.dumps(sorted(normalized), separators=(",", ":")).encode()
    return "rack-v1-" + hashlib.sha256(payload).hexdigest()


def generate(seed: int, level: int) -> dict:
    check_params(seed, level)
    cases = _suite(Random(f"rack-v1/requests/{seed}"))
    return {
        "seed": seed,
        "level": level,
        "public": {
            "instruction": INSTRUCTION,
            "example": _example(Random(f"rack-v1/demo/{seed}")),
            **starter(seed, level),
        },
        "cases": cases,
        "lineage": _lineage(cases),
    }
