"""Bounded, reset-based discovery. Supply a trusted pure oracle and a worker adapter.

The transition predicts the public observation after one legal operation. The
observer receives actions only and must replay them from reset in isolation.
No worker failure is converted into a behavioral discrepancy.
"""

import json
import re
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from .records import digest

type History = tuple[str, ...]
type Observer = Callable[[History], tuple[object, ...]]


@dataclass(frozen=True)
class Machine:
    task: str
    oracle: str
    invariant: str
    alphabet: History
    reset: Callable[[], object]
    legal: Callable[[object, str], bool]
    transition: Callable[[object, str], tuple[object, object]]


@dataclass(frozen=True)
class Sequence:
    task: str
    oracle: str
    invariant: str
    alphabet: History
    seed: int
    original: History
    reduced: History
    status: str
    expected: tuple
    actual: tuple
    evaluations: int
    trace: tuple
    # Canonical serializers may reorder ordinary dictionaries. Keep the exact
    # typed, ordered frame text alongside the convenient decoded observations.
    expected_frames: tuple[str, ...]
    actual_frames: tuple[str, ...]


def _frame(value):
    if type(value) is list:
        for item in value:
            _frame(item)
    elif type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("invalid record")
            _frame(item)
    elif value is not None and type(value) not in (str, bool, int):
        raise ValueError("invalid observation")
    encoded = json.dumps(value, sort_keys=False, separators=(",", ":"))
    if len(encoded) > 65536:
        raise ValueError("oversize frame")
    return encoded


class _Limit(Exception):
    pass


class _Trial:
    def __init__(self, model, observe, budget, seed):
        if (
            not model.invariant
            or not model.alphabet
            or any(type(op) is not str or not op for op in model.alphabet)
            or tuple(sorted(set(model.alphabet))) != model.alphabet
            or type(budget) is not int
            or not 1 <= budget <= 4096
            or type(seed) is not int
            or not 0 <= seed < 2**64
            or any(not re.fullmatch("[0-9a-f]{64}", s) for s in (model.task, model.oracle))
        ):
            raise ValueError("invalid machine or search bounds")
        self.model, self.observe = model, observe
        self.seed, self.budget = seed, budget
        self.trace = []
        self.original = ()

    def result(self, status, reduced=(), expected=(), actual=()):
        m = self.model
        return Sequence(
            m.task,
            m.oracle,
            m.invariant,
            m.alphabet,
            self.seed,
            self.original,
            reduced,
            status,
            expected,
            actual,
            len(self.trace),
            tuple(self.trace),
            tuple(map(_frame, expected)),
            tuple(map(_frame, actual)),
        )

    def evaluate(self, hist):
        if len(self.trace) >= self.budget:
            raise _Limit
        state = self.model.reset()
        expected = []
        for op in hist:
            if self.model.legal(state, op) is not True:
                self.trace.append((hist, "ILLEGAL", None))
                return "ILLEGAL", (), ()
            state, value = self.model.transition(state, op)
            expected.append(value)
        want = tuple(map(_frame, expected))
        actual = self.observe(hist)
        if type(actual) is not tuple or len(actual) != len(hist):
            raise ValueError("missing observation")
        got = tuple(map(_frame, actual))
        if want[:-1] != got[:-1]:
            outcome = "EARLY_FAILURE"
        elif want[-1] != got[-1]:
            outcome = "WITNESS"
        else:
            outcome = "MATCH"
        self.trace.append((hist, outcome, digest([want, got])))
        return outcome, tuple(expected), actual

    def replay(self, hist, expected, actual):
        status, want, got = self.evaluate(hist)
        if (
            status != "WITNESS"
            or tuple(map(_frame, expected)) != tuple(map(_frame, want))
            or tuple(map(_frame, actual)) != tuple(map(_frame, got))
        ):
            return self.result("DRIFT")
        return self.result(status, hist, want, got)


