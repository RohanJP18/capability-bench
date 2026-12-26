"""Development-only H5 LFU workload. Expected outputs stay outside the V12 worker."""

import ast
import json
import random
import re
import time
import uuid
from pathlib import Path

from ...v12 import sandbox
from ..local_generation import sources
from . import Hold, digest, encode, key, need
from .source_tasks import _tree_root

FIX = "e96310286ed0f5a8bcb5a2f52adc1bab7ebe8634"
_TASK = "fa652eb77518c527ae12468510195e22fd073e9eb1d73c3ec6c9d9cb7401e3d7"
_MODULE = "src/cachetools/__init__.py"
_SPEC = next(row for row in sources.OPEN if row["origin"] == "tkem/cachetools")
_SUITE = sorted(_SPEC["suite"])
_ROOTS = {
    "starter": "8c7ed99dcc538a638134eb9781acf56aadac4fe4caf919e812bef27c552f4e02",
    "reference": "b7651dd3d1ba9def5f4848094a9ad95ab27ed081d0613f2b97f1f36d9a70e570",
}
_MECHANISM = "frequency_ties"
_SIZES = (16, 256, 4096)
_PAIRS = 2048
_LIMIT_NS = 20_000
_TICKET = """Cachetools | LFU eviction order | H5 v1

When entries have equal use counts, LFUCache sometimes drops the most recently
used one. With capacity two, insert A then B, read B then A, and insert C.
B should leave and A and C should remain.

Evict the least frequently used entry. Break ties by evicting the one used
least recently. Insertion counts as one use. Successful reads and overwrites
each count as another use. Membership checks do not count. Deletion and clear
discard usage history. Reinsertion starts fresh. Apply this rule both when
making room and when returning a key and value from popitem().

Change only the LFUCache class in src/cachetools/__init__.py. Keep the public
API, sizing behavior, other classes and tests intact.

Runtime is measured on one Python 3.12 worker separately from coding time.
Fill caches of 16, 256 and 4096 distinct integer keys at unit size. Read every
fourth key in insertion order. Time 2048 pairs of popitem() and insertion of a
fresh key, including recording returned pairs. Exclude setup and result checks.
Use one warmup and five fresh runs per size. Measure process CPU time in ns.
At 4096 entries the median cost must be below 20 microseconds per pair.
Hold if fewer than four runs agree beyond a 10% margin or the fourth fastest
time exceeds 1.5 times the second fastest. Smaller sizes are diagnostic.
"""


def _check_task(task):
    # Batch may only receive these exact historical bytes or our scripted controls.
    src = task["source"]
    need(
        task["task_id"] == _TASK
        and src["origin"] == _SPEC["origin"]
        and src["pinned_revision"] == _SPEC["revision"]
        and src["fix_commit"] == FIX
        and src["parent_commit"] == "825bf661a71b910693b0b289ec3ee12978046b73"
        and src["production_paths"] == [_MODULE]
        and src["acceptance_test_paths"] == _SUITE
        and not task.get("test_support_files"),
        "unsupported H5 LFU history or test suite",
    )
    for tree, expected in _ROOTS.items():
        files, modes = task[tree + "_files"], task[tree + "_modes"]
        need(
            files.keys() == modes.keys()
            and all(type(raw) is bytes for raw in files.values())
            and _tree_root(files, modes) == src[tree + "_root"] == expected,
            f"unverified {tree} tree",
        )


def _step(live, capacity, op):
    """Small oracle. Iteration is oldest use first, so min breaks ties by recency."""
    action, *args = op
    result = None
    if action in ("get", "put"):
        k = args[0]
        if action == "get":
            result = live[k][0]
        if k not in live and len(live) == capacity:
            del live[min(live, key=lambda i: live[i][1])]
        _, uses = live.pop(k, (None, 0))
        live[k] = (args[1] if action == "put" else result, uses + 1)
    elif action == "del":
        del live[args[0]]
    elif action == "pop":
        k = min(live, key=lambda i: live[i][1])
        result = [k, live.pop(k)[0]]
    elif action == "contains":
        result = args[0] in live
    elif action == "clear":
        live.clear()
    else:
        raise ValueError("unknown cache operation")
    return [result, len(live), [[i, live[i][0]] for i in sorted(live)]]


def _oracle(capacity, ops):
    live = {}
    return [_step(live, capacity, op) for op in ops]


