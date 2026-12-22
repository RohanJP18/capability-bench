"""Build an action-disjoint training set using only admitted V8 training tasks."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from .. import catalog, dataset, demos, policy, replay, sandbox
from ..core import ROOT as PARENT
from ..core import digest, raw
from ..generation import factory as f
from ..replay import require
from ..store import Ledger

ROOT = PARENT / "v9"
SPEC = Path("specs/004-interactive-training/protocol.md")
FAMILIES = ("scheduling", "reconciliation", "pipeline")
SEEDS = (17, 29, 43)


def describe(name, index):
    require(name in FAMILIES and f.SPLITS[name] == "train", "training only")
    t = f.get(name, index)
    return dict(
        id=t["id"],
        family=name,
        index=index,
        private=digest(t),
        script=digest(demos.plan(t)),
        profile=digest(t["edits"]),
    )


def guard(s):
    for k, n in (("demo", 32), ("rl", 2)):
        require(Counter(r["family"] for r in s[k]) == dict.fromkeys(FAMILIES, n), "unbalanced")
        require(len({r["id"] for r in s[k]}) == n * 3, "duplicate")
    for key in ("id", "script", "profile"):
        tr = {r[key] for r in s["demo"]}
        rl = {r[key] for r in s["rl"]}
        require(len(rl) == 6 and tr.isdisjoint(rl), "overlap " + key)


def split():
    data = dict(demo=[], rl=[])
    for family in FAMILIES:
        rows = [describe(family, j) for j in range(f.COUNT)]
        rows.sort(key=lambda r: digest(["v9-pilot", r["id"]]))
        groups = []
        for r in rows:
            if all(r["profile"] != x["profile"] and r["script"] != x["script"] for x in groups):
                groups.append(r)
                if len(groups) == 2:
                    break
        bins = defaultdict(list)
        for r in rows:
            if all(r["profile"] != x["profile"] and r["script"] != x["script"] for x in groups):
                bins[r["script"]].append(r)
        eligible = [r for key in sorted(bins) for r in bins[key]]
        rank = {r["id"]: j for items in bins.values() for j, r in enumerate(items)}
        eligible.sort(key=lambda r: (rank[r["id"]], r["script"]))
        data["demo"] += eligible[:32]
        data["rl"] += groups
    guard(data)
    return data


def verified_split():
    rows = split()
    lut = {r["id"]: r for r in catalog.read()}
    for task in rows["demo"] + rows["rl"]:
        row = lut[task["id"]]
        require(
            row["private"] == task["private"] and row["ok"] and row["split"] == "train", "version"
        )
    verdict = json.loads((PARENT / "catalog/release/admission.json").read_bytes())
    require(
        not verdict["failures"] and verdict["count"] == 1008 and verdict["controls"] == 3024,
        "admission",
    )
    return rows


def publish(path, data):
    dataset.same(ROOT / path, data, True)


def build():
    sandbox.ROOT = ROOT
    policy.base()
    tok = replay.tokenizer()
    roster = verified_split()
    with Ledger(ROOT) as db:
        version = digest(roster)
        if db.get("roster") is None:
            db.start("roster", dict(split=version))
            db.finish("roster", roster)
        require(db.get("roster") == roster, "selection changed")
        todo = [
            (r["family"], r["index"]) for r in roster["demo"] if db.get("demo-" + r["id"]) is None
        ]
        for n, (j, payload, elapsed) in enumerate(catalog.stream(4, todo, demos.demonstrate), 1):
            task = f.get(*todo[j])
            k = "demo-" + task["id"]
            require(payload["id"] == task["id"], "worker identity")
            db.start(k, dict(private=digest(task)))
            db.finish(k, dict(**payload, elapsed=elapsed))
            if n % 16 == 0:
                print("Docker demonstrations", n, flush=True)
        encoded = []
        for r in roster["demo"]:
            t = f.get(r["family"], r["index"])
            encoded.extend(dataset.encode(t, db.get("demo-" + t["id"]), tok))
        require(len(encoded) == 960, "targets")
        info = dict(
            split=version,
            labels=digest(encoded),
            demos=96,
            commands=len(encoded),
            tokens=sum(len(x["label"]) for x in encoded),
            longest=max(len(x["prefix"]) for x in encoded),
            profiles=len({x["profile"] for x in roster["demo"]}),
            scripts=len({x["script"] for x in roster["demo"]}),
        )
        if db.get("inputs") is None:
            db.start("inputs", dict(data=version))
            db.finish("inputs", info)
        require(info == db.get("inputs"), "data drift")
        publish("targets.jsonl", "".join(raw(x) + "\n" for x in encoded).encode())
        publish("roster.json", (raw(roster) + "\n").encode())
        print(info, flush=True)


if __name__ == "__main__":
    build()
