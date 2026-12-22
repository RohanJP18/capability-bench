"""Prespecified exploratory sensitivity check. Never changes the primary campaign."""

import argparse
import json
import sqlite3
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from statistics import fmean

from .coding_rl import live
from .coding_rl.analysis import interval
from .coding_rl.contracts import Job, digest, encode, unpack, write
from .coding_rl.environment import RepairEnv
from .coding_rl.evidence import describe, receipt_guard

OUT = Path("results/coding-rl-temperature")
TEMPERATURE = 1.3
WIDTH = 3


def budget(primary, probe):
    # Leave 12 full reservations for the independent Docker source pilot.
    return primary + probe + live.HOLD * (WIDTH + 12) <= live.LIMIT


def paired(base, test):
    def groups(rows):
        g = defaultdict(list)
        for row in rows:
            g[row["task"]].append(row["reward"])
        if any(len(rs) != 6 for rs in g.values()):
            raise ValueError("bad repeat count")
        return {k: fmean(rs) for k, rs in g.items() if None not in rs}

    a, b = groups(base), groups(test)
    keys = sorted(set(a) & set(b))
    if not keys:
        raise ValueError("empty")
    rate = [b[k] - a[k] for k in keys]
    change = [int(0 < b[k] < 1) - int(0 < a[k] < 1) for k in keys]
    return dict(
        pairs=len(keys),
        base_pass=fmean(a[k] for k in keys),
        test_pass=fmean(b[k] for k in keys),
        base_mixed=sum(0 < a[k] < 1 for k in keys),
        test_mixed=sum(0 < b[k] < 1 for k in keys),
        gained=change.count(1),
        lost=change.count(-1),
        mixed_delta=fmean(change),
        mixed_delta_ci=interval(change),
        pass_delta=fmean(rate),
        pass_delta_ci=interval(rate),
    )


def protocol():
    parent = json.loads((live.ROOT / "confirmation.json").read_text())
    if (
        parent["source"] != live.policy_files()
        or parent["group"] != 6
        or len(parent["tasks"]) != 60
    ):
        raise RuntimeError("source drift")
    p = {
        "parent": digest(parent),
        "phase": "temperature",
        "config": {**parent["config"], "temperature": TEMPERATURE},
        "order": parent["order"],
        "width": WIDTH,
        "retries": 0,
        "group": 6,
        "cap": live.LIMIT,
        "question": "Does mixed@6 rise when temperature changes from 0.8 to 1.3?",
        "primary": "paired difference in mixed@6 on all complete pairs",
        "secondary": "paired pass@1 difference and format error rates",
        "scope": "Exploratory follow-up after observing baseline. Same tasks, later time window.",
        "implementation": digest(Path(__file__).read_bytes().hex()),
    }
    return p, parent


def check(db, plan, parent):
    raw = db.execute("select id,reserved,row from calls order by rowid")
    seen = set()
    rows = []
    for (key, reserved, text), (i, j) in zip(raw, plan["order"], strict=True):
        r = json.loads(text)
        card = parent["tasks"][i]
        job = Job(**card["job"])
        receipt_guard(r, job.family + str(job.level), reserved, seen)
        env = RepairEnv()
        if (
            digest(env.reset(job)) != card["public"]
            or key != digest([digest(plan), i, j])
            or r["task"] != card["task"]
            or r["repeat"] != j
            or r["index"] != i
            or r["spend"] != 400 * r["prompt_tokens"] + 1600 * r["completion_tokens"]
            or env.step(unpack(r["response"])).reward != r["reward"]
        ):
            raise RuntimeError("drift")
        rows.append({k: v for k, v in r.items() if k != "request_id"})
    base = [
        json.loads(line)
        for line in (live.ROOT / "confirmation-traces.jsonl").read_text().splitlines()
    ]
    result = {
        "paired": paired(base, rows),
        "overall": describe(rows, 6),
        "spend_nano": live.exposure(db),
    }
    write(OUT / "report.json", result)
    (OUT / "traces.jsonl").write_text("".join(encode(r) + "\n" for r in rows), encoding="utf8")
    return result


def run(mode):
    plan, parent = protocol()
    spec = digest(plan)
    OUT.mkdir(exist_ok=True)
    path = OUT / "protocol.json"
    if mode == "freeze":
        with path.open("x", encoding="utf8") as f:
            f.write(encode(plan))
        print(spec)
        return
    if digest(json.loads(path.read_text())) != spec:
        raise RuntimeError("changed")
    with closing(sqlite3.connect(OUT / "temperature.sqlite3")) as db:
        live.setup(db, spec)
        if mode == "evaluate":
            settings = dict(
                line.split("=", 1)
                for line in Path("results/coding-rl.local.env")
                .read_text(encoding="utf-8-sig")
                .splitlines()
                if "=" in line
            )
            if settings["MODEL"] != live.MODEL or settings["PROVIDER"] != "openai":
                raise RuntimeError("model")
            primary = json.loads((live.ROOT / "replayed.json").read_text())["total_upper_nano"]
            with ThreadPoolExecutor(max_workers=WIDTH) as pool:
                for pos in range(0, len(plan["order"]), WIDTH):
                    batch = []
                    if db.execute("select 1 from calls where row is null").fetchone() or not budget(
                        primary, live.exposure(db)
                    ):
                        raise RuntimeError("unresolved charge or cap")
                    with db:
                        db.execute("begin immediate")
                        if db.execute("select 1 from calls where row is null").fetchone():
                            raise RuntimeError("busy")
                        for i, j in plan["order"][pos : pos + WIDTH]:
                            key = digest([spec, i, j])
                            if db.execute("select 1 from calls where id=?", (key,)).fetchone():
                                continue
                            card = parent["tasks"][i]
                            job = Job(**card["job"])
                            env = RepairEnv()
                            if digest(env.reset(job)) != card["public"]:
                                raise RuntimeError("prompt drift")
                            body = encode(
                                {
                                    **plan["config"],
                                    "messages": [
                                        {"role": "system", "content": parent["guide"]},
                                        {"role": "user", "content": card["prompt"]},
                                    ],
                                }
                            ).encode()
                            db.execute(
                                "insert into calls(id,phase,reserved) values(?,?,?)",
                                (key, "temperature", live.HOLD),
                            )
                            batch.append((key, i, j, job, env, body))
                    if not batch:
                        continue
                    pending = [
                        pool.submit(live.post, settings["API_KEY"].strip(), v[-1]) for v in batch
                    ]
                    errors = []
                    for (key, i, j, job, env, _), future in zip(batch, pending, strict=True):
                        try:
                            r = future.result()
                        except Exception as exc:
                            errors.append(type(exc).__name__)
                            continue
                        result = env.step(unpack(r["response"]))
                        r.update(
                            asdict(result),
                            task=parent["tasks"][i]["task"],
                            cell=job.family + str(job.level),
                            index=i,
                            repeat=j,
                        )
                        live.finish(db, key, r, r["spend"])
                        if result.reward is None:
                            errors.append("excluded")
                    if errors:
                        raise SystemExit("halted with retained exposure " + str(errors))
                    if pos % 30 == 0:
                        print("batch", pos, flush=True)
                    time.sleep(0.15)
        print(encode(check(db, plan, parent)))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["freeze", "evaluate", "replay"])
    run(p.parse_args().mode)
