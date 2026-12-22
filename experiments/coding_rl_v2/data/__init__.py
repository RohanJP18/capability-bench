"""Generate a capacity reconciliation incident. No submission is executed here."""

from functools import lru_cache

from .prefix import PREFIX
from .programs import (
    BILL,
    BY_POOL,
    ENDPOINT_CACHE,
    INTAKE,
    OVERLAY,
    POSTING,
    SPAN_CACHE,
    WORKER,
)
from .ticket import TITLE, ticket
from .verification import JUDGE
from .workload import CASES


def _program(faults, strategy, policy):
    intake, posting = INTAKE, POSTING
    if "arrival_order" in faults:
        intake = intake.replace(
            "        if previous and previous[1] > version:\n            continue\n", ""
        )
    if "supplier_collision" in faults:
        intake = intake.replace("key = (supplier, booking)", "key = booking")
    if "stale_origin" in faults:
        posting = posting.replace("if previous and", "if previous and previous[4] == pool and")
    if "resize_reversal" in faults:
        posting = posting.replace("-previous[7]", "-units")
    if "endpoint_cache" in faults:
        strategy = BILL + ENDPOINT_CACHE
    if "window_cache" in faults:
        strategy = BILL + SPAN_CACHE
    return {
        "intake.py": intake,
        "posting.py": posting,
        "usage.py": policy + strategy,
        "worker.py": WORKER,
    }


def make(seed: int, level: int, variant: int) -> dict:
    if (
        any(type(x) is not int for x in (seed, level, variant))
        or level not in (1, 2, 3)
        or variant not in range(8)
    ):
        raise ValueError("integer seed, level 1..3 and variant 0..7 required")
    endpoint, floor, late = bool(variant & 4), bool(variant & 2), bool(variant & 1)
    policy = f"SIGN = {-1 if floor else 1}\nTIE = {1 if late else -1}\n"
    faults = [
        "supplier_collision" if seed & 1 else "arrival_order",
        "resize_reversal" if seed & 2 else "stale_origin",
        "window_cache" if endpoint else "endpoint_cache",
    ][:level]
    strategy, other = (PREFIX, OVERLAY) if endpoint else (OVERLAY, PREFIX)
    private = f"SEED = {seed}\nFLOOR = {floor}\nLATE = {late}\n"
    return {
        "title": TITLE,
        "instruction": ticket(floor, late),
        "starter": _program(faults, strategy, policy),
        "reference": _program([], strategy, policy),
        "alternative": {"worker.py": BY_POOL, "usage.py": policy + other},
        "judge": private + JUDGE + CASES,
        "defects": faults,
        "algorithm": "endpoint differences" if endpoint else "interval overlays",
        "rules": {
            "contract": "shortfall rebate" if floor else "burst debit",
            "longest_tie": "latest" if late else "earliest",
            "minutes_per_block": 15,
        },
    }


@lru_cache(maxsize=128)
def _trusted(sources):
    # Stitch trusted modules in dependency order for bulk generation. The CLI and
    # subprocess tests independently exercise normal imports and JSON Lines I/O.
    scope = {"__name__": "trusted"}
    for source in sources:
        cleaned = "\n".join(
            line
            for line in source.splitlines()
            if not line.startswith(("from intake ", "from posting ", "from usage "))
        )
        exec(cleaned, scope)
    return scope["solve"]


def _partial(task, mask):
    modules = ["intake.py", "posting.py", "usage.py", "worker.py"]
    return _trusted(
        tuple(
            task["starter" if mask >> i & 1 else "reference"][module]
            for i, module in enumerate(modules)
        )
    )


def _coupled(outputs, level):
    """Require joint deviation *and* a non-additive residual on a single field."""
    if level < 2:
        return None
    for i, expected in enumerate(outputs[0]):
        for j, row in enumerate(expected):
            for k, base in enumerate(row):
                singles = [outputs[1 << bit][i][j][k] for bit in range(level)]
                joint = outputs[-1][i][j][k]
                if (
                    base not in singles
                    and joint != base
                    and joint - base != sum(v - base for v in singles)
                ):
                    return {
                        "case": i,
                        "quote": j,
                        "field": k,
                        "clean": base,
                        "singles": singles,
                        "joint": joint,
                    }
    return None


