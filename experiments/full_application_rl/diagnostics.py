"""Post hoc command diagnostics on sealed logs only. No rescoring or policy calls."""

import json
from collections import Counter

from experiments.coding_rl_v2.harness import finite, strict

from .core import ROOT, digest, raw
from .dataset import same
from .evidence import Archive
from .generation import factory as f
from .replay import normalize, require


def submit_line(reply):
    return any(line.strip().lower() == "submit" for line in reply.splitlines())


def echo(command, example):
    # A single literal JSON response. Order of object fields need not match.
    text = normalize(command)
    try:
        value = json.loads(
            text, object_pairs_hook=strict, parse_constant=finite, parse_float=finite
        )
    except (ValueError, RecursionError):
        return False
    return raw(value) == raw(example)


def diagnose(db, phase):
    folder = ROOT / "evidence"
    traces = (folder / (phase + "-traces.jsonl")).read_bytes().splitlines()
    outcomes = (folder / (phase + "-outcomes.jsonl")).read_bytes().splitlines()
    spans = {
        n: row["metrics"]["elapsed"]
        for n, row in db.group("batch-" if phase == "pilot" else "transfer-")
    }
    rows = []
    for trace, obs in zip(traces, outcomes, strict=True):
        data = json.loads(trace)
        out = json.loads(obs)
        trial = data["trial"]
        events = trial["log"]
        require(out["trace"] == digest(trial) and out["id"] == trial["id"], "trace")
        reasons = Counter(
            ("token cap" if not x["complete"] else x["output"])
            for x in events
            if x["status"] == "invalid"
        )
        lines = [x for x in events if submit_line(x["response"])]
        matches = None
        if phase == "transfer":
            task = f.get(out["family"], int(out["task"].split("-")[-1]))
            matches = sum(echo(x["action"], task["expected"][0]) for x in events)
        rows.append(
            dict(
                id=out["id"],
                task=out["task"],
                family=out["family"],
                policy=out["policy"],
                budget_outcome=trial["reason"],
                batch_seconds=spans[data["batch"]],
                batch=data["batch"],
                turns=len(events),
                tokens=trial["tokens"],
                capped=out["truncated"],
                invalid=reasons,
                submit_lines=len(lines),
                multi_with_submit=sum(x["output"] == "one command only" for x in lines),
                distinct_actions=len({x["action"] for x in events}),
                example_matches=matches,
                files_edited=out["files_edited"],
                target_edits=out["target_edits"],
                submitted=trial["submitted"],
                reward=out["reward"],
            )
        )
    return rows


def run(write=False):
    with Archive() as db:
        rows = diagnose(db, "pilot") + diagnose(db, "transfer")
    same(
        ROOT / "evidence/failure-modes.jsonl",
        "".join(raw(row) + "\n" for row in rows).encode(),
        write,
    )
    out = {}
    for family in sorted({r["family"] for r in rows}):
        part = [r for r in rows if r["family"] == family]
        out[family] = dict(
            n=len(part),
            max_tokens=max(r["tokens"] for r in part),
            caps=sum(r["capped"] > 0 for r in part),
            submit_lines=sum(r["submit_lines"] for r in part),
            mentions=sum(r["submit_lines"] > 0 for r in part),
            menu_rejected=sum(r["multi_with_submit"] for r in part),
            matching=sum(r["example_matches"] or 0 for r in part)
            if part[0]["example_matches"] is not None
            else None,
            episodes_matching=sum(bool(r["example_matches"]) for r in part)
            if part[0]["example_matches"] is not None
            else None,
        )
    return out


if __name__ == "__main__":
    print(run(write=True))