def _case(seed, phase, capacity):
    rng = random.Random(key("h5-lfu-case", [seed, phase, capacity]))
    keys = rng.sample(range(1_000_000), capacity + 3)
    if capacity == 2:
        # Reverse promotion order on neighboring keys, independently of key magnitude.
        base = rng.randrange(100_000, 200_000) * 16
        keys[:2] = [base + 1, base + 2]
    ops = []
    live = {}

    def emit(action, *args):
        op = [action, *args]
        ops.append(op)
        _step(live, capacity, op)

    def put(k):
        emit("put", k, rng.randrange(100_000))

    # Reach capacity, promote in a different order, then disturb and recreate a tie.
    for k in keys[:capacity]:
        put(k)
    for k in reversed(keys[:capacity]):
        if phase == "challenge" and k == keys[0]:
            put(k)
        else:
            emit("get", k)
    emit("contains", keys[capacity - 1])
    emit("pop")
    put(keys[capacity - 1])
    emit("del", keys[0])
    put(keys[0])
    put(keys[capacity])
    emit("clear")
    put(keys[0])
    emit("get", keys[0])
    put(keys[1])
    emit("pop")
    # After an explicit deletion a previously hot key can become the oldest
    # single-use item. Carrying the old frequency forward reverses this victim.
    if capacity > 1:
        a, b = keys[-2:]
        emit("clear")
        put(a)
        emit("get", a)
        emit("del", a)
        put(a)
        put(b)
        emit("pop")
    for _ in range(36):
        choice = rng.randrange(8)
        if not live or choice < 3:
            put(rng.choice(keys))
        elif choice == 3:
            emit("pop")
        elif choice == 4:
            emit("contains", rng.choice(keys))
        else:
            emit("del" if choice == 5 else "get", rng.choice(list(live)))
    return {"phase": phase, "capacity": capacity, "ops": ops, "expected": _oracle(capacity, ops)}


def _cases(seed):
    return [_case(seed, phase, n) for phase in ("screen", "challenge") for n in (1, 2, 3, 7)]


def _loads(seed):
    # Nonoverlapping keys within a trace. Only parameters go to the worker.
    rng = random.Random(key("h5-lfu-cost", seed))
    return [[size, rng.randrange(1 << 24), rng.randrange(3, 1000, 2)] for size in _SIZES]


def profile(task, seed=0):
    """Return a ticket and its private edition commitment for the pinned repair."""
    _check_task(task)
    need(type(seed) is int and 0 <= seed < 2**64, "invalid workload seed")
    edition = key(
        "h5-lfu-v1",
        [_TASK, seed, _TICKET, _cases(seed), _loads(seed), digest(Path(__file__).read_bytes())],
    )
    return {"public_prompt": _TICKET, "mechanism": _MECHANISM, "edition_id": edition}


def _timing_decision(samples):
    if len(samples) != 5 or any(type(t) is not int or t <= 0 for t in samples):
        return "hold"
    _, second, _, fourth, _ = sorted(samples)
    if 2 * fourth > 3 * second:
        return "hold"
    if 10 * fourth < 9 * _PAIRS * _LIMIT_NS:
        return "pass"
    if 10 * second > 11 * _PAIRS * _LIMIT_NS:
        return "slow"
    return "hold"


def _native_ok(native, expected):
    return (
        bool(expected)
        and native["code"] == 0
        and native["collected"] == native["passed"] == expected
        and not native["failed"]
    )


def _backend(*, controls):
    try:
        image = sandbox.image_id()
    except FileNotFoundError as exc:
        if controls:
            return sandbox.batch, sandbox.BASE
        raise Hold("V12 run image missing for submission") from exc
    need(re.fullmatch(r"sha256:[0-9a-f]{64}", image), "invalid V12 image identity")
    try:
        _, actual = sandbox.call("image", "inspect", "--format", "{{.Id}}", image)
    except sandbox.InfrastructureError as exc:
        if controls and "no such image" in str(exc).lower():
            return sandbox.batch, sandbox.BASE
        raise
    need(actual.strip() == image, "V12 image mismatch")
    return sandbox.run, image


