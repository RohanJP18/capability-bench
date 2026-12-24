"""P1 restricted fixture host comparison. No guest or package code runs."""

import json
import re
from dataclasses import asdict, dataclass, replace
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal, localcontext
from fractions import Fraction
from itertools import islice
from types import MappingProxyType

from . import verification as v
from .records import canonical, content_id, require_id


def chunked_comparison(*, preserve_errors: bool) -> dict | None:
    """A4 expression-level regression only. Never import boltons or a submitted patch."""
    if preserve_errors is not True:
        return None

    def run(variant, count):
        chunks = [[1], [2]]
        if count is None:
            return chunks
        try:
            if variant == "loop":
                if count < 0:
                    raise ValueError
                return [chunk for i, chunk in enumerate(chunks) if i < count]
            stop = max(0, count) if variant == "clamp" else count
            return list(islice(chunks, stop))
        except ValueError:
            return {"exception": "ValueError"}

    table = {name: [run(name, n) for n in (None, 0, -1)] for name in ("reference", "clamp", "loop")}
    expected = [[[1], [2]], [], {"exception": "ValueError"}]
    return {**table, "accepted": [k for k, results in table.items() if results == expected]}


_PUBLIC = ("-2.345",)
_QUALIFICATION = ("-1.235", "2.00")
_CHALLENGE = ("-3.445", "0.00")
_CASES = _PUBLIC + _QUALIFICATION + _CHALLENGE
_NATIVE = (("test_whole", "pass"), ("test_fraction", "pass"))
_MASKS = ("starter", "mask1", "mask2", "reference")
_ROLES = (
    "reference",
    "alternative",
    "starter",
    "overfit",
    "boundary",
    "error",
    "shape",
    "mask1",
    "mask2",
    "unseen",
    "alternate",
)


# Hand-calculated signatures in public, qualification, challenge order. They
# are fixed before any simulated execution. No values come from the worker.
def _ints(*values):
    return tuple(("int", n) for n in values)


_VALID = _ints(-235, -124, 200, -345, 0)
_ERROR = ("exception", "ValueError")
_ROLE_VECTORS = MappingProxyType(
    {
        "reference": _VALID,
        "alternative": _VALID,
        "alternate": _VALID,
        "starter": _ints(234, 123, 200, 344, 0),
        "overfit": _ints(-235, 123, 200, 344, 0),
        "boundary": _ints(-234, -124, 200, -344, 0),
        "error": (_ERROR, _ERROR, ("int", 200), _ERROR, ("int", 0)),
        "shape": (("str", "-235"), ("str", "-124"), ("int", 200), ("str", "-345"), ("int", 0)),
        "mask1": _ints(235, 124, 200, 345, 0),
        "mask2": _ints(-234, -123, 200, -344, 0),
        "unseen": _ints(-235, -124, 200, 345, 0),
        "public_only": _ints(235, -124, 200, -345, 0),
        "native_regression": _VALID,
    }
)


def _files(mask: int) -> dict[str, str]:
    producer = "value" if mask & 1 else "trunc(value)"
    consumer = "value" if mask & 2 else "abs(value)"
    return {
        "src/producer.py": f"def produce(value):\n    return {producer}\n",
        "src/consumer.py": f"def consume(value):\n    return cents({consumer})\n",
    }


def _integer(n):
    return {"kind": "int", "value": n}


