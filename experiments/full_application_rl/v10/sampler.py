"""V10 learner episodes."""

import time
from concurrent.futures import ThreadPoolExecutor

from .. import pilot, policy, replay, sandbox
from ..core import digest
from ..generation import factory as f
from ..replay import require
from ..v9 import trial
from . import quality
from .curriculum import ARMS, SEEDS
from .curriculum import ROOT as ROOT


def policies():
    return [f"{a}-{seed}" for i, seed in enumerate(SEEDS) for a in ARMS[:: 1 if i % 2 == 0 else -1]]


def schedule():
    jobs = []
    for p, policy_name in enumerate(policies()):
        for k in range(6):
            family = quality.FAMILIES[k // 3]
            first = (k % 3) * 4
            ids = [f"{family}-{i:03d}" for i in range(first, first + 4)]
            for panel in ("fresh", "challenge")[:: 1 if (k + p) % 2 == 0 else -1]:
                jobs.append(
                    dict(
                        job=f"eval-{len(jobs):03d}",
                        policy=policy_name,
                        panel=panel,
                        ids=ids,
                        turns=24,
                        grammar=False,
                        seconds=300,
                        rng=710000 + 1000 * k + 300 * int(panel == "challenge"),
                    )
                )
    return jobs


def tasks(job):
    return [quality.get(k.split("-")[0], int(k.split("-")[1])) for k in job["ids"]]


def intervention(public):
    # Only read a starter line in the entry point. Never inspect the fault list.
    choices = [
        (i, s.strip())
        for i, s in enumerate(public.files["worker.py"].splitlines(), 1)
        if s.strip() and "#" not in s
    ]
    i, code = choices[int(digest(public.ticket)[:8], 16) % len(choices)]
    return ["read worker.py", f"edit worker.py {i} {code})", "test"]


def setup(t):
    view = f.expose(t)
    e = trial.Episode(view, 0, sandbox.execute, 24)
    for cmd in intervention(view):
        e.step(cmd)
    record = dict(id=t["id"], log=e.log.copy(), snapshot=digest(e.files))
    begin(t, 0, record, None)
    line = int(record["log"][1]["action"].split()[2])
    original = view.files["worker.py"].splitlines()[line - 1].strip()
    require(
        e.step(f"edit worker.py {line} {original}")["status"] == "edited" and e.files == view.files,
        "cannot undo",
    )
    require(e.step("test")["status"] == "executed", "starter unrestorable")
    record["undo"] = e.log[-2:]
    return record


def begin(t, rng, setup_record, execute):
    e = trial.Episode(f.expose(t), rng, None, 24)
    if setup_record is not None:
        require(setup_record["id"] == t["id"], "wrong issue")
        for act, status, event in zip(
            intervention(e.start),
            ("read", "edited", "candidate_exit"),
            setup_record["log"],
            strict=True,
        ):
            require(
                event["generated"] == 0 and act == event["action"] and status == event["status"],
                "setup trace",
            )
            replay.advance(e, event)
        require(
            digest(e.files) == setup_record["snapshot"] and "SyntaxError" in e.log[-1]["output"],
            "missing error",
        )
        # The public history is visible. Keep the student horizon at 24.
        e.horizon += len(e.log)
    e.execute = execute
    return e


def verify_setup(t, record):
    e = begin(t, 0, record, None)
    for event, kind in zip(record["undo"], ["edited", "executed"], strict=True):
        require(event["status"] == kind and event["generated"] == 0, "undo")
        replay.advance(e, event)
    require(e.files == e.start.files and e.log[-1]["action"] == "test", "undo drift")


def student_record(e, key, record):
    row = pilot.record(e, key)
    offset = len(record["log"]) if record else 0
    row["log"] = row["log"][offset:]
    row["setup"] = digest(record) if record else None
    return row


def rollout(ts, cfg, records, execute, sample, checkpoint, clock=time.monotonic):
    eps = [
        begin(t, cfg["rng"], records[t["id"]] if cfg["panel"] == "challenge" else None, execute)
        for t in ts
    ]
    stats = []
    late = []
    start = clock()
    stop = start + cfg["seconds"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for turn in range(cfg["turns"]):
            active = trial.packs(eps)
            if not active:
                break
            for pack, (limit, indices) in enumerate(active):
                before = clock()
                if before >= stop:
                    trial.timeout(eps)
                    break
                rng = cfg["rng"] + 8 * turn + pack
                actions = sample([eps[i] for i in indices], rng, limit)
                after = clock()
                if after > stop:
                    late.append(
                        dict(
                            turn=turn,
                            pack=pack,
                            indices=indices,
                            seconds=after - start,
                            decisions=actions,
                        )
                    )
                    trial.timeout(eps)
                    break
                futures = [
                    pool.submit(policy.transition, eps[i], a)
                    for i, a in zip(indices, actions, strict=True)
                ]
                events = [job.result() for job in futures]
                end = clock()
                tick = dict(
                    turn=turn,
                    pack=pack,
                    indices=indices,
                    limit=limit,
                    generation=after - before,
                    tools=end - after,
                    elapsed=end - start,
                )
                stats.append(tick)
                checkpoint(tick, events)
            if clock() >= stop:
                trial.timeout(eps)
                break
    return eps, stats, late, clock() - start


def play(model, tok, ts, cfg, records, checkpoint):
    import torch

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()

    def sample(eps, rng, limit):
        return trial.sample(model, tok, eps, rng, limit, False)

    eps, stats, late, elapsed = rollout(ts, cfg, records, sandbox.execute, sample, checkpoint)
    rows = []
    for t, e in zip(ts, eps, strict=True):
        setup_record = records[t["id"]] if cfg["panel"] == "challenge" else None
        trial_record = student_record(e, cfg["job"] + "-" + t["id"], setup_record)
        verdict = trial.judge(t, e)
        rows.append(
            dict(
                task=t["id"],
                trial=trial_record,
                verdict=verdict,
                link=digest([trial_record, verdict]),
            )
        )
    return dict(
        config=cfg,
        rows=rows,
        stats=stats,
        late=late,
        seconds=elapsed,
        peak=torch.cuda.max_memory_allocated(),
        reserved=torch.cuda.max_memory_reserved(),
        free=torch.cuda.mem_get_info()[0],
    )
