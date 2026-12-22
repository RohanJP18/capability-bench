"""Paired expert trajectories with identical loss-bearing commands."""

import itertools
import json
from collections import defaultdict
from pathlib import Path

from .. import catalog, dataset, demos, policy, replay, runtime, sandbox
from ..core import ROOT as PARENT
from ..core import digest, raw
from ..generation import factory as f
from ..replay import require
from ..store import Ledger
from ..v9.trial import Episode

ROOT = PARENT / "v10"
SPEC = Path("specs/005-recovery-training/protocol.md")
ARMS = ("clean", "recovery")
FAMILIES = ("scheduling", "reconciliation", "pipeline")
SEEDS = (17, 29, 43)
ORDERS = tuple(itertools.permutations(range(3)))


def plan(t, item, arm):
    require(t["family"] in FAMILIES and t["split"] == "train" and arm in ARMS, "training only")
    require(
        item["id"] == t["id"]
        and sorted(item["order"]) == [0, 1, 2]
        and item["mode"] in ("noop", "exit"),
        "script",
    )
    script = demos.plan(t)
    out = [(x, True) for x in script[:2]]
    for j, k in enumerate(item["order"]):
        read, edit = script[2 + 2 * k : 4 + 2 * k]
        if j == 2:
            # Match the number of turns and target tokens. The model never learns
            # to predict the injected action. Feedback remains visible in context.
            bad = t["edits"][k][2].strip()
            fault = " ".join(
                edit.split(" ", 3)[:3] + [bad + (")" if item["mode"] == "exit" else "")]
            )
            out.extend([(read, False), ("diff" if arm == "clean" else fault, False)])
            if item["mode"] == "exit":
                out.append(("test", False))
        out.extend([(read, True), (edit, True)])
    return out + [(x, True) for x in script[-2:]]


def select():
    manifest = {x["id"]: x for x in catalog.read()}
    result = []
    for fam in FAMILIES:
        bins = defaultdict(list)
        for idx in range(f.COUNT):
            task = f.get(fam, idx)
            bins[digest(demos.plan(task))].append(task)
        ranks = []
        for key, bucket in bins.items():
            for j, t in enumerate(sorted(bucket, key=lambda t: digest(["v10", t["id"]]))):
                ranks.append((j, key, t))
        for i, (j, key, t) in enumerate(sorted(ranks)[:32]):
            item = dict(
                family=fam,
                index=t["index"],
                id=t["id"],
                private=digest(t),
                order=list(ORDERS[(j + int(key[:4], 16)) % 6]),
                canonical=key,
                profile=digest(t["edits"]),
                mode="exit" if i % 2 else "noop",
            )
            row = manifest[t["id"]]
            require(
                row["ok"] and row["split"] == "train" and row["private"] == item["private"],
                "admission",
            )
            item["script"] = digest([a for a, learn in plan(t, item, "clean") if learn])
            result.append(item)
    require(len(result) == len({i["id"] for i in result}) == 96, "coverage")
    return result


def accepted(j, arm, item, r):
    if j == 7:
        if arm == "clean":
            return r["status"] == "diff"
        if item["mode"] == "noop":
            return r["status"] == "invalid" and r["output"] == "no change"
        return r["status"] == "edited"
    if j == 8 and item["mode"] == "exit" and arm == "recovery":
        return r["status"] == "candidate_exit" and "SyntaxError" in r["output"]
    return r["status"] in {"read", "edited", "executed", "submitted"}


def demonstrate(job):
    item, arm = job
    t = f.get(item["family"], item["index"])
    e = Episode(f.expose(t), 8257, sandbox.execute, 24)
    for j, (action, _) in enumerate(plan(t, item, arm)):
        require(
            accepted(j, arm, item, e.step(action)),
            f"bad intervention {item['id']} {arm} turn {j + 1}",
        )
    require(e.submit() == t["files"], "wrong reconstruction")
    grade = runtime.grade(e.submit(), t["cases"], t["expected"])
    require(grade["reward"] == 1, "expert failed")
    return dict(id=item["id"], arm=arm, log=e.log, grade=grade, public=digest(vars(e.start)))


