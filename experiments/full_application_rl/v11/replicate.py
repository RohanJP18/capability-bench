"""Independent streams for the follow-up grade-2 open screen. No policy update."""

import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import evidence, policy, replay, sandbox
from ..core import digest, raw
from ..replay import require
from ..v9 import train
from . import analysis, diversity, draw, inference, revision, scoring, tasks
from . import calibrate as c
from . import submission as s
from .journal import Journal, Worker

OUT = s.ROOT / "replication"
WINDOWS = (301, 302)
PROTOCOL = Path("specs/006-critique-remediation/replication.md")
PROBE = "A function must return 2*x. Write its return statement. No other text."


def plan():
    result = []
    for w in WINDOWS:
        indices = list(range(24))
        random.Random(w).shuffle(indices)
        for i in indices:
            result.append(
                dict(
                    name=f"r2-{w}-{i:02}",
                    index=i,
                    window=w,
                    policy="clean-17",
                    mode="open",
                    limit=96,
                    keys=draw.streams(i, w, 4),
                )
            )
    return result


def guard(g):
    require(
        g.get("accepted") is True
        and g.get("version") == revision.VERSION
        and g.get("issues") == []
        and g.get("positive_failures") == []
        and g.get("controls") == 324,
        "grade-2 requalification",
    )


def config():
    prev = json.loads((c.OUT / "lock.json").read_bytes())
    require(prev == c.configuration(), "screen source mismatch")
    with evidence.Archive(revision.ROOT) as db:
        qualification = revision.audit(db)
        guard(qualification)
    code = Path(__file__).parent
    sources = [*map(Path, [__file__, train.__file__]), PROTOCOL]
    sources.extend(
        code / f"{k}.py" for k in ("revision", "tasks", "contracts", "qualify", "analysis")
    )
    return dict(
        previous=digest(prev),
        qualification=digest(qualification),
        files={p.name: s.sha(p) for p in sources},
        base=digest(prev["base"]),
        adapter=prev["policies"]["clean-17"],
        protocol=s.sha(PROTOCOL),
        prompts={str(i): prev["prompts"][f"clean-17-1-{i:02}-open"] for i in range(24)},
        panels={str(i): digest(revision.panel(i)) for i in range(24)},
        plan=plan(),
        probe=PROBE,
        horizon=7200,
        seconds=300,
    )


def serve(pipe, base, adapter):
    require(digest(policy.base()) == base, "worker base drift")
    inference.serve(pipe, "clean-17", adapter)


def freeze():
    OUT.mkdir(exist_ok=True, parents=True)
    cfg = config()
    lock = digest(cfg)
    c.persist(OUT / "lock.json", cfg)
    with Journal(OUT / "jobs.sqlite") as db:
        for j in plan():
            db.queue(j["name"], dict(job=j, lock=lock))
            db.queue("grade-" + j["name"], dict(job=j, lock=lock))
        for w in WINDOWS:
            db.queue(f"probe-{w}", dict(lock=lock, probe=w))
    print("replication locked", lock, flush=True)


def checks(t, files, status):
    g = s.grade(t, revision.VERSION, files, status)
    extra = None
    if g["official"] == 1:
        second = tasks.build(t["index"], seed=s.SEEDS[1])
        extra = s.grade(second, s.SEEDS[1], files, status)
    return dict(primary=g, secondary=extra)


def finish(db, aid, data):
    db.grade(aid, data)
    db.commit(aid)


def take(db, k):
    state = db.state(k)
    row = db.db.execute("SELECT * FROM jobs WHERE name=?", (k,)).fetchone()
    if state == "graded":
        db.commit(row["current"])
        return None
    if state in ("committed", "dead"):
        return None
    if (
        state != "queued"
        or row["count"]
        or db.db.execute("SELECT 1 FROM attempts WHERE name=?", (k,)).fetchone()
    ):
        raise ValueError("active or stale attempt")
    a = db.take(k, ttl=600)
    require(a is not None, "duplicate")
    db.start(a)
    return a