def search(model: Machine, observe: Observer, *, depth=8, budget=4096, seed=13) -> Sequence:
    """Breadth first, including every single-step alternative before longer histories."""
    if type(depth) is not int or not 1 <= depth <= 8:
        raise ValueError("depth")
    trial = _Trial(model, observe, budget, seed)
    queue = deque([()])
    try:
        while queue:
            prefix = queue.popleft()
            for op in model.alphabet:
                hist = (*prefix, op)
                status, want, got = trial.evaluate(hist)
                if status == "WITNESS":
                    trial.original = hist
                    if len(hist) == 1:
                        return trial.result("ONE_STEP")
                    # Every shorter legal subsequence has already been checked.
                    return trial.replay(hist, want, got)
                if status == "EARLY_FAILURE":
                    return trial.result("DRIFT")
                if status == "MATCH" and len(hist) < depth:
                    queue.append(hist)
    except _Limit:
        return trial.result("INCOMPLETE")
    return trial.result("NO_WITNESS")


def shrink(
    model: Machine, observe: Observer, original: History, *, budget=4096, seed=13
) -> Sequence:
    """Largest deletions first, preserving endpoint action and typed discrepancy."""
    trial = _Trial(model, observe, budget, seed)
    if (
        not isinstance(original, tuple)
        or not 1 <= len(original) <= 4096
        or any(op not in model.alphabet for op in original)
    ):
        raise ValueError("history")
    trial.original = hist = original
    try:
        status, want, got = trial.evaluate(hist)
        if status != "WITNESS":
            return trial.result(status)
        if len(hist) == 1 or any(trial.evaluate((op,))[0] == "WITNESS" for op in model.alphabet):
            return trial.result("ONE_STEP")
        target = (_frame(want[-1]), _frame(got[-1]))
        while True:
            candidates = (
                hist[:i] + hist[i + size :]
                for size in range(len(hist) - 2, 0, -1)
                for i in range(len(hist) - size + 1)
            )
            for smaller in candidates:
                if smaller[-1] != hist[-1]:
                    continue
                status, left, right = trial.evaluate(smaller)
                if status == "WITNESS" and (_frame(left[-1]), _frame(right[-1])) == target:
                    hist, want, got = smaller, left, right
                    break
            else:
                return trial.replay(hist, want, got)
    except _Limit:
        return trial.result("INCOMPLETE")


# One reviewed training-source demonstration only. This adapter cannot contribute
# to generic onboarding, task admission, diversity, calibration or selection.
_SOURCE = "ba9460c39078f25e6f1d2a24ac941ac6f8d2ee97197fa8c8d0c262d8a1e67a02"
_ALPHABET = ("keys", "lower", "upper")
_SCRIPT = """
import json, resource, signal
resource.setrlimit(resource.RLIMIT_AS, (512<<20,512<<20))
resource.setrlimit(resource.RLIMIT_CPU, (30,30))
signal.alarm(45)
import original, altered

def replay(cls,ops):
    headers=cls()
    observed=[]
    for op in ops:
        if op=='keys':
            observed.append(list(headers))
        else:
            headers['Accept' if op=='upper' else 'accept']='value'
            observed.append(None)
    return observed

ops=json.loads(sys.argv[1])
print(json.dumps([[[replay(module.CaseInsensitiveDict,h) for h in ops]
                   for _ in range(4)] for module in (original,altered)]))
"""


def _projection(source):
    from hashlib import sha256

    if sha256(source.encode()).hexdigest() != _SOURCE:
        raise ValueError("unreviewed source")
    # The class bytes are untouched. Resolve Requests' compatibility alias
    # directly from the Python 3.12 standard library in this projection.
    original = """from __future__ import annotations
from collections import OrderedDict
from collections.abc import Iterable, Iterator, Mapping, MutableMapping
from typing import Any, Generic, TypeVar
_VT=TypeVar("_VT")
""" + source[source.index("class CaseInsensitiveDict") : source.index("class LookupDict")]
    anchor = "self._store[key.lower()] = (key, value)"
    if original.count(anchor) != 1:
        raise ValueError("ambiguous mutation")
    altered = original.replace(
        anchor, "self._store[key.lower()] = (self._store.get(key.lower(), (key,))[0], value)"
    )
    return {"original.py": original, "altered.py": altered}


def _histories():
    from itertools import product

    return [ops for n in range(1, 5) for ops in product(_ALPHABET, repeat=n)]


def _latest(spelling, action):
    if action == "keys":
        return spelling, [] if spelling is None else [spelling]
    return ("accept" if action == "lower" else "Accept"), None


