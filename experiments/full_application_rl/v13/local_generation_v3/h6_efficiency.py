"""H6 LFU calibration. Measure eviction after promotion as well as steady churn."""

import hashlib
import json
from pathlib import Path

from ...v12 import sandbox
from . import Hold, digest, encode, key, need, valid_id
from . import h5_workloads as base
from .source_tasks import _tree_root

_FAST = (
    Path(__file__).resolve().parents[4]
    / "results/full-application-rl/v13/local-generation-v3/h-v6/private"
    / base._TASK
    / "alternative"
    / base._MODULE
)
_FAST_SHA = "1ec32980a18eb1398a8136b371a6fd9f5ebf786bc7b390e8b0e0d53a68ddcb47"
_INVENTORY = "77a1e38820662396a54ddfc6e49085537b04e27be4a3d65b2a9df75dfd6913d7"
_SEED = 6
_WIDTH = 8
_ROUNDS = 32
_PAIRS = _WIDTH * _ROUNDS
_BLOCKS = 5
_FACTOR = 24
_POLICIES = {"reference": "pass", "alternative": "pass", "slow": "slow", "heap": "slow"}
_TICKET = (
    base._TICKET.replace("H5 v1", "H6 v1")
    + f"""
For the 2048-pair workload at 4096, repeat the full block (warmup and five
fresh runs) {_BLOCKS} times. Average corresponding run times across blocks,
rounding down to whole ns, to get five samples for the rules above.

Also measure the first evictions after updates. Use the same capacities and
unit sizes. In each workload the integer keys form an increasing arithmetic
progression starting in [0, 2^24), with odd step from 3 through 999. Index
from zero. Start each round by filling a fresh cache with value -key.
Read the keys at indices 3, 7, 11, ... twice each. For each index 7, 15,
23, ... delete the key and immediately reinsert it with value -key. Then
visit all indices in reverse, overwriting odd indices with key + 1 and
reading even indices.

Time {_WIDTH} consecutive popitem() calls (record each result), followed by {_WIDTH}
insertions of the next fresh keys with value -key. Count this burst as
{_WIDTH} pairs. Sum the process CPU nanoseconds for {_ROUNDS} such bursts per run.
Exclude all setup, updates and checks. Check the reads, returned pairs,
size and remaining contents. After one full warmup, take one fresh round
from each of five measured runs in turn until every run has {_ROUNDS} rounds.
At 4096 entries the median burst cost per pair must be below {_FACTOR} times
the median cost per pair of a fixed grading baseline on the 2048-pair
workload at 4096. Calibrate once before solving on the same worker image
and round the limit down to whole ns after multiplying. Apply the same
margin and dispersion rules to this separate limit.
Both workloads must pass. Smaller sizes are diagnostic.
"""
)


def profile(task):
    """Bind private input identities without requiring access to the control file."""
    inherited = base.profile(task, _SEED)
    edition = key(
        "h6-lfu-v1",
        [inherited["edition_id"], _TICKET, _FAST_SHA, digest(Path(__file__).read_bytes())],
    )
    return dict(inherited, public_prompt=_TICKET, edition_id=edition)


def control(task, name):
    """Return the exact overlay also used by the independent behavior proof."""
    base._check_task(task)
    need(name in _POLICIES or name in base._NEGATIVE, "unknown LFU control")
    if name != "alternative":
        return base._control(task, name)
    raw = _FAST.read_bytes()
    need(digest(raw) == _FAST_SHA, "changed efficient LFU control")
    files = {**task["starter_files"], base._MODULE: raw}
    base._submission(task, files)
    return files


# Append a second JSON record to the unmodified H5 worker in the same V12 run.
# No expected values, baseline times or control identities enter the worker.
_BURST = (
    f"""
width, rounds, blocks = {_WIDTH}, {_ROUNDS}, {_BLOCKS}
"""
    + r"""
def burst(size, start, step):
    keys = range(start, start + (size + width) * step, step)
    fresh = keys[size:]
    totals = [0] * 6
    checks = [hashlib.sha256() for _ in totals]
    # Complete the warmup first. Interleave the five disjoint samples so
    # short changes in host load are not concentrated in a single sample.
    for block in range(2 * rounds):
        for trial in ([0] if block < rounds else range(1, 6)):
            cache = LFUCache(size)
            for k in keys[:size]:
                cache[k] = -k
            reads = []
            for k in keys[3:size:4]:
                reads.extend((cache[k], cache[k]))
            for k in keys[7:size:8]:
                del cache[k]
                cache[k] = -k
            for i in range(size - 1, -1, -1):
                k = keys[i]
                if i % 2:
                    cache[k] = k + 1
                else:
                    reads.append(cache[k])
            removed = []
            begin = process_time_ns()
            for _ in range(width):
                removed.append(cache.popitem())
            for k in fresh:
                cache[k] = -k
            elapsed = process_time_ns() - begin
            totals[trial] += elapsed
            state = [reads, removed, cache.currsize, [[k, cache[k]] for k in sorted(cache)]]
            checks[trial].update(json.dumps(state).encode())
    return {"capacity": size, "samples_ns": totals[1:], "checks": [c.hexdigest() for c in checks]}

with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    repeats = [benchmark(*loads[-1]) for _ in range(blocks - 1)] if code == 0 else []
    bursts = [burst(*params) for params in loads] if code == 0 else []
print(json.dumps([repeats, bursts]))
"""
)


