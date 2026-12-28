"""H8 private trial plans and evidence replay. No execution, persistence or trust roots.

Callers must resolve immutable artifact digests, supply the verified admission
records and reserve resources transactionally. A split decision scores agent
evidence only. It cannot establish generation, isolation or campaign DoD.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from math import lcm
from random import Random

from . import Reject, encode, h8_cost, key, require, valid_id
from .h5_study import POLICY
from .h8_select import check_roster, validate_task

NS = 10**9
BUDGET_NS = 1800 * NS
PHASES = ("pilot", "calibration", "confirmation")
BINDINGS = (
    "campaign",
    "sources",
    "confirmation",
    "exposures",
    "generator",
    "dirty_tree",
    "protocol",
    "runner",
    "permissions",
    "environment",
    "hardware",
    "rule",
    "analysis",
    "limits",
)


def _positive(x):
    return type(x) is int and x > 0


def _tie(seed, name):
    return key("h8/v1/pilot", [seed, name])


def _matches(high, ordinary, limit, seed):
    """Minimum sum of max/min byte ratios for each attainable cardinality.

    Ratio is exp(abs(log size difference)), convex in that difference. Crossing
    matches cannot improve cost. DP over sorted prefixes needs only two rows.
    """

    def order(t):
        return t["source_bytes"], _tie(seed, t["id"])

    high.sort(key=order)
    ordinary.sort(key=order)
    previous = [{0: (0, ())} for _ in range(len(ordinary) + 1)]
    for a in high:
        row = [{0: (0, ())}]
        for j, b in enumerate(ordinary):
            lo, hi = sorted([a["source_bytes"], b["source_bytes"]])
            ratio = Fraction(hi, lo)
            pair = (_tie(seed, [a["id"], b["id"]]), a["id"], b["id"])
            best = dict(previous[j + 1])
            for count, option in row[-1].items():
                best[count] = min(best.get(count, option), option)
            for count, (cost, pairs) in previous[j].items():
                if count < limit:
                    option = (cost + ratio, pairs + (pair,))
                    best[count + 1] = min(best.get(count + 1, option), option)
            row.append(best)
        previous = row
    return previous[-1]


def match_pilot(pool, policy):
    """Pair one canonical development candidate per lineage without replacement."""
    require(
        type(pool) is list and type(policy) is dict and type(policy.get("seed")) is int,
        "invalid pilot policy",
    )
    seed = policy["seed"]
    groups = defaultdict(lambda: ([], []))
    lookup, lineages = {}, set()
    for t in pool:
        high = validate_task(t)
        require(t["id"] not in lookup and t["lineage"] not in lineages, "duplicate pilot lineage")
        lookup[t["id"]] = t
        lineages.add(t["lineage"])
        if t["phase"] not in ("development", "pilot") or t.get("exposed"):
            continue
        for arm in ("B", "D"):
            if arm in t["arms"]:
                require(_positive(t.get("source_bytes")), "missing public source size")
                groups[arm, t["family"], t["mechanism"]][int(not high)].append(t)
    tasks, shortfall = [], {}
    for arm, count in (("B", 8), ("D", 2)):
        best = {0: (0, ())}
        for group, (high, ordinary) in sorted(groups.items()):
            if group[0] != arm or not high or not ordinary:
                continue
            local = _matches(high, ordinary, count, seed)
            merged = {}
            for k, (cost, pairs) in best.items():
                for n, (extra, new) in local.items():
                    if k + n <= count:
                        option = (cost + extra, tuple(sorted(pairs + new)))
                        merged[k + n] = min(merged.get(k + n, option), option)
            best = merged
        if count not in best:
            shortfall[arm] = count - max(best)
            continue
        for _, a, b in best[count][1]:
            pair = len(tasks) // 2 + 1
            for name in sorted([a, b], key=lambda x: _tie(seed, x)):
                tasks.append(
                    lookup[name]
                    | dict(
                        pair=pair, group="high" if name == a else "ordinary", arm=arm, phase="pilot"
                    )
                )
    return dict(
        status="infeasible" if shortfall else "selected",
        phase="pilot",
        seed=seed,
        tasks=[] if shortfall else tasks,
        shortfall=shortfall,
    )


def _check_pilot(tasks, seed):
    require(
        len(tasks) == 20 and all(len({t[k] for t in tasks}) == 20 for k in ("id", "lineage")),
        "overlapping or missing pilot pair",
    )
    for i in range(0, 20, 2):
        a, b = tasks[i : i + 2]
        require(
            a["family"] == b["family"]
            and a["mechanism"] == b["mechanism"]
            and {a["group"], b["group"]} == {"high", "ordinary"}
            and _tie(seed, a["id"]) < _tie(seed, b["id"]),
            "unmatched pilot",
        )
        for t in (a, b):
            require(
                validate_task(t) == (t["group"] == "high")
                and t["phase"] == "pilot"
                and not t.get("exposed")
                and _positive(t.get("source_bytes"))
                and t["arm"] == ("B" if i < 16 else "D")
                and t["arm"] in t["arms"]
                and type(t["pair"]) is int
                and t["pair"] == i // 2 + 1,
                "invalid pilot pair",
            )


def _validate_steps(t, bindings):
    n = t["stages"] if t["arm"] in ("C", "E") else 1
    steps = t.get("steps")
    require(
        valid_id(t.get("starter"))
        and valid_id(t.get("reference"))
        and t["starter"] != t["reference"]
        and type(steps) is list
        and len(steps) == n,
        "missing source or step binding",
    )
    seen, requests = set(), set()
    for step in steps:
        checks = step.get("checks")
        require(
            valid_id(step.get("request"))
            and step["request"] not in requests
            and type(checks) is list
            and all(type(k) is str and k.strip() for k in checks)
            and len(set(checks)) == len(checks)
            and seen < set(checks),
            "missing cumulative checks or request",
        )
        requests.add(step["request"])
        seen = set(checks)
    require(set(t["proof"]["requirements"]) <= seen, "ungraded requirement")
    cost = t.get("cost")
    if t["arm"] not in ("D", "E"):
        require(cost is None, "unexpected cost gate")
        return dict(cost_id=None, workload=None)
    require(
        type(cost) is dict and cost.keys() == {"history", "workloads", "samples"},
        "missing raw cost profile",
    )
    result = h8_cost.profile(**cost)
    require(
        result["starter"] == t["starter"]
        and result["presentation"] == t["arm"]
        and result["stages"] == n
        and result["speed"] == t["proof"]["speed"]
        and cost["history"]["expert"] == t["reference"]
        and cost["history"]["environment"]["hardware"] == bindings["hardware"]
        and cost["workloads"]["invariants"].keys() == seen,
        "changed timing proof",
    )
    return dict(
        cost_id=key("h8/v1/cost", cost),
        workload=result["workload"],
        cost_rule=result["rule"],
        cells=result["cells"],
    )


def _provenance(tasks):
    origins, proofs = {}, set()
    for t in tasks:
        origin, family = t.get("origin", t["family"]), t["family"]
        require(
            type(origin) is str and origin.strip() and origins.setdefault(origin, family) == family,
            "split origin",
        )
        _unique(proofs, t["proof"]["controls"])


def _control_nonces(tasks, seen):
    for t in tasks:
        if "cost" not in t:
            continue
        samples = t["cost"]["samples"]
        for row in samples["profile"] + samples["admission"]:
            _unique(seen, row["nonce"])
        if "staged" in samples["controls"]:
            witnesses = samples["controls"]["staged"]["witnesses"]
            for row in witnesses["runs"] + witnesses["endpoints"]:
                _unique(seen, row["nonce"])


def plan_draws(manifest):
    """Compile and bind the complete ordered roster. This does not authorize dispatch."""
    phase, seed = manifest.get("phase"), manifest.get("seed")
    tasks, bindings = manifest.get("tasks"), manifest.get("bindings")
    require(phase in PHASES and type(seed) is int and type(tasks) is list, "invalid manifest")
    require(manifest.get("policy") == POLICY, "wrong solver policy")
    require(
        type(bindings) is dict and all(valid_id(bindings.get(k)) for k in BINDINGS),
        "incomplete campaign bindings",
    )
    if phase == "pilot":
        _check_pilot(tasks, seed)
    else:
        check_roster(tasks, phase)
    _provenance(tasks)
    frozen = key("h8/v1/manifest", manifest)
    slots = []
    for pos, t in enumerate(tasks, 1):
        profile = _validate_steps(t, bindings)
        for draw in range(1, 4 if phase == "pilot" else 6):
            slot = dict(
                id=key("h8/v1/draw", [frozen, pos, draw]),
                manifest=frozen,
                phase=phase,
                split="development" if phase == "pilot" else phase,
                position=pos,
                task=t["id"],
                arm=t["arm"],
                draw=draw,
                stages=len(t["steps"]),
                budget_ns=BUDGET_NS,
                bindings=bindings,
            )
            slots.append(slot | {k: t[k] for k in ("starter", "reference", "steps")} | profile)
    _control_nonces(tasks, set())
    return slots


def workload(manifest):
    slots = plan_draws(manifest)
    processes = sum(s["stages"] for s in slots)
    return dict(
        draws=len(slots),
        processes=processes,
        grades=2 * processes,
        active_ns=BUDGET_NS * len(slots),
    )


def admit(manifest, resources, previous=None):
    """Check estimates against measured availability and explicit authorization.

    previous is a chronological list of earlier raw ledgers. The caller still
    needs to reserve capacities, verify dependencies and enforce exclusive timing.
    """
    work = workload(manifest)
    demand, supply = resources.get("required", {}), resources.get("available", {})
    require(type(demand) is dict and type(supply) is dict, "invalid resources")
    deficits = {}
    needed = {k: demand.get(k) for k in ("bytes", "wall_ns", "tokens", "cost_micros", "workers")}
    needed.update(
        free_bytes=needed["bytes"], **{k: work[k] for k in ("processes", "grades", "active_ns")}
    )
    for k, required in needed.items():
        available = supply.get(k)
        if (
            type(required) is not int
            or required < int(k != "cost_micros")
            or type(available) is not int
        ):
            deficits[k] = "unknown"
        elif available < required:
            deficits[k] = required - available
    if not deficits and needed["wall_ns"] * needed["workers"] < work["active_ns"]:
        deficits["wall_ns"] = "insufficient worker time"
    deps = resources.get("dependencies")
    if not (type(deps) is list and deps and all(map(valid_id, deps))):
        deficits["dependencies"] = "unverified"
    if not valid_id(resources.get("authorization")):
        deficits["authorization"] = "missing"
    if resources.get("isolated_timing") is not True:
        deficits["timing"] = "no exclusive worker"
    if not _ready(manifest, previous or []) or (previous and not replay(previous)["passed"]):
        deficits["previous"] = "missing or failed phase"
    return dict(admitted=not deficits, deficits=deficits, workload=work)


def _ready(manifest, previous):
    if len(previous) != PHASES.index(manifest["phase"]):
        return False
    prior = [ledger["manifest"] for ledger in previous]
    if any(m["phase"] != PHASES[i] for i, m in enumerate(prior)):
        return False
    _provenance([t for m in [*prior, manifest] for t in m["tasks"]])
    for old in prior:
        for k in ("campaign", "confirmation"):
            require(old["bindings"][k] == manifest["bindings"][k], "different campaign")
        for field in ("id", "lineage"):
            require(
                {t[field] for t in old["tasks"]}.isdisjoint(t[field] for t in manifest["tasks"]),
                "exposed task",
            )
        if manifest["phase"] == "confirmation":
            require(
                {t["family"] for t in old["tasks"]}.isdisjoint(
                    t["family"] for t in manifest["tasks"]
                ),
                "exposed family",
            )
    if manifest["phase"] == "confirmation":
        locked = prior[-1]
        require(
            locked["bindings"] == manifest["bindings"] and locked["seed"] == manifest["seed"],
            "changed frozen policy",
        )
        check_roster(manifest["tasks"], "confirmation", {t["mechanism"] for t in locked["tasks"]})
    return True


SCORABLE = ("success", "semantic", "efficiency")
UNSCORABLE = (
    "timeout",
    "missing",
    "infrastructure",
    "invalid",
    "ambiguous",
    "reference",
    "changed_suite",
    "flaky",
    "disagreement",
    "unstable",
    "interrupted",
)


def grade_requests(submission):
    """Build both private physical requests for {slot, stage, after} (tree digest)."""
    slot, stage = submission["slot"], submission["stage"]
    require(
        _positive(stage) and stage <= slot["stages"] and valid_id(submission["after"]),
        "invalid submission",
    )
    if stage == slot["stages"] and slot["cost_id"]:
        return h8_cost.grade_requests(**_cost_submission(submission))
    bindings = slot["bindings"]
    req = {k: slot[k] for k in ("phase", "split", "task", "arm", "draw", "reference")}
    req.update(
        slot=slot["id"],
        stage=stage,
        submitted=submission["after"],
        environment=bindings["environment"],
        rule=bindings["rule"],
        workload=slot["workload"] if stage == slot["stages"] else None,
        checks=slot["steps"][stage - 1]["checks"],
        purpose="submission",
    )
    return [req | dict(ordinal=i) for i in (1, 2)]


def reference_request(request):
    """Separate health check on the frozen reference for this grade."""
    return request | dict(
        submitted=request["reference"], purpose="reference", grade=key("h8/v1/grade", request)
    )


def _unique(seen, nonce):
    require(valid_id(nonce) and nonce not in seen, "missing or reused physical identity")
    seen.add(nonce)


def _ratio(x):
    return [x.numerator, x.denominator]


def _cost_submission(submission):
    slot, cost = submission["slot"], submission.get("cost")
    require(key("h8/v1/cost", cost) == slot["cost_id"], "changed cost inputs")
    identity = {k: slot[k] for k in ("phase", "split", "task", "draw")}
    identity.update(
        slot=slot["id"],
        presentation=slot["arm"],
        stage=submission["stage"],
        tree=submission["after"],
        rule=slot["cost_rule"],
    )
    return cost | dict(submission=identity)


def _cost_grade(submission, receipts, seen):
    raw, elapsed = [], 0
    for row in receipts:
        _unique(seen, row["nonce"])
        require(type(row.get("elapsed_ns")) is int and row["elapsed_ns"] >= 0, "missing grade time")
        elapsed += row["elapsed_ns"]
        raw.append({k: v for k, v in row.items() if k != "elapsed_ns"})
    try:
        result = h8_cost.verdict(**_cost_submission(submission), receipts=raw)
    except Reject as exc:
        # The verifier rejects both malformed identities and unscorable observations.
        # Only known observation failures may remain in the accounting as missing.
        if str(exc) in ("independent grades disagree", "functional disagreement"):
            reason = "disagreement"
        elif str(exc) in (
            "reference failed",
            "reference or control drift",
            "reference missed historical path",
            "reference missed frozen limit",
        ):
            reason = "reference"
        elif str(exc) == "noisy control samples":
            reason = "unstable"
        else:
            raise
        return dict(outcome=reason, failed=[], speed=[], grade_ns=elapsed)
    outcome = {
        "slow": "efficiency",
        "wrong": "semantic",
        "unstable": "unstable",
        "pass": "success",
    }[result["decision"]]
    first = result["rounds"][0]
    failed = first["failed"] + sorted(first["wrong"])
    if outcome == "efficiency":
        failed = sorted(k for k, v in first["timing"].items() if v == "slow")
    speed = []
    if outcome != "semantic":
        cells = submission["slot"]["cells"]
        for row in result["rounds"]:
            ratios = {
                k: Fraction(cell["expert_ns"], row["medians"][k]) for k, cell in cells.items()
            }
            speed.append(
                dict(
                    cells={k: _ratio(v) for k, v in ratios.items()},
                    minimum=_ratio(min(ratios.values())),
                )
            )
    return dict(outcome=outcome, failed=failed, speed=speed, grade_ns=elapsed)


def _physical(row, req, seen):
    require(
        type(row) is dict and encode(row.get("request")) == encode(req), "stale physical receipt"
    )
    _unique(seen, row.get("nonce"))
    require(
        row.keys() <= {"nonce", "request", "elapsed_ns", "outcomes", "samples", "reference"}
        and row.get("samples", {}) == {},
        "unexpected receipt fields",
    )
    outcomes = row.get("outcomes")
    require(
        type(outcomes) is dict and type(row.get("elapsed_ns")) is int and row["elapsed_ns"] >= 0,
        "incomplete receipt",
    )
    if set(outcomes) != set(req["checks"]):
        return "changed_suite", []
    failed = []
    for name in req["checks"]:
        status = outcomes[name]
        if status in ("flaky", "invalid", "ambiguous", "infrastructure", "changed_suite"):
            return status, []
        require(status in ("pass", "assertion"), "unsupported check result")
        if status == "assertion":
            failed.append(name)
    if failed:
        return "semantic", failed
    return "success", []


def grade(submission, receipts, *, _seen=None):
    """Grade {slot, stage, after, cost?}. Record elapsed_ns on every physical row.

    Use h8_cost receipts for final timed stages. Otherwise supply two receipts
    with request, nonce and outcomes plus a nested reference receipt on failures.
    """
    seen = set() if _seen is None else _seen
    slot, stage = submission["slot"], submission["stage"]
    require(
        type(receipts) is list and _positive(stage) and stage <= slot["stages"],
        "invalid stage or receipts",
    )
    if stage == slot["stages"] and slot["cost_id"]:
        return _cost_grade(submission, receipts, seen)
    require(len(receipts) == 2, "need two physical grades")
    results, elapsed = [], 0
    for row, req in zip(receipts, grade_requests(submission), strict=True):
        outcome, failed = _physical(row, req, seen)
        elapsed += row["elapsed_ns"]
        if outcome == "semantic" or "reference" in row:
            require("reference" in row, "missing reference recheck")
            ref = row["reference"]
            if _physical(ref, reference_request(req), seen)[0] != "success":
                outcome = "reference"
            elapsed += ref["elapsed_ns"]
        results.append((outcome, failed))
    reason = next((name for name, _ in results if name in UNSCORABLE), None)
    outcome, failed = results[0]
    if reason or results[0] != results[1]:
        outcome, failed = reason or "disagreement", []
    return dict(outcome=outcome, failed=failed, speed=[], grade_ns=elapsed)


def _process(row, slot, before, stage, seen):
    require(
        row.get("before") == before
        and row.get("request") == slot["steps"][stage - 1]["request"]
        and row.get("observed") == POLICY
        and row.get("permissions") == slot["bindings"]["permissions"],
        "changed solver state, source, request or policy",
    )
    require(
        row.keys()
        == {
            "run_id",
            "workspace",
            "thread",
            "events",
            "stage",
            "state",
            "before",
            "after",
            "request",
            "observed",
            "permissions",
            "start_ns",
            "end_ns",
            "clock",
            "usage",
            "exit_code",
            "receipts",
        },
        "unexpected process fields",
    )
    for field in ("run_id", "workspace", "thread"):
        _unique(seen, row.get(field))
    start, end = row.get("start_ns"), row.get("end_ns")
    require(
        type(start) is type(end) is int
        and end >= start >= 0
        and valid_id(row.get("clock"))
        and valid_id(row.get("events"))
        and type(row.get("usage")) is dict
        and row["usage"]
        and all(type(n) is int and n >= 0 for n in row["usage"].values()),
        "invalid clock or process evidence",
    )
    return end - start


def validate_draw(slot, draw, *, cost=None, _seen=None):
    """Replay a single draw, preserving ordinary errors and later recovery."""
    seen = set() if _seen is None else _seen
    require(
        type(draw) is dict and draw.keys() <= {"slot", "stages", "outcome"}, "unexpected draw field"
    )
    rows = draw.get("stages")
    require(
        draw.get("slot") == slot["id"] and type(rows) is list and 0 < len(rows) <= slot["stages"],
        "invalid draw identity or stage count",
    )
    before = slot["starter"]
    elapsed = grade_ns = 0
    first = None
    passed, broken, regressed, recovered = set(), set(), set(), set()
    durations, speed, usage = [], [], Counter()
    for i, row in enumerate(rows, 1):
        require(type(row.get("stage")) is int and row["stage"] == i, "wrong stage")
        outcome = row.get("state")
        if outcome == "interrupted":
            require(set(row) == {"stage", "state", "interruption"}, "invalid interruption")
            _unique(seen, row["interruption"])
        else:
            duration = _process(row, slot, before, i, seen)
            require(
                i == 1
                or (row["clock"] == rows[0]["clock"] and row["start_ns"] >= rows[i - 2]["end_ns"]),
                "clock discontinuity",
            )
            elapsed += duration
            durations.append(duration)
            usage.update(row["usage"])
            if outcome == "returned":
                require(
                    type(row.get("exit_code")) is int
                    and row["exit_code"] == 0
                    and valid_id(row.get("after")),
                    "missing successful return",
                )
                before = row["after"]
                if elapsed >= BUDGET_NS and row.get("receipts") == []:
                    outcome = "timeout"
                else:
                    result = grade(
                        dict(slot=slot, stage=i, after=before, cost=cost),
                        row["receipts"],
                        _seen=seen,
                    )
                    grade_ns += result["grade_ns"]
                    outcome = "timeout" if elapsed >= BUDGET_NS else result["outcome"]
                    if outcome in SCORABLE:
                        failed = set(result["failed"])
                        if failed and first is None:
                            first = dict(stage=i, checks=result["failed"])
                        current = set(slot["steps"][i - 1]["checks"]) - failed
                        regressed.update(passed & failed)
                        recovered.update(broken & current)
                        passed.update(current)
                        broken.update(failed)
                        speed = result["speed"]
            else:
                require(
                    outcome in UNSCORABLE and not row.get("receipts") and row.get("after") is None,
                    "unsupported process outcome",
                )
        require(outcome in SCORABLE or i == len(rows), "continued after unscorable stage")
    require(outcome in UNSCORABLE or len(rows) == slot["stages"], "missing final submission")
    require("outcome" not in draw or draw["outcome"] == outcome, "false outcome label")
    return dict(
        slot=slot["id"],
        task=slot["task"],
        outcome=outcome,
        elapsed_ns=elapsed,
        stage_ns=durations,
        grade_ns=grade_ns,
        usage=dict(usage),
        first_failure=first,
        regressions=sorted(regressed),
        recovered=sorted(recovered),
        speed=speed,
        whole_chain=outcome == "success" and first is None,
    )


def _median2(values):
    """Twice the exact median. Never round across a gate."""
    ordered = sorted(values)
    n = len(ordered)
    return ordered[(n - 1) // 2] + ordered[n // 2] if n else None


def _median(values):
    twice = _median2(values)
    if twice is None:
        return None
    return twice // 2 if twice % 2 == 0 else [twice, 2]


def _percentiles(values):
    if not values:
        return None
    ordered = sorted(values)
    return dict(
        p10=ordered[(len(values) - 1) // 10],
        p50=_median(values),
        p90=ordered[(9 * len(values) - 1) // 10],
    )


def _times(rows):
    return [r["elapsed_ns"] for r in rows if r["outcome"] == "success"]


def _summary(rows):
    outcomes = Counter(r["outcome"] for r in rows)
    solved = _times(rows)
    return dict(
        solves=len(solved),
        scorable=sum(outcomes[k] for k in SCORABLE),
        outcomes=dict(outcomes),
        median_success_ns=_median(solved),
        whole_chain=sum(r["whole_chain"] for r in rows),
    )


def _interval(counts):
    """Nearest-rank 2.5 and 97.5 percentiles over 10,000 samples."""
    result = []
    n = 0
    for value, weight in sorted(counts.items()):
        n += weight
        if n >= 250 and not result:
            result.append(_ratio(value))
        if n >= 9750:
            return [*result, _ratio(value)]


def _family_rates(families, seed):
    values = [(r["solves"], r["scorable"]) for _, r in sorted(families.items())]
    n = len(values)
    if any(valid == 0 for _, valid in values):
        return None, dict(samples=0, families=n, reason="family without scorable draws")
    scale = lcm(*(valid for _, valid in values))
    triples = [(s, valid, s * (scale // valid)) for s, valid in values]
    equal = _ratio(Fraction(sum(t[2] for t in triples), n * scale))
    rng = Random(seed)
    weighted, balanced = Counter(), Counter()
    for _ in range(10_000):
        successes = draws = total = 0
        for _ in range(n):
            wins, count, scaled = rng.choice(triples)
            successes += wins
            draws += count
            total += scaled
        weighted[Fraction(successes, draws)] += 1
        balanced[Fraction(total, n * scale)] += 1
    return equal, dict(
        samples=10_000,
        families=n,
        draw_weighted=_interval(weighted),
        equal_family=_interval(balanced),
    )


def _pilot(report, tasks, by_task):
    grouped = defaultdict(list)
    pairs = []
    for i in range(0, 20, 2):
        pair = {}
        for t in tasks[i : i + 2]:
            rows = by_task[t["id"]]
            grouped[t["group"]].extend(rows)
            pair[t["group"]] = dict(
                task=t["id"],
                score=t["score"],
                solves=len(_times(rows)),
                times_ns=_times(rows),
                outcomes=[r["outcome"] for r in rows],
            )
        pair["difference"] = pair["high"]["solves"] - pair["ordinary"]["solves"]
        pairs.append(pair)
    high, ordinary = grouped["high"], grouped["ordinary"]
    wins = len(_times(high))
    report.update(high=_summary(high), ordinary=_summary(ordinary), pairs=pairs)
    report["gates"].update(
        complete=report["U"] == 0,
        high=3 <= wins <= 18,
        separation=len(_times(ordinary)) - wins >= 6,
        duration=(_median2(_times(high)) or 0) >= 600 * NS,
    )


def _primary(report, rows, by_family, seed):
    tasks = report["tasks"]
    n, s, u = report["N"], report["S"], report["U"]
    distribution = Counter(str(t["solves"]) for t in tasks)
    qualifying = sum(t["scorable"] == 5 and t["solves"] in (1, 2) for t in tasks)
    zero = distribution["0"]
    families = {family: _summary(records) for family, records in sorted(by_family.items())}
    equal, bootstrap = _family_rates(families, seed)
    report.update(
        qualifying=qualifying,
        zero=zero,
        distribution=dict(distribution),
        families=families,
        equal_family_rate=equal,
        bootstrap=bootstrap,
    )
    report["gates"].update(
        coverage=50 * u <= n,
        per_task=all(t["scorable"] >= 4 for t in tasks),
        lower=5 * s >= n,
        upper=5 * (s + u) <= 2 * n,
        qualifying=5 * qualifying >= 3 * len(tasks),
        zero=5 * zero <= len(tasks),
        duration=960 * NS <= (_median2(_times(rows)) or 0) <= 1800 * NS,
    )


def decide(ledger, *, _seen=None):
    """Recompute one split, including every scheduled draw, from private raw evidence.

    Rates are reduced [numerator, denominator] pairs, or null if undefined. Median
    times are integer ns except a half-ns median is represented as [twice_ns, 2].
    A supplied decision must replay byte for byte. Use replay for phase gates.
    """
    manifest = ledger["manifest"]
    slots = plan_draws(manifest)
    require(encode(ledger.get("slots")) == encode(slots), "changed frozen slots")
    draws = ledger.get("draws")
    require(type(draws) is list and len(draws) == len(slots), "incomplete assignment ledger")
    index = {d["slot"]: d for d in draws}
    require(set(index) == {slot["id"] for slot in slots}, "duplicate or missing draw")
    seen = set() if _seen is None else _seen
    roster = manifest["tasks"]
    _control_nonces(roster, seen)
    rows = [
        validate_draw(
            slot, index[slot["id"]], cost=roster[slot["position"] - 1].get("cost"), _seen=seen
        )
        for slot in slots
    ]
    by_task, by_family = defaultdict(list), defaultdict(list)
    errors = defaultdict(set)
    for slot, row in zip(slots, rows, strict=True):
        t = roster[slot["position"] - 1]
        by_task[t["id"]].append(row)
        by_family[t["family"]].append(row)
        errors[row["outcome"]].add(t["lineage"])
    tasks = [
        {k: t[k] for k in ("id", "family", "lineage", "mechanism", "arm", "score")}
        | _summary(by_task[t["id"]])
        for t in roster
    ]
    valid = [r["elapsed_ns"] for r in rows if r["outcome"] in SCORABLE]
    n, s, u = len(rows), len(_times(rows)), len(rows) - len(valid)
    semantic, efficiency = errors["semantic"], errors["efficiency"]
    gates = dict(
        valid_tasks=not any(errors[k] for k in ("invalid", "ambiguous", "reference")),
        reproduced_errors=bool(
            semantic
            and efficiency
            and (manifest["phase"] == "pilot" or len(semantic | efficiency) > 1)
        ),
    )
    report = dict(
        phase=manifest["phase"],
        manifest=slots[0]["manifest"],
        evidence=key("h8/v1/evidence", [index[slot["id"]] for slot in slots]),
        policy=manifest["policy"],
        bindings=manifest["bindings"],
        seed=manifest["seed"],
        N=n,
        S=s,
        F=n - s - u,
        U=u,
        rate=_ratio(Fraction(s, n - u)) if n > u else None,
        lower=_ratio(Fraction(s, n)),
        upper=_ratio(Fraction(s + u, n)),
        median_valid_ns=_median(valid),
        valid_ns=_percentiles(valid),
        success_ns=_percentiles(_times(rows)),
        tasks=tasks,
        draws=rows,
        gates=gates,
        **_summary(rows),
    )
    if manifest["phase"] == "pilot":
        _pilot(report, roster, by_task)
    else:
        _primary(report, rows, by_family, manifest["seed"])
    report["passed"] = all(gates.values())
    if "decision" in ledger:
        require(encode(ledger["decision"]) == encode(report), "decision mismatch")
    return report


def replay(ledgers):
    """Replay an ordered campaign prefix without solver calls. Never unlock a failed phase."""
    require(type(ledgers) is list and 1 <= len(ledgers) <= len(PHASES), "invalid phase count")
    seen, reports = set(), []
    for i, ledger in enumerate(ledgers):
        require(
            (not reports or reports[-1]["passed"]) and _ready(ledger["manifest"], ledgers[:i]),
            "premature or repeated phase",
        )
        reports.append(decide(ledger, _seen=seen))
    return dict(passed=reports[-1]["passed"], complete=len(ledgers) == len(PHASES), splits=reports)