def _summarize(rows):
    """Check all reset replicates. Never reuse an observation for a replay."""
    histories = _histories()
    rule = "Iteration retains the last spelling after case-insensitive assignment."
    machine = Machine(
        digest([_SOURCE, "first-spelling"]),
        digest([rule, _ALPHABET]),
        rule,
        _ALPHABET,
        lambda: None,
        lambda state, op: True,
        _latest,
    )
    reference, mutant = rows
    failures = []
    for arm in (reference, mutant):
        if len(arm) != 4 or any(digest(epoch) != digest(arm[0]) for epoch in arm[1:]):
            raise ValueError("missing or inconsistent resets")
        wrong = 0
        for history, actual in zip(histories, arm[0], strict=True):
            if type(actual) is not list or len(actual) != len(history):
                raise ValueError("truncated transcript")
            state = None
            expected = []
            for action in history:
                state, output = _latest(state, action)
                expected.append(output)
            # The spelling adapter admits only null writes and lists of string keys.
            # Reject unsupported records before canonical storage of raw resets.
            if any(
                (type(value) is not list or not all(type(k) is str for k in value))
                if op == "keys"
                else value is not None
                for op, value in zip(history, actual, strict=True)
            ):
                raise ValueError("invalid spelling observation")
            wrong += digest(expected) != digest(actual)
        failures.append(wrong)
    if failures[0]:
        raise ValueError("reference violates independent invariant")
    copies = {h: deque(tuple(epoch[i]) for epoch in mutant) for i, h in enumerate(histories)}

    def observe(h):
        return copies[h].popleft()

    found = search(machine, observe, depth=4)
    reduced = shrink(machine, observe, ("keys", "lower", "upper", "keys"))
    if found.status != "WITNESS" or reduced.status != "WITNESS" or found.reduced != reduced.reduced:
        raise ValueError("no reproducible minimal discrepancy")
    return dict(
        status="WITNESS",
        profile="local-discovery",
        qualified=False,
        hand_authored=True,
        task=machine.task,
        invariant=rule,
        oracle=machine.oracle,
        seed=found.seed,
        alphabet=list(_ALPHABET),
        histories=len(histories),
        resets_per_history=4,
        reference_failures=failures[0],
        mutant_failures=failures[1],
        original=list(reduced.original),
        reduced=list(reduced.reduced),
        expected=list(reduced.expected),
        actual=list(reduced.actual),
        search_evaluations=found.evaluations,
        shrink_evaluations=reduced.evaluations,
        traces=json.loads(json.dumps([found.trace, reduced.trace])),
        observations=digest(rows),
        raw_resets=rows,
    )


def _prepare():
    """Execute a locked hand-built training example in the networkless discovery lane."""
    from hashlib import sha256
    from shutil import disk_usage

    from ..v12 import sandbox
    from .records import LOCK, ROOT, roster, snapshot

    origin = "psf/requests"
    if dict(roster()).get(origin) != "train" or disk_usage(ROOT).free < 1280 << 20:
        raise ValueError("role or disk admission failed")
    identity, files = snapshot(ROOT / "inputs" / "psf--requests.git", LOCK[origin])
    projection = _projection(files["src/requests/structures.py"])
    return projection, {
        "origin": origin,
        "tree": identity["tree"],
        "revision": identity["revision"],
        "source": _SOURCE,
        "image": sandbox.BASE,
        "script": sha256(_SCRIPT.encode()).hexdigest(),
        "projection": {p: sha256(s.encode()).hexdigest() for p, s in projection.items()},
    }


def recheck(record):
    """Reconstruct provenance independently and validate all reset observations."""
    try:
        _, identity = _prepare()
        expected = {**_summarize(record["raw_resets"]), **identity}
        return digest(expected) == digest(record)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False


def discovery():
    from ..v12 import sandbox

    projection, identity = _prepare()
    _, available = sandbox.call("info", "--format", "{{.MemTotal}}", timeout=10)
    sandbox.call("image", "inspect", sandbox.BASE, "--format", "{{.Id}}", timeout=10)
    if int(available) < 1 << 30:
        raise ValueError("Docker VM admission failed")
    output = sandbox.batch(projection, _SCRIPT, args=(json.dumps(_histories()),), timeout=60)
    result = _summarize(json.loads(output))
    return {**result, **identity}
