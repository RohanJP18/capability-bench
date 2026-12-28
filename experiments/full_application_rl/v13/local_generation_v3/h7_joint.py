"""C/E. Isolate two real LFU changes without carrying over unrelated release edits."""

import json
from pathlib import Path

from ...v12 import sandbox
from ..history import _git
from ..local_generation import sources
from . import (
    Hold,
    Reject,
    digest,
    encode,
    h5_study,
    h5_validation,
    h5_workloads,
    h6_efficiency,
    h6_study,
    h7_trials,
    key,
    need,
    require,
    valid_id,
)
from .source_tasks import _tree_root

ROOT = Path("results/full-application-rl/v13/local-generation-v3")
MOD = "src/cachetools/__init__.py"
ORIGIN = "tkem/cachetools"
END = "a14178f0cd3d03db5604e1518e0954cf4bd04645"
COPY_FIX = "01eba78f12fd6d1ca598ae8de60405f0e28bc305"
TIMING = ROOT / "h-v6" / "check-d" / h5_workloads._TASK / "timing.json"
LEGACY_GRADER = "4338d371523c0223b68f37868901cfe2f2034a6e5d915a2b3fc4b5a6b64db889"
CHECK_COPY = b"""from cachetools import LFUCache
import copy


def test_deep_frequency_chain():
    c=LFUCache(351)
    for k in range(350):
        c[k]=k
        for _ in range(k):
            c[k]
    c[350]=350
    other=copy.deepcopy(c)
    assert [other.popitem()[0] for _ in range(351)]==[0,350,*range(1,350)]
    assert len(c)==351 and c.popitem()==(0,0)
"""
CHECK_PERSIST = b"""import pickle
from cachetools import LFUCache


def test_shallow_copy_values():
    import copy
    cache=LFUCache(2)
    value=[]
    cache[0]=value
    cache[1]=1
    other=copy.copy(cache)
    assert other[0] is value
    assert other.popitem()==(1,1)
    assert len(cache)==2 and cache.popitem()==(0,value)


def test_after_reload():
    c=LFUCache(4)
    for k in [2,1,7,4]:
        c[k]=k
    for k in [7,4,2,2]:
        c[k]
    first=pickle.loads(pickle.dumps(c))
    del first[1]
    first[1]=1
    assert [first.popitem()[0] for _ in range(4)]==[1,7,4,2]
    assert len(c)==4
"""


def _region(source):
    a, b = b"class LFUCache(Cache):", b"class LRUCache(Cache):"
    require(
        source.count(a) == source.count(b) == 1 and source.index(a) < source.index(b),
        "cannot separate cache implementations",
    )
    return source[source.index(a) : source.index(b)]


def isolate(before, after):
    return before.replace(_region(before), _region(after), 1)


def _independent_copy(files):
    # The independent heap and scan both store only flat containers of immutable
    # metadata. Copy each container, retaining references to keys and values.
    method = b"""
    def __copy__(self):
        from copy import copy
        clone=type(self).__new__(type(self))
        for k,v in vars(self).items():
            setattr(clone,k,copy(v) if isinstance(v,(dict,list)) else v)
        return clone


"""
    raw = files[MOD]
    region = _region(raw)
    return files | {MOD: raw.replace(region, region.rstrip() + b"\n" + method)}


def prepare(*, legacy=False):
    """Rebuild the LFU case. The h7.2 smoke edition is replay-only."""
    spec = next(row for row in h6_study.catalog() if row["origin"] == ORIGIN)
    task, _, checks, variants = h5_study.prepare(spec, ROOT / "h-v6" / "private", h6_study.V6)
    mirror = sources.repo(ORIGIN)
    start = spec["fix"]
    pin = task["source"]["pinned_revision"]
    for first, last in [(start, END), (END, COPY_FIX), (COPY_FIX, pin)]:
        require(
            _git(mirror, "merge-base", first, last).decode().strip() == first, "different branch"
        )
    first = task["reference_files"]
    last = _git(mirror, "show", END + ":" + MOD)
    parent = _git(mirror, "show", END + "^:" + MOD)
    require(
        _region(parent) == _region(first[MOD]) and isolate(parent, last) == last,
        "intervening LFU change or unrelated edits",
    )
    path = "tests/test_lfu.py"
    original = first[path]
    require(_git(mirror, "show", END + "^:" + path) == original, "intervening test change")
    tests = _git(mirror, "show", END + ":" + path)
    require(tests.startswith(original) and b"test_lfu_copy_use_counts" in tests[len(original) :])
    extra = (
        b"import unittest\nfrom cachetools import LFUCache\n"
        b"class TestHistoricalCopy(unittest.TestCase):\n" + tests[len(original) :]
    )
    deep_only = first | {MOD: isolate(first[MOD], last)}
    require(_git(mirror, "show", COPY_FIX + "^:" + MOD) == last, "unexpected copy ancestry")
    final = _git(mirror, "show", COPY_FIX + ":" + MOD)

    def base(raw):
        return raw[raw.index(b"class Cache(") : raw.index(b"class FIFOCache(")]

    require(
        base(first[MOD]) == base(last) and b"def __copy__(" in base(final),
        "different underlying Cache",
    )
    expert = first | {MOD: isolate(first[MOD], final).replace(base(last), base(final), 1)}
    controls = dict(
        starter=task["starter_files"],
        expert=expert,
        tie_only=first,
        deep_only=deep_only,
        alternative=_independent_copy(variants["alternative"]),
        shortcut=variants["shortcut"],
        slow=_independent_copy(variants["slow"]),
    )
    ticket = h6_efficiency.profile(task)["public_prompt"]
    requests = [
        ticket.split("Change only")[0].strip(),
        "Support deepcopy of LFUCache even with as many distinct use counts as the Python "
        "recursion limit. Preserve order, counts and values. Draining a copy must not change "
        "the original. Do not raise the recursion limit.",
        "Preserve those guarantees for shallow copies and pickle round trips too. "
        "A restored cache must support deletion, reinsertion and continued eviction. "
        "For shallow copies, keep the normal sharing of stored values.",
    ]
    timing = json.loads(TIMING.read_bytes())
    h6_efficiency.verify(task, timing)
    cost = "Runtime is measured" + ticket.split("Runtime is measured", 1)[1]
    suites = [checks, checks | {"test_h7_deep.py": CHECK_COPY}]
    suites.append(suites[-1] | {"test_h7_roundtrip.py": CHECK_PERSIST, "test_h7_native.py": extra})
    public = h5_validation.public_task(task, spec["request"], "advanced")["starter_files"]
    widened = task | {"source": task["source"] | {"production_paths": sorted(public)}}
    grader_id = key(
        "h7-lfu-grader",
        [
            timing["evidence_id"],
            [h5_validation.suite_id(widened, c) for c in suites],
            {name: digest(f[MOD]) for name, f in controls.items()},
        ],
    )
    if legacy:
        require(grader_id == LEGACY_GRADER, "changed diagnostic grader")
    else:
        grader_id = key("h7-lfu-parity-v2", grader_id)
    data = dict(
        legacy=legacy,
        lineage=[start, END, COPY_FIX],
        task=widened,
        original=task,
        checks=suites,
        controls=controls,
        timing=timing,
    )

    def grade(stage, files, arm):
        require(not legacy, "diagnostic replay only")
        require(files.keys() == public.keys() and 1 <= stage <= 3 and arm in ("B", "C", "E"))
        return measure(data, stage, task["starter_files"] | files, arm == "E" and stage == 3)

    data["case"] = h7_trials.Case(
        ORIGIN,
        key("h7-lfu", [start, END, COPY_FIX, grader_id]),
        "LFU persistence",
        public,
        requests,
        grade,
        cost,
        grader_id,
    )
    return data


