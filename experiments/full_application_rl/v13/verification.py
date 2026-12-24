"""Host-side checks of restricted C05 observations, without worker authority.

Inputs project already authenticated receipt fields. This module checks observable
consistency. It cannot establish supervisor authenticity or independent authorship.
"""

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass

from .records import digest

type Inventory = tuple[tuple[str, str], ...]
MAX_FRAME_BYTES = 64 * 1024


@dataclass(frozen=True)
class Panel:
    task: str
    variant: str
    grade_lock: str
    repeat: int
    cases: tuple[str, ...]
    expected: tuple[dict, ...]
    actual: tuple[dict, ...]
    native: tuple[Inventory, Inventory]
    scope: bool
    authority: str  # Unique supervisor invocation ID and frame nonce prefix.
    environment: str
    startup: str  # Hash of accepted startup receipt for this run
    parents: tuple[str, ...]
    healthy: bool  # Supervisor confirms all case, native and proxy executions completed cleanly.


@dataclass(frozen=True)
class Approval:
    """Restricted projection of an externally authenticated adjudication."""

    receipt: str
    task: str
    grade_lock: str
    reviewer: str
    role: str
    variant: str
    witness: str | None


@dataclass(frozen=True)
class Seal:
    """Restricted view of the independent dual challenge registration."""

    task: str
    grade_lock: str
    reviewer: str
    invalid: str
    valid: str
    witness: str
    invalid_approval: Approval
    valid_approval: Approval
    seen_by_generator: bool
    sealed_at: int
    first_run: int


@dataclass(frozen=True)
class ControlLock:
    task: str
    grade_lock: str
    units: int
    dependency: bool
    public: tuple[str, ...]
    qualification: tuple[str, ...]
    challenge: tuple[str, ...]
    expected: tuple[dict, ...]
    expected_peer: tuple[dict, ...]
    inventory: Inventory
    variants: dict[str, str]
    witnesses: dict[str, str]
    principals: tuple[str, ...]
    seal: Seal | None
    environment: str
    exceptions: tuple[tuple[str, str], ...]  # Locked (case, exact exception class)
    exceptions_peer: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Challenge:
    attempted: int
    killed: int
    retired: tuple[str, ...]
    missing: tuple[str, ...]
    passed: bool


@dataclass(frozen=True)
class GradeEvidence:
    """Private projection returned only by the trusted supervisor's receipt resolver.

    The resolver authenticates the accepted Qualified and fresh submission receipts,
    including their parent chains and signer roles. Consumed contains invocation and
    startup IDs allocated to *other* attempts by the authoritative single writer.
    """

    qualification: str
    controls: tuple[Panel, ...]
    execution: str
    consumed: tuple[str, ...]


def _require(ok):
    if not ok:
        raise ValueError("Invalid or incomplete control evidence")


def _text(value):
    _require(type(value) is str and unicodedata.is_normalized("NFC", value))
    value.encode("utf8")  # escaped lone surrogates can survive json.loads


def _wire_limit(data):
    _require(type(data) is bytes and len(data) <= MAX_FRAME_BYTES)


def partition_cases(pool, public, boundaries, *, seed, challenge_seed):
    """Partition immutable input identities before any observations are available."""
    cases = set(pool)
    _require(seed and challenge_seed and seed != challenge_seed)
    _require(0 < len(pool) <= 4096 and len(pool) == len(cases))
    _require(public and len(set(public)) == len(public) and set(public) < cases)
    _require(len(set(boundaries)) == len(boundaries) and set(boundaries) <= cases - set(public))

    def ranked(items, key):
        return tuple(sorted(items, key=lambda x: (digest(["panel", key, x]), x)))

    available = cases - set(public)
    if len(pool) <= 256:
        ordered = ranked(available, seed)
        _require(len(ordered) >= 4)
        return ordered[::2], ordered[1::2]
    eligible = available - set(boundaries)
    qualification = ranked(boundaries, seed) + ranked(eligible, seed)[:64]
    challenge = ranked(available - set(qualification), challenge_seed)[:64]
    _require(len(challenge) == 64)
    return qualification, challenge