# Independently implement the documented Cache interface on the starter. The
# efficient control bounds stale heap entries, the slow one scans live ranks.
_CONTROL = """
class LFUCache(Cache):
    policy = "heap"

    def __init__(self, maxsize, getsizeof=None):
        super().__init__(maxsize, getsizeof)
        self.clear()

    def clear(self):
        super().clear()
        self.rank = {}
        self.heap = []
        self.discarded = {}
        self.tick = 0

    def _record(self, k):
        self.tick += 1
        old, first = self.rank.get(k, (self.discarded.pop(k, 0), self.tick))
        count = 1 if self.policy == "lru" else old + 1
        stamp = first if self.policy == "fifo_tie" else self.tick
        self.rank[k] = count, stamp
        if self.policy in ("heap", "stale"):
            heapq.heappush(self.heap, (count, stamp, k))
            if len(self.heap) > 2 * len(self.rank) + 32:
                self.heap = [(*v, i) for i, v in self.rank.items()]
                heapq.heapify(self.heap)

    def __setitem__(self, k, value):
        super().__setitem__(k, value)
        self._record(k)

    def __getitem__(self, k):
        value = super().__getitem__(k)
        if k in self.rank:
            self._record(k)
        return value

    def __delitem__(self, k):
        super().__delitem__(k)
        frequency, _ = self.rank.pop(k)
        if self.policy == "stale":
            self.discarded[k] = frequency

    def popitem(self):
        if not self.rank:
            raise KeyError("empty cache") from None
        if self.policy in ("heap", "stale"):
            while True:
                count, stamp, k = heapq.heappop(self.heap)
                if self.rank.get(k) == (count, stamp):
                    break
        else:
            k = min(self.rank, key=self.rank.__getitem__)
        value = super().__getitem__(k)
        del self[k]
        return k, value


"""


def _parts(raw):
    start = raw.index(b"class LFUCache(Cache):")
    end = raw.index(b"class LRUCache(Cache):", start)
    return raw[:start], raw[end:]


def _control(task, policy):
    if policy in _ROOTS:
        return task[policy + "_files"]
    starter = task["starter_files"]
    before, after = _parts(starter[_MODULE])
    body = _CONTROL.replace('"heap"', f'"{policy}"', 1).lstrip().encode()
    return {**starter, _MODULE: before + body + after}


# This script is data for V12, never imported or evaluated by the host.
_WORKER = r"""
import contextlib, hashlib, importlib, io, json, sys
from time import process_time_ns
importlib.invalidate_caches()
import pytest

suite, traces, loads, pairs = json.loads(sys.argv[1])
class Log:
    def __init__(self):
        self.collected, self.passed, self.failed = [], [], []

    def pytest_collection_finish(self, session):
        self.collected = sorted(item.nodeid for item in session.items)

    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            if report.passed:
                self.passed.append(report.nodeid)
            if report.failed:
                self.failed.append(report.nodeid)

def exercise(capacity, ops, rows):
    # Observing values can promote keys. Replay each prefix on a fresh instance
    # so observations have no effect on any subsequent operation.
    for stop in range(1, len(ops) + 1):
        cache = LFUCache(capacity)
        for action, *args in ops[:stop]:
            result = None
            if action == "put":
                cache[args[0]] = args[1]
            elif action == "get":
                result = cache[args[0]]
            elif action == "del":
                del cache[args[0]]
            elif action == "pop":
                result = cache.popitem()
            elif action == "contains":
                result = args[0] in cache
            elif action == "clear":
                cache.clear()
        rows.append([result, cache.currsize, [[k, cache[k]] for k in sorted(cache)]])

def benchmark(size, start, step):
    keys = range(start, start + (size + pairs) * step, step)
    samples, checks = [], []
    for trial in range(6):
        cache = LFUCache(size)
        for k in keys[:size]:
            cache[k] = -k
        for k in keys[:size:4]:
            cache[k]
        removed = []
        begin = process_time_ns()
        for k in keys[size:]:
            removed.append(cache.popitem())
            cache[k] = -k
        elapsed = process_time_ns() - begin
        if trial:
            samples.append(elapsed)
        final = [removed, cache.currsize, [[k, cache[k]] for k in sorted(cache)]]
        checks.append(hashlib.sha256(json.dumps(final).encode()).hexdigest())
    return {"capacity": size, "samples_ns": samples, "checks": checks}

log = Log()
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    code = pytest.main(["-q", "-p", "no:cacheprovider", "--tb=no", *suite], plugins=[log])
    report = {"native": {"code": int(code), "collected": log.collected,
                         "passed": sorted(log.passed), "failed": sorted(log.failed)}}
    if code in (0, 1):
        from cachetools import LFUCache
        report["observed"] = []
        for capacity, ops in traces:
            rows = []
            try:
                exercise(capacity, ops, rows)
            except Exception as exc:
                rows.append({"exception": type(exc).__name__})
            report["observed"].append(rows)
        if code == 0:
            report["timings"] = [benchmark(*params) for params in loads]
print(json.dumps(report, separators=(",", ":")))
"""