def encode(item, arm, r, tok):
    t = f.get(item["family"], item["index"])
    e = Episode(f.expose(t), 8257, None, 24)
    require(
        r["id"] == t["id"]
        and r["arm"] == arm
        and r["public"] == digest(vars(e.start))
        and digest(t) == item["private"],
        "expert ID",
    )
    rows = []
    for j, ((act, learn), event) in enumerate(zip(plan(t, item, arm), r["log"], strict=True)):
        require(
            event["action"] == act and event["generated"] == 0 and accepted(j, arm, item, event),
            "script mismatch",
        )
        if learn and tok is not None:
            prefix = policy.observe(tok, e)
            label = tok.encode(act, add_special_tokens=False) + [tok.eos_token_id]
            require(
                len(label) <= policy.PER_TURN
                and tok.decode(label, skip_special_tokens=True) == act,
                "label overflow",
            )
            rows.append(dict(id=t["id"], turn=len(rows) + 1, prefix=prefix, label=label))
        replay.advance(e, event)
    g = r["grade"]
    require(
        e.submit() == t["files"]
        and g["key"] == dataset.key(t, e.submit())
        and g["reward"] == 1
        and g["cases"] == [1] * len(t["cases"]),
        "grade mismatch",
    )
    return rows


def parity(clean, recovery):
    for x, y in zip(clean, recovery, strict=True):
        require(all(x[k] == y[k] for k in ("id", "turn", "label")), "unequal labels")
        for a in (x, y):
            require(
                set(a) == {"id", "turn", "prefix", "label"}
                and 0 < len(a["label"]) <= 170
                and 0 < len(a["prefix"]) <= 4096,
                "bounds",
            )
    require(len(clean) == 960, "target count")


def name(item, arm):
    return "expert-" + arm + "-" + item["id"]


def targets(arm):
    return ROOT / (arm + ".jsonl")


def verify(db, tok=None, write=False):
    roster = select()
    require(db.get("roster") == roster, "split")
    data = {}
    for arm in ARMS:
        path = targets(arm)
        records = []
        for item in roster:
            records.extend(encode(item, arm, db.get(name(item, arm)), tok))
        if tok is None:
            records = [json.loads(line) for line in path.read_bytes().splitlines()]
        require(
            [(x["id"], x["turn"]) for x in records]
            == [(i["id"], j) for i in roster for j in range(1, 11)],
            "order",
        )
        dataset.same(path, "".join(raw(r) + "\n" for r in records).encode(), write)
        data[arm] = records
    parity(*[data[a] for a in ARMS])
    info = dict(
        roster=digest(roster),
        targets={a: digest(v) for a, v in data.items()},
        tokens=sum(len(x["label"]) for x in data["clean"]),
        longest={a: max(len(x["prefix"]) for x in v) for a, v in data.items()},
        prefixes={a: sum(len(x["prefix"]) for x in v) for a, v in data.items()},
        distinct={k: len({i[k] for i in roster}) for k in ("script", "profile", "canonical")},
    )
    if write and not db.get("inputs"):
        db.start("inputs", dict(roster=digest(roster)))
        db.finish("inputs", info)
    require(info == db.get("inputs"), "training data changed")
    dataset.same(ROOT / "inputs.json", (raw(info) + "\n").encode(), write)
    return roster, data


def run():
    sandbox.ROOT = ROOT
    policy.base()
    tok = replay.tokenizer()
    roster = select()
    with Ledger(ROOT) as db:
        if not db.get("roster"):
            db.start("roster", dict(split=digest(roster)))
            db.finish("roster", roster)
        require(db.get("roster") == roster, "roster")
        todo = [(i, a) for i in roster for a in ARMS if db.get(name(i, a)) is None]
        for n, (idx, rec, elapsed) in enumerate(catalog.stream(4, todo, demonstrate), 1):
            i, a = todo[idx]
            key = name(i, a)
            require(rec["id"] == i["id"] and rec["arm"] == a, "worker")
            db.start(key, dict(task=i["private"], arm=a))
            db.finish(key, dict(**rec, elapsed=elapsed))
            if n % 24 == 0:
                print(n, "expert programs graded", flush=True)
        verify(db, tok, True)
        print(db.get("inputs"), flush=True)


if __name__ == "__main__":
    run()
