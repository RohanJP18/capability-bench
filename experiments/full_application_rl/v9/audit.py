"""Reconstruct V9 records from sealed evidence. No generated action is executed."""

import json
import math
from collections import Counter
from statistics import mean

from .. import catalog, checks, dataset, evidence, pilot, replay, validation
from .. import policy as p
from ..core import digest, raw
from ..generation import factory as f
from ..replay import require
from . import evaluate, grammar, metrics, regrade, train, trial
from .prepare import ROOT, SEEDS


def decision(e, r, rng, slot, masked, tok):
    require(r["slot"] == slot and r["rng"] == rng, "packing")
    ids = r["label"]
    require(0 < len(ids) == r["generated"] <= e.left and 0 < len(r["prefix"]) <= p.WIDTH, "tokens")
    require(
        r["action"] == (r["response"] if r["complete"] else "")
        and (r["complete"] or len(ids) == e.left),
        "cap",
    )
    if tok is not None:
        require(
            r["complete"] == (tok.eos_token_id == ids[-1]) and tok.eos_token_id not in ids[:-1],
            "EOS",
        )
        require(tok.decode(ids, skip_special_tokens=True) == r["response"], "decode")
        require(p.observe(tok, e) == r["prefix"], "prefix")
        if masked:
            require(grammar.validate(tok, e.files, ids), "invalid masked token")


def outcome(t, e, ev, nop):
    if e.reason != "submitted":
        require(
            e.done
            and ev == dict(reward=None if e.reason == "infrastructure" else 0, reason=e.reason),
            "no submission",
        )
        return None
    require(ev["key"] == dataset.key(t, e.submit()), "grade identity")
    checks.grade(ev, len(t["cases"]))
    if ev.get("cases") is not None and nop is not None:
        return validation.changes(nop, ev["cases"])
    return None


def check_training_row(t, r, rng, slots, tok):
    require(r["split"] == t["split"] == "train", "training row")
    base = dict(r)
    if r["submitted"]:
        base["reward"] = None
    e, _ = replay.verify_episode(f.expose(t), base, rng, slots, tok)
    if r["submitted"]:
        require(r["reward"] == r["grade"]["reward"], "training reward")
        outcome(t, e, r["grade"], None)
    else:
        require("grade" not in r, "spurious grade")
    return e


def rebuild(db, cfg, item, tasks, tok):
    eps = [trial.Episode(f.expose(t), cfg["rng"], None, cfg["turns"]) for t in tasks]
    require(item["config"] == cfg and len(eps) == len(item["rows"]), "job match")
    pos = 0
    late = list(item["late"])
    last = 0
    for j in range(cfg["turns"]):
        active = trial.packs(eps)
        if not active:
            break
        for pack, (limit, indices) in enumerate(active):
            rng = cfg["rng"] + j * 8 + pack
            if pos >= len(item["stats"]):
                require(item["seconds"] >= cfg["seconds"], "early timeout")
                if late:
                    lost = late.pop(0)
                    require(
                        lost["turn"] == j
                        and lost["indices"] == indices
                        and cfg["seconds"] < lost["seconds"] <= item["seconds"],
                        "late sample",
                    )
                    for slot, (idx, r) in enumerate(zip(indices, lost["decisions"], strict=True)):
                        decision(eps[idx], r, rng, slot, cfg["grammar"], tok)
                trial.timeout(eps)
                break
            s = item["stats"][pos]
            require(
                (s["turn"], s["pack"], s["indices"], s["limit"]) == (j, pack, indices, limit),
                "pack schedule",
            )
            require(
                0 <= s["tools"]
                and 0 <= s["generation"]
                and last <= s["elapsed"] <= item["seconds"],
                "latency",
            )
            last = s["elapsed"]
            records = [item["rows"][idx]["trial"]["log"][j] for idx in indices]
            require(
                db.get(f"tick-{cfg['job']}-{j}-{pack}") == dict(timing=s, events=records),
                "checkpoint",
            )
            for slot, (idx, r) in enumerate(zip(indices, records, strict=True)):
                e = eps[idx]
                decision(e, r, rng, slot, cfg["grammar"], tok)
                replay.advance(e, r)
            pos += 1
    require(pos == len(item["stats"]) and not late, "extra events")
    for t, e, row in zip(tasks, eps, item["rows"], strict=True):
        rebuilt = pilot.record(e, cfg["job"] + "-" + t["id"])
        r = row["trial"]
        require(e.done and all(v == r[k] for k, v in rebuilt.items() if k != "log"), "terminal")
    return eps


