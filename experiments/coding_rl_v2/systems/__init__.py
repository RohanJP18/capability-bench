"""Generate complete lease broker incidents and their private, offline controls."""

import json
from functools import lru_cache
from pathlib import Path

from .checks import inspect_repairs, inspect_validator


@lru_cache(maxsize=16)
def _source(name):
    return (Path(__file__).parent / (name + ".py")).read_text(encoding="utf8")


def _replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"ambiguous generation site {old}")
    return text.replace(old, new)


def _policy(source, rules):
    if "SURGE = " in source:
        source = _replace(source, "SURGE = 100", f"SURGE = {rules['surge_percent']}")
    if "DRAIN_ON_REFRESH = " in source:
        source = _replace(
            source, "DRAIN_ON_REFRESH = False", f"DRAIN_ON_REFRESH = {rules['drain_on_refresh']}"
        )
    return source


def _inject(files, defects):
    """Apply one guarded transformation at each selected stage."""
    files = files.copy()
    for defect in defects:
        if defect in ("credit_after_move", "retain_same_spare"):
            if defect == "credit_after_move":
                files["routing.py"] = _replace(
                    files["routing.py"],
                    "failure = zones[src]",
                    "failure = zones[new[0]] if new and new[1] == backup else zones[src]",
                )
            else:
                files["routing.py"] = _replace(
                    files["routing.py"],
                    "post((backup, failure),",
                    "if not new or new[1] != backup:\n                post((backup, failure),",
                )
        elif defect in ("closed_drain", "reuse_new_lag"):
            # Alter the expiry key in both timer implementations.
            expression = {
                "closed_drain": "tick + lag + 1",
                "reuse_new_lag": "tick + (new[-1] if new else lag)",
            }[defect]
            files["drain.py"] = _replace(files["drain.py"], "tick + lag", expression)
        elif defect in ("leak_primary", "leak_spare"):
            name = "undo" if "undo" in files["admission.py"] else "before"
            selector = "==" if defect == "leak_primary" else "!="
            files["admission.py"] = _replace(
                files["admission.py"],
                f"for key in {name}:",
                f"for key in {name}:\n                if key[0] != node and key[1] {selector} -1:\n"
                "                    continue",
            )
        else:
            raise ValueError("unknown defect")
    return files


