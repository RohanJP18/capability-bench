"""One conservation or feasibility test and one equivalent-input test per domain."""

from collections import Counter, defaultdict

from . import catalog, validation
from .core import digest, raw
from .generation import cache, inventory, pipeline, reconciliation, scheduling, workflow
from .generation import factory as f
from .replay import require

REFERENCES = {
    "scheduling": scheduling._reference,
    "inventory": inventory._replay,
    "pipeline": pipeline._reference,
    "workflow": workflow._reference,
    "cache": cache._reference,
    "reconciliation": reconciliation._statement,
}


def balance(name, q, a, r):
    if name == "scheduling":
        ends = {k: end for k, _, _, end in a["plan"]}
        jobs = {it[0]: it[1:] for it in q["jobs"]}
        ids = list(ends) + a["missed"] + a["blocked"]
        require(
            set(ids) == set(jobs) and len(ids) == len(jobs) and len(ends) == len(a["plan"]),
            "partition",
        )
        require(
            set(a["blocked"]) == {k for k, it in jobs.items() if not set(it[-1]) <= ends.keys()},
            "blocked jobs",
        )
        taken = {(key, t) for key, start, stop in q["closed"] for t in range(start, stop)}
        tools = set()
        for k, bay, start, end in a["plan"]:
            release, duration, due, _, bays, tool, parents = jobs[k]
            require(
                release <= start < end <= due
                and end - start == duration
                and bay in bays
                and all(ends[key] + r["handoff"] <= start for key in parents),
                "time windows",
            )
            for calendar, item, stop in ((taken, bay, end + r["cleanup"]), (tools, tool, end)):
                for t in range(start, stop):
                    require((item, t) not in calendar, "resource conflict")
                    calendar.add((item, t))
    elif name == "reconciliation":
        deposits = defaultdict(int)
        for shop, day, amt in q["deposits"]:
            deposits[shop, day] += amt
        require({(s, d) for s, d, *_ in a} >= deposits.keys(), "missing posting")
        require(
            all(deposits[s, d] == paid and paid - owed == gap for s, d, owed, paid, gap in a),
            "payout ledger",
        )
        credits = {(sale, key): v for sale, key, v in q["credits"]}
        net_due = 0
        for sale, _, _, gross in q["charges"]:
            net = max(0, gross - sum(x for (k, _), x in credits.items() if k == sale))
            numerator = (gross if r["basis"] == "gross" else net) * r["bps"]
            bias = {"nearest": 5000, "up": 9999, "down": 0}[r["rounding"]]
            net_due += net - (numerator + bias) // 10000 - r["flat"]
        require(net_due == sum(row[2] for row in a), "net payable")
    elif name == "inventory":
        total = Counter(dict(q["stock"]))
        orders = {}
        for _, op, *args in q["events"]:
            if op == "supply":
                total[args[0]] += args[1]
            if op == "hold":
                orders[args[0]] = args[1:]
        sent = Counter()
        for oid, state, *_ in a["orders"]:
            sku, qty = orders[oid]
            if state in ("shipped", "held"):
                total[sku] -= qty
            if state == "shipped":
                sent[sku] += qty
        require(
            all(n >= 0 for n in total.values())
            and a["stock"] == [[k, total[k], sent[k]] for k in sorted(total)],
            "inventory",
        )
    elif name == "pipeline":
        rows, dupes, lost = a
        require(
            sum(k[0] == "sample" for k in q) == sum(g[2] for g in rows) + dupes + lost
            and all(g[1] % r["minutes"] == 0 and g[2] > 0 for g in rows),
            "sample conservation",
        )
    elif name == "workflow":
        total = dict(q["stock"])
        groups = defaultdict(list)
        for k, item, n in a["returns"]:
            groups[k].append([item, n])
        for k, items in q["orders"].items():
            state, count, _, _ = a["orders"][k]
            prior = items[:count]
            require(
                0 <= count <= len(items) and (state == "done") == (count == len(items)),
                "order lines",
            )
            for item, n in prior:
                total[item] -= n
            expected = (
                [[item, max(0, n - r["loss"])] for item, n in reversed(prior)]
                if state == "void"
                else []
            )
            require(expected == groups[k], "compensation")
            for item, n in expected:
                total[item] += n
        require(total == a["stock"] and min(total.values(), default=0) >= 0, "stock conservation")
    elif name == "cache":
        read, removed, live = a
        allowed = {k[1]: k[2:4] for k in q if k[0] == "put" and k[3] <= r["capacity"]}
        require(
            len(read) == sum(k[0] == "get" for k in q) and set(removed) <= allowed.keys(),
            "cache events",
        )
        require(
            len({k for k, _, _ in live}) == len(live)
            and all(
                k in allowed and allowed[k][0] == v and 0 < ttl <= r["ttl"] for k, v, ttl in live
            )
            and sum(allowed[k][1] for k, _, _ in live) <= r["capacity"],
            "live capacity",
        )
    else:
        raise ValueError("unknown family")


def equivalent(name, q, r):
    if name == "scheduling":
        return {**q, "jobs": q["jobs"][::-1], "closed": q["closed"][::-1]}
    if name == "inventory":
        return {**q, "stock": q["stock"][::-1]}
    if name == "reconciliation":
        return {**q, "charges": q["charges"][::-1], "deposits": q["deposits"][::-1]}
    if name == "workflow":
        return {**q, "events": [ev for ev in q["events"] for _ in range(2)]}
    if name == "pipeline":
        return q + [["flush"]]
    if name == "cache":
        return q + [["wait", 0], ["put", "a", 9, r["capacity"] + 1, []]]
    raise ValueError("unknown family")


def verify(t):
    name = t["family"]
    r = t["semantic"]
    changed = 0
    for q, a in zip(t["cases"], t["expected"], strict=True):
        balance(name, q, a, r)
        altered = equivalent(name, q, r)
        changed += altered != q
        require(raw(REFERENCES[name](altered, r)) == raw(a), "inconsistent oracle " + t["id"])
    return dict(checked=len(t["cases"]), altered=changed)


def run(write=True):
    rows = catalog.read()
    report = {}
    for family in f.SPLITS:
        c = Counter()
        group = [r for r in rows if r["family"] == family]
        for r in group:
            t = f.get(family, r["index"])
            require(digest(t) == r["private"], "invariant version")
            c.update(verify(t))
            other = f.get(family, r["index"], seed=validation.SECOND)
            seen = set(map(digest, t["cases"]))
            c["new_cases"] += sum(digest(q) not in seen for q in other["cases"])
        report[family] = dict(c)
    if write:
        catalog.publish("invariants.json", report)
    return report


if __name__ == "__main__":
    print(run())
