"""One-shot full-code pilot. Local Docker running is a prerequisite, never a fallback."""

import argparse
import http.client
import json
import sqlite3
import time
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from . import live
from .contracts import Job, digest, encode, fingerprint, unpack, write
from .environment import RepairEnv, Result

IMAGE = "python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b"
SYSTEM = (
    "Respond with a JSON object with exactly one field named source containing the complete "
    "repaired Python 3.12 program. Read each JSON line from stdin and write one JSON answer "
    "per line. Standard library only. Do not use Markdown, files or network."
)
ROOT = Path("results/coding-rl-source")


def message(view):
    return (
        view["instruction"].split(" You may combine the proposed edits.")[0]
        + "\nExample\n"
        + encode(view["example"])
        + "\nProgram to repair\n"
        + view["starter"]
    )


def extract(text):
    obj = unpack(text)
    if type(obj) is dict and set(obj) == {"source"} and type(obj["source"]) is str:
        return obj["source"]
    return None


def decode(data):
    usage = data.get("usage", {})
    a, b = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if (
        data.get("model") != live.RESOLVED
        or type(a) is not int
        or type(b) is not int
        or not 0 < a <= 1047576
        or not 0 <= b <= 2048
    ):
        raise RuntimeError("model or usage mismatch")
    choice = data["choices"][0]
    raw = choice["message"]["content"]
    if type(raw) is not str or choice["finish_reason"] not in ("stop", "length"):
        raise RuntimeError("incomplete response")
    return dict(
        response=raw,
        finish=choice["finish_reason"],
        spend=a * 400 + b * 1600,
        prompt_tokens=a,
        completion_tokens=b,
        model=live.RESOLVED,
    )


def request(secret, body):
    conn = http.client.HTTPSConnection("api.openai.com", timeout=90)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            body,
            {"Content-Type": "application/json", "Authorization": "Bearer " + secret},
        )
        r = conn.getresponse()
        if r.status != 200:
            raise RuntimeError("HTTP failure")
        return decode(json.loads(r.read(1000000)))
    finally:
        conn.close()


def freeze():
    path = live.ROOT / "pilot.json"
    plan = json.loads(path.read_text())
    if plan["source"] != live.policy_files() or len(plan["tasks"]) != 12:
        raise RuntimeError("need original 12 pilot tasks")
    cards = []
    for card in plan["tasks"]:
        job = Job(**card["job"])
        if digest(job.build()) != card["task"]:
            raise RuntimeError("drift")
        cards.append(
            dict(job=card["job"], task=card["task"], prompt=message(job.build()["public"]))
        )
    spec = dict(
        tasks=cards,
        model=live.MODEL,
        resolved=live.RESOLVED,
        source=fingerprint(),
        image=IMAGE,
        system=SYSTEM,
        timeout=10,
        config=dict(
            model=live.MODEL,
            temperature=0.8,
            max_completion_tokens=2048,
            response_format={"type": "json_object"},
            store=False,
        ),
    )
    ROOT.mkdir(exist_ok=True, parents=True)
    target = ROOT / "protocol.json"
    if target.exists():
        if digest(json.loads(target.read_text())) != digest(spec):
            raise RuntimeError("protocol drift")
    else:
        with target.open("x", encoding="utf8") as f:
            f.write(encode(spec))
    return spec


def grade(card, raw):
    env = RepairEnv()
    job = Job(**card["job"])
    env.reset(job)
    code = extract(raw)
    if code is None:
        return Result(0, "malformed_source")
    return env.submit_source(code, image=IMAGE)


def run(replay):
    spec = freeze()
    if not replay:
        settings = dict(
            line.split("=", 1)
            for line in Path("results/coding-rl.local.env")
            .read_text(encoding="utf-8-sig")
            .splitlines()
            if "=" in line
        )
        if settings["MODEL"] != live.MODEL or settings["PROVIDER"] != "openai":
            raise RuntimeError("model")
    rows = []
    with closing(sqlite3.connect(ROOT / "source.sqlite3")) as db:
        live.setup(db, digest(spec))
        if not replay:
            with closing(
                sqlite3.connect(
                    (live.ROOT / "receipts.sqlite3").resolve().as_uri() + "?mode=ro", uri=True
                )
            ) as previous:
                if live.exposure(previous) + 12 * live.HOLD > live.LIMIT or previous.execute(
                    "select count(row) from calls"
                ).fetchone() != (408,):
                    raise RuntimeError("incomplete or insufficient budget")
            from .sandbox import run_worker

            if run_worker("print(1)", [1], image=IMAGE) != [1]:
                raise RuntimeError("missing isolation")
        for i, card in enumerate(spec["tasks"]):
            key = digest([digest(spec), i])
            saved = db.execute("select row from calls where id=?", (key,)).fetchone()
            if saved:
                if not saved[0]:
                    raise RuntimeError("pending outcome")
                row = json.loads(saved[0])
                if replay:
                    result = grade(card, row["response"])
                    if result.reward != row["reward"] or result.reason != row["reason"]:
                        raise RuntimeError("replay mismatch")
            elif replay:
                raise RuntimeError("missing response")
            else:
                body = encode(
                    {
                        **spec["config"],
                        "messages": [
                            {"role": "system", "content": SYSTEM},
                            {"role": "user", "content": card["prompt"]},
                        ],
                    }
                ).encode()
                live.reserve(db, key, "source", live.HOLD)
                try:
                    row = request(settings["API_KEY"].strip(), body)
                except Exception as exc:
                    raise SystemExit("unknown request, halted: " + type(exc).__name__) from None
                start = time.monotonic()
                result = grade(card, row["response"])
                row.update(
                    asdict(result),
                    task=card["task"],
                    family=card["job"]["family"],
                    level=card["job"]["level"],
                    execution_s=time.monotonic() - start,
                )
                live.finish(db, key, row, row["spend"])
                if result.reward is None:
                    raise RuntimeError("check Docker")
            print(i, row["family"], row["reason"], flush=True)
            rows.append(row)
        result = {
            "phase": "source",
            "scored": sum(r["reward"] is not None for r in rows),
            "passes": sum(r["reward"] == 1 for r in rows),
            "cost_nano": live.exposure(db),
            "protocol": digest(spec),
            "image": IMAGE,
            "tasks": [{k: v for k, v in r.items() if k != "response"} for r in rows],
        }
        if not replay:
            write(ROOT / "report.json", result)
            (ROOT / "responses.jsonl").write_text(
                "".join(encode(r) + "\n" for r in rows), encoding="utf8"
            )
        else:
            if result != json.loads((ROOT / "report.json").read_text()):
                raise RuntimeError("report drift")
        print("passed", result["passes"], "cost", result["cost_nano"] / 1e9)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["freeze", "evaluate", "replay"])
    args = p.parse_args()
    if args.mode == "freeze":
        print(digest(freeze()))
    else:
        run(args.mode == "replay")
