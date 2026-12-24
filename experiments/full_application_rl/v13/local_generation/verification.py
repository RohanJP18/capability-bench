"""Local consistency tests. Only authenticated full C05 evidence could support eligibility."""

from .. import verification as parent
from .oracle import unframe
from .sources import encode, require


def challenge(frozen, actual):
    require(
        frozen and len({t for t, _, _ in frozen}) == len({m for _, m, _ in frozen}) == len(frozen)
    )
    inventory = {t: m for t, m, _ in frozen}
    # Arithmetic diagnostics only. The full challenge requires independent receipts.
    last = 0
    for _, _, stamp in frozen:
        require(type(stamp) is int and stamp > last, "unordered registration")
        last = stamp
    status = {}
    for task, mutant, stamp, result in actual:
        require(task in inventory and mutant == inventory[task] and task not in status)
        require(type(stamp) is int and stamp > last, "unordered challenge outcome")
        require(result in {"rejected", "survivor", "unknown"})
        last = stamp
        status[task] = result
    complete = set(status) == set(inventory) and "unknown" not in status.values()
    kept = sorted(t for t, v in status.items() if v == "rejected")
    gate = complete and len(frozen) >= 150 and 100 * len(kept) >= 95 * len(frozen)
    return dict(
        attempted=len(frozen),
        resolved=len(status),
        kept=kept,
        raw_gate=gate,
        count_floor=gate and len(kept) >= 150,
        enough=False,
    )


def check_controls(expected, peer, negative, observations, preserve, *, declared=()):
    """Check the typed submatrix independently of native and authority requirements."""
    if encode(expected) != encode(peer):
        return "quarantine"
    if not preserve or not set(preserve) <= expected.keys():
        return "hold"
    if not {"starter", "nop", "public_only", "wrong"} <= negative.keys():
        return "hold"
    if not {"public", "hidden"} <= expected.keys() or {"public", "hidden"}.intersection(preserve):
        return "hold"
    if (
        negative["public_only"] != "hidden"
        or negative["starter"] != "public"
        or negative["nop"] != "public"
    ):
        return "reject"
    variants = {"reference", "alternate"} | set(negative)
    if len(variants) != len(negative) + 2:
        return "quarantine"
    checked = {}
    seen = set()
    for name, repeat, attempt, values in observations:
        if (name, repeat) in checked or attempt in seen or not attempt:
            return "quarantine"
        if name not in variants or type(repeat) is not int or repeat not in (0, 1):
            return "quarantine"
        if set(values) != set(expected):
            return "hold"
        for k, v in values.items():
            unframe(v, declared=declared)
            unframe(expected[k], declared=declared)
        seen.add(attempt)
        checked[name, repeat] = values
    if len(checked) != 2 * len(variants):
        return "hold"
    for name in sorted(variants):
        a, b = checked[name, 0], checked[name, 1]
        if encode(a) != encode(b):
            return "quarantine"
        failures = {k for k in a if encode(a[k]) != encode(expected[k])}
        if name == "public_only" and failures != {negative[name]}:
            return "reject"
        if failures.intersection(preserve):
            return "reject"
        if name not in negative and failures:
            return "reject"
        if name in negative and negative[name] not in failures:
            return "reject"
    return "consistent"


def native_matrix(entries, exposed):
    """Preserve the full parent controls, ownership, repeat and unseen-pair checks."""
    entries = tuple(entries)
    return tuple(parent.qualify(lock, panels) for lock, panels in entries), parent.challenge_gate(
        entries, exposed=exposed
    )


def diagnostic_contract(source):
    """One locked open example for the test-only bridge, never an evaluation role."""
    from . import audit, oracle
    from . import sources as s

    (plan,) = audit.registrations(["python-validators/validators"])
    require(s.reviewed(source) and source.id == plan["approval"])
    grid = s.key(
        "control-grid",
        [[oracle.frame(k), oracle.frame(v)] for k, v in oracle.range_panel().items()],
    )
    require(grid == "652cfc647181bab793e638058b6fb4c1f6b14aba7fb6f0af0b912f7ea8442b93")
    return dict(
        scope="test-only",
        source=source.id,
        grid=grid,
        roster=["alternate", "public_only"],
        inventory="8365b1621933770e9e5f4e4968c8cf5423bdaef9373bf02681cb136727baccea",
    )


def diagnostic_bridge(source, document, permissions, authenticate, root):
    """Dispatch real, reviewed replacements. Keep raw test data in the evaluator store."""
    from . import audit, oracle, runtime
    from . import sources as s

    contract = diagnostic_contract(source)
    require(encode(document) == encode(contract) and set(permissions) == {"export", "evaluator"})
    require(permissions["export"] != permissions["evaluator"])
    for role in ("export", "evaluator"):
        require(authenticate(role, s.decode(encode(contract)), permissions[role]) is True)
    answers = [
        ["bool", True] if flag else ["str", "validators.utils.ValidationError"]
        for flag in oracle.range_panel().values()
    ]
    seen = set()
    stats = dict(evaluated=0, native_pass=0, both_pass=0, qualified=0)
    plan = dict(
        profile="test-only", registration=contract, producer=s.key("producer", audit.producer())
    )
    with audit.Ledger(root, plan) as db:
        for replacement in contract["roster"]:
            native = []
            panel = []
            for repeat in (0, 1):
                for probe in (False, True):
                    files, request = runtime.control(source, replacement, repeat, probe)
                    audit.fresh(seen, request["nonce"])
                    pinned = encode(request)
                    job = db.intent("probe" if probe else "native", request)
                    result = runtime.run(files, request)
                    require(encode(result["request"]) == pinned)
                    if probe:
                        values = runtime.validate_probe(result)
                        require(
                            all(
                                native[-1]["request"]["files"][k] == v
                                for k, v in request["files"].items()
                            )
                        )
                        panel.append(values)
                    else:
                        runtime.validate(result)
                        require(
                            s.key("inventory", result["data"]["nodes"]) == contract["inventory"]
                        )
                        require("src/validators/between.py" in result["data"]["imports"])
                        native.append(result)
                    db.end(job, result)
            require(audit.repeat_equal(*native) and encode(panel[0]) == encode(panel[1]))
            correct = runtime.healthy(*native)
            stats["evaluated"] += 1
            stats["native_pass"] += int(correct)
            stats["both_pass"] += int(correct and encode(panel[0]) == encode(answers))
        db.end(db.intent("summary", {}), stats)
        lock = db.seal()
    require(audit.verify(root, lock)["summary"] == stats)
    return stats
