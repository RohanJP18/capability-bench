"""H7 D. Historical RRCache churn, native correctness and repeated CPU controls."""

import json
import time
from statistics import median

from ...v12 import sandbox
from . import Hold, digest, h5_validation, key, need, require

SIZES = (4096, 16384)
SHAPES = ("pop_int", "replace_str")
CELLS = tuple(f"{shape}_{n}" for shape in SHAPES for n in SIZES)
PAIRS = 2048
ROUNDS = 11
RUNS = 5 * ROUNDS
SEED = 7109
TIMEOUT = 120
CONTROLS = dict(reference="pass", alternative="pass", starter="slow", slow="slow", wrong="wrong")
MODULE = "src/cachetools/__init__.py"
TICKET = """Optimize cachetools.RRCache for high turnover on Python 3.12.
The current cache works but evicting from a full cache is expensive. Preserve its
mapping behavior, size accounting (including custom getsizeof), updates, explicit
deletion, empty-cache errors, and automatic eviction. Preserve the choice property
and call the supplied chooser once per eviction with an indexable sequence of all
live keys, one entry per key, in any order. The chooser may iterate or index the
sequence and can raise. Translate IndexError to KeyError and propagate other
exceptions, including ValueError from min on an empty cache. Preserve the
default random.choice. Use only the supplied source and standard library.
You can edit any supplied module."""


def cost_ticket(limits):
    rows = "\n".join(f"* {cell} below {limits[cell]} ns" for cell in CELLS)
    return f"""Time {PAIRS} consecutive replacements on an initially full unit-size cache.
pop_int uses distinct integer keys and explicit popitem then insert. replace_str
uses distinct string keys and insertion at capacity. The suffix gives capacity.
Each eviction uses a seeded random index via a custom chooser. CPU time includes
choice, recording results and insertion. Exclude key generation, filling and
validation. After one warmup, use {ROUNDS} rounds of five fresh runs per workload.
For each position take the median across rounds. Total process CPU limits per
sample (four times the slower of two expert medians) are
{rows}
Every workload must pass. At least four samples must be below 90% of the limit
for a clear pass. Four above 110% is slow. Borderline measurements or a fourth
fastest sample over 1.5 times the second fastest are inconclusive."""


# Independent control. Present a read-only Sequence over a dense integer-keyed
# mapping, separate from the cache. Arbitrary positional removals use the tail.
_ALTERNATIVE = b"""
class _Positions(collections.abc.Sequence):
    def __init__(self):
        self.at = {}
        self.position = {}

    def __len__(self):
        return len(self.at)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self.at[j] for j in range(*i.indices(len(self)))]
        if i < 0:
            i += len(self)
        if i not in self.at:
            raise IndexError(i)
        return self.at[i]

    def add(self, key):
        if key not in self.position:
            i = len(self)
            self.position[key] = i
            self.at[i] = key

    def remove(self, key):
        i = self.position.pop(key)
        last = self.at.pop(len(self) - 1)
        if i < len(self):
            self.at[i] = last
            self.position[last] = i

"""
_METHODS = b"""
        self.__positions = _Positions()

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self.__positions.add(key)

    def __delitem__(self, key):
        super().__delitem__(key)
        self.__positions.remove(key)
"""


def controls(starter, reference):
    """Build every variant from registered project bytes, with no host execution."""
    raw = starter[MODULE]
    call = b"self.__choice(list(self))"
    init = b"        self.__choice = choice\n"
    header = b"class RRCache(Cache):"
    require(all(raw.count(token) == 1 for token in (call, init, header)), "RRCache source drift")
    alt = raw.replace(header, _ALTERNATIVE + header).replace(init, init + _METHODS)
    alt = alt.replace(call, b"self.__choice(self.__positions)")
    slow = raw.replace(call, b"self.__choice(tuple(self))")
    wrong = reference[MODULE].replace(b"self.__choice(self.__keys)", b"self.__keys[-1]")
    require(len({raw, reference[MODULE], alt, slow, wrong}) == len(CONTROLS), "duplicate control")
    return dict(
        reference=reference,
        alternative=starter | {MODULE: alt},
        starter=starter,
        slow=starter | {MODULE: slow},
        wrong=reference | {MODULE: wrong},
    )


# Both strings below run only inside the existing restricted V12 guest.
CHECKS = b"""
import pytest
from cachetools import RRCache


def test_choice():
    expected = {}
    seen = []

    def choose(keys):
        assert len(keys) == len(expected) and set(keys) == set(expected)
        assert keys[-1] in expected and keys[0] in expected
        seen.append(keys[-1])
        return seen[-1]

    cache = RRCache(13, choice=choose)
    for i in range(13):
        cache[i] = expected[i] = i
    for i in range(40):
        key = min(expected)
        cache[key] = expected[key] = -i
        del cache[key]
        del expected[key]
        cache[key] = expected[key] = i
        removed, value = cache.popitem()
        assert len(seen) == i + 1 and removed == seen[-1]
        assert value == expected.pop(removed)
        cache[i+13] = expected[i+13] = i
        assert dict(cache) == expected and cache.currsize == len(expected)


def test_weight_growth_and_rejection():
    cache = RRCache(7, choice=min, getsizeof=len)
    for k in (3, 2, 1):
        cache[k] = b'ab'
    cache[1] = b'abcd'
    assert dict(cache) == {1:b'abcd', 3:b'ab'} and cache.currsize == 6
    with pytest.raises(ValueError):
        cache[1] = b'x' * 8
    assert cache.popitem() == (1, b'abcd')
    assert cache.popitem() == (3, b'ab')
    with pytest.raises(ValueError):
        cache.popitem()
    with pytest.raises(KeyError):
        RRCache(5).popitem()
"""