def measure(data, stage, files, timed, *, control=False):
    """Retain indeterminate timings for the control ledger only."""
    require(not data.get("legacy"), "diagnostic replay only")
    try:
        run = h5_validation.execute(data["task"], files, data["checks"][stage - 1])
        result = _result(data, stage, files, timed, run)
        need(control or result["cost"] != "hold", "timing indeterminate")
        return result
    except (sandbox.InfrastructureError, OSError, *h5_workloads._ERRORS) as exc:
        raise Hold("incomplete joint measurement") from exc


def _coverage(run, code):
    inventory = run["collected"]
    need(
        inventory
        and inventory == sorted(set(inventory))
        and sorted(run["passed"] + run["failed"]) == inventory
        and type(code) is int
        and code == int(bool(run["failed"])),
        "inventory",
    )


def _result(data, stage, files, timed, run, *, replay=None):
    """Use identical final LFU outputs on C and E. Only E gates on CPU time."""
    require(1 <= stage <= 3 and (not timed or stage == 3))
    _coverage(run, run["exit_code"])
    need(run["failed"] == run["call_failures"] and valid_id(run["run_id"]), "native receipt")
    checks = {n: True for n in run["passed"]} | {n: False for n in run["failed"]}
    result = dict(run_id=run["run_id"], checks=checks, cost="na", native=run)
    legacy = data.get("legacy", False)
    if stage == 3 and not run["failed"] and (not legacy or timed):
        prior = data["timing"]["evidence"]
        if replay is None:
            backend = h5_workloads._backend(controls=False)
            need(backend[1] == prior["image"], "timing image")
            row = h6_efficiency._run(data["original"], files, prior, backend=backend)
        else:
            require(type(replay.get("cpu")) is dict, "missing LFU workload")
            row = h6_efficiency._run(data["original"], files, prior, replay=replay["cpu"])
        _coverage(row["native"], row["native"]["code"])
        need(
            row["native"]["collected"] == prior["controls"]["reference"]["native"]["collected"]
            and valid_id(row["run_id"])
            and row["run_id"] != run["run_id"],
            "LFU workload coverage or run ID",
        )
        result["cpu"] = row
        if not legacy:
            result["workload_id"] = key("h7-lfu-link", [run["run_id"], row["receipt_id"]])
        checks["timed_outputs"] = not (
            row["native"]["failed"] or row["mismatches"] or row["wrong_outputs"]
        )
        if timed and checks["timed_outputs"]:
            decisions = [row["steady_performance"], row["performance"]]
            if all(s in ("slow", "pass") for s in decisions):
                result["cost"] = "slow" if "slow" in decisions else "pass"
            else:
                result["cost"] = "hold"
    return result


def replay(data, stage, files, timed, receipt):
    """Check a full private tree and its raw workload without opening a worker."""
    try:
        task = data["task"]
        run = receipt["native"]
        require(
            run["task_id"] == task["task_id"]
            and run["tree_root"] == _tree_root(files, task["starter_modes"])
            and run["tests_root"] == h5_validation.suite_id(task, data["checks"][stage - 1])
            and type(run["elapsed_ns"]) is int
            and run["elapsed_ns"] > 0
            and run["state"] == ("failed" if run["failed"] else "passed"),
            "different joint execution",
        )
        expected = _result(data, stage, files, timed, run, replay=receipt)
        require(expected["cost"] != "hold", "timing indeterminate")
        require(encode(receipt) == encode(expected), "changed joint grade")
    except Reject:
        raise
    except (Hold, *h5_workloads._ERRORS) as exc:
        raise Reject("invalid joint receipt") from exc