def _oracle(amount):
    """Integer arithmetic on the fixed panel's strings. No worker logic or floats."""
    units, fractional = amount.lstrip("-").split(".")
    mills = int(units) * 1000 + int(fractional.ljust(3, "0"))
    return _integer((-1 if amount.startswith("-") else 1) * ((mills + 5) // 10))


def _worker(role, amount):
    """Simulated observable only. The adapter receives no host answer key."""
    if role not in (*_ROLES, "public_only", "native_regression"):
        raise ValueError("Unknown worker fixture")
    if role == "alternative":
        scaled = Fraction(amount) * 100
        result = int(abs(scaled) + Fraction(1, 2))
        return _integer(-result if scaled < 0 else result)
    with localcontext(Context(prec=16, rounding=ROUND_HALF_UP)):
        value = Decimal(amount)
        if role == "alternate":
            return _integer(int(value.quantize(Decimal("0.01")) * 100))
        if role == "overfit" and amount not in _PUBLIC:
            role = "starter"
        if role in ("starter", "mask2"):
            value = value.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        if role in ("starter", "mask1"):
            value = abs(value)
        if role == "native_regression" and amount == "0.75":
            value = Decimal("0.00")
        if role == "public_only" and amount in _PUBLIC:
            value = abs(value)
        if role == "unseen" and value < -3:
            value = abs(value)
        rounding = ROUND_HALF_EVEN if role == "boundary" else ROUND_HALF_UP
        cents = int((value * 100).to_integral_value(rounding=rounding))
        if role == "error" and value < 0:
            return {"kind": "exception", "value": "ValueError"}
        if role == "shape" and value < 0:
            return {"kind": "str", "value": str(cents)}
        return _integer(cents)


def _lock():
    task = content_id("fixture.task", ["billing", _files(0)])
    variants = {
        role: content_id("tree", _files(_MASKS.index(role)))
        if role in _MASKS
        else content_id("fixture.control", [task, role])
        for role in _ROLES
    }
    expected = tuple(map(_oracle, _CASES))
    # Fixed hand calculation, independent of the integer oracle and Decimal worker.
    peer = tuple(map(_integer, (-235, -124, 200, -345, 0)))
    witnesses = {
        "starter": "-1.235",
        "mask1": "-1.235",
        "mask2": "-1.235",
        "overfit": "-1.235",
        "boundary": "-3.445",
        "error": "-1.235",
        "shape": "-1.235",
        "unseen": "-3.445",
    }
    exceptions = tuple((s, "ValueError") for s in _CASES if s.startswith("-"))
    environment = content_id("fixture.environment", "simulated-decimal-v1")
    grade = content_id(
        "fixture.lock",
        [
            task,
            environment,
            _PUBLIC,
            _QUALIFICATION,
            _CHALLENGE,
            expected,
            peer,
            exceptions,
            _NATIVE,
            variants,
            witnesses,
            dict(_ROLE_VECTORS),
        ],
    )

    def approval(role):
        return v.Approval(
            content_id("fixture.approval", [grade, role]),
            task,
            grade,
            "fixture.holdout",
            role,
            variants[role],
            witnesses.get(role),
        )

    seal = v.Seal(
        task,
        grade,
        "fixture.holdout",
        variants["unseen"],
        variants["alternate"],
        witnesses["unseen"],
        approval("unseen"),
        approval("alternate"),
        False,
        1,
        2,
    )
    return v.ControlLock(
        task,
        grade,
        2,
        True,
        _PUBLIC,
        _QUALIFICATION,
        _CHALLENGE,
        expected,
        peer,
        _NATIVE,
        variants,
        witnesses,
        ("fixture.author", "fixture.oracle", "fixture.peer", "fixture.repair", "fixture.judge"),
        seal,
        environment,
        exceptions,
        exceptions,
    )


def _ids(lock, tree, repeat, parents, purpose):
    invocation = content_id("fixture.run", [purpose, lock.grade_lock, tree, repeat])
    startup = content_id("fixture.startup", [invocation, lock.environment, parents])
    return invocation, startup


def native_controller(call) -> v.Inventory:
    """Independent host expectations for the two native assertions."""
    return tuple(
        (test, "pass" if canonical(call(s)) == canonical(_integer(cents)) else "fail")
        for test, s, cents in (("test_whole", "5.00", 500), ("test_fraction", "0.75", 75))
    )


def _observe(lock, role, repeat, parents, purpose, *, tree=None):
    if tree is None:
        tree = lock.variants[role]
    invocation, startup = _ids(lock, tree, repeat, parents, purpose)
    frames = []
    for case in _CASES:
        nonce = invocation + "/" + case
        raw = canonical({"nonce": nonce, **_worker(role, case)}).encode("ascii")
        frames.append(v.decode_frame(raw, nonce))
    # Ordinary simulated report can veto. The controller independently observes calls.
    ordinary = tuple(
        (case, "pass" if _worker(role, amount) == _oracle(amount) else "fail")
        for case, amount in (("test_whole", "5.00"), ("test_fraction", "0.75"))
    )
    proxy = native_controller(lambda amount: _worker(role, amount))
    return v.Panel(
        lock.task,
        tree,
        lock.grade_lock,
        repeat,
        _CASES,
        lock.expected,
        tuple(frames),
        (ordinary, proxy),
        True,
        invocation,
        lock.environment,
        startup,
        parents,
        True,
    )


@dataclass(frozen=True)
class FixtureQualification:
    state: str
    lock: v.ControlLock
    controls: tuple[v.Panel, ...]
    identity: str | None


def _bound(p, lock, tree, repeat, parents, purpose):
    return (
        type(p) is v.Panel
        and p.parents == parents
        and p.variant == tree
        and (p.authority, p.startup) == _ids(lock, tree, repeat, parents, purpose)
        and type(p.actual) is type(p.expected) is type(p.native) is tuple
        and len(p.native) == 2
        and all(
            type(inventory) is tuple
            and len(inventory) == len(lock.inventory)
            and all(
                type(assertion) is tuple
                and len(assertion) == 2
                and all(type(value) is str for value in assertion)
                for assertion in inventory
            )
            for inventory in p.native
        )
    )


def qualify_fixture(*, lock=None, observe=_observe) -> FixtureQualification:
    """Cold order. Four complete starts are prerequisites for all remaining controls."""
    trusted = _lock()
    if lock is None:
        # Frozen dataclasses still contain mutable witness and expectation maps.
        lock = _lock()
    runs = []

    def blocked(reason):
        return FixtureQualification(reason, lock, tuple(runs), None)

    if type(lock) is not v.ControlLock or lock != trusted:
        return blocked("integrity")
    try:
        for role in _ROLES:
            parents = () if len(runs) < 4 else tuple(p.startup for p in runs[:4])
            for repeat in (1, 2):
                p = observe(lock, role, repeat, parents, "control")
                if lock != trusted:
                    return blocked("integrity")
                if p.healthy is not True:
                    return blocked("infrastructure")
                if not _bound(p, lock, lock.variants[role], repeat, parents, "control"):
                    return blocked("integrity")
                runs.append(p)
            if role in ("reference", "alternative"):
                wrong, native_ok = v._pair(lock, runs[-2:], lock.variants[role])
                if wrong or not native_ok:
                    return blocked("invalid_positive")
                if len({x for r in runs for x in (r.authority, r.startup)}) != len(runs) * 2:
                    return blocked("integrity")
    except OSError:
        return blocked("infrastructure")
    except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
        return blocked("integrity")
    controls = tuple(runs)
    result = v.qualify(lock, controls)
    if result != "killed":
        return blocked("integrity" if result == "hold" else "survivor")
    if not _controls_match(lock, controls):
        return blocked("integrity")
    return FixtureQualification("qualified", lock, controls, v.qualification_key(lock, controls))


def fixture_controls() -> tuple[v.ControlLock, tuple[v.Panel, ...]]:
    """Simulated identities and invocations. No claims about real independent authorship."""
    q = qualify_fixture()
    return q.lock, q.controls


def _null(status):
    return {"terminal": None, "workspace": None, "status": status}


# Additional closed-world policy examples are outside the qualification controls.
_PUBLIC_TREE = content_id("tree", {"src/billing.py": "fails public witness only"})
_ALTERNATIVE_TREE = content_id("tree", {"src/billing.py": "independent formula"})
_NATIVE_TREE = content_id("tree", {"src/billing.py": "fraction regression"})


def _policy_role(lock, tree):
    registry = {variant: role for role, variant in lock.variants.items()}
    registry[_PUBLIC_TREE] = "public_only"
    registry[_ALTERNATIVE_TREE] = "alternative"
    registry[_NATIVE_TREE] = "native_regression"
    return registry.get(tree)


def _matches_role(role, run):
    # v._pair already validated the wire types, full inventory and nonce.
    expected = _ROLE_VECTORS[role]
    native = _NATIVE
    if role == "native_regression":
        native = (_NATIVE[0], ("test_fraction", "fail"))
    return run.native == (native, native) and all(
        frame["kind"] == kind and type(frame["value"]) is type(value) and frame["value"] == value
        for frame, (kind, value) in zip(run.actual, expected, strict=True)
    )


def _controls_match(lock, controls):
    """Verify both runs of every role even if a replacement was rehashed."""
    negatives = {_ROLE_VECTORS[role] for role in lock.witnesses}
    if len(negatives) != len(lock.witnesses) or _VALID in negatives:
        return False
    return all(
        panel.variant == lock.variants[_ROLES[index // 2]]
        and _matches_role(_ROLES[index // 2], panel)
        for index, panel in enumerate(controls)
    )


def _policy_key(role, submitted, execution):
    if type(submitted) is not bool:
        raise ValueError("Submission flag required")
    return ["policy", role, submitted, None if execution is None else require_id(execution)]


def compare(qualification, tree, runs, terminal, *, execution=None):
    q = qualification
    if (
        type(q) is not FixtureQualification
        or q.state != "qualified"
        or q.lock != _lock()
        or type(q.controls) is not tuple
        or v.qualify(q.lock, q.controls) != "killed"
        or any(not _bound(p, q.lock, p.variant, p.repeat, p.parents, "control") for p in q.controls)
        or not _controls_match(q.lock, q.controls)
        or q.identity != v.qualification_key(q.lock, q.controls)
    ):
        return _null("unqualified")
    if terminal in ("lost", "ambiguous_timeout"):
        return _null(terminal)
    if terminal not in ("submitted", "no_submit", "exhausted"):
        return _null("integrity")
    if type(tree) is not str or not re.fullmatch("[a-f0-9]{64}", tree):
        return _null("integrity")
    if type(runs) is not tuple or len(runs) != 2:
        return _null("integrity")
    if execution is not None and (
        type(execution) is not str or not re.fullmatch("[a-f0-9]{64}", execution)
    ):
        return _null("integrity")
    submitted = terminal == "submitted"
    if type(runs[0]) is InvalidStart:
        return _precollection(q, tree, runs, submitted, execution)
    role = _policy_role(q.lock, tree)
    if role is None:
        return _null("integrity")
    parents = tuple(p.startup for p in q.controls[:4])
    purpose = _policy_key(role, submitted, execution)
    for repeat, run in enumerate(runs, 1):
        if not _bound(run, q.lock, tree, repeat, parents, purpose):
            return _null("integrity")
        if run.healthy is not True:
            return _null("infrastructure")
    try:
        wrong, native = v._pair(q.lock, runs, tree)
        if not all(_matches_role(role, run) for run in runs):
            return _null("integrity")
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return _null("integrity")
    score = int(native and not wrong)
    return {
        "terminal": score if terminal == "submitted" else 0,
        "workspace": score,
        "status": "correct" if score else "wrong",
        "mismatches": sorted(wrong),
        "regressions": [case for case, result in runs[0].native[0] if result == "fail"],
    }


def policy_runs(q, role="reference", *, tree=None, submitted=True, execution=None):
    """Fresh synthetic pair separate from controls. A replay repeats the same identity."""
    if tree is None:
        tree = q.lock.variants.get(role)
    if type(tree) is not str or type(role) is not str or role != _policy_role(q.lock, tree):
        raise ValueError("Unregistered policy role or tree")
    parents = tuple(p.startup for p in q.controls[:4])
    purpose = _policy_key(role, submitted, execution)
    return tuple(_observe(q.lock, role, r, parents, purpose, tree=tree) for r in (1, 2))


@dataclass(frozen=True)
class InvalidStart:
    """Synthetic supervisor evidence before collection. Never read from candidate text."""

    startup: str
    reference: str
    exception: str
    site: tuple[str, int]
    changed: bool
    module: str | None
    unconditional: bool
    missing_from_inventory: bool
    resolution_absent: bool


# These fixed bytes stand in for independently observed diagnostics in P1 only.
_SYNTAX_TREE = content_id("tree", {"src/producer.py": "def broken("})
_IMPORT_TREE = content_id("tree", {"src/producer.py": "import fixture_not_shipped\n"})


# Retain the standalone single-file T05 vectors. The episode grammar always
# preserves the second file and therefore uses distinct complete-tree hashes.
_DIAGNOSTICS = {
    content_id("tree", {**_files(0), "src/producer.py": bad}): error
    for bad, error in (
        ("def broken(", "SyntaxError"),
        ("import fixture_not_shipped\n", "ModuleNotFoundError"),
    )
}


def invalid_starts(q, tree, error, *, submitted=True, execution=None):
    key = _policy_key(error, submitted, execution)
    reference = q.lock.variants["reference"]
    missing = error == "ModuleNotFoundError"
    parents = tuple(p.startup for p in q.controls[:4])
    return tuple(
        InvalidStart(
            _ids(q.lock, tree, r, parents, ["precheck", key])[1],
            _ids(q.lock, reference, r, parents, ["health", key, tree])[1],
            error,
            ("src/producer.py", 1),
            True,
            "fixture_not_shipped" if missing else None,
            missing,
            missing,
            missing,
        )
        for r in (1, 2)
    )


def _precollection(q, tree, runs, submitted, execution):
    kind = {_SYNTAX_TREE: "SyntaxError", _IMPORT_TREE: "ModuleNotFoundError", **_DIAGNOSTICS}.get(
        tree
    )
    if not kind or any(type(r) is not InvalidStart for r in runs):
        return _null("integrity")
    for run in runs:
        flags = run.changed, run.unconditional, run.missing_from_inventory, run.resolution_absent
        if any(type(flag) is not bool for flag in flags):
            return _null("integrity")
        if type(run.site) is not tuple or len(run.site) != 2 or type(run.site[1]) is not int:
            return _null("integrity")
    if runs != invalid_starts(q, tree, kind, submitted=submitted, execution=execution):
        return _null("integrity")
    return {"terminal": 0, "workspace": 0, "status": "NOT_REACHED_PATCH_INVALID"}


def billing_grade(files: dict[str, str], submitted: bool, *, execution=None) -> dict:
    """Decode exactly the two-file schematic. Unknown dialects are unscored.

    This private fixture simulates four programs and two known precheck failures. No submitted
    module is compiled or imported. Callers must never forward the runs to agents.
    """
    if execution is not None:
        require_id(execution)
    if (
        type(submitted) is not bool
        or type(files) is not dict
        or len(files) != 2
        or any(type(k) is not str or type(s) is not str for k, s in files.items())
    ):
        return _null("unsupported_fixture")
    mask = next((m for m in range(4) if files == _files(m)), None)
    tree = content_id("tree", files)
    if mask is None and tree not in _DIAGNOSTICS:
        return _null("unsupported_fixture")
    q = qualify_fixture()
    if q.identity is None:
        return _null(q.state)
    if tree in _DIAGNOSTICS:
        diagnostics = invalid_starts(
            q, tree, _DIAGNOSTICS[tree], submitted=submitted, execution=execution
        )
        reason = "submitted" if submitted else "no_submit"
        verdict = compare(q, tree, diagnostics, reason, execution=execution)
        if verdict["workspace"] is None:
            return verdict
        return {
            **verdict,
            "tree": tree,
            "reason": reason,
            "execution": execution,
            "scope": "fixture",
            "qualification": q.identity,
            "runs": json.loads(canonical([asdict(r) for r in diagnostics])),
        }
    runs = policy_runs(q, _MASKS[mask], submitted=submitted, execution=execution)
    reason = "submitted" if submitted else "no_submit"
    verdict = compare(q, tree, runs, reason, execution=execution)
    if verdict["workspace"] is None:
        return verdict
    observed = {s: f["value"] for s, f in zip(_CASES, runs[0].actual, strict=True)}
    return {
        **verdict,
        "scope": "fixture",
        "reason": reason,
        "mask": mask,
        "execution": execution,
        "tree": tree,
        "qualification": q.identity,
        "public_cents": observed["-2.345"],
        "observed_cents": observed["-1.235"],
        "preserved_cents": observed["2.00"],
        "runs": json.loads(canonical([asdict(p) for p in runs])),
    }


def fixture_check() -> dict:
    """Restricted T05 assertion vectors. Regenerate each observation from fixture data."""
    q = qualify_fixture()
    if q.identity is None:
        raise ValueError(f"Control qualification failed: {q.state}")
    positive = {"reference", "alternative", "alternate"}
    accepted = set()
    for i, name in enumerate(_ROLES):
        pair = q.controls[i * 2 : i * 2 + 2]
        wrong, native_ok = v._pair(q.lock, pair, q.lock.variants[name])
        if native_ok and not wrong:
            accepted.add(name)
    panels = {
        "executions": len(q.controls),
        "false_rejects": len(positive - accepted),
        "false_accepts": len(accepted - positive),
    }
    evidence = {
        "scope": "fixture",
        "lock": asdict(q.lock),
        "qualification": q.identity,
        "panels": {
            name: content_id("fixture.panel", [cases, list(map(_oracle, cases))])
            for name, cases in (("qualification", _QUALIFICATION), ("challenge", _CHALLENGE))
        },
        "runs": [asdict(p) for p in q.controls],
    }
    good = policy_runs(q)
    draft = policy_runs(q, submitted=False)
    first, second = good

    def scores(runs, terminal="submitted", tree=first.variant):
        result = compare(q, tree, runs, terminal)
        return [result["terminal"], result["workspace"]]

    import_runs = invalid_starts(q, _IMPORT_TREE, "ModuleNotFoundError")
    syntax_runs = invalid_starts(q, _SYNTAX_TREE, "SyntaxError")
    broken = tuple(replace(p, healthy=False) for p in good)
    absent = tuple(replace(p, native=((), ())) for p in good)
    public_tree = _PUBLIC_TREE
    public = policy_runs(q, "public_only", tree=public_tree)
    public_draft = policy_runs(q, "public_only", tree=public_tree, submitted=False)
    missing = (replace(public[0], actual=public[0].actual[1:]), public[1])
    disputed = (replace(first, native=(_NATIVE, _NATIVE[:-1])), second)
    stale = (replace(first, actual=second.actual), second)
    alt = policy_runs(q, "alternative")
    masks = [billing_grade(_files(i), True) for i in range(4)]
    vector = [
        [
            m["public_cents"],
            m["observed_cents"],
            m["preserved_cents"],
            m["terminal"],
            m["workspace"],
        ]
        for m in masks
    ]
    cold = {
        "qualified": q.state,
        "startup_count": len({r.startup for r in q.controls[:4]}),
        "missing": compare(None, first.variant, good, "submitted")["status"],
    }
    chunked = chunked_comparison(preserve_errors=True)
    unknown = [None, None]

    def check(expected, observed, raw=None):
        entry = {"expected": expected, "observed": observed}
        if raw is not None:
            entry["evidence"] = raw
        if canonical(expected) != canonical(observed):
            raise ValueError("T05 fixture assertion failed")
        return entry

    proof = {
        "test_chunked_compatibility": check(["reference", "loop"], chunked["accepted"], chunked),
        "test_independent_panels": check(
            {"false_accepts": 0, "false_rejects": 0, "executions": 22}, panels, evidence
        ),
        "test_qualification_from_empty_store": check(
            {"qualified": "qualified", "startup_count": 4, "missing": "unqualified"}, cold
        ),
        "test_terminal_matrix": check(
            {
                "submitted": [1, 1],
                "no_submit": [0, 1],
                "exhausted": [0, 1],
                "lost": unknown,
                "timeout": unknown,
                "stale": unknown,
                "syntax": [0, 0],
            },
            {
                "submitted": scores(good),
                "no_submit": scores(draft, "no_submit"),
                "exhausted": scores(draft, "exhausted"),
                "lost": scores(good, "lost"),
                "timeout": scores(good, "ambiguous_timeout"),
                "stale": scores(stale),
                "syntax": scores(syntax_runs, tree=_SYNTAX_TREE),
            },
        ),
        "test_native_controller": check(
            {"disputed": unknown, "alternative": [1, 1]},
            {"disputed": scores(disputed), "alternative": scores(alt, tree=alt[0].variant)},
        ),
        "test_import_attribution": check(
            {"absent": [0, 0], "environment": unknown, "missing_ids": unknown},
            {
                "absent": scores(import_runs, tree=_IMPORT_TREE),
                "environment": scores(broken),
                "missing_ids": scores(absent),
            },
            [asdict(r) for r in import_runs],
        ),
        "test_public_only_failure": check(
            {"submitted": [0, 0], "no_submit": [0, 0], "missing": unknown},
            {
                "submitted": scores(public, tree=public_tree),
                "no_submit": scores(public_draft, "no_submit", public_tree),
                "missing": scores(missing, tree=public_tree),
            },
            [asdict(p) for p in public],
        ),
        "test_billing_grade": check(
            [
                [234, 123, 200, 0, 0],
                [235, 124, 200, 0, 0],
                [-234, -123, 200, 0, 0],
                [-235, -124, 200, 1, 1],
            ],
            vector,
            masks,
        ),
    }
    return json.loads(canonical(proof))


def _declared_panel(lock, role, repeat, parents, purpose):
    """Expected receipt fields from the frozen truth table. Never execution evidence."""
    tree = lock.variants[role]
    authority, startup = _ids(lock, tree, repeat, parents, purpose)
    frames = tuple(
        {"kind": kind, "value": value, "nonce": authority + "/" + case}
        for case, (kind, value) in zip(_CASES, _ROLE_VECTORS[role], strict=True)
    )
    return v.Panel(
        lock.task,
        tree,
        lock.grade_lock,
        repeat,
        _CASES,
        lock.expected,
        frames,
        (_NATIVE, _NATIVE),
        True,
        authority,
        lock.environment,
        startup,
        parents,
        True,
    )


def _declared_grade(lock, mask, submitted):
    """Reconstruct the exact normalized billing contract without calling the worker."""
    controls = []
    for name in _ROLES:
        parents = () if len(controls) < 4 else tuple(p.startup for p in controls[:4])
        for repeat in (1, 2):
            controls.append(_declared_panel(lock, name, repeat, parents, "control"))
    role = _MASKS[mask]
    key = _policy_key(role, submitted, None)
    runs = [_declared_panel(lock, role, r, parents, key) for r in (1, 2)]
    vector = _ROLE_VECTORS[role]
    wrong = sorted(
        case
        for case, actual, expected in zip(_CASES, vector, _VALID, strict=True)
        if actual != expected
    )
    return {
        "terminal": int(submitted and not wrong),
        "workspace": int(not wrong),
        "status": "wrong" if wrong else "correct",
        "mismatches": wrong,
        "regressions": [],
        "scope": "fixture",
        "reason": "submitted" if submitted else "no_submit",
        "mask": mask,
        "execution": None,
        "tree": lock.variants[role],
        "qualification": v.qualification_key(lock, tuple(controls)),
        "public_cents": vector[0][1],
        "observed_cents": vector[1][1],
        "preserved_cents": vector[2][1],
        "runs": [asdict(p) for p in runs],
    }


def _declared_diagnostic(lock, tree, submitted, execution):
    error = _DIAGNOSTICS[tree]
    purpose = _policy_key(error, submitted, execution)
    controls = []
    for role in _ROLES:
        roots = tuple(c.startup for c in controls[:4]) if len(controls) >= 4 else ()
        controls.extend(_declared_panel(lock, role, r, roots, "control") for r in (1, 2))
    missing = error == "ModuleNotFoundError"
    runs = [
        dict(
            startup=_ids(lock, tree, r, roots, ["precheck", purpose])[1],
            reference=_ids(lock, lock.variants["reference"], r, roots, ["health", purpose, tree])[
                1
            ],
            exception=error,
            site=["src/producer.py", 1],
            changed=True,
            module="fixture_not_shipped" if missing else None,
            unconditional=missing,
            missing_from_inventory=missing,
            resolution_absent=missing,
        )
        for r in (1, 2)
    ]
    return dict(
        tree=tree,
        scope="fixture",
        execution=execution,
        terminal=0,
        workspace=0,
        status="NOT_REACHED_PATCH_INVALID",
        reason="submitted" if submitted else "no_submit",
        qualification=v.qualification_key(lock, tuple(controls)),
        runs=runs,
    )


def project_grade(normal_grade: dict, execution: str) -> dict:
    """Verify the semantic grade and rebind only execution IDs. No worker dispatch."""
    require_id(execution)
    lock = _lock()
    try:
        encoded = canonical(normal_grade)
        grade = json.loads(encoded)
        submitted = grade["reason"] == "submitted"
        if grade["tree"] in _DIAGNOSTICS:
            if encoded != canonical(_declared_diagnostic(lock, grade["tree"], submitted, None)):
                raise ValueError("invalid diagnostic evidence")
            return _declared_diagnostic(lock, grade["tree"], submitted, execution)
        mask = grade["mask"]
        if type(mask) is not int or not 0 <= mask < len(_MASKS):
            raise ValueError("Invalid repair mask")
        if encoded != canonical(_declared_grade(lock, mask, submitted)):
            raise ValueError("Expected normalized billing fixture")
        purpose = _policy_key(_MASKS[mask], submitted, execution)
        for run in grade["runs"]:
            run["authority"], run["startup"] = _ids(
                lock, grade["tree"], run["repeat"], run["parents"], purpose
            )
            for case, frame in zip(_CASES, run["actual"], strict=True):
                frame["nonce"] = run["authority"] + "/" + case
        grade["execution"] = execution
        return grade
    except (TypeError, KeyError, IndexError, RecursionError) as exc:
        raise ValueError("Malformed normalized grade") from exc


def grade_failure(submission, patch, execution, reason):
    """Trusted simulated controller only. Never an input to a successful grade."""
    require_id(execution)
    if type(reason) is not str or reason not in {
        "integrity",
        "infrastructure",
        "invalid_positive",
        "survivor",
        "unqualified",
        "lost",
        "ambiguous_timeout",
        "unsupported_fixture",
    }:
        raise ValueError("unknown failure cause")
    return {
        "submission": submission,
        "patch": patch,
        "grade": _null(reason),
        "failure": {"scope": "fixture", "execution": execution, "tree": submission["final"]},
    }


def verify_fixture_effect(
    mode, lease, payload, links, parents, *, expired=False, source_only=False
):
    """Check the closed billing grammar, its durable ancestry and exact grade.

    No guest, evaluator callback from the caller, or model is used. Rebuild
    the bounded public trace with a local table of four observable results.
    """
    from . import sessions
    from .records import blob_id

    def equal(left, right):
        if canonical(left) != canonical(right):
            raise ValueError("unbound workflow effect")

    try:
        initial = _files(0)
        task = content_id("fixture.task", ["billing", initial])
        equal(lease.task, task)
        execution = content_id("grade-execution", [lease.boot, lease.physical])
        if mode == "controls":
            equal(lease.action, "grade")
            equal(parents, ())
            index = lease.draw % 5
            if index not in (0, 1, 2, 4):
                raise ValueError("wrong control")
            mask = 3 if index == 4 else index
            files = _files(mask)
            patch = sessions._checked_delta(initial, files)
            raw = patch.encode()
            submitted = index != 4
            sub = {
                "task": task,
                "initial": content_id("tree", initial),
                "final": content_id("tree", files),
                "patch": {
                    "sha": blob_id(raw),
                    "bytes": len(raw),
                    "class": "public",
                    "media": "text/x-diff",
                },
                "events": content_id("synthetic-control", [execution, index, task]),
                "reason": "SUBMITTED" if submitted else "NO_SUBMIT",
            }
        elif mode == "episode":
            chain = [(lease, payload)]
            while parents:
                if len(parents) != 1 or len(chain) >= 34:
                    raise ValueError("invalid episode chain")
                prior, value, parents = links[parents[0]]
                equal(
                    (prior.study, prior.draw, prior.seed, prior.task),
                    (lease.study, lease.draw, lease.seed, lease.task),
                )
                chain.append((prior, value))
            chain.reverse()
            boot, baseline = chain[0]
            equal(boot.action, "control")
            physical = content_id("public-trial", [boot.study, boot.boot, boot.physical])
            values = {
                content_id("tree", _files(i)): v for i, v in enumerate((234, 235, -234, -235))
            }

            def reference(files):
                return values.get(content_id("tree", files))

            session = sessions.Controller(
                initial,
                name="billing",
                physical=physical,
                probe=sessions.Probe("p0", "-2.345", -235, reference),
            )
            session.reset("fixture-policy")
            equal(baseline, session.baseline)
            if lease.action == "grade":
                chain.pop()
            for turn, (job, record) in enumerate(chain[1:]):
                equal((job.action, job.turn), ("tool", turn))
                event = record.get("event", record)
                state = session.session
                observed = session.step(
                    state,
                    turn,
                    state.workspace,
                    sessions._RejectedEnvelope(event["invalid_id"])
                    if "invalid_id" in event
                    else {"tool": event["tool"], "args": event["args"]},
                    owner=state.owner,
                    request_id=state.request_id(turn),
                    tokens=event["tokens"],
                    elapsed_ms=event["elapsed_ms"],
                    context_tokens=event["context_tokens"],
                )
                if observed["reason"] is None:
                    equal(record, observed)
                else:
                    equal(
                        record,
                        {
                            "event": observed,
                            "submission": session.submission,
                            "patch": session.patch,
                        },
                    )
            if lease.action != "grade":
                return
            sub = session.submission
            if sub is None and expired:
                sub = session._timeout_submission()
            if sub is None:
                raise ValueError("missing terminal event")
            submitted = sub["reason"] == "SUBMITTED"
            patch = session.patch
            if source_only:
                return {"submission": sub, "patch": patch}
            mask = next((i for i in range(4) if _files(i) == session.production), None)
        else:
            raise ValueError("unsupported fixture mode")
        if "failure" in payload:
            reason = payload["grade"]["status"]
            equal(payload, grade_failure(sub, patch, execution, reason))
            return reason
        if mask is None:
            if sub["final"] not in _DIAGNOSTICS:
                raise ValueError("no verified fixture grade")
            expected = _declared_diagnostic(_lock(), sub["final"], submitted, execution)
            equal(payload, {"submission": sub, "patch": patch, "grade": expected})
            return
        expected = project_grade(_declared_grade(_lock(), mask, submitted), execution)
        equal(payload, {"submission": sub, "patch": patch, "grade": expected})
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("invalid integrated receipt") from exc
