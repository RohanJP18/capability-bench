"""Exploratory second full-source pilot changing only the example framing."""

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .coding_rl import live
from .coding_rl import source_run as source
from .coding_rl.contracts import Job, digest, encode, write
from .coding_rl_diagnosis import wire_message

OUT = Path("results/coding-rl-wire")


def relabel(card):
    task = Job(**card["job"]).build()
    if digest(task) != card["task"]:
        raise RuntimeError("assignment drift")
    return {**card, "prompt": wire_message(task["public"])}


def run(mode):
    prior = source.freeze()
    plan = {
        **prior,
        "tasks": [relabel(c) for c in prior["tasks"]],
        "prior": digest(prior),
        "variant": "separate example streams",
        "rule": "one fresh attempt in prior order, no retries",
    }
    spec = digest(plan)
    OUT.mkdir(exist_ok=True)
    path = OUT / "protocol.json"
    if mode == "freeze":
        with path.open("x", encoding="utf8") as f:
            f.write(encode(plan))
        print(spec)
        return
    if digest(json.loads(path.read_text())) != spec:
        raise RuntimeError("protocol mismatch")
    if mode == "evaluate":
        cfg = dict(
            line.split("=", 1)
            for line in Path("results/coding-rl.local.env")
            .read_text(encoding="utf-8-sig")
            .splitlines()
            if "=" in line
        )
        if cfg["MODEL"] != live.MODEL or cfg["PROVIDER"] != "openai":
            raise RuntimeError("settings")
    rows = []
    with closing(sqlite3.connect(OUT / "wire.sqlite3")) as db:
        live.setup(db, spec)
        for i, card in enumerate(plan["tasks"]):
            key = digest([spec, i])
            found = db.execute("select row from calls where id=?", (key,)).fetchone()
            if found:
                if not found[0]:
                    raise RuntimeError("unknown outcome")
                row = json.loads(found[0])
                if mode == "replay":
                    r = source.grade(card, row["response"])
                    if row["task"] != card["task"] or (row["reward"], row["reason"]) != (
                        r.reward,
                        r.reason,
                    ):
                        raise RuntimeError("scoring drift")
            else:
                if mode != "evaluate":
                    raise RuntimeError("missing")
                if live.exposure(db) + live.HOLD > 1_000_000_000:
                    raise RuntimeError("sub-budget")
                body = encode(
                    {
                        **plan["config"],
                        "messages": [
                            {"role": "system", "content": plan["system"]},
                            {"role": "user", "content": card["prompt"]},
                        ],
                    }
                ).encode()
                live.reserve(db, key, "wire", live.HOLD)
                try:
                    row = source.request(cfg["API_KEY"].strip(), body)
                except Exception as exc:
                    raise SystemExit("unknown outcome " + type(exc).__name__) from None
                result = source.grade(card, row["response"])
                row.update(
                    asdict(result),
                    task=card["task"],
                    family=card["job"]["family"],
                    level=card["job"]["level"],
                )
                live.finish(db, key, row, row["spend"])
                if result.reward is None:
                    raise RuntimeError("infrastructure")
            print(i, row["reason"], flush=True)
            rows.append(row)
        summary = dict(
            passes=sum(r["reward"] for r in rows),
            cost_nano=live.exposure(db),
            protocol=spec,
            tasks=[{k: v for k, v in r.items() if k != "response"} for r in rows],
        )
        if mode == "evaluate":
            write(OUT / "report.json", summary)
            (OUT / "responses.jsonl").write_text(
                "".join(encode(r) + "\n" for r in rows), encoding="utf8"
            )
        elif summary != json.loads((OUT / "report.json").read_text()):
            raise RuntimeError("drift")
        print(summary["passes"], summary["cost_nano"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["freeze", "evaluate", "replay"])
    run(p.parse_args().mode)