def check_inputs(db, tok):
    s, entries = train.inputs(db)
    proof = []
    for r in s["demo"]:
        t = f.get(r["family"], r["index"])
        payload = db.get("demo-" + r["id"])
        evidence.config(db, "demo-" + r["id"], dict(private=digest(t)))
        proof.extend(dataset.encode(t, payload, tok))
    require(
        [(r["id"], j) for r in s["demo"] for j in range(1, 11)]
        == [(r["id"], r["turn"]) for r in entries],
        "target order",
    )
    if tok is not None:
        require(entries == proof, "teacher labels")
    cfg = train.freeze(db)
    start = db.get("training-lock")
    evidence.config(db, "training-lock", cfg)
    require(
        start["lock"] == digest(cfg)
        and json.loads((ROOT / "training-lock.json").read_bytes()) == dict(**start, config=cfg),
        "train lock",
    )
    return s, entries, start


def audit_seed(db, seed, s, entries, lock, tok):
    name = f"sft-{seed}"
    record = db.get(name)
    plan = train.plan(s, seed)
    evidence.config(db, name, json.loads(raw(dict(seed=seed, lock=lock, plan=plan))))
    info = record["stats"]
    require(len(info) == 96 and record["seconds"] > 0 and record["peak"] > 0, "train count")
    for batch, r in zip(train.old.observation_batch(plan, entries), info, strict=True):
        require(
            r["id"] == batch[0]["id"]
            and r["tokens"] == sum(len(x["label"]) for x in batch)
            and all(math.isfinite(r[k]) and r[k] >= 0 for k in ("norm", "loss")),
            "supervision",
        )
    require(
        record["sha"] == p.sha(ROOT / "adapters" / name / "adapter_model.safetensors"), "weights"
    )
    all_groups = []
    counts = []
    for j, meta in enumerate(s["rl"]):
        t = f.get(meta["family"], meta["index"])
        key = f"group-{seed}-{j}"
        data = db.get(key)
        rng = 430000 + seed * 1000 + 32 * j
        evidence.config(db, key, dict(task=t["id"], sha=record["sha"], rng=rng, lock=lock))
        all_groups.append(data)
        rows = data["group"]
        require(
            data["private"] == digest(t) and data["task"] == t["id"] and len(rows) == 4,
            "training group",
        )
        order = [[] for _ in rows]
        rounds = data["metrics"]["timing"]
        require(len(rounds) == max(len(r["log"]) for r in rows), "training turns")
        for k, m in enumerate(rounds):
            active = [idx for idx, r in enumerate(rows) if len(r["log"]) > k]
            require(len(active) == m["active"], "training active")
            for slot, idx in enumerate(active):
                order[idx].append(slot)
        for i, (r, slots) in enumerate(zip(rows, order, strict=True)):
            require(r["id"] == f"{key}-{i}" and r["policy"] == record["sha"], "sample id")
            if r["reason"] == "agent_deadline":
                require(len(slots) == len(rounds) and data["metrics"]["elapsed"] >= 300, "deadline")
            check_training_row(t, r, rng, slots, tok)
        counts.append(
            dict(
                task=t["id"],
                solved=sum(r["reward"] == 1 for r in rows),
                missing=sum(r["reward"] is None for r in rows),
                submitted=sum(r["submitted"] for r in rows),
                submitted_changed=sum(r["submitted"] and bool(r["changed"]) for r in rows),
                reason=Counter(r["reason"] for r in rows),
                seconds=data["metrics"]["elapsed"],
            )
        )
    result = db.get(f"decision-{seed}")
    evidence.config(db, f"decision-{seed}", dict(lock=lock, groups=digest(all_groups)))
    mixed = [j for j, g in enumerate(all_groups) if train.old.relative(g["group"]) is not None]
    passed = len(mixed) >= 2
    require(
        result["seed"] == seed
        and result["sft"] == record["sha"]
        and result["mixed"] == mixed
        and result["eligible"] == (mixed if passed else [])
        and ("relative" in result) == passed,
        "RL gate",
    )
    if passed:
        require(
            result["relative"]
            == p.sha(ROOT / "adapters" / f"relative-{seed}" / "adapter_model.safetensors")
            != record["sha"]
            and 0 < result["norm"] < math.inf,
            "relative adapter",
        )
    return dict(
        **result,
        groups=counts,
        peak=record["peak"],
        seconds=record["seconds"],
        loss_first12=mean(r["loss"] for r in info[:12]),
        loss_last12=mean(r["loss"] for r in info[-12:]),
        tokens=sum(r["tokens"] for r in info),
    )


def training_audit(db, tok):
    s, entries, start = check_inputs(db, tok)
    results = [audit_seed(db, i, s, entries, start["lock"], tok) for i in SEEDS]
    require(
        db.get("training-complete") == [db.get(f"decision-{i}") for i in SEEDS], "training complete"
    )
    require(len({r["sft"] for r in results}) == 3, "duplicate checkpoint")
    return results