def _expected(params):
    """Closed form, O(n) time per round and O(n) space. No cache implementation."""
    size, start, step = params
    keys = range(start, start + (size + _WIDTH) * step, step)
    reads = [-k for k in keys[3:size:4] for _ in range(2)]
    reads.extend(-k for k in reversed(keys[:size:2]))
    # Only indices 3 mod 8 retain the two extra reads. All others tie at two
    # uses, oldest first in reverse index order, including the reinsertions.
    order = [i for i in reversed(range(size)) if i % 8 != 3]
    items = [[k, k + 1 if i < size and i % 2 else -k] for i, k in enumerate(keys)]
    removed = [items[i] for i in order[:_WIDTH]]
    victims = set(order[:_WIDTH])
    live = [pair for i, pair in enumerate(items) if i not in victims]
    state = json.dumps([reads, removed, size, live]).encode()
    check = hashlib.sha256()
    for _ in range(_ROUNDS):
        check.update(state)
    return check.hexdigest()


def _decision(samples, limit):
    """The same 4-of-5 rule as H5, with a relative per-pair CPU budget."""
    if len(samples) != 5 or any(type(t) is not int or t <= 0 for t in samples):
        return "hold"
    _, second, _, fourth, _ = sorted(samples)
    if 2 * fourth > 3 * second:
        return "hold"
    if 10 * fourth < 9 * _PAIRS * limit:
        return "pass"
    if 10 * second > 11 * _PAIRS * limit:
        return "slow"
    return "hold"


