"""Replay both live observations and workspace transitions. Never rerun the policy."""

import json
import math
import sys
from collections import Counter, defaultdict

from .. import evidence, replay
from ..core import digest
from ..replay import require
from . import analysis, budget, draw
from . import calibrate as c
from . import submission as s
from .journal import Journal


def exhausted(event):
    return event["remaining_turns"] == 0, event["remaining_tokens"] == 0


def quantiles(values):
    vs = sorted(values)
    return {f"p{p}": vs[math.ceil(len(vs) * p / 100) - 1] for p in (50, 95, 99)}


def probe_report(samples):
    require([len(b["rows"]) for b in samples] == [1, 4, 2, 4, 4, 2, 4, 1], "membership")
    ref = {}
    delta = []
    detail = []
    for ix, b in enumerate(samples):
        require(b["prefix"] == samples[0]["prefix"], "fixture")
        require([r["rng"] for r in b["rows"]] == draw.streams(-1, 0, len(b["rows"])), "streams")
        for r in b["rows"]:
            k = r["rng"]
            if k in ref:
                first = ref[k]
                same = r["tokens"] == first["tokens"]
                detail.append(dict(run=ix, seed=k, identical=same))
                if same:
                    delta.append(
                        [
                            max(abs(a - b) for a, b in zip(r[field], first[field], strict=True))
                            for field in ("lp", "entropy")
                        ]
                    )
            else:
                ref[k] = r
    return dict(
        comparisons=len(detail),
        different=sum(not r["identical"] for r in detail),
        max_abs_lp_delta=max((r[0] for r in delta), default=None),
        max_abs_entropy_delta=max((r[1] for r in delta), default=None),
        details=detail,
        unique_sequences=len({tuple(r["tokens"]) for r in ref.values()}),
        runs=[
            dict(
                rows=len(b["rows"]),
                seconds=b["elapsed"],
                live_tokens=sum(len(r["tokens"]) for r in b["rows"]),
                allocated=b["allocated"],
            )
            for b in samples
        ],
    )


def probes():
    with evidence.Archive(s.ROOT / "probe") as db:
        base = probe_report([x for i in range(2) for x in db.get(f"base-{i}")["samples"]])
    with Journal(s.ROOT / "replication/jobs.sqlite") as db:
        trained = probe_report([x for w in [301, 302] for x in db.get(f"probe-{w}")["samples"]])
    result = dict(base=base, clean=trained)
    c.persist(s.ROOT / "probe/report.json", result)
    print(
        "nonidentical sequences", [(k, r["different"], r["comparisons"]) for k, r in result.items()]
    )


