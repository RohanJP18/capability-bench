"""F12 diagnostic. Only the filename in the example changes."""

import json
import sys
import time
from pathlib import Path

from .. import evidence, replay
from ..core import digest
from ..replay import require
from ..store import Ledger
from . import analysis, api, budget, calibrate, draw, gateway, replicate, revision, tasks
from . import submission as s
from .journal import Worker

ROOT = s.ROOT / "legend"
SPEC = Path("specs/006-critique-remediation/legend.md")


def jobs():
    return [
        j
        for j in budget.jobs()
        if j["policy"] == "clean-17"
        and not j["baseline"]
        and j["turns"] == 12
        and j["tokens"] == 480
    ]


def replace(prompt):
    require(prompt.startswith(api.HELP), "legend")
    expected = prompt.replace('"a.py"', '"worker.py"', 1)
    require(expected == gateway.HELP + prompt[len(api.HELP) :], "additional drift")
    return expected


def run():
    api.configure_worker()
    cfg = budget.freeze()
    screen = json.loads((calibrate.OUT / "lock.json").read_bytes())
    tok = replay.tokenizer()

    def measure(text):
        return len(
            tok.apply_chat_template(
                [dict(role="user", content=replace(text))],
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        )

    lock = dict(
        parent=digest(cfg),
        schedule=jobs(),
        before=api.HELP,
        after=gateway.HELP,
        spec=s.sha(SPEC),
        code=s.sha(__file__),
        entry=s.sha(gateway.__file__),
    )
    with Ledger(ROOT) as db:
        calibrate.persist(ROOT / "lock.json", lock)
        with Worker(
            replicate.serve, (screen["policies"]["base"], screen["policies"]["clean-17"]), 180
        ) as w:
            for j in jobs():
                name = j["name"]
                db.start(name, dict(lock=digest(lock), job=j))
                end = time.monotonic() + 300

                def generate(text, keys, cap, stop=end):
                    prompt = replace(text)
                    result = w.call(
                        (prompt, keys, False, cap), max(0.00001, stop - time.monotonic())
                    )
                    result.update(prompt=prompt)
                    return result

                e, hist, error = budget.episode(j, generate, measure, end)
                status = e.reason if not error else "cancelled"
                primary = s.grade(tasks.build(j["index"]), 81173, e.snapshot().files(), status)
                secondary = s.grade(
                    revision.panel(j["index"]), revision.VERSION, e.snapshot().files(), status
                )
                db.finish(
                    name,
                    dict(hist=hist, grade=primary, second=secondary, reason=status, error=error),
                )
                print(name, len(hist), status, flush=True)
    audit(True)


def metrics(events, grade):
    valid = {
        "edited",
        "executed",
        "read",
        "submitted",
        "listed",
        "diff",
        "searched",
        "candidate_exit",
        "deadline",
    }
    return dict(
        turns=len(events),
        valid=sum(r["status"] in valid for r in events),
        first=int(bool(events) and events[0]["status"] in valid),
        phantom=sum(r["action"] == "read a.py" for r in events),
        first_phantom=int(bool(events) and events[0]["action"] == "read a.py"),
        submitted=int(grade["status"] == "submitted"),
        passed=int(grade["official"] == 1),
        missing=int(grade["official"] is None),
        semantic=int(grade["semantic"] == 1),
    )


def audit(local=False):
    lock = json.loads((ROOT / "lock.json").read_bytes())
    require(
        lock["spec"] == s.sha(SPEC)
        and lock["entry"] == s.sha(gateway.__file__)
        and lock["code"] == s.sha(__file__)
        and lock["schedule"] == jobs(),
        "lock",
    )
    tok = replay.tokenizer() if local else None
    comparisons = []
    with evidence.Archive(ROOT) as db, evidence.Archive(budget.OUT) as old:
        for j in jobs():
            k = j["name"]
            evidence.config(db, k, dict(lock=digest(lock), job=j))
            x = db.get(k)
            initial = old.get(k)
            before = [old.get(f"tick-{k}-{i}")["event"] for i in range(initial["ticks"])]
            after = []
            t = tasks.build(j["index"])
            ep = api.Session(tasks.public(t), j["index"], 12, 480, None)
            for i, node in enumerate(x["hist"]):
                tick = node["tick"]
                prompt = tick["prompt"]
                require(
                    prompt.startswith(gateway.HELP)
                    and digest(api.HELP + prompt[len(gateway.HELP) :]) == node["obs"]["prompt"],
                    "prompt identity",
                )
                if tok:
                    analysis.replay_inputs(tok, prompt, tick)
                e = node["event"]
                row = tick["rows"][0]
                require(row["rng"] == draw.streams(j["index"], 100 + i, 1)[0], "sampling")

                def recorded(files, cmd, requests, event=e):
                    out = event["output"]
                    if cmd == "test":
                        out = out.removeprefix("Public output:\n").partition(
                            "\nExample output (other valid answers may exist):\n"
                        )[0]
                    return dict(output=out, status=event["status"])

                ep._execute = recorded
                check = ep.step(str(i), row["text"] if row["complete"] else "", len(row["tokens"]))
                require(check == dict(e, seconds=check["seconds"]), "transition")
                after.append(e)
            require(x["error"] or ep.reason == x["reason"], "terminal")
            files = ep.snapshot().files()
            analysis.verify_grade(t, files, 81173, x["reason"], x["grade"])
            analysis.verify_grade(
                revision.panel(j["index"]), files, revision.VERSION, x["reason"], x["second"]
            )
            comparisons.append(
                dict(
                    task=k,
                    before=metrics(before, initial["grade"]),
                    after=metrics(after, x["grade"]),
                    revised=x["second"]["official"],
                )
            )
    result = {
        tag: {k: sum(pair[tag][k] for pair in comparisons) for k in comparisons[0][tag]}
        for tag in ("before", "after")
    }
    print(result)
    calibrate.persist(ROOT / "report.json", dict(result, pairs=comparisons))


if __name__ == "__main__":
    if "--audit" in sys.argv:
        audit("--local" in sys.argv)
    else:
        run()
