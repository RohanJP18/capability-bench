"""Matched environment diagnostic on one-fault tickets. No training."""

import json
import random
import sys
import time
from pathlib import Path

from .. import core, evidence, replay
from ..core import digest
from ..store import Ledger
from . import api, draw, tasks
from . import calibrate as c
from . import submission as s
from .inference import serve
from .journal import Worker

OUT = s.ROOT / "budgets"


def jobs():
    rng = random.Random(11223)
    roster = [i + rng.randrange(4) for i in range(0, 24, 4)]
    plan = []
    for model in c.POLICIES:
        block = []
        for index in roster:
            for turns, tokens in [(6, 160), (6, 480), (12, 160), (12, 480), (12, 480)]:
                baseline = len(block) % 5 == 4
                name = f"budget-{model}-{index:02}-{turns}-{tokens}-{int(baseline)}"
                block.append(
                    dict(
                        name=name,
                        policy=model,
                        index=index,
                        turns=turns,
                        tokens=tokens,
                        baseline=baseline,
                    )
                )
        rng.shuffle(block)
        plan.extend(block)
    return plan


class Original(api.Session):
    legend = core.TOOLS

    def _transition(self, cmd):
        if cmd == "undo" or cmd.startswith("patch "):
            raise ValueError("unavailable")
        return super()._transition(cmd)


def episode(job, generate, measure, deadline=None, receipt=None):
    issue = tasks.build(job["index"])
    impl = Original if job["baseline"] else api.Session
    ep = impl(tasks.public(issue), job["index"], job["turns"], job["tokens"], api.isolated)
    history = []
    left = job["tokens"]
    for i in range(job["turns"]):
        text, obs = ep.observe(measure)
        rng = draw.streams(job["index"], 100 + i, 1)
        cap = min(96, left)
        try:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError()
            result = generate(text, rng, cap)
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError()
        except (TimeoutError, EOFError, OSError) as exc:
            ep.cancel()
            return ep, history, type(exc).__name__
        row = result["rows"][0]
        if row["rng"] != rng[0] or not 0 < len(row["tokens"]) <= cap:
            raise ValueError("behavior mismatch")
        event = ep.step(str(i), row["text"] if row["complete"] else "", len(row["tokens"]))
        late = deadline is not None and time.monotonic() >= deadline
        record = dict(tick=result, event=event, obs=obs, late=late)
        history.append(record)
        if receipt is not None:
            receipt(i, record)
        if late:
            ep.cancel()
            return ep, history, "tool_timeout"
        left -= event["generated"]
        if ep.reason:
            break
    return ep, history, None


def freeze():
    screen = json.loads((c.OUT / "lock.json").read_bytes())
    if c.configuration() != screen:
        raise ValueError("screen drift")
    files = [
        Path(__file__),
        Path(api.__file__),
        Path("specs/006-critique-remediation/budget-protocol.md"),
    ]
    pinned = dict(
        protocol={p.name: s.sha(p) for p in files},
        parent=digest(screen),
        schedule=jobs(),
        policies=screen["policies"],
        group_limit=300,
        study_limit=7200,
    )
    OUT.mkdir(exist_ok=True, parents=True)
    c.persist(OUT / "lock.json", pinned)
    return pinned


def run():
    if not (OUT / "lock.json").exists():
        raise ValueError("freeze first")
    cfg = freeze()
    api.configure_worker()
    tok = replay.tokenizer()

    def measure(text):
        return len(
            tok.apply_chat_template(
                [dict(role="user", content=text)],
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        )

    with Ledger(OUT) as db:
        stamp = digest(cfg)
        if db.get("study") is None:
            db.start("study", dict(freeze=stamp))
            db.finish("study", dict(end=time.time() + cfg["study_limit"]))
        evidence.config(db, "study", dict(freeze=stamp))
        end = time.monotonic() + db.get("study")["end"] - time.time()
        for name in c.POLICIES:
            worker = None
            try:
                for j in cfg["schedule"]:
                    if j["policy"] != name:
                        continue
                    job = j["name"]
                    if db.get(job) is not None:
                        evidence.config(db, job, dict(freeze=stamp, job=j))
                        continue
                    if any(db.group(f"tick-{job}-")):
                        raise ValueError("orphaned generation")
                    if end - time.monotonic() < 550:
                        raise TimeoutError("study cap")
                    if worker is None:
                        worker = Worker(serve, (name, cfg["policies"][name]), 180)
                    db.start(job, dict(freeze=stamp, job=j))
                    start = time.monotonic()
                    deadline = start + cfg["group_limit"]

                    def generate(text, keys, cap, w=worker, stop=deadline):
                        return w.call(
                            (text, keys, False, cap), max(0.00001, stop - time.monotonic())
                        )

                    def receipt(i, row, k=job):
                        tick = f"tick-{k}-{i}"
                        db.start(tick, dict(job=k, turn=i))
                        db.finish(tick, row)

                    ep, hist, error = episode(j, generate, measure, deadline, receipt)
                    active = time.monotonic() - start
                    if error:
                        worker.close()
                        worker = None
                    status = ep.reason if not error else "cancelled"
                    g = s.grade(tasks.build(j["index"]), s.SEEDS[0], ep.snapshot().files(), status)
                    db.finish(
                        job,
                        dict(active=active, ticks=len(hist), error=error, grade=g, reason=status),
                    )
                    print(job, len(hist), round(active, 2), status, flush=True)
            finally:
                if worker is not None:
                    worker.close()
        print("sealed", sum(1 for _ in db.group("budget-")))


if __name__ == "__main__":
    {"freeze": freeze, "run": run}[sys.argv[1]]()