# The order of the live sequence is unspecified. Validate the actual chooser
# transcript against an independent mapping instead of requiring expert order.
_WORKLOAD = """
import random
from time import process_time_ns

def sample(size, shape, seed):
    from cachetools import RRCache
    rng = random.Random(seed)
    picks, removed = [], []
    def select(keys):
        victim = rng.choice(keys)
        picks.append(victim)
        return victim
    pool = range(seed, seed + size + pairs)
    keys = list(pool) if shape == 'pop_int' else ['item-' + str(i) for i in pool]
    initial = {k: i for i, k in enumerate(keys[:size])}
    fresh = list(enumerate(keys[size:], size))
    cache = RRCache(size, choice=select)
    cache.update(initial)
    begin = process_time_ns()
    if shape == 'pop_int':
        for i, k in fresh:
            removed.append(cache.popitem())
            cache[k] = i
    else:
        for i, k in fresh:
            cache[k] = i
    elapsed = process_time_ns() - begin
    if len(picks) != pairs:
        return elapsed, False
    for j, (victim, (i, k)) in enumerate(zip(picks, fresh)):
        if victim not in initial:
            return elapsed, False
        value = initial.pop(victim)
        if removed and removed[j] != (victim, value):
            return elapsed, False
        initial[k] = i
    return elapsed, cache.currsize == len(cache) == size and dict(cache) == initial

rows = {}
if code == 0:
    for shape in shapes:
        for size in sizes:
            times, verified = [], 0
            for j in range(1 + runs):
                try:
                    elapsed, correct = sample(size, shape, seed0 + j)
                except Exception:
                    elapsed, correct = 0, False
                if j:
                    times.append(elapsed)
                verified += int(correct)
            rows[shape + '_' + str(size)] = dict(samples_ns=times, verified=verified)
print('H7OUTPUT' + json.dumps(rows))
"""
WORKER = (
    h5_validation._WORKER
    + f"\nsizes, shapes, pairs, seed0 = {SIZES!r}, {SHAPES!r}, {PAIRS}, {SEED}\n"
    + f"runs = {RUNS}\n"
    + _WORKLOAD
)


def decision(samples, limit):
    """Reject missing or unstable samples, then require 4 of 5 beyond the margin."""
    if (
        type(samples) is not list
        or len(samples) != 5
        or any(type(t) is not int or t <= 0 for t in samples)
    ):
        return "hold"
    _, low, _, high, _ = sorted(samples)
    if 2 * high > 3 * low:
        return "hold"
    if 10 * high < 9 * limit:
        return "pass"
    if 10 * low > 11 * limit:
        return "slow"
    return "hold"


def samples(raw):
    """All runs must be present. Interleave positions to spread host load."""
    need(
        type(raw) is list and len(raw) == RUNS and all(type(t) is int and t > 0 for t in raw),
        "invalid timing block",
    )
    return [median(raw[i::5]) for i in range(5)]


def limits(references):
    need(len(references) == 2 and all(set(r) == set(CELLS) for r in references), "incomplete cells")
    result = {}
    for cell in CELLS:
        need(all(r[cell]["verified"] == RUNS + 1 for r in references), "incorrect reference output")
        times = [samples(r[cell]["samples_ns"]) for r in references]
        centers = [median(t) for t in times]
        need(2 * max(centers) <= 3 * min(centers), "unstable reference")
        result[cell] = 4 * max(centers)
        need(all(decision(t, result[cell]) == "pass" for t in times), "noisy reference")
    return result


def evaluate(native, cells, inventory, budgets):
    passed, failed = native["passed"], native["failed"]
    need(
        inventory
        and native["collected"] == sorted(set(inventory)) == inventory
        and sorted(passed + failed) == inventory
        and failed == native["call_failures"]
        and native["exit_code"] == int(bool(failed)),
        "native inventory or execution changed",
    )
    successes = set(passed)
    checks = {node: node in successes for node in inventory}
    if failed:
        need(not cells, "timing despite native failure")
        return dict(checks=checks, cost="na")
    need(set(cells) == set(budgets) == set(CELLS), "missing timing cell")
    for cell in CELLS:
        checks[cell] = cells[cell]["verified"] == RUNS + 1
    if not all(checks.values()):
        return dict(checks=checks, cost="na")
    outcomes = {c: decision(samples(cells[c]["samples_ns"]), budgets[c]) for c in CELLS}
    need("hold" not in outcomes.values(), "unstable or borderline timing")
    return dict(
        checks=checks, cost="slow" if "slow" in outcomes.values() else "pass", outcomes=outcomes
    )


def tree(files):
    return key("h7-rr-tree", {path: digest(raw) for path, raw in files.items()})


def measure(plan, files):
    require(
        type(files) is dict
        and files.keys() == plan["controls"]["starter"].keys()
        and all(type(raw) is bytes and len(raw) <= 2 << 20 for raw in files.values())
        and sum(map(len, files.values())) <= 8 << 20,
        "invalid submission",
    )
    need(sandbox.image_id() == plan["manifest"]["image"], "image changed")
    started = time.monotonic_ns()
    try:
        text = sandbox.run(files | plan["suite"], WORKER, args=plan["args"], timeout=TIMEOUT)
        native, loads = text.rsplit("H5OUTPUT", 1)[1].split("H7OUTPUT", 1)
        row = dict(native=json.loads(native), cells=json.loads(loads))
    except (sandbox.InfrastructureError, IndexError, ValueError) as exc:
        raise Hold("V12 timing run unavailable") from exc
    row.update(started_ns=started, elapsed_ns=time.monotonic_ns() - started, tree_root=tree(files))
    row["run_id"] = key("h7-rr-run", row)
    return row