def _cost_check(params):
    size, start, stride = params
    keys = list(range(start, start + (size + _PAIRS) * stride, stride))
    # After setup, the touched quarter outrank every unpromoted entry.
    waiting = [k for i, k in enumerate(keys) if i >= size or i % 4]
    removed = [[k, -k] for k in waiting[:_PAIRS]]
    survivors = sorted(keys[:size:4] + waiting[_PAIRS:])
    result = [removed, size, [[k, -k] for k in survivors]]
    return digest(json.dumps(result).encode())


def _run(backend, files, cases, loads):
    runner, image = backend
    if runner is sandbox.run:
        need(sandbox.image_id() == image, "V12 image changed")
    traces = [[case["capacity"], case["ops"]] for case in cases]
    args = [json.dumps([_SUITE, traces, loads, _PAIRS])]
    run_id = key("h5-lfu-run", uuid.uuid4().hex)
    started = time.monotonic_ns()
    raw = runner(files, _WORKER, args=args, timeout=90)
    elapsed = time.monotonic_ns() - started
    need(len(raw) < 1_000_000, "oversized V12 result")
    result = json.loads(raw)
    native = result["native"]
    need(
        type(native["code"]) is int and native["code"] in (0, 1) and native["collected"],
        "upstream collection failed",
    )
    observations = result["observed"]
    need(len(observations) == len(cases), "missing hidden trace")
    mismatches = []
    for i, (case, observed) in enumerate(zip(cases, observations, strict=True)):
        need(
            type(observed) is list
            and 0 < len(observed) <= len(case["ops"])
            and (len(observed) == len(case["ops"]) or isinstance(observed[-1], dict)),
            "missing operation",
        )
        for j, actual in enumerate(observed):
            expected = case["expected"][j]
            if json.dumps(expected) != json.dumps(actual):
                mismatches.append({"case": i, "step": j, "actual": actual})
                break
    timings = result.get("timings", [])
    wrong_outputs = []
    if native["code"] == 0:
        need(len(timings) == len(loads), "missing cost curve")
        for params, row in zip(loads, timings, strict=True):
            need(row["capacity"] == params[0], "changed performance input")
            checks = row.pop("checks")
            need(len(checks) == 6 and len(set(checks)) == 1, "unstable performance output")
            row["output_digest"] = checks[0]
            if checks[0] != _cost_check(params):
                wrong_outputs.append(params[0])
            samples = row["samples_ns"]
            need(
                len(samples) == 5 and all(type(t) is int and t > 0 for t in samples),
                "invalid CPU samples",
            )
            row["median_ns_per_pair"] = sorted(samples)[2] // _PAIRS
    encode(result)  # Only canonical JSON values can enter the evidence ledger.
    return {
        "run_id": run_id,
        "elapsed_ns": elapsed,
        "production_sha256": digest(files[_MODULE]),
        "native": native,
        "hidden_digest": key("h5-lfu-observations", observations),
        "mismatches": mismatches,
        "wrong_outputs": wrong_outputs,
        "timings": timings,
        "performance": _timing_decision(timings[-1]["samples_ns"]) if timings else "unmeasured",
    }


_NEGATIVE = {
    "starter": ("test_lfu_tie", "test_lfu_tie_insert_only"),
    "lru": ("test_lfu",),
    "fifo_tie": ("test_lfu_tie",),
    "stale": (),
}
_POLICIES = {"reference": "reference", "alternative": "heap", "slow": "slow"}
_ERRORS = (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError)


def _check_controls(evidence):
    rows = evidence["controls"]
    expected = rows["reference"]["native"]["collected"]
    need(len(set(expected)) == len(expected) == 257, "incomplete reference inventory")
    need(rows.keys() == _POLICIES.keys() | _NEGATIVE.keys(), "incomplete controls")
    need(len({r["production_sha256"] for r in rows.values()}) == len(rows), "duplicate control")
    for name in _POLICIES:
        row = rows[name]
        need(_native_ok(row["native"], expected), f"{name} failed preservation or coverage")
        need(not row["mismatches"], f"{name} failed hidden behavior")
        need(not row["wrong_outputs"], f"{name} failed performance output checks")
        samples = row["timings"][-1]["samples_ns"]
        target = "slow" if name == "slow" else "pass"
        need(_timing_decision(samples) == target, f"{name} inconclusive performance separation")
    for name, failures in _NEGATIVE.items():
        native = rows[name]["native"]
        need(
            native["collected"] == expected
            and native["code"] == int(bool(failures))
            and sorted(native["passed"] + native["failed"]) == expected
            and native["failed"] == [f"tests/test_lfu.py::LFUCacheTest::{f}" for f in failures],
            f"{name} missing intended call failure or coverage",
        )
        witnessed = set()
        for mismatch in rows[name]["mismatches"]:
            case = evidence["cases"][mismatch["case"]]
            step = mismatch["step"]
            if case["ops"][step] == ["pop"] and isinstance(mismatch["actual"], list):
                if mismatch["actual"][0][0] != case["expected"][step][0][0]:
                    witnessed.add(case["phase"])
        need(witnessed == {"screen", "challenge"}, f"{name} lacks wrong-victim witnesses")