def analyze(local=False):
    lock = json.loads((budget.OUT / "lock.json").read_bytes())
    if local:
        require(lock == budget.freeze(), "freeze")
    require(lock["schedule"] == budget.jobs(), "design")
    tok = replay.tokenizer() if local else None

    def count(x):
        return len(
            tok.apply_chat_template(
                [dict(role="user", content=x)],
                tokenize=True,
                enable_thinking=False,
                add_generation_prompt=True,
            )
        )

    outcomes = []
    names = {"study"}
    speeds = []
    with evidence.Archive(budget.OUT) as db:
        evidence.config(db, "study", dict(freeze=digest(lock)))
        finish = db.db.execute("select max(finished) from runs").fetchone()[0]
        require(finish <= db.get("study")["end"], "study cap")
        for j in budget.jobs():
            name = j["name"]
            names.add(name)
            evidence.config(db, name, dict(freeze=digest(lock), job=j))
            r = db.get(name)
            t = budget.tasks.build(j["index"])
            v = budget.tasks.public(t)
            cls = budget.Original if j["baseline"] else budget.api.Session
            ep = cls(v, j["index"], j["turns"], j["tokens"], None)
            stats = Counter()
            for i in range(r["ticks"]):
                key = f"tick-{name}-{i}"
                names.add(key)
                evidence.config(db, key, dict(job=name, turn=i))
                tick = db.get(key)
                data = tick["tick"]
                e = tick["event"]
                if tok:
                    prompt, obs = ep.observe(count)
                    require(tick["obs"] == obs, "observation receipt")
                    analysis.replay_inputs(tok, prompt, data)
                cap = min(96, ep._tokens)
                c.validate(
                    dict(keys=draw.streams(j["index"], 100 + i, 1), mode="open", limit=cap), data
                )
                row = data["rows"][0]

                def tool(files, cmd, requests, event=e):
                    require(
                        event["status"]
                        in ("candidate_exit", "executed", "deadline", "infrastructure"),
                        "unknown tool",
                    )
                    o = event["output"]
                    if cmd == "test":
                        o = o.removeprefix("Public output:\n").partition(
                            "\nExample output (other valid answers may exist):\n"
                        )[0]
                    return dict(status=event["status"], output=o)

                ep._execute = tool
                got = ep.step(str(i), row["text"] if row["complete"] else "", len(row["tokens"]))
                require(got == dict(e, seconds=got["seconds"]), "observed transition")
                stats["invalid"] += int(e["status"] == "invalid")
                stats["edited"] += int(e["status"] == "edited")
                stats["incomplete"] += int(not row["complete"])
                stats["dropped"] += int(bool(tick["obs"]["dropped"]))
                stats["clipped"] += int(e["output_clipped"] or bool(tick["obs"]["clipped"]))
                stats["tokens"] += len(row["tokens"])
                stats["inputs"] += len(data["prefix"])
                stats["tool_s"] += e["seconds"]
                stats["gen_s"] += data["elapsed"]
                stats["prefill_s"] += data["first"]
                stats["tested"] += int(e["action"].strip() == "test")
                speeds.append(data["elapsed"])
            reason = "cancelled" if r["error"] else ep.reason
            require(reason == r["reason"] and (r["error"] or r["active"] <= 300), "clock or reason")
            files = ep.snapshot().files()
            grade = r["grade"]
            official = analysis.verify_grade(t, files, s.SEEDS[0], reason, grade)
            turns, tokens = exhausted(ep.history[-1]) if ep.history else (False, False)
            tag = (
                j["policy"]
                + "-"
                + str(j["turns"])
                + "-"
                + str(j["tokens"])
                + ("-legacy" if j["baseline"] else "")
            )
            outcomes.append(
                dict(
                    name=name,
                    cell=tag,
                    index=j["index"],
                    policy=j["policy"],
                    turns=r["ticks"],
                    duration=r["active"],
                    error=r["error"],
                    reason=reason,
                    horizon_reached=turns,
                    token_cap_reached=tokens,
                    changed=files != v.files,
                    result=grade["verdict"]["reason"],
                    reward=official,
                    semantic=grade["semantic"],
                    **dict(stats),
                )
            )
        require(names == {k[0] for k in db.db.execute("select name from runs")}, "inventory")
    cells = defaultdict(list)
    for row in outcomes:
        cells[row["cell"]].append(row)
    details = {}
    for k, rows in [*cells.items(), ("all", outcomes)]:
        totals = {
            field: sum(r.get(field, 0) for r in rows)
            for field in [
                "turns",
                "tokens",
                "inputs",
                "invalid",
                "incomplete",
                "dropped",
                "clipped",
                "changed",
                "edited",
                "duration",
                "horizon_reached",
                "token_cap_reached",
                "gen_s",
                "tool_s",
                "prefill_s",
                "tested",
            ]
        }
        details[k] = dict(
            **totals,
            issued=len(rows),
            passed=sum(x["reward"] == 1 for x in rows),
            missing=sum(x["reward"] is None for x in rows),
            terminal_pass=sum(x["semantic"] == 1 for x in rows),
            both=sum(x["horizon_reached"] and x["token_cap_reached"] for x in rows),
            termination=dict(Counter(x["reason"] for x in rows)),
            result=dict(Counter(x["result"] for x in rows)),
        )
    report = dict(
        cells=details,
        episodes=outcomes,
        seal=digest(outcomes),
        action_seconds=quantiles(speeds),
        episode_seconds=quantiles([x["duration"] for x in outcomes]),
    )
    c.persist(budget.OUT / "analysis.json", report)
    print(report["seal"], details["all"])


if __name__ == "__main__":
    if "--probes" in sys.argv:
        probes()
    else:
        analyze("--local" in sys.argv)
