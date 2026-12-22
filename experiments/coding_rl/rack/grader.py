"""Mirror rack feasibility by occupancy BFS and independent schedule replay."""

from functools import lru_cache

type Job = tuple[int, int, int, int]
type Plan = tuple[tuple[int, int], ...]


def oracle(case: dict) -> Plan | None:
    return _search(case["slots"], tuple(tuple(job) for job in case["jobs"]))


@lru_cache(maxsize=2048)
def _search(width: int, jobs: tuple[Job, ...]) -> Plan | None:
    """Each layer commits one whole job. Equal occupancy gives equal futures."""
    stride = 1 + max((job[1] for job in jobs), default=0)
    order = sorted(range(len(jobs)), key=lambda i: jobs[i][1] - jobs[i][0] - jobs[i][2])
    frontier: dict[int, Plan] = {0: ()}
    for index in order:
        release, last, duration, home = jobs[index]
        block = (1 << duration) - 1
        placements = [
            (block << (slot * stride + start), (start, slot))
            for slot in range(width)
            if slot == home or slot + home == width - 1
            for start in range(release, last + 1)
            if start + duration <= last + 1
        ]
        following = {}
        for occupied, path in frontier.items():
            for bits, placement in placements:
                union = occupied | bits
                if not occupied & bits and union not in following:
                    following[union] = (*path, placement)
        if not following:
            return None
        frontier = following
    chosen = dict(zip(order, next(iter(frontier.values())), strict=True))
    return tuple(chosen[i] for i in range(len(jobs)))


def _accept(case: dict, answer: object) -> bool:
    if answer is None:
        return oracle(case) is None
    jobs = case["jobs"]
    if type(answer) is not list or len(answer) != len(jobs):
        return False
    occupied = set()
    for job, pair in zip(jobs, answer, strict=False):
        if type(pair) is not list or len(pair) != 2:
            return False
        start, slot = pair
        if type(start) is not int or type(slot) is not int:
            return False
        release, last, duration, home = job
        if start < release or start + duration - 1 > last:
            return False
        if slot not in (home, case["slots"] - 1 - home):
            return False
        for tick in range(start, start + duration):
            if (slot, tick) in occupied:
                return False
            occupied.add((slot, tick))
    return True


def verify(task: dict, outputs: list) -> bool:
    """Only the generated request side is trusted. Never compare plans literally."""
    cases = task["cases"]
    return (
        type(outputs) is list
        and bool(cases)
        and len(outputs) == len(cases)
        and all(_accept(case, answer) for case, answer in zip(cases, outputs, strict=True))
    )
