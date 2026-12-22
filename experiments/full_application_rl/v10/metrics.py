"""Outcome definitions for the V10 paired experiment."""

import random
from collections import Counter
from statistics import mean, median

from ..replay import normalize, require
from ..v9 import metrics as v9
from .curriculum import ARMS, SEEDS
from .quality import COUNT, FAMILIES

PANELS = ("fresh", "challenge")
FIELDS = (
    "reward",
    "submitted_changed",
    "submitted",
    "edited",
    "targeted",
    "restored",
    "repeated",
    "process_error",
    "first_valid",
)


def project(cfg, t, r, vote, initial, case_changes, late=None):
    late_tokens = late["generated"] if late else 0
    late_caps = int(late is not None and not late["complete"])
    require(r["tokens"] + late_tokens <= 2040, "token accounting")
    log = r["log"]
    status = [e["status"] for e in log]
    commands = [normalize(x["action"]) for x in log]
    test = [j for j, c in enumerate(commands) if c.lower() == "test"]
    failure = [j for j in test if status[j] == "candidate_exit"]
    success = [j for j in test if status[j] == "executed"]
    injected = cfg["panel"] == "challenge"
    first = -1 if injected else min(failure, default=None)
    restored = first is not None and any(j > first for j in success)
    after = [] if first is None else [k for k in success if k > first]
    noops = sum(
        s == "invalid" and e["output"] == "no change" for s, e in zip(status, log, strict=True)
    )
    repeats = sum(
        status[i - 1] == status[i] == "invalid"
        and bool(commands[i])
        and commands[i] == commands[i - 1]
        for i in range(1, len(log))
    )
    edited = {x["output"].split()[1].rstrip(".") for x in log if x["status"] == "edited"}
    targets = {z[0] for z in t["edits"]}
    arm, seed = cfg["policy"].split("-")
    diff = r["snapshot"] != initial
    return dict(
        id=r["id"],
        job=cfg["job"],
        panel=cfg["panel"],
        policy=cfg["policy"],
        arm=arm,
        seed=int(seed),
        task=t["id"],
        family=t["family"],
        reward=vote["reward"],
        terminal=r["reason"],
        result=vote["reason"],
        turns=len(log),
        tokens=r["tokens"],
        late_tokens=late_tokens,
        late_caps=late_caps,
        generated=r["tokens"] + late_tokens,
        incomplete=sum(not x["complete"] for x in log) + late_caps,
        caps=sum(not x["complete"] for x in log),
        submitted=r["submitted"],
        diff_starter=bool(r["changed"]),
        diff_supplied=diff,
        submitted_changed=r["submitted"] and diff,
        edited=bool(edited),
        targeted=bool(edited & targets),
        targets=len(edited & targets),
        edited_files=sorted(edited),
        first_valid=bool(status) and status[0] in v9.OK,
        commands=dict(Counter(status)),
        tests=len(test),
        public_runs=len(success),
        process_error=bool(failure),
        first_error_turn=(failure[0] + 1 if failure else None),
        exposed=first is not None,
        restored=restored,
        first_restoration=(after[0] + 1 if after else None),
        reread_after_error=first is not None and "read" in status[first + 1 :],
        retested_after_error=first is not None and any(k > first for k in test),
        edited_after_error=first is not None and "edited" in status[first + 1 :],
        noops=noops,
        consecutive_invalid_repeats=repeats,
        repeated=bool(repeats),
        case_changes=case_changes,
        **v9.recovery(status),
    )