def project(cfg, t, r, ev, transitions, seconds):
    key = cfg["phase"]
    if key == "dev":
        cell = f"dev {cfg['policy']} {cfg['turns']} " + ("masked" if cfg["grammar"] else "free")
    elif key == "test":
        cell = "test " + cfg["policy"]
    else:
        cell = f"clock {cfg['seconds']}"
    log = r["log"]
    status = [k["status"] for k in log]
    targets = {edit[0] for edit in t["edits"]}
    edited = {k["output"].split()[1].rstrip(".") for k in log if k["status"] == "edited"}
    echoes = 0
    for event in log:
        try:
            obj = json.loads(replay.normalize(event["action"]))
        except (ValueError, RecursionError):
            continue
        echoes += raw(obj) == raw(t["expected"][0])
    return dict(
        id=r["id"],
        cell=cell,
        phase=key,
        policy=cfg["policy"],
        task=t["id"],
        family=t["family"],
        reward=ev["reward"],
        terminal=r["reason"],
        result=ev["reason"],
        submitted=r["submitted"],
        submitted_changed=r["submitted"] and bool(r["changed"]),
        changed=r["changed"],
        reads=status.count("read"),
        edits=len(edited),
        edited=bool(edited),
        targets=len(edited & targets),
        turns=len(log),
        tokens=r["tokens"],
        commands=Counter(status),
        first_valid=bool(status) and status[0] in metrics.OK,
        **metrics.recovery(status),
        tests=sum(
            x["status"] == "executed" and replay.normalize(x["action"]).lower() == "test"
            for x in log
        ),
        caps=sum(not x["complete"] for x in log),
        echoes=echoes,
        case_changes=transitions,
        seconds=seconds,
        snapshot=r["snapshot"],
        trace=digest(r),
    )


def run(local=False):
    tok = None
    if local:
        p.base()
        tok = replay.tokenizer()
    with evidence.Archive(ROOT) as db:
        require(db.db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "sqlite")
        seals = {}
        for k, stamp in db.db.execute("SELECT name,seal FROM runs ORDER BY name"):
            db.get(k)
            seals[k] = stamp
        training = training_audit(db, tok)
        settings = evaluate.inputs(db)
        require(
            settings
            == db.get("eval-lock")
            == json.loads((ROOT / "evaluation-lock.json").read_bytes()),
            "evaluation inputs",
        )
        lut = {r["id"]: r for r in catalog.read()}
        rows = []
        times = []
        ticks = 0
        hashes = []
        for cfg in settings["jobs"]:
            k = cfg["job"]
            evidence.config(db, k, dict(lock=digest(settings), job=cfg))
            data = db.get(k)
            hashes.append(digest(data))
            ts = evaluate.tasks(cfg)
            eps = rebuild(db, cfg, data, ts, tok)
            ticks += len(data["stats"])
            times.append(
                dict(
                    job=k,
                    phase=cfg["phase"],
                    seconds=data["seconds"],
                    peak=data["peak"],
                    late=len(data["late"]),
                    late_tokens=sum(
                        x["generated"] for group in data["late"] for x in group["decisions"]
                    ),
                    late_caps=sum(
                        not x["complete"] for group in data["late"] for x in group["decisions"]
                    ),
                )
            )
            for e, t, row in zip(eps, ts, data["rows"], strict=True):
                r, ev = row["trial"], row["verdict"]
                require(row["task"] == t["id"] and row["link"] == digest([r, ev]), "vote")
                nop = [int(i not in lut[t["id"]]["fails"][7]) for i in range(len(t["cases"]))]
                trans = outcome(t, e, ev, nop)
                rows.append(project(cfg, t, r, ev, trans, data["seconds"]))
        require(
            db.get("evaluation-complete") == dict(jobs=len(hashes), results=digest(hashes)),
            "end lock",
        )
        require(
            sum(k.startswith("tick-") for k in seals) == ticks
            and len({r["id"] for r in rows}) == len(rows),
            "checkpoints",
        )
        require(
            sum(k.startswith("demo-") for k in seals) == 96
            and sum(k.startswith("group-") for k in seals) == 18,
            "jobs",
        )
        require(sum(k.startswith("eval-") for k in seals) == 1 + len(hashes), "evaluation count")
        proof = regrade.verify(db)
        require(proof == json.loads((ROOT / "rechecks.json").read_bytes()), "regrade export")
        end = db.db.execute(
            "SELECT finished FROM runs WHERE name='evaluation-complete'"
        ).fetchone()[0]
        limit = db.get("training-lock")["deadline"]
        require(end <= limit, "study cap")
        result = dict(
            rechecks=proof,
            inputs=db.get("inputs"),
            training=training,
            ledger=digest(seals),
            jobs=len(seals),
            elapsed=end - limit + 86400,
            batch_times=times,
            ticks=ticks,
            study=metrics.panel(rows),
        )
        dataset.same(ROOT / "outcomes.jsonl", "".join(raw(r) + "\n" for r in rows).encode(), local)
        dataset.same(
            ROOT / "analysis.json",
            (json.dumps(result, indent=2, sort_keys=True) + "\n").encode(),
            local,
        )
        print("verified", len(seals), "records", len(rows), "episodes", digest(seals), flush=True)
        return result


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("--local", action="store_true")
    run(cli.parse_args().local)
