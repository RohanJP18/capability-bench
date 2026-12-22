"""Prespecified paired summaries. Slot and seed repetitions are not new independent tasks."""

from collections import Counter
from statistics import mean, median

from ..replay import require

OK = {"listed", "searched", "diff", "read", "edited", "submitted", "executed"}


def recovery(status):
    pairs = [b for a, b in zip(status, status[1:], strict=False) if a == "invalid"]
    hits = sum(k in OK for k in pairs)
    return dict(after_error=len(pairs), recovered=hits, ever_recovered=bool(hits))


def summary(rows):
    n = len(rows)
    require(n > 0, "empty")
    valid = [r for r in rows if r["reward"] is not None]
    c = sum(r["reward"] for r in valid)
    missing = n - len(valid)
    total = Counter()
    for r in rows:
        total.update(r["commands"])
    turns = sum(r["turns"] for r in rows)

    def pos(field):
        return sum(bool(r[field]) for r in rows)

    def count(field):
        return sum(r[field] for r in rows)

    panels = [r["case_changes"] for r in rows if r.get("case_changes") is not None]
    return dict(
        issued=n,
        panels=len(panels),
        cases={
            k: sum(t[k] for t in panels) for k in ("repairs", "regressions", "intact", "unresolved")
        },
        scored=len(valid),
        nulls=missing,
        solved=c,
        pass1=c / len(valid) if valid else None,
        bounds=[c / n, (c + missing) / n],
        submitted=pos("submitted"),
        submitted_changed=pos("submitted_changed"),
        submitted_changed_scored=sum(r["submitted_changed"] for r in valid),
        first_valid=pos("first_valid"),
        read=pos("reads"),
        edited=pos("edits"),
        targeted=pos("targets"),
        public_test=pos("tests"),
        recovered_episodes=pos("ever_recovered"),
        invalid=total["invalid"],
        invalid_share=total["invalid"] / turns if turns else None,
        terminal=Counter(r["terminal"] for r in rows),
        results=Counter(r["result"] for r in rows),
        actions=turns,
        commands=dict(total),
        tokens=count("tokens"),
        caps=count("caps"),
        recovery_opportunities=count("after_error"),
        recoveries=count("recovered"),
        median_turns=median(r["turns"] for r in rows),
    )


def diff(a, b, field):
    def index(rows):
        return {
            (r["family"], r["task"]): int(r[field]) if r[field] is not None else None for r in rows
        }

    x, y = index(a), index(b)
    require(len(x) == len(a) == len(b) > 0 and x.keys() == y.keys(), "unpaired")
    pieces = {}
    all_d = []
    for family in sorted({k for k, _ in x}):
        pairs = [(x[k], y[k]) for k in x if k[0] == family]
        d = [i - j for i, j in pairs if i is not None and j is not None]
        all_d.extend(d)
        lows = [(i or 0) - (1 if j is None else j) for i, j in pairs]
        highs = [(1 if i is None else i) - (j or 0) for i, j in pairs]
        pieces[family] = dict(
            n=len(d),
            wins=d.count(1),
            losses=d.count(-1),
            ties=d.count(0),
            delta=mean(d) if d else None,
            bounds=[mean(lows), mean(highs)],
        )
    dx = [r["delta"] for r in pieces.values()]
    return dict(
        n=len(all_d),
        wins=all_d.count(1),
        losses=all_d.count(-1),
        ties=all_d.count(0),
        delta=mean(dx) if None not in dx else None,
        by_family=pieces,
        bounds=[mean(r["bounds"][j] for r in pieces.values()) for j in range(2)],
    )


def comparison(a, b):
    return {
        field: diff(a, b, field)
        for field in (
            "submitted_changed",
            "submitted",
            "reward",
            "first_valid",
            "ever_recovered",
            "edited",
        )
    }


def panel(rows):
    def arm(k):
        return [r for r in rows if r["cell"] == k]

    def sub(k, v):
        return [r for r in rows if r[k] == v]

    cells = {k: summary(arm(k)) for k in sorted({r["cell"] for r in rows})}
    compare = {}
    for seed in (17, 29, 43):
        fresh = f"sft-{seed}"
        compare[f"test {fresh} minus base"] = comparison(arm("test " + fresh), arm("test base"))
        if "test relative-" + str(seed) in cells:
            compare[f"test relative-{seed} minus SFT"] = comparison(
                arm(f"test relative-{seed}"), arm("test " + fresh)
            )
    for policy in ("base", "sft-17", "sft-29", "sft-43"):

        def dev(turns, mask, *, a=policy):
            return arm(f"dev {a} {turns} {mask}")

        for horizon in (12, 24):
            compare[f"grammar {policy} {horizon}"] = comparison(
                dev(horizon, "masked"), dev(horizon, "free")
            )
        for mode in ("free", "masked"):
            compare[f"horizon {policy} {mode}"] = comparison(dev(24, mode), dev(12, mode))
    for seconds in (600, 1200):
        compare[f"clock {seconds} minus 300"] = comparison(
            arm(f"clock {seconds}"), arm("clock 300")
        )
    variation = {}
    for field in ("submitted_changed", "reward", "edited"):
        values = [compare[f"test sft-{i} minus base"][field]["delta"] for i in (17, 29, 43)]
        variation[field] = dict(deltas=values)
        if None not in values:
            variation[field].update(low=min(values), high=max(values), mean=mean(values))
    return dict(
        episodes=len(rows),
        seed_variation=variation,
        cells=cells,
        paired=compare,
        summary={k: summary(sub("phase", k)) for k in ("dev", "clock", "test")},
        test_families={
            k: {
                family: summary([r for r in arm(k) if r["family"] == family])
                for family in ("workflow", "cache")
            }
            for k in cells
            if k.startswith("test ")
        },
    )