def _tag(item, *, allowed=None):
    _require(type(item) is dict and set(item) == {"kind", "value"})
    k, v = item["kind"], item["value"]
    if k == "list":
        _require(type(v) is list)
        return k, tuple(_tag(child, allowed=allowed) for child in v)
    if k == "record":
        _require(type(v) is dict)
        for key in v:
            _text(key)
        return k, tuple((key, _tag(val, allowed=allowed)) for key, val in v.items())
    types = {"none": type(None), "int": int, "bool": bool, "str": str, "exception": str}
    _require(k in types and type(v) is types[k])
    if type(v) is str:
        _text(v)
    if k == "exception":
        # Raw decoding checks syntax and reserved failure classes. Only a
        # registered case can authorize a specific observable exception.
        _require(allowed is None or v in allowed)
        _require(all(part.isidentifier() for part in v.split(".")))
        _require(
            v.split(".")[-1]
            not in {
                "ImportError",
                "ModuleNotFoundError",
                "SyntaxError",
                "IndentationError",
                "TabError",
                "MemoryError",
                "TimeoutError",
                "SystemExit",
                "KeyboardInterrupt",
                "GeneratorExit",
                "BaseException",
                "CancelledError",
                "RecursionError",
                "SystemError",
                "RunnerCrashed",
            }
        )
    return k, v


def _frame(obj, nonce, *, allowed=None):
    _require(type(obj) is dict and set(obj) == {"nonce", "kind", "value"})
    _text(nonce)
    _require(nonce and obj["nonce"] == nonce)
    return _tag({"kind": obj["kind"], "value": obj["value"]}, allowed=allowed)


def decode_frame(data: bytes, nonce: str):
    """Enforce the limit on wire bytes, including whitespace and escapes."""

    def unique(pairs):
        obj = dict(pairs)
        _require(len(obj) == len(pairs))
        return obj

    _wire_limit(data)
    try:
        obj = json.loads(data.decode("utf8"), object_pairs_hook=unique)
        _frame(obj, nonce)
    except (TypeError, RecursionError) as exc:
        raise ValueError("Malformed frame") from exc
    return obj


def _principal(value):
    # Opaque lower-case account handles, never display names or provider aliases.
    # The resolver must separately authenticate identity and role ownership.
    return type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9_.:@-]*", value) is not None


def _validate(lock):
    cases = lock.public + lock.qualification + lock.challenge
    ids = (*cases, lock.task, lock.grade_lock, lock.environment, *lock.principals)
    _require(all(type(v) is str and v for v in ids))
    _require(
        lock.public and lock.qualification and lock.challenge and len(set(cases)) == len(cases)
    )
    _require(type(lock.principals) is tuple and all(map(_principal, lock.principals)))
    _require(len(lock.principals) == len(set(lock.principals)) == 5)
    _require(len(cases) == len(lock.expected))
    _require(type(lock.exceptions) is tuple and lock.exceptions == lock.exceptions_peer)
    allowed = {case: set() for case in cases}
    for declaration in lock.exceptions:
        _require(type(declaration) is tuple)
        case, name = declaration
        _require(case in allowed and name not in allowed[case])
        _tag({"kind": "exception", "value": name})
        allowed[case].add(name)
    for case, wanted, peer in zip(cases, lock.expected, lock.expected_peer, strict=True):
        _require(_tag(wanted, allowed=allowed[case]) == _tag(peer, allowed=allowed[case]))
    native = dict(lock.inventory)
    _require(native and len(native) == len(lock.inventory))
    for test, outcome in lock.inventory:
        _text(test)
        _require(test.strip() and outcome in ("pass", "skip", "xfail"))
    _require("pass" in native.values())
    return cases, allowed