def _ticket(rules):
    refresh = (
        "Every replacement drains the old primary, even a same-primary refresh."
        if rules["drain_on_refresh"]
        else "A same-primary refresh frees the old primary immediately, regardless of lag."
    )
    sample = {
        "zone": [0, 0, 2, 3],
        "limit": [[9, 9], [9, 9], [9, 6], [9, 9]],
        "events": [
            [0, [[1, 0, 2, 1, 4, 2]]],
            [0, [[2, 1, 2, 1, 3, 0]]],
            [1, [[1, 3, 2, 1, 4, 1], [2, 1, 2, 1, 3, 0]]],
            [2, [[3, 0, 1, 1, 6, 0]]],
            [3, [[3, 0, 1, 1, 6, 0]]],
        ],
    }
    empty = {"zone": [0, 1], "limit": [[1, 1], [1, 1]], "events": []}
    return f"""# Repair gateway reservations during a rolling deployment

Our replay worker reports inconsistent admission decisions after a maintenance window.
Operations needs a corrected worker for reprocessing historical transactions. You can
replace any part of the implementation. Keep `python worker.py` as the entry point.

## Input

Read one independent JSON object per line on stdin, starting each line with no leases
or drains. All inputs are valid. Gateways are numbered from zero by position in
`zone` and `limit`. Each gateway has a nonnegative integer failure-zone label and
a pair of inclusive CPU and RAM limits. Zone labels can repeat and can have gaps.

Process `events` in array order. Each `[tick, edits]` is one indivisible transaction.
Ticks are nondecreasing. Equal ticks still represent distinct ordered transactions.
An edit `[id, primary, spare, cpu, ram, lag]` creates or replaces the lease with
that id. Primary and spare are gateway indices in different zones. An edit `[id]`
removes a lease, doing nothing for an absent id. An id appears at most once per
transaction. Apply all edits together before checking capacity.

## Drain and failover policy

* Removal or a primary change retains the **old** CPU and RAM on the old primary
  from this tick up to, but excluding, this tick plus the old lag. {refresh}
  Zero lag means instant release. Drains are independent of id reuse and can overlap.
  Process all expirations due at or before a transaction before attempting its edits.
  Retired leases lose their standby requirement immediately.
* Check normal operation and every possible **single** zone outage independently.
  A surviving gateway carries all its drains and all its primary leases.
  For each lease whose primary is in the failed zone, its spare additionally needs
  `ceil(cpu * {rules["surge_percent"]} / 100)` CPU and the full RAM amount.
  Round each lease separately. Failed gateways carry no load. Never place a drain on a spare.
* Accept precisely when both limits hold on every surviving gateway in every
  scenario. On rejection discard every edit and newly proposed drain. Earlier
  expirations remain effective. Outages are hypothetical and never alter the log.

## Output

Emit one JSON array per input line, one entry per transaction in order.
Use `null` for acceptance. For rejection give **any** pair of integers
`[gateway, zoneLabel]` proving that this surviving gateway would exceed at least
one limit in the tentative state. Use `-1` for normal operation or an actual
failed zone label different from the gateway's own. No other output.

Up to 40,000 gateways and 150,000 transactions with up to 150,000 total edits
per line. There is at least one gateway. Limits, CPU and RAM are positive integers.
All input numbers are integers from 0 through 1,000,000,000. Plan for large
fan-in at a single spare and repeated rejections. Aim for near-linear total work
up to logarithmic factors. Scanning all active leases or zones per edit will be costly.

### Example stdin
```jsonl
{json.dumps(sample)}
{json.dumps(empty)}
```

### Example stdout
```jsonl
[null, [2, 0], null, [0, -1], null]
[]
```

At tick zero, the second request would send seven RAM units to gateway 2
on a zone 0 failure. At tick one, the two leases can coexist because their
primaries are in different zones. Four RAM units still drain on gateway 0 until
tick three. The six-unit request fits there only after that release.
"""


def make(seed: int, level: int, variant: int) -> dict:
    if (
        any(type(x) is not int for x in (seed, level, variant))
        or level not in (1, 2, 3)
        or variant not in range(8)
    ):
        raise ValueError("expected integer seed, level 1..3 and variant 0..7")
    rules = {"surge_percent": 100 + seed % 101, "drain_on_refresh": bool(seed // 101 % 2)}
    strategy = {
        "retirement": "buckets" if variant & 1 else "timers",
        "pressure": "tree" if variant & 2 else "heap",
        "admission": "grouped" if variant & 4 else "journal",
    }
    defects = [
        "credit_after_move" if seed & 1 else "retain_same_spare",
        "closed_drain" if seed & 2 else "reuse_new_lag",
        "leak_primary" if seed & 4 else "leak_spare",
    ][:level]
    reference = {
        "worker.py": _source("app/worker"),
        "routing.py": _policy(_source("app/routing"), rules),
        "drain.py": _policy(_source("app/drain"), rules),
        **{f"{k}.py": _source(f"app/{v}") for k, v in strategy.items()},
    }
    return {
        "title": "Gateway reservations during a rolling deployment",
        "instruction": _ticket(rules),
        "starter": _inject(reference, defects),
        "reference": reference,
        "alternative": {"worker.py": _policy(_source("app/alternative"), rules)},
        "judge": _policy(_source("validator"), rules)
        + "\n\n"
        + _replace(_source("workloads"), "SEED = 0", f"SEED = {seed}"),
        "defects": defects,
        "algorithm": "/".join(strategy.values()),
        "rules": rules,
    }


def audit(seed: int, level: int, variant: int) -> dict:
    return inspect_repairs(make(seed, level, variant), _inject)


def mutation_report(seed: int = 172106467968617484) -> dict[str, bool]:
    return inspect_validator(make(seed, 3, 0))