def audit(seed: int, level: int, variant: int) -> dict:
    task = make(seed, level, variant)
    private = {}
    exec(task["judge"], private)
    cases = private["cases"]()
    alt = _trusted((task["alternative"]["usage.py"], task["alternative"]["worker.py"]))
    reasons = []
    truth = []
    for i, request in enumerate(cases):
        expected = private["replay"](request)
        truth.append(expected)
        if alt(request) != expected or private["tiled"](request) != expected:
            reasons.append(f"independent pricing disagreement on case {i}")
    outputs = []
    masks = {}
    for mask in range(1 << level):
        solve = _partial(task, mask)
        answers = [solve(request) for request in cases]
        outputs.append(answers)
        failed = []
        for i, answer in enumerate(answers):
            try:
                private["check"](cases[i], answer)
            except AssertionError:
                failed.append(i)
            if (answer != truth[i]) != (i in failed):
                reasons.append(f"judge disagreement on mask {mask}, case {i}")
        masks[str(mask)] = failed
        if bool(mask) != bool(failed):
            reasons.append(f"unexpected result for mask {mask}")
    witnesses = {}
    for bit, fault in enumerate(task["defects"]):
        failures = set(masks[str(1 << bit)])
        for other in range(level):
            if bit != other:
                failures.difference_update(masks[str(1 << other)])
        if failures:
            witnesses[fault] = min(failures)
        else:
            reasons.append(f"missing isolated witness for {fault}")
    coupled = _coupled(outputs, level)
    if level > 1 and not coupled:
        reasons.append("missing non-additive interaction")
    return {
        "ok": not reasons,
        "reasons": reasons,
        "compared": len(cases),
        "witnesses": witnesses,
        "masks": masks,
        "interaction": coupled is not None,
        "coupling": coupled,
        "attribution": "all singletons fail one scalar and their deltas do not sum to joint delta",
    }


def mutation_report(
    seed: int = 751563553879043609, level: int = 3, variant: int = 0
) -> dict[str, bool]:
    """Mutate the emitted checker's actual source and probe both error directions."""
    task = make(seed, level, variant)
    source = task["judge"]
    original = {}
    exec(source, original)
    solve = _partial(task, 0)
    jobs = original["cases"]()
    # Force the large-case path on a small, reviewable history of account moves.
    moves = jobs[6]
    jobs.append({"bookings": moves["bookings"], "quotes": moves["quotes"] * 80})
    fixtures = [(request, solve(request), True) for request in jobs]
    empty = jobs[1]
    for field in range(6):
        bad = solve(empty)
        bad[0][field] += 1
        fixtures.append((empty, bad, False))
    boolean = solve(empty)
    boolean[0][0] = False
    fixtures.append((empty, boolean, False))
    fixtures.append((empty, [solve(empty)[0] + [0]], False))

    def accepts(check, request, answer):
        try:
            check(request, answer)
        except AssertionError:
            return False
        return True

    if not all(accepts(original["check"], r, a) == expected for r, a, expected in fixtures):
        raise ValueError("unmutated grader disagrees with the fixture suite")
    patches = {
        "boolean_amount": ("type(field) is int", "isinstance(field, int)"),
        "trailing_fields": ("len(line) == 6", "len(line) >= 6"),
        "exclusive_cutoff": ("seen <= cutoff", "seen < cutoff"),
        "receipt_over_revision": ("rank = (rev, seen, line)", "rank = (seen, rev, line)"),
        "unscoped_booking": ("key = (supplier, code)", "key = code"),
        "tie_direction": ("if LATE else", "if not LATE else"),
        "pooled_rounding": ("sum(1 + (b - a - 1) // 15 for a, b in runs)", "(minutes + 14) // 15"),
        "ignored_reversal": ("-prior[7]", "0"),
    }
    for field in ("0", "1", "2", "3:5", "5"):
        patches[f"unchecked_{field}"] = (f"actual[{field}] == want[{field}]", "True")
    report = {}
    for name, (before, after) in patches.items():
        if source.count(before) != 1:
            raise ValueError(f"mutation target drifted for {name}")
        scope = {}
        exec(source.replace(before, after), scope)
        report[name] = any(accepts(scope["check"], r, a) != ok for r, a, ok in fixtures)
    return report
