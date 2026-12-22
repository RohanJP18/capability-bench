"""Verify expert demonstrations and export assistant-only targets without training."""

import json
from collections import Counter

from . import demos, policy, replay, runtime
from .core import ROOT, digest, raw, reset
from .generation import factory as f
from .replay import require
from .store import Ledger


def key(t, files):
    payload = dict(files=files, data="".join(raw(q) + "\n" for q in t["cases"]))
    return digest([runtime.SUPERVISOR, payload, t["expected"]])


def usable(rows):
    """GRPO eligibility only. No evaluation or demonstration may supply a training group."""
    require(
        len(rows) >= 2
        and len({r["id"] for r in rows}) == len(rows)
        and all(r["split"] == "train" and r["reward"] in (0, 1, None) for r in rows)
        and len({(r["policy"], r["prompt"]) for r in rows}) == 1,
        "unmatched group",
    )
    return {r["reward"] for r in rows} == {0, 1}


def encode(t, r, tok):
    actions = demos.plan(t)
    e = reset(f.expose(t), 8257)
    require(
        r["kind"] == "scripted_reference"
        and r["split"] == "train"
        and r["id"] == t["id"]
        and r["public"] == digest(vars(e.start)),
        "nontraining example",
    )
    rows = []
    for turn, (a, event) in enumerate(zip(actions, r["log"], strict=True), 1):
        require(
            a == event["action"]
            and event["generated"] == 0
            and event["status"] in {"read", "edited", "executed", "submitted"},
            "expert command",
        )
        if tok is not None:
            prefix = policy.observe(tok, e)
            label = tok.encode(a, add_special_tokens=False) + [tok.eos_token_id]
            require(
                len(label) <= policy.PER_TURN and tok.decode(label, skip_special_tokens=True) == a,
                "label overflow",
            )
            rows.append(dict(id=t["id"], turn=turn, prefix=prefix, label=label))
        replay.advance(e, event)
    grade = r["grade"]
    require(
        e.submit() == t["files"]
        and grade["reward"] == 1
        and grade["key"] == key(t, e.submit())
        and grade["cases"] == [1] * len(t["cases"]),
        "expert grade",
    )
    return rows


def same(path, payload, write):
    if write and not path.exists():
        with path.open("xb") as out:
            out.write(payload)
    require(path.read_bytes() == payload, "export drift " + path.name)


def check(db, tok=None, write=False):
    folder = ROOT / "evidence"
    source = (folder / "demos.jsonl").read_bytes().splitlines()
    roster = demos.select()
    labels = folder / "sft.jsonl"
    entries = []
    counts = Counter()
    profiles = set()
    for j, line in zip(roster, source, strict=True):
        t = f.get(*j)
        r = db.get("demo-" + t["id"])
        require(json.loads(line) == r, "demo link")
        counts[t["family"]] += 1
        profiles.add(digest(t["edits"]))
        entries.extend(encode(t, r, tok))
    if tok is None:
        entries = [json.loads(line) for line in labels.read_bytes().splitlines()]
    require(
        [(r["id"], r["turn"]) for r in entries]
        == [(f"{fam}-{idx:03d}", turn) for fam, idx in roster for turn in range(1, 11)],
        "target order",
    )
    require(
        all(
            set(r) == {"id", "turn", "prefix", "label"}
            and 0 < len(r["label"]) <= policy.PER_TURN
            and 0 < len(r["prefix"]) <= policy.WIDTH
            for r in entries
        ),
        "schema",
    )
    same(labels, "".join(raw(r) + "\n" for r in entries).encode(), write)
    summary = dict(
        trajectories=len(roster),
        profiles=len(profiles),
        by_family=counts,
        targets=len(entries),
        labels=sum(len(r["label"]) for r in entries),
        max_label=max(len(r["label"]) for r in entries),
        max_prefix=max(len(r["prefix"]) for r in entries),
        sha=policy.sha(labels),
        source=policy.sha(folder / "demos.jsonl"),
    )
    same(folder / "dataset.json", (raw(summary) + "\n").encode(), write)
    return summary


def run():
    policy.base()
    tok = replay.tokenizer()
    with Ledger() as db:
        print(check(db, tok, write=True))


if __name__ == "__main__":
    run()