def _pair(lock, panels, variant):
    cases, allowed = _validate(lock)
    first, second = panels
    _require(first.authority != second.authority and first.startup != second.startup and variant)
    observed = []
    for repeat, p in enumerate(panels, 1):
        _require(type(p.repeat) is int and p.repeat == repeat)
        _require(p.healthy is True)
        _require(type(p.authority) is str and p.authority and p.scope is True)
        _require(p.environment == lock.environment and type(p.startup) is str and p.startup)
        _require(
            (p.task, p.grade_lock, p.cases, p.variant)
            == (lock.task, lock.grade_lock, cases, variant)
        )
        _require(tuple(map(_tag, p.expected)) == tuple(map(_tag, lock.expected)))
        compatibility, proxy = p.native
        _require(compatibility == proxy and len(proxy) == len(lock.inventory))
        for (test, baseline), (seen, outcome) in zip(lock.inventory, proxy, strict=True):
            _require(
                test == seen and (outcome == baseline or (baseline == "pass" and outcome == "fail"))
            )
        actual = []
        for case, frame in zip(cases, p.actual, strict=True):
            actual.append(_frame(frame, p.authority + "/" + case, allowed=allowed[case]))
            # Local projections lack the original transport bytes. Reject values
            # that cannot fit even compactly, preserving field order. Live raw
            # frames must always have passed decode_frame before projection.
            wire = json.dumps(frame, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            _wire_limit(wire.encode("utf8"))
        observed.append((actual, proxy))
    _require(observed[0] == observed[1])
    values, native = observed[0]
    wrong = {
        k
        for k, want, got in zip(cases, map(_tag, lock.expected), values, strict=True)
        if want != got
    }
    return wrong, native == lock.inventory


_ERRORS = (ValueError, KeyError, TypeError, IndexError, RecursionError, AttributeError)


def _receipt_value(value):
    """Canonical JSON sorts map keys. Preserve order-sensitive record fields explicitly."""
    if isinstance(value, (list, tuple)):
        return [_receipt_value(child) for child in value]
    if isinstance(value, dict):
        if value.get("kind") == "record" and isinstance(value.get("value"), dict):
            return {**value, "value": [[k, _receipt_value(v)] for k, v in value["value"].items()]}
        return {k: _receipt_value(v) for k, v in value.items()}
    return value


def qualification_key(lock: ControlLock, panels: tuple[Panel, ...]) -> str:
    """Shared C05/C07 identity. Qualification and receipt authentication are separate."""
    return digest(_receipt_value(["qualified", asdict(lock), [asdict(p) for p in panels]]))


def _invocations(panels):
    # Missing or malformed IDs cannot contribute to required cardinality. Keep
    # the remaining well-typed IDs reserved even when this attempt is on hold.
    return {
        identifier
        for p in panels
        if isinstance(p, Panel)
        for identifier in (p.authority, p.startup)
        if type(identifier) is str and identifier
    }


def _approvals(lock):
    seal = getattr(lock, "seal", None)
    if isinstance(seal, Seal):
        for approval in (seal.invalid_approval, seal.valid_approval):
            if type(approval) is Approval and type(approval.receipt) is str:
                yield approval.receipt


def _control_receipts(lock, panels):
    """Execution, startup and approval receipts share one physical namespace."""
    identifiers = _invocations(panels) if isinstance(panels, (tuple, list)) else set()
    identifiers.update(_approvals(lock))
    return identifiers


def grade(
    lock: ControlLock,
    panels: tuple[Panel, ...],
    terminal: str,
    *,
    tree: str,
    submission: str | None = None,
    resolve: Callable[[str], GradeEvidence | None] | None = None,
):
    """Verify a complete execution against an authenticated, host-owned snapshot.

    Never deserialize a resolver from untrusted inputs. No resolver is installed
    in discovery. Local panel consistency cannot supply the missing authentication.
    Rechecking an existing receipt is deterministic and does not create a new attempt.
    """
    if terminal not in ("submitted", "exhausted", "no_submit"):
        return None, None
    try:
        _require(type(tree) is str and tree and type(submission) is str and submission)
        _require(callable(resolve))
        evidence = resolve(submission)
        _require(type(evidence) is GradeEvidence)
        controls = evidence.controls
        _require(qualify(lock, controls) == "killed")
        qualified = qualification_key(lock, controls)
        _require(qualified == evidence.qualification)
        parents = tuple(p.startup for p in controls[:4])
        _require(len(panels) == 2 and all(p.parents == parents for p in panels))
        reserved = _control_receipts(lock, controls)
        _require(type(evidence.consumed) is tuple)
        _require(all(type(v) is str and v for v in evidence.consumed))
        _require(len(set(evidence.consumed)) == len(evidence.consumed))
        reserved.update(evidence.consumed)
        fresh = _invocations(panels)
        _require(len(fresh) == 4 and not reserved.intersection(fresh))
        execution = digest(
            _receipt_value(
                ["execution", qualified, submission, tree, terminal, [asdict(p) for p in panels]]
            )
        )
        _require(execution == evidence.execution)
        wrong, native_ok = _pair(lock, panels, tree)
        # A newly computed grade on a known tree must reproduce its entire
        # authenticated observation, even when both answers would earn zero.
        # Both pairs have already proved repeat agreement, so compare one each.
        for registered in controls:
            if registered.variant == tree:
                fresh_panel = panels[0]
                _require(registered.native == fresh_panel.native)
                for case, prior, actual in zip(
                    registered.cases, registered.actual, fresh_panel.actual, strict=True
                ):
                    _require(
                        _frame(prior, registered.authority + "/" + case)
                        == _frame(actual, fresh_panel.authority + "/" + case)
                    )
                break
    except (*_ERRORS, OSError):
        return None, None
    semantic = int(not wrong and native_ok)
    return (semantic if terminal == "submitted" else 0), semantic


def qualify(lock: ControlLock, panels: tuple[Panel, ...]) -> str:
    """Check paired, ordered original controls before the sealed challenge."""
    try:
        _require(type(lock.units) is int and lock.units in (1, 2, 3))
        _require(type(lock.dependency) is bool and (not lock.dependency or lock.units >= 2))
        masks = tuple(f"mask{i}" for i in range(1, 2**lock.units - 1))
        order = (
            "reference",
            "alternative",
            "starter",
            "overfit",
            "boundary",
            "error",
            "shape",
            *masks,
            "unseen",
            "alternate",
        )
        positives = {"reference", "alternative", "alternate"}
        _require(set(lock.variants) == set(order))
        _require(set(lock.witnesses) == set(order) - positives)
        _require(len(set(lock.variants.values())) == len(order))
        _require(all(type(v) is str and v for v in lock.variants.values()))
        seal = lock.seal
        _require(
            type(seal) is Seal and seal.task == lock.task and seal.grade_lock == lock.grade_lock
        )
        _require(seal.reviewer not in lock.principals and seal.seen_by_generator is False)
        _require(_principal(seal.reviewer))
        for approval, role in (
            (seal.invalid_approval, "unseen"),
            (seal.valid_approval, "alternate"),
        ):
            _require(type(approval) is Approval)
            _text(approval.receipt)
            _require(approval.receipt and approval.receipt.strip() == approval.receipt)
            _require(
                approval
                == Approval(
                    approval.receipt,
                    lock.task,
                    lock.grade_lock,
                    seal.reviewer,
                    role,
                    lock.variants[role],
                    lock.witnesses.get(role),
                )
            )
        _require(
            seal.invalid == lock.variants["unseen"] and seal.valid == lock.variants["alternate"]
        )
        _require(seal.witness == lock.witnesses["unseen"])
        _require(
            type(seal.sealed_at) is type(seal.first_run) is int
            and 0 <= seal.sealed_at < seal.first_run
        )
        _require(len(panels) == 2 * len(order))
        _require(len(_control_receipts(lock, panels)) == 2 * len(panels) + 2)
        parents = tuple(p.startup for p in panels[:4])
        _require(all(p.parents == () for p in panels[:4]))
        _require(all(p.parents == parents for p in panels[4:]))
        private = set(lock.qualification + lock.challenge)
        wrong = {}
        starter_failures = set()
        for i, key in enumerate(order):
            failed, ok = _pair(lock, panels[i * 2 : i * 2 + 2], lock.variants[key])
            wrong[key] = failed
            if key in positives:
                _require(not failed and ok)
                continue
            # _pair already proves exact inventory, native/proxy and repeat agreement.
            # A negative may retain existing starter failures but cannot add a new one.
            regressions = {test for test, outcome in panels[2 * i].native[0] if outcome == "fail"}
            if key == "starter":
                starter_failures = regressions
            else:
                _require(regressions <= starter_failures)
            witness = lock.witnesses[key]
            _require(witness in private)
            if key == "unseen":
                _require(witness in lock.challenge)
                continue
            _require(witness in failed)
            if key == "overfit":
                _require(not failed.intersection(lock.public))
        starter = wrong["starter"]
        _require(
            all(
                starter.intersection(group)
                for group in (lock.public, lock.qualification, lock.challenge)
            )
        )
        _require(len(private - starter) >= 2)
        # The private evidence floor is separate from preservation. No wrong
        # repair may introduce any new failing public or private case.
        _require(all(wrong[key].issubset(starter) for key in lock.witnesses))
        if lock.dependency:
            _require(all(lock.witnesses["starter"] in wrong[m] for m in masks))
        return "killed" if lock.witnesses["unseen"] in wrong["unseen"] else "survivor"
    except _ERRORS:
        return "hold"


def challenge_gate(
    entries: Iterable[tuple[ControlLock, tuple[Panel, ...]]], *, exposed: Iterable[str] = ()
) -> Challenge:
    """Supply every irrevocably assigned pair and the frozen prior exposure index.

    Index all declared and observed variants before scoring. The order of the
    input must not allow an early challenge to escape a later control collision.
    """
    entries = tuple(entries)
    _require(not isinstance(exposed, (str, bytes)) and exposed is not None)
    owners = Counter()
    for previous in exposed:
        _require(type(previous) is str and previous.strip())
        owners[previous] += 1
    proofs, receipt_owners = set(), Counter()
    for lock, panels in entries:
        proofs.update(_approvals(lock))
        receipt_owners.update(_control_receipts(lock, panels))
        declared = getattr(lock, "variants", None)
        ids = set()
        if type(declared) is dict:
            ids.update(v for v in declared.values() if type(v) is str)
        if isinstance(panels, (tuple, list)):
            ids.update(p.variant for p in panels if isinstance(p, Panel) and type(p.variant) is str)
        owners.update(ids)
    # A proof cannot authorize either claim when assigned to conflicting
    # adjudications. Withhold every claim, independent of consumption order.
    contested = {proof for proof in proofs if receipt_owners[proof] > 1}
    tasks, physical = set(), set()
    retired, missing = [], []
    attempted = killed = 0
    for lock, panels in entries:
        attempted += 1
        variants = getattr(lock, "variants", None)
        pair = (
            tuple(variants.get(k) for k in ("unseen", "alternate"))
            if type(variants) is dict
            else ()
        )
        status = qualify(lock, panels)
        identifiers = _control_receipts(lock, panels)
        task = getattr(lock, "task", None)
        if type(task) is not str or not task:
            status = "hold"
            task = f"unidentified-entry-{attempted}"
        if (
            task in tasks
            or not pair
            or any(type(item) is not str or not item or owners[item] != 1 for item in pair)
            or not physical.isdisjoint(identifiers)
            or not contested.isdisjoint(identifiers)
        ):
            status = "hold"
        tasks.add(task)
        physical.update(identifiers)
        if status == "killed":
            killed += 1
        else:
            retired.append(task)
            if status == "hold":
                missing.append(task)
    passed = not missing and attempted >= 150 and killed * 100 >= 95 * attempted
    return Challenge(attempted, killed, tuple(retired), tuple(missing), passed)


def controls_disjoint(
    entries: Iterable[tuple[ControlLock, tuple[Panel, ...]]], *, exposed: Iterable[str] = ()
) -> bool:
    """Check one or more unique qualified sites, without awarding campaign credit.

    Include prior sites and deduplicate the same physical site before this check.
    Shared reference trees are expected. Sealed challenge variants and physical
    receipts must be fresh. Authentication remains external.
    """
    try:
        result = challenge_gate(entries, exposed=exposed)
        return result.killed == result.attempted > 0
    except _ERRORS:
        return False
