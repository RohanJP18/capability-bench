"""Fresh private grades. No scoring result is part of the policy worker input."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

from .. import sandbox
from ..core import digest
from ..evidence import config
from ..store import Ledger
from . import calibrate as c
from . import submission as s
from . import tasks
from .journal import Journal


def lock_check(job, lock):
    task, view, _, prompt = c.material(job)
    second = tasks.build(job["index"], seed=s.SEEDS[1])
    if (
        digest(task) != lock["primary"].get(task["id"])
        or digest(second) != lock["secondary"].get(task["id"])
        or digest(prompt) != lock["prompts"].get(job["name"])
        or view != tasks.public(second)
    ):
        raise ValueError("grading panel mismatch")


def workspace(job, row):
    task, view, menu, _ = c.material(job)
    text = row["text"] if row["complete"] else ""
    files, status = s.apply(view, job["mode"], text, menu)
    return task, files, status


def score(job, row):
    task, files, status = workspace(job, row)
    primary = s.grade(task, s.SEEDS[0], files, status)
    secondary = None
    if primary["official"] == 1:
        t = tasks.build(job["index"], seed=s.SEEDS[1])
        secondary = s.grade(t, s.SEEDS[1], files, status)
    return dict(primary=primary, secondary=secondary)


def claim(job, row, seal):
    return f"{job['name']}-{job['keys'].index(row['rng'])}", dict(
        freeze=seal, job=job, draw=digest(row)
    )


def run():
    lock = json.loads((c.OUT / "lock.json").read_bytes())
    if s.contract() != lock["grade"] or lock["jobs"] != c.groups():
        raise ValueError("wrong grader")
    seal = digest(lock)
    sandbox.ROOT = c.OUT
    start = time.monotonic()
    with (
        Journal(c.OUT / "samples.sqlite") as samples,
        Ledger(c.OUT / "grades") as grades,
        ThreadPoolExecutor(3) as pool,
    ):
        for ix, j in enumerate(lock["jobs"]):
            while samples.state(j["name"]) not in ("committed", "dead"):
                if time.monotonic() - start > lock["cap"]:
                    raise TimeoutError("sampling not finished")
                time.sleep(1)
            if samples.state(j["name"]) == "dead":
                continue
            data = samples.get(j["name"])
            c.validate(j, data)
            lock_check(j, lock)
            queue = []
            for r in data["rows"]:
                name, cfg = claim(j, r, seal)
                if grades.get(name) is None:
                    grades.start(name, cfg)
                    queue.append((name, pool.submit(score, j, r)))
                else:
                    config(grades, name, cfg)
            for name, future in queue:
                grades.finish(name, future.result())
            if (ix + 1) % 12 == 0:
                print("checked", ix + 1, "of", len(lock["jobs"]), flush=True)
        print("grade stage seconds", round(time.monotonic() - start, 3), flush=True)


if __name__ == "__main__":
    run()