def run():
    cfg = config()
    require(cfg == json.loads((OUT / "lock.json").read_bytes()), "identity")
    sandbox.ROOT = OUT
    require((OUT / "jobs.sqlite").exists(), "missing journal")
    with Journal(OUT / "jobs.sqlite") as db, ThreadPoolExecutor(max_workers=4) as pool:
        db.reap()
        begin = db.db.execute("select min(issued) from jobs").fetchone()[0]
        end = time.monotonic() + cfg["horizon"] + begin - time.time()
        for w in WINDOWS:
            with Worker(serve, (cfg["base"], cfg["adapter"]), 180) as proc:
                a = take(db, f"probe-{w}")
                if a:
                    fixture = draw.streams(-1, 0, 4)
                    runs = [
                        proc.call((PROBE, fixture[:n], False, 32), 60)
                        for n in ([1, 4, 2, 4] if w == 301 else [4, 2, 4, 1])
                    ]
                    finish(db, a, dict(samples=runs))
                for j in plan():
                    if j["window"] != w:
                        continue
                    name = j["name"]
                    i = j["index"]
                    panel = revision.panel(i)
                    prompt = c.material(j)[-1]
                    require(
                        digest(panel) == cfg["panels"][str(i)]
                        and digest(prompt) == cfg["prompts"][str(i)],
                        "fixture",
                    )
                    if end - time.monotonic() < 480:
                        raise TimeoutError("study")
                    a = take(db, name)
                    if a is not None:
                        try:
                            data = proc.call((prompt, j["keys"], False, 96), 300)
                        except (TimeoutError, EOFError, OSError) as e:
                            db.fail(a, type(e).__name__)
                            raise
                        c.validate(j, data)
                        finish(db, a, data)
                    a = take(db, "grade-" + name)
                    if not a:
                        continue
                    if db.state(name) == "dead":
                        db.fail(a, "missing_generation")
                        continue
                    data = db.get(name)
                    state = [scoring.workspace(j, r) for r in data["rows"]]
                    checks_done = [pool.submit(checks, panel, f, k) for _, f, k in state]
                    finish(
                        db, a, dict(sample=digest(data), grades=[p.result() for p in checks_done])
                    )
                    print(name, "graded", round(data["elapsed"], 3), flush=True)


def audit(local=False):
    cfg = json.loads((OUT / "lock.json").read_bytes())
    if local:
        require(cfg == config(), "drift")
    tok = replay.tokenizer() if local else None
    stats = {}
    issued = 0
    nulls = 0
    confirmed = []
    with Journal(OUT / "jobs.sqlite") as db:
        require(db.db.execute("select count(*) from attempts").fetchone()[0] == 98, "attempts")
        require(db.db.execute("select count(*) from jobs").fetchone()[0] == 98, "jobs")
        for w in WINDOWS:
            require(len(db.get(f"probe-{w}")["samples"]) == 4, "probe roster")
        for j in plan():
            name = j["name"]
            i = j["index"]
            p = revision.panel(i)
            require(digest(p) == cfg["panels"][str(i)], "panel")
            for key in (name, "grade-" + name):
                record = db.db.execute("select * from jobs where name=?", (key,)).fetchone()
                require(
                    record["config"] == raw(dict(job=j, lock=digest(cfg)))
                    and record["count"] == 1
                    and record["lim"] == 1,
                    "attempt identity",
                )
            issued += 4
            votes = []
            extra = []
            if db.state(name) == "dead" or db.state("grade-" + name) == "dead":
                votes = [None] * 4
            else:
                data = db.get(name)
                c.validate(j, data)
                if tok:
                    analysis.replay_inputs(tok, c.material(j)[-1], data)
                grades = db.get("grade-" + name)
                require(grades["sample"] == digest(data), "draw")
                for r, v in zip(data["rows"], grades["grades"], strict=True):
                    _, files, status = scoring.workspace(j, r)
                    y = analysis.verify_grade(p, files, revision.VERSION, status, v["primary"])
                    votes.append(y)
                    if y == 1:
                        t = tasks.build(i, seed=s.SEEDS[1])
                        extra.append(
                            analysis.verify_grade(t, files, s.SEEDS[1], status, v["secondary"])
                        )
                    else:
                        require(v["secondary"] is None, "unplanned recheck")
            nulls += votes.count(None)
            stats.setdefault(str(i), []).append(
                dict(**analysis.window(votes), extra=extra, votes=votes)
            )
        seconds = db.db.execute("SELECT MAX(finished)-MIN(leased) FROM attempts").fetchone()[0]
        require(seconds <= cfg["horizon"], "duration")
    for i, (x, y) in stats.items():
        if analysis.confirm(x, y, x["extra"] + y["extra"]):
            confirmed.append(int(i))
    distinct = {diversity.signatures(tasks.build(i))["repair"] for i in confirmed}

    def summarize(k):
        return [sum(t[i][k] or 0 for t in stats.values()) for i in range(2)]

    result = dict(
        grader=revision.VERSION,
        missing=nulls,
        issued=issued,
        windows=stats,
        seconds=seconds,
        confirmed=sorted(confirmed),
        confirmed_mechanisms=len(distinct),
        passed=summarize("k"),
        mixed=summarize("mixed"),
        any4=summarize("any4"),
        primary_signal=len(distinct) >= 2 and nulls == 0,
        updates=0,
    )
    c.persist(OUT / "report.json", result)
    print({k: v for k, v in result.items() if k != "windows"})


if __name__ == "__main__":
    {"freeze": freeze, "run": run, "audit": lambda: audit("--local" in sys.argv)}[sys.argv[1]]()
