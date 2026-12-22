"""Opt-in one-step policy evaluation. One request per row, no automatic retries.

Never reads the secret in freeze/report. Never imports or executes model text.
All costs are conservative integer nanodollars at standard list prices.
"""

import argparse
import http.client
import json
import random
import sqlite3
import time
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .analysis import metrics
from .contracts import BASE, Job, digest, encode, jobs, unpack, write
from .environment import RepairEnv
from .validation import inspect_job, mutations

ROOT = Path("results/coding-rl-live")
LIMIT = 40_000_000_000
HOLD = 430_000_000  # >1,047,576 inputs at 400 + 128 outputs at 1600
PLAN = {"pilot": (12, 4), "confirmation": (60, 6)}
MODEL = "gpt-4.1-mini"
RESOLVED = "gpt-4.1-mini-2025-04-14"
GUIDE = (
    "You are repairing a Python worker. Return only a JSON object with the single key "
    "'apply' and a list of distinct zero-based edit indices. For example, "
    '{"apply":[0,3]} selects the first and last replacements. '
    "Choose exactly the subset that makes the worker satisfy the entire specification. "
    "Do not include an explanation."
)


def policy_files():
    import hashlib

    names = ["live.py", "environment.py", "validation.py", "contracts.py", "analysis.py"]
    paths = [BASE / f for f in names] + [
        p for d in ["billing", "rack"] for p in (BASE / d).glob("*.py")
    ]
    return digest(
        {p.relative_to(BASE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    )


def prompt(view):
    return (
        view["instruction"]
        + "\nExample input and expected result\n"
        + encode(view["example"])
        + "\nPython worker\n"
        + view["starter"]
        + "\nProposed edits\n"
        + "\n".join(f"{i}. " + encode(edit) for i, edit in enumerate(view["edits"]))
    )


def freeze(out, phase):
    n, group = PLAN[phase]
    out.mkdir(parents=True, exist_ok=True)
    seen = set()
    if phase == "confirmation":
        pilot = json.loads((out / "pilot.json").read_text())
        for row in pilot["tasks"]:
            seen.update((row["lineage"], row["public"]))
    cards = []
    gates = mutations()
    for job in jobs(phase, n):
        evidence = inspect_job(job, True)
        if not evidence["ok"] or evidence["lineage"] in seen or evidence["public"] in seen:
            raise RuntimeError("inadmissible assignment " + str(job))
        seen.update((evidence["lineage"], evidence["public"]))
        cards.append(
            {
                "job": asdict(job),
                "task": evidence["task"],
                "lineage": evidence["lineage"],
                "public": evidence["public"],
                "prompt": prompt(job.build()["public"]),
            }
        )
    config = {
        "model": MODEL,
        "temperature": 0.8,
        "max_completion_tokens": 128,
        "response_format": {"type": "json_object"},
        "store": False,
    }
    order = [(i, j) for j in range(group) for i in range(n)]
    random.Random(271828).shuffle(order)
    plan = {
        "phase": phase,
        "group": group,
        "config": config,
        "source": policy_files(),
        "guide": GUIDE,
        "tasks": cards,
        "order": order,
        "mutations": gates,
        "resolved": RESOLVED,
        "pricing_nano_per_token": [400, 1600],
        "cap": LIMIT,
        "hold": HOLD,
        "rule": "No retries. Incomplete groups excluded from primary rates. Preserve all receipts.",
    }
    path = out / (phase + ".json")
    if path.exists():
        if digest(json.loads(path.read_text())) != digest(plan):
            raise RuntimeError("frozen manifest drift")
    else:
        with path.open("x", encoding="utf8") as file:
            file.write(encode(plan))
    return plan


def setup(db, protocol):
    db.execute("pragma journal_mode=WAL")
    db.execute("pragma synchronous=FULL")
    db.execute("create table if not exists config(id integer primary key check(id=1),spec text)")
    db.execute("""create table if not exists calls(id text primary key,phase text not null,
               reserved integer not null check(reserved>=0),row text,
               created text default current_timestamp)""")
    with db:
        db.execute("insert or ignore into config values(1,?)", (protocol,))
        if db.execute("select spec from config").fetchone() != (protocol,):
            raise RuntimeError("ledger drift")


def exposure(db):
    return db.execute("select coalesce(sum(reserved),0) from calls").fetchone()[0]


def reserve(db, key, phase, hold):
    with db:
        db.execute("begin immediate")
        if db.execute("select 1 from calls where row is null or id=?", (key,)).fetchone():
            raise RuntimeError("duplicate or uncertain call")
        if hold <= 0 or exposure(db) + hold > LIMIT:
            raise RuntimeError("budget limit reached")
        db.execute("insert into calls(id,phase,reserved) values(?,?,?)", (key, phase, hold))


def finish(db, key, record, spend):
    with db:
        changed = db.execute(
            "update calls set reserved=?,row=? where id=? and row is null and reserved>=?",
            (spend, encode(record), key, spend),
        ).rowcount
        if not changed:
            raise RuntimeError("bad receipt")


def decode(data):
    usage = data.get("usage", {})
    a, b = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if (
        data.get("model") != RESOLVED
        or type(a) is not int
        or type(b) is not int
        or not 0 < a <= 1047576
        or not 0 <= b <= 128
    ):
        raise RuntimeError("incompatible model or usage")
    choice = data["choices"][0]
    raw = choice["message"]["content"]
    if not isinstance(raw, str) or choice["finish_reason"] not in ("stop", "length"):
        raise RuntimeError("incomplete or refused response")
    return dict(
        spend=a * 400 + b * 1600,
        model=RESOLVED,
        prompt_tokens=a,
        completion_tokens=b,
        response=raw,
        finish=choice["finish_reason"],
        request_id=data.get("id"),
    )


def post(secret, body):
    conn = http.client.HTTPSConnection("api.openai.com", timeout=45)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            body,
            {"Content-Type": "application/json", "Authorization": "Bearer " + secret},
        )
        r = conn.getresponse()
        if r.status != 200:
            raise RuntimeError("HTTP " + str(r.status))
        return decode(json.loads(r.read(1000000)))
    finally:
        conn.close()


def summarize(db, phase, out):
    rows = [
        json.loads(r[0])
        for r in db.execute(
            "select row from calls where phase=? and row is not null order by id", (phase,)
        )
    ]
    data = {
        "phase": phase,
        "count": len(rows),
        "group": PLAN[phase][1],
        "exposure_nano": exposure(db),
        "spend_nano": sum(r["spend"] for r in rows),
        "overall": metrics(rows, PLAN[phase][1]),
        "cells": {},
    }
    for cell in sorted({r["cell"] for r in rows}):
        data["cells"][cell] = metrics([r for r in rows if r["cell"] == cell], PLAN[phase][1])
    write(out / (phase + "-report.json"), data)
    return data


def evaluate(out, phase, cap):
    path = out / (phase + ".json")
    if not path.exists():
        raise RuntimeError("freeze first")
    plan = freeze(out, phase)
    settings = dict(
        line.split("=", 1)
        for line in Path("results/coding-rl.local.env").read_text(encoding="utf-8-sig").splitlines()
        if "=" in line
    )
    if (
        settings.get("PROVIDER") != "openai"
        or settings.get("MODEL") != MODEL
        or not settings.get("API_KEY", "").startswith("sk-")
    ):
        raise RuntimeError("check settings")
    with closing(sqlite3.connect(out / "receipts.sqlite3")) as db:
        setup(db, digest([policy_files(), MODEL, RESOLVED, PLAN, LIMIT, HOLD]))
        if phase == "confirmation":
            prior = summarize(db, "pilot", out)
            if prior["overall"]["complete"] != PLAN["pilot"][0]:
                raise RuntimeError("pilot incomplete")
        for count, (i, j) in enumerate(plan["order"][:cap], 1):
            task = plan["tasks"][i]
            key = digest([digest(plan), i, j])
            if db.execute("select 1 from calls where id=? and row is not null", (key,)).fetchone():
                continue
            job = Job(**task["job"])
            env = RepairEnv()
            if digest(env.reset(job)) != task["public"]:
                raise RuntimeError("prompt drift")
            body = encode(
                {
                    **plan["config"],
                    "messages": [
                        {"role": "system", "content": GUIDE},
                        {"role": "user", "content": task["prompt"]},
                    ],
                }
            ).encode()
            if len(body) > 50_000:
                raise RuntimeError("prompt oversize")
            reserve(db, key, phase, HOLD)
            start = time.monotonic()
            try:
                r = post(settings["API_KEY"].strip(), body)
            except Exception as exc:
                code = (
                    str(exc)
                    if type(exc) is RuntimeError and str(exc).startswith("HTTP ")
                    else type(exc).__name__
                )
                print("Halt, reservation retained", code, flush=True)
                raise SystemExit(2) from None
            result = env.step(unpack(r["response"]))
            r.update(
                asdict(result),
                task=task["task"],
                index=i,
                repeat=j,
                cell=job.family + str(job.level),
                seconds=time.monotonic() - start,
                protocol=digest(plan),
            )
            finish(db, key, r, r["spend"])
            if r["reward"] is None:
                raise RuntimeError("environment failed")
            if count % 12 == 0:
                print("completed", count, "total USD bound", exposure(db) / 1e9, flush=True)
            time.sleep(0.25)
        print(encode(summarize(db, phase, out)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["freeze", "evaluate", "report"])
    parser.add_argument("phase", choices=PLAN)
    parser.add_argument("--max-total", type=int, default=360)
    args = parser.parse_args()
    if args.mode == "freeze":
        print(digest(freeze(ROOT, args.phase)))
    elif args.mode == "evaluate":
        if not 1 <= args.max_total <= 360:
            raise ValueError("invalid cap")
        evaluate(ROOT, args.phase, args.max_total)
    else:
        with closing(sqlite3.connect(ROOT / "receipts.sqlite3")) as db:
            print(encode(summarize(db, args.phase, ROOT)))


if __name__ == "__main__":
    main()
