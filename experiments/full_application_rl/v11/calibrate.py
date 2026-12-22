"""Pre-committed development probe. No V9/V10 writes and no optimizer."""

import json
import math
import random
import sys
import time
from pathlib import Path

from .. import policy
from ..core import digest, raw
from . import draw, tasks
from . import submission as s
from .inference import serve
from .journal import Journal, Worker

OUT = s.ROOT / "screen"
PROTOCOL = Path("specs/006-critique-remediation/protocol.md")
POLICIES = ("base", "clean-17")


def groups():
    plan = []
    for policy_name in POLICIES:
        for w in [1, 2] if policy_name == "base" else [1]:
            block = []
            for i in range(24):
                for mode in s.MODES:
                    keys = draw.streams(i, w, 4 if policy_name == "base" else 1)
                    block.append(
                        dict(
                            name=f"{policy_name}-{w}-{i:02}-{mode}",
                            policy=policy_name,
                            index=i,
                            window=w,
                            mode=mode,
                            keys=keys,
                            limit=1 if mode == "choice" else 96,
                        )
                    )
            random.Random(f"v11/{policy_name}/{w}").shuffle(block)
            plan.extend(block)
    return plan


def material(job):
    if job["index"] not in range(24):
        raise ValueError("development only")
    t = tasks.build(job["index"], seed=s.SEEDS[0])
    if t["split"] != "development":
        raise ValueError("development only")
    view = tasks.public(t)
    lines = s.options(t) if job["mode"] == "choice" else None
    menu = (*s.location(t, view), lines) if lines else None
    return t, view, menu, s.prompt(t, view, job["mode"], lines)


def validate_admission(roster):
    truth = {t["id"]: digest(t) for t in map(tasks.build, range(24))}
    if truth != roster or len(roster) != 24:
        raise ValueError("development admission")
    return truth


def validate(job, result):
    if [x["rng"] for x in result["rows"]] != job["keys"]:
        raise ValueError("stream")
    if not 0 < len(result["prefix"]) <= 4096 or bool(result["mask"]) != (job["mode"] == "choice"):
        raise ValueError("prompt")
    if result["elapsed"] > 300 or not 0 <= result["first"] <= result["elapsed"]:
        raise ValueError("latency")
    for r in result["rows"]:
        n = len(r["tokens"])
        if not (1 <= n <= job["limit"] and len(r["lp"]) == len(r["entropy"]) == n):
            raise ValueError("token accounting")
        if not all(math.isfinite(v) and v <= 0 for v in r["lp"]):
            raise ValueError("log probability")
        if not all(math.isfinite(v) and v >= 0 for v in r["entropy"]):
            raise ValueError("entropy")
        if result["mask"] and (not r["complete"] or r["tokens"][0] not in result["mask"]):
            raise ValueError("legal support")
        if not r["complete"] and n != job["limit"]:
            raise ValueError("termination")
    if result["padded"] != max(len(r["tokens"]) for r in result["rows"]) * len(job["keys"]):
        raise ValueError("padding count")


def configuration():
    from .qualify import admitted

    primary = validate_admission(admitted())
    base = policy.base()
    trained = json.loads((s.ROOT.parent / "v10/evaluation-lock.json").read_bytes())["policies"][
        "clean-17"
    ]
    files = [PROTOCOL, Path(policy.__file__), Path(policy.c.__file__), Path(__file__)]
    files.extend(
        Path(__file__).parent / f"{name}.py"
        for name in ("draw", "submission", "journal", "inference", "scoring")
    )
    prompts = {}
    for j in groups():
        t, view, menu, prompt = material(j)
        prompts[j["name"]] = digest(prompt)
        if primary[t["id"]] != digest(t):
            raise ValueError("task drift")
    secondary = {}
    for i in range(24):
        t = tasks.build(i, seed=s.SEEDS[1])
        if tasks.public(t) != tasks.public(tasks.build(i)):
            raise ValueError("public drift")
        secondary[t["id"]] = digest(t)
    return dict(
        jobs=groups(),
        prompts=prompts,
        policies={"base": digest(base), "clean-17": trained},
        base=base,
        primary=primary,
        secondary=secondary,
        grade=s.contract(),
        seconds=300,
        cap=21600,
        temperature=0.8,
        context=4096,
        thinking=False,
        source={p.name: s.sha(p) for p in files},
        protocol=s.sha(PROTOCOL),
    )


