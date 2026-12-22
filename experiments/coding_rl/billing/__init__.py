"""Reconstruct historical balances from corrected service credits."""

from hashlib import sha256
from random import Random

from .grading import alternative, mutation_report, oracle, verify
from .program import design, instruction, trusted

__all__ = ["audit", "generate", "mutation_report", "trusted", "verify"]


def _credit(account, tick, start, days, cents, *, seq=1, service="mail", item="refund"):
    return dict(
        account=account,
        item=item,
        service=service,
        logged=tick,
        seq=seq,
        start=start,
        stop=start + days,
        cents=cents,
    )


def _query(account, tick, lo, hi):
    return dict(account=account, as_of=tick, lo=lo, hi=hi)


def _example(seed: int) -> dict:
    rng = Random(f"service-credit-v1/example/{seed}")
    day = rng.randrange(1, 50)
    tick = rng.randrange(10, 40)
    account = f"dept-{rng.randrange(100)}"
    return {
        "credits": [
            _credit(account, tick, day + 2, 3, rng.randrange(81, 147)),
            _credit(account, tick - 3, day, 4, rng.randrange(201, 299)),
        ],
        "queries": [
            _query(account, tick - 1, day, day + 1),
            _query(account, tick, day, day + 1),
            _query(account, tick + 1, day + 2, day + 6),
        ],
    }


def _witnesses(rng: Random) -> dict:
    """Each query distinguishes one policy bit regardless of all other settings."""
    day, tick = rng.randrange(10, 500), rng.randrange(10, 500)
    a, b, c, d, e, f = rng.sample(list("ABCDEFGHIJKL"), 6)
    unit = 6 * rng.randrange(1, 90)
    credits = [
        _credit(a, tick, day, 2, unit),
        _credit(b, tick, day, 2, unit),
        _credit(b, tick, day, 2, unit + 3, seq=2),
        _credit(c, tick, day, 2, unit),
        _credit(c, tick + 1, day, 2, unit + 8, service="vpn"),
        _credit(d, tick, day, 2, unit),
        _credit(e, tick, day + 2, 2, unit),
        _credit(f, tick, day, 4, 1),
    ]
    queries = [
        _query(a, tick, day, day + 5),
        _query(b, tick + 2, day, day + 5),
        _query(c, tick + 2, day, day + 5),
        _query(d, tick + 2, day + 2, day + 5),
        _query(e, tick + 2, day, day + 2),
        _query(f, tick + 2, day, day + 1),
    ]
    rng.shuffle(credits)
    rng.shuffle(queries)
    return {"credits": credits, "queries": queries}


def _cases(seed: int) -> list[dict]:
    rng = Random(f"service-credit-v1/private/{seed}")
    day, tick = rng.randrange(10, 200), rng.randrange(20, 60)
    # A late, backdated edit and a later void must each suppress the older interval.
    history = [
        _credit("X", tick - 4, day, 5, 2**53 + 9),
        _credit("X", tick, day - 4, 2, rng.randrange(5, 77)),
        _credit("X", tick + 2, day, 5, 0),
        _credit("Y", tick, day, 5, 60),
    ]
    rng.shuffle(history)
    queries = [
        _query("X", tick + 1, day, day + 6),
        _query("X", tick - 1, day, day + 6),
        _query("X", tick + 3, day - 5, day + 6),
        _query("Y", tick + 1, day, day + 6),
        _query("X", tick - 1, day, day + 6),
    ]
    cases = [
        _witnesses(rng),
        {"credits": history, "queries": queries},
        {"credits": [], "queries": [_query("X", 3, 1, 5)]},
        {"credits": history[:1], "queries": []},
    ]
    for _ in range(2):
        entries = [
            _credit(
                rng.choice("XY"),
                rng.randrange(1, 8),
                rng.randrange(-3, 9),
                rng.randrange(1, 8),
                rng.randrange(0, 1001),
                seq=seq,
                service=rng.choice(("mail", "vpn")),
                item=rng.choice(("refund", "rebate")),
            )
            for seq in range(rng.randrange(10, 20))
        ]
        rng.shuffle(entries)
        windows = [
            _query(
                rng.choice("XY"), rng.randrange(1, 10), rng.randrange(-3, 4), rng.randrange(5, 14)
            )
            for _ in range(7)
        ]
        cases.append({"credits": entries, "queries": windows})
    return cases


def generate(seed: int, level: int) -> dict:
    rules, starter, edits, _ = design(seed, level)
    example = _example(seed)
    return {
        "seed": seed,
        "level": level,
        "lineage": sha256(f"service-credit-v1/{seed}".encode()).hexdigest(),
        "rules": rules,
        "public": {
            "instruction": instruction(rules),
            "example": {"request": example, "answer": oracle(example, rules)},
            "starter": starter,
            "edits": edits,
        },
        "cases": _cases(seed),
    }


def audit(task: dict) -> dict:
    """Compare independent truth on every case and check the entire edit space."""
    report = {"ok": False, "compared": 0, "alternative": 0, "mask": 0, "reasons": []}
    reasons = report["reasons"]
    try:
        canonical = generate(task["seed"], task["level"])
        if any(task[key] != value for key, value in canonical.items()):
            reasons.append("task changed")
            return report
        rules, _, _, mask = design(task["seed"], task["level"])
        report["mask"] = mask
        example = task["public"]["example"]
        if alternative(example["request"], rules) != example["answer"]:
            reasons.append("public example mismatch")
        truth = [oracle(case, rules) for case in task["cases"]]
        other = [alternative(case, rules) for case in task["cases"]]
        report["compared"] = len(truth)
        if truth != other or not verify(task, other):
            reasons.append("independent reference mismatch")
        else:
            report["alternative"] = 1
        passing = [candidate for candidate in range(16) if verify(task, trusted(task, candidate))]
        if passing != [mask] or mask.bit_count() != task["level"]:
            reasons.append("non-unique or incorrect repair")
    except (KeyError, TypeError, ValueError, SyntaxError, ArithmeticError):
        reasons.append("invalid task")
    report["ok"] = not reasons
    return report