def _steady(raw):
    """Average disjoint equal-work CPU samples without dropping any slow runs."""
    first, repeats = raw["steady"], raw["repeats"]
    if first["native"]["code"] != 0:
        need(not repeats, "unexpected steady samples")
        return first
    last = first["timings"][-1]
    blocks = [last, *repeats]
    need(len(blocks) == _BLOCKS, "missing steady block")
    for row in blocks:
        times = row["samples_ns"]
        need(
            row["capacity"] == base._SIZES[-1]
            and row["checks"] == last["checks"]
            and len(times) == 5
            and all(type(t) is int and t > 0 for t in times),
            "unstable or invalid steady block",
        )
    means = [sum(row["samples_ns"][i] for row in blocks) // _BLOCKS for i in range(5)]
    return dict(first, timings=[*first["timings"][:-1], dict(last, samples_ns=means)])


def _run(task, files, evidence, *, backend=None, replay=None):
    """Feed live or recorded native/trace results through the same H5 grader."""
    need((backend is None) != (replay is None), "missing or ambiguous LFU receipt")
    raw = {} if replay is None else replay["raw"]
    loads = evidence["loads"]

    def receive(tree, script, args, timeout):
        if replay is None:
            runner, image = backend
            need(runner is sandbox.run and image == sandbox.image_id(), "V12 image changed")
            result = runner(tree, script + _BURST, args=args, timeout=timeout)
            need(len(result) < 1_000_000, "oversized LFU result")
            steady, additional = result.splitlines()
            repeats, burst = json.loads(additional)
            raw.update(steady=json.loads(steady), repeats=repeats, burst=burst)
        need(raw.keys() == {"steady", "repeats", "burst"}, "invalid LFU receipt")
        encode(raw)
        return json.dumps(_steady(raw))

    row = base._run((receive, None), files, evidence["cases"], loads)
    if replay is not None:
        need(valid_id(replay["run_id"]), "invalid LFU run ID")
        need(type(replay["elapsed_ns"]) is int and replay["elapsed_ns"] > 0, "invalid duration")
        row.update(run_id=replay["run_id"], elapsed_ns=replay["elapsed_ns"])
    need(digest(encode(row["native"]["collected"])) == _INVENTORY, "changed LFU inventory")
    tree = _tree_root(files, task["starter_modes"])
    row.update(
        raw=raw,
        tree_root=tree,
        receipt_id=key(
            "h6-lfu-receipt",
            [
                evidence["edition_id"],
                evidence["image"],
                tree,
                row["run_id"],
                row["elapsed_ns"],
                raw,
            ],
        ),
        steady=row["timings"],
        steady_performance=row["performance"],
        timings=[],
        performance="unmeasured",
    )
    active = loads if row["native"]["code"] == 0 else []
    for params, measurement in zip(active, raw["burst"], strict=True):
        checks = measurement["checks"]
        samples = measurement["samples_ns"]
        need(
            measurement.keys() == {"capacity", "samples_ns", "checks"}
            and measurement["capacity"] == params[0],
            "changed burst measurement",
        )
        need(len(checks) == 6 and len(set(checks)) == 1, "unstable burst output")
        need(len(samples) == 5 and all(type(t) is int and t > 0 for t in samples), "invalid CPU")
        if checks[0] != _expected(params):
            row["wrong_outputs"].append(params[0])
        row["timings"].append(
            dict(
                capacity=params[0],
                samples_ns=samples,
                output_digest=checks[0],
                median_ns_per_pair=sorted(samples)[2] // _PAIRS,
            )
        )
    if row["timings"]:
        if "limit_ns_per_pair" not in evidence:
            need(tree == task["source"]["reference_root"], "missing reference baseline")
            baseline = sorted(row["steady"][-1]["samples_ns"])[2]
            evidence["limit_ns_per_pair"] = _FACTOR * baseline // base._PAIRS
        row["performance"] = _decision(
            row["timings"][-1]["samples_ns"], evidence["limit_ns_per_pair"]
        )
    return row


def _check(evidence):
    controls = evidence["controls"]
    need(len({r["run_id"] for r in controls.values()}) == len(controls), "reused LFU run")
    # Preserve all prior native and victim witnesses, including the stale
    # deletion shortcut. The formerly fast heap is now a second slow control.
    steady = {
        name: dict(row, timings=row["steady"]) for name, row in controls.items() if name != "heap"
    }
    base._check_controls(dict(evidence, controls=steady))
    need(controls["stale"]["wrong_outputs"] == list(base._SIZES), "missed deletion history")
    limit = _PAIRS * evidence["limit_ns_per_pair"]
    expected = controls["reference"]["native"]["collected"]
    for name, target in _POLICIES.items():
        row = controls[name]
        need(
            base._native_ok(row["native"], expected)
            and not row["mismatches"]
            and not row["wrong_outputs"],
            f"incorrect {name} LFU control",
        )
        need(
            row["steady_performance"] == ("slow" if name == "slow" else "pass"),
            f"unstable {name} steady timing",
        )
        samples = row["timings"][-1]["samples_ns"]
        separated = max(samples) < limit if target == "pass" else min(samples) > limit
        need(separated and row["performance"] == target, f"inconclusive {name} burst timing")


def _calibrate(task, evidence, *, replay=None):
    edition = profile(task)["edition_id"]
    backend = base._backend(controls=False) if replay is None else None
    image = sandbox.image_id() if replay is not None else backend[1]
    controls = {}
    evidence.update(
        task_id=task["task_id"],
        edition_id=edition,
        seed=_SEED,
        image=image,
        backend="run",
        cases=base._cases(_SEED),
        loads=base._loads(_SEED),
        pairs=_PAIRS,
        controls=controls,
    )
    for name in (*_POLICIES, *base._NEGATIVE):
        files = control(task, name)
        prior = None if replay is None else replay["controls"][name]
        controls[name] = _run(task, files, evidence, backend=backend, replay=prior)
    _check(evidence)


def validate(task):
    """Run fresh offline controls. Preserve partial receipts for diagnosis."""
    evidence = {}
    try:
        _calibrate(task, evidence)
    except Hold as exc:
        return base._report("held", evidence, str(exc))
    except (sandbox.InfrastructureError, OSError):
        return base._report("held", evidence, "V12 or private LFU control unavailable")
    except base._ERRORS:
        return base._report("held", evidence, "invalid LFU task or control response")
    return base._report("passed", evidence)


def verify(task, timing):
    """Reconstruct a trusted local calibration from raw receipts without Docker."""
    try:
        need(type(timing["evidence"]) is dict and timing["passed"] is True, "no LFU calibration")
        expected = {}
        _calibrate(task, expected, replay=timing["evidence"])
        need(encode(timing) == encode(base._report("passed", expected)), "changed LFU evidence")
    except (OSError, *base._ERRORS) as exc:
        raise Hold("invalid LFU calibration") from exc
    return True


def grade(task, files, timing):
    """Check the submission against the frozen controls and both CPU limits."""
    evidence = {}
    try:
        verify(task, timing)
        prior = timing["evidence"]
        base._submission(task, files)
        backend = base._backend(controls=False)
        need(backend[1] == prior["image"], "different V12 image")
        evidence.update(
            task_id=task["task_id"],
            edition_id=prior["edition_id"],
            image=prior["image"],
            calibration=timing["evidence_id"],
        )
        row = _run(task, files, prior, backend=backend)
        evidence["submission"] = row
        native = row["native"]
        need(
            sorted(native["passed"] + native["failed"]) == native["collected"]
            and native["code"] == int(bool(native["failed"])),
            "lost native coverage",
        )
        if native["failed"] or row["mismatches"] or row["wrong_outputs"]:
            return base._report("failed", evidence, "semantic")
        decisions = (row["steady_performance"], row["performance"])
        need("hold" not in decisions, "unstable performance")
        if "slow" in decisions:
            return base._report("failed", evidence, "performance")
        need(decisions == ("pass", "pass"), "missing performance result")
    except Hold as exc:
        return base._report("held", evidence, str(exc))
    except (sandbox.InfrastructureError, OSError):
        return base._report("held", evidence, "V12 submission runner unavailable")
    except base._ERRORS:
        return base._report("held", evidence, "invalid LFU submission response")
    return base._report("passed", evidence)