def persist(path, cfg):
    body = raw(cfg) + "\n"
    if path.exists():
        if path.read_text(encoding="utf-8") != body:
            raise ValueError("lock mismatch")
    else:
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(body)


def seal():
    OUT.mkdir(exist_ok=True, parents=True)
    cfg = configuration()
    path = OUT / "lock.json"
    with Journal(OUT / "samples.sqlite") as db:
        if not path.exists() and db.db.execute("select count(*) from jobs").fetchone()[0]:
            raise ValueError("missing lock")
        persist(path, cfg)
        for j in cfg["jobs"]:
            db.queue(j["name"], dict(freeze=digest(cfg), job=j))
        if db.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] != len(cfg["jobs"]):
            raise ValueError("job census")
    print("locked", digest(cfg), len(cfg["jobs"]), "groups", flush=True)
    return cfg


def run():
    if not (OUT / "lock.json").is_file() or not (OUT / "samples.sqlite").is_file():
        raise ValueError("freeze first")
    cfg = configuration()
    persist(OUT / "lock.json", cfg)
    with Journal(OUT / "samples.sqlite") as db:
        names = [j["name"] for j in cfg["jobs"]]
        found = {r["name"]: r for r in db.db.execute("SELECT * FROM jobs")}
        if set(names) != set(found):
            raise ValueError("missing jobs")
        deadline = (
            time.monotonic() + min(r["issued"] for r in found.values()) + cfg["cap"] - time.time()
        )
        db.reap()
        for j in cfg["jobs"]:
            row = found[j["name"]]
            if raw(dict(freeze=digest(cfg), job=j)) != row["config"]:
                raise ValueError("job drift")
            if row["state"] == "graded":
                db.commit(row["current"])
            if db.state(j["name"]) not in ("committed", "dead", "queued"):
                raise ValueError("concurrent worker")
            if row["state"] == "queued" and (
                row["count"]
                or row["current"]
                or db.db.execute("select 1 from attempts where name=?", (j["name"],)).fetchone()
            ):
                raise ValueError("replaced job")
        for name in POLICIES:
            for window in (1, 2):
                jobs = [
                    j
                    for j in cfg["jobs"]
                    if j["policy"] == name
                    and j["window"] == window
                    and db.state(j["name"]) == "queued"
                ]
                if not jobs:
                    continue
                worker = None
                try:
                    for ix, j in enumerate(jobs):
                        if time.monotonic() + 180 + 300 >= deadline:
                            raise TimeoutError("study deadline")
                        if worker is None:
                            worker = Worker(serve, (name, cfg["policies"][name]), 180)
                        task, _, _, prompt = material(j)
                        k = j["name"]
                        if (
                            digest(task) != cfg["primary"][task["id"]]
                            or digest(prompt) != cfg["prompts"][k]
                        ):
                            raise ValueError("input drift")
                        a = db.take(k)
                        if not a:
                            raise ValueError("duplicate claim")
                        db.start(a)
                        try:
                            result = worker.call(
                                (prompt, j["keys"], j["mode"] == "choice", j["limit"]), 300
                            )
                        except (TimeoutError, EOFError, BrokenPipeError, OSError) as error:
                            db.fail(a, type(error).__name__)
                            worker.close()
                            worker = None
                            print("failed", k, type(error).__name__, flush=True)
                            continue
                        validate(j, result)
                        db.grade(a, result)
                        db.commit(a)
                        if ix % 6 == 0 or ix == len(jobs) - 1:
                            print(
                                name,
                                window,
                                ix + 1,
                                "of",
                                len(jobs),
                                "sealed",
                                round(result["elapsed"], 3),
                                flush=True,
                            )
                finally:
                    if worker is not None:
                        worker.close()
        print(
            "terminal counts",
            [tuple(r) for r in db.db.execute("select state,count(*) from jobs group by state")],
            flush=True,
        )


if __name__ == "__main__":
    {"freeze": seal, "sample": run}[sys.argv[1]]()