def _report(state, evidence, reason=None):
    return {
        "passed": state == "passed",
        "state": state,
        "diagnostic_only": True,
        "mechanism": _MECHANISM,
        "evidence": evidence,
        "evidence_id": key("h5-lfu-evidence", evidence),
        "reason": reason,
    }


def validate(task, seed=0):
    """Calibrate a single repair unit (unchanged and complete) and five controls."""
    evidence = {}
    try:
        edition = profile(task, seed)["edition_id"]
        backend = _backend(controls=True)
        cases, loads = _cases(seed), _loads(seed)
        controls = {}
        evidence.update(
            task_id=_TASK,
            edition_id=edition,
            seed=seed,
            image=backend[1],
            backend=backend[0].__name__,
            cases=cases,
            loads=loads,
            pairs=_PAIRS,
            limit_ns_per_pair=_LIMIT_NS,
            controls=controls,
        )
        for name in (*_POLICIES, *_NEGATIVE):
            files = _control(task, _POLICIES.get(name, name))
            row = _run(backend, files, cases, loads)
            row["tree_root"] = _tree_root(files, task["starter_modes"])
            controls[name] = row
        _check_controls(evidence)
    except Hold as exc:
        return _report("held", evidence, str(exc))
    except (sandbox.InfrastructureError, OSError):
        return _report("held", evidence, "V12 control runner unavailable")
    except _ERRORS:
        return _report("held", evidence, "invalid task or control response")
    return _report("passed", evidence)


def _submission(task, files):
    starter = task["starter_files"]
    need(
        type(files) is dict
        and files.keys() == starter.keys()
        and all(type(data) is bytes for data in files.values())
        and all(files[k] == v for k, v in starter.items() if k != _MODULE),
        "submission changed tests, metadata or file roster",
    )
    before, after = _parts(starter[_MODULE])
    body = files[_MODULE]
    need(
        len(body) <= 600_000 and body.startswith(before) and body.endswith(after),
        "submission changed code outside LFUCache",
    )
    try:
        statements = ast.parse(body[len(before) : -len(after)].decode("utf-8")).body
    except SyntaxError as exc:
        raise Hold("invalid LFUCache class") from exc
    need(
        len(statements) == 1
        and isinstance(statements[0], ast.ClassDef)
        and statements[0].name == "LFUCache",
        "only the LFUCache class may change",
    )


def grade(task, files, report, seed=0):
    """Check a full submitted byte tree against a trusted local calibration record.

    The digest catches accidental record changes. It is not a signature. Never
    accept the report from the solver or send submissions through BuildKit.
    """
    evidence = {}
    try:
        edition = profile(task, seed)["edition_id"]
        prior = report["evidence"]
        need(
            encode(report) == encode(_report("passed", prior))
            and prior["edition_id"] == edition
            and prior["task_id"] == _TASK
            and prior["seed"] == seed,
            "missing or mismatched control evidence",
        )
        _check_controls(prior)
        _submission(task, files)
        backend = _backend(controls=False)
        need(backend[1] == prior["image"], "recalibrate controls on the submission image")
        evidence.update(
            task_id=_TASK, edition_id=edition, image=backend[1], calibration=report["evidence_id"]
        )
        row = _run(backend, files, _cases(seed), _loads(seed))
        evidence["submission"] = row
        expected = prior["controls"]["reference"]["native"]["collected"]
        native = row["native"]
        need(
            native["collected"] == expected
            and sorted(native["passed"] + native["failed"]) == expected
            and native["code"] == int(bool(native["failed"])),
            "lost native coverage",
        )
        if native["failed"] or row["mismatches"] or row["wrong_outputs"]:
            return _report("failed", evidence, "semantic")
        if row["performance"] == "slow":
            return _report("failed", evidence, "performance")
        need(row["performance"] == "pass", "unstable performance")
    except Hold as exc:
        return _report("held", evidence, str(exc))
    except (sandbox.InfrastructureError, OSError):
        return _report("held", evidence, "V12 submission runner unavailable")
    except _ERRORS:
        return _report("held", evidence, "invalid submission or control response")
    return _report("passed", evidence)