def summary(rows):
    require(bool(rows), "empty cohort")

    def count(field):
        return sum(r[field] for r in rows)

    cmds = Counter()
    changes = Counter()
    for r in rows:
        cmds.update(r["commands"])
        changes.update(r["case_changes"] or {})
    rewards = Counter(r["reward"] for r in rows)
    n = len(rows)
    c = rewards[1]
    miss = rewards[None]
    require(c + miss + rewards[0] == n, "non-binary outcome")
    fields = (
        "tokens",
        "late_tokens",
        "late_caps",
        "generated",
        "incomplete",
        "turns",
        "caps",
        "exposed",
        "restored",
        "noops",
        "consecutive_invalid_repeats",
        "after_error",
        "recovered",
        "reread_after_error",
        "edited_after_error",
        "retested_after_error",
        "diff_starter",
        "diff_supplied",
        "targeted",
        "first_valid",
        "edited",
        "submitted",
        "submitted_changed",
        "repeated",
        "process_error",
    )
    return dict(
        issued=n,
        scored=n - miss,
        solved=c,
        nulls=miss,
        pass1=c / (n - miss) if n > miss else None,
        bounds=[c / n, (c + miss) / n],
        terminal=dict(Counter(r["terminal"] for r in rows)),
        result=dict(Counter(r["result"] for r in rows)),
        commands=dict(cmds),
        panels=sum(r["case_changes"] is not None for r in rows),
        cases=dict(changes),
        public_test=sum(bool(r["tests"]) for r in rows),
        median_turns=median(r["turns"] for r in rows),
        restore_rate=count("restored") / count("exposed") if count("exposed") else None,
        **{k: count(k) for k in fields},
    )


def cluster(rows, field):
    # Keep all three paired seeds for an issue together, resampling within family.
    by = {(r["arm"], r["seed"], r["task"]): r[field] for r in rows}
    ids = [(fam, f"{fam}-{j:03d}") for fam in FAMILIES for j in range(COUNT)]
    require(
        len(by) == len(rows)
        and by.keys() == {(a, s, t) for _, t in ids for s in SEEDS for a in ARMS},
        "unpaired bootstrap",
    )
    if None in by.values():
        return dict(mean=None, n_tasks=len(ids), interval=None, reason="missing data")
    groups = {fam: [] for fam in FAMILIES}
    for fam, t in ids:
        groups[fam].append(sum(int(by["recovery", s, t]) - int(by["clean", s, t]) for s in SEEDS))
    center = mean(mean(g) for g in groups.values()) / len(SEEDS)
    if all(len(set(g)) == 1 for g in groups.values()):
        return dict(
            mean=center,
            n_tasks=len(ids),
            interval=None,
            reason="no observed within-family variation",
        )
    rng = random.Random(101029)
    draws = sorted(
        sum(sum(rng.choices(g, k=COUNT)) for g in groups.values()) / (len(ids) * len(SEEDS))
        for _ in range(5000)
    )
    return dict(mean=center, n_tasks=len(ids), interval=[draws[124], draws[4874]], resamples=5000)


def paired(panel):
    pairs = {}
    for seed in SEEDS:
        a, b = (
            [r for r in panel if r["arm"] == arm and r["seed"] == seed]
            for arm in ("recovery", "clean")
        )
        pairs[str(seed)] = {k: v9.diff(a, b, k) for k in FIELDS}
    result = {}
    for field in FIELDS:
        ds = [v[field]["delta"] for v in pairs.values()]
        result[field] = dict(
            deltas=ds,
            mean=mean(ds) if None not in ds else None,
            bounds=[mean(v[field]["bounds"][j] for v in pairs.values()) for j in (0, 1)],
            bootstrap=cluster(panel, field),
        )
    return dict(by_seed=pairs, estimates=result)


def panel(rows):
    require(len(rows) == 288 and len({r["id"] for r in rows}) == 288, "episode count")
    results = {}
    for key in PANELS:
        current = [r for r in rows if r["panel"] == key]
        comparison = paired(current)
        stats = {}
        for arm in ARMS:
            data = [r for r in current if r["arm"] == arm]
            stats[arm] = dict(
                total=summary(data),
                by_family={f: summary([r for r in data if r["family"] == f]) for f in FAMILIES},
                by_seed={str(s): summary([r for r in data if r["seed"] == s]) for s in SEEDS},
                by_seed_family={
                    str(s): {
                        f: summary([r for r in data if r["seed"] == s and r["family"] == f])
                        for f in FAMILIES
                    }
                    for s in SEEDS
                },
            )
        results[key] = dict(arms=stats, comparison=comparison)
    return results
