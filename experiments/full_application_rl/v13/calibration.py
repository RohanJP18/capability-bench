"""Pure analysis of local G4 projections, no authority to admit or run policies."""

import ast
import hashlib
import json
import math
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from itertools import combinations
from statistics import mean, median
from textwrap import dedent

from . import coupling, mutation, partition, verification
from .records import LOCK, digest, path_role, roster, test_files
from .verification import ControlLock, Panel, qualification_key, qualify

POLICIES = ("Astra", "Sol", "Qwen")
_ROLES = {f: ("development" if role == "dev" else role) for f, role in roster()}
_DEVELOPMENT = tuple(f for f, role in _ROLES.items() if role == "development")
_TRAINING = tuple(f for f, role in _ROLES.items() if role == "train")
_COUNTS = {"train": 18, "development": 10, "sealed": 15}
_SOURCE_LOCK = tuple((f, LOCK[f], role) for f, role in _ROLES.items())


@dataclass(frozen=True)
class Task:
    task: str
    family: str
    mechanism: str
    tree: str
    role: str = "development"
    family_rank: int | None = None


@dataclass(frozen=True)
class Limits:
    actions: int = 32
    tokens: int = 8192
    seconds: int = 600
    context: int = 16384
    per_turn: int = 2048
    command_seconds: int = 60


def _uint(n):
    return type(n) is int and 0 <= n < 2**64


def _text(s):
    return isinstance(s, str) and bool(s) and unicodedata.is_normalized("NFC", s)


def _hash(domain, *values):
    def check(x):
        if isinstance(x, (list, tuple)):
            for item in x:
                check(item)
        elif isinstance(x, dict):
            check(tuple(x.keys()))
            check(tuple(x.values()))
        elif x is not None and type(x) is not bool and not (_uint(x) or _text(x)):
            raise ValueError("noncanonical projection")

    check(values)
    raw = json.dumps(
        values, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    return hashlib.sha256(f"pr13.gen.1.{domain}\x00{raw}".encode("ascii")).hexdigest()


@dataclass(frozen=True)
class PolicyLocks:
    """Identities of frozen policy records. Defaults are fixture labels only."""

    Astra: str = "local-Astra"
    Sol: str = "local-Sol"
    Qwen: str = "local-Qwen"


@dataclass(frozen=True)
class Member:
    """Opaque C06 commitments for the controller's cross-role membership check."""

    family: str
    role: str
    task: str
    tree: str
    mechanism: str


def member(t: Task) -> Member:
    return Member(
        t.family,
        t.role,
        _hash("assigned-task", t.task),
        _hash("assigned-tree", t.tree),
        _hash("assigned-mechanism", t.mechanism),
    )


def assignment_key(members: tuple[Member, ...]) -> str:
    return _hash("C06-membership", _SOURCE_LOCK, [asdict(m) for m in members])


@dataclass(frozen=True)
class StudyRegistration:
    """Resolved by the trusted supervisor independently of requested task projections.

    Its authenticated study parents include the frozen C06 assignment, exact
    ordering, policy snapshots and (for replication) the complete census lock.
    Discovery has no default authority and never verifies signatures here.
    """

    study: str
    kind: str
    order_seed: int
    policies: PolicyLocks
    members: tuple[Member, ...]
    assignment: str
    signer: str
    signature: str
    parent: str | None = None


@dataclass(frozen=True)
class Membership:
    registration: str
    assignment: str
    cohort: str
    selected: str
    parent: str | None


@dataclass(frozen=True)
class Cell:
    study: str
    kind: str
    arm: str
    task: Task
    policy: str
    draw: int
    seed: str
    limits: Limits
    order_seed: int
    contract: str
    policies: PolicyLocks
    budget_roster: tuple[Task, ...]
    membership: Membership


def _order(t: Task, seed: int):
    return _hash("task-order", seed, t.task), t.task


def _cohort(tasks, seed):
    return _hash("cohort", [asdict(t) for t in sorted(tasks, key=lambda t: _order(t, seed))])


def _selected(kind, ordered):
    if kind != "budget":
        return ordered
    taken = Counter()
    selected = []
    for task in ordered:
        if taken[task.family] < 2:
            selected.append(task)
            taken[task.family] += 1
    return selected


def _selected_key(tasks):
    return _hash("scheduled-tasks", [asdict(t) for t in tasks])


def _make_cells(study, tasks, kind, seed, policies, membership):
    draws = {
        "development": dict.fromkeys(POLICIES, 5),
        "budget": {"Qwen": 3},
        "census": {"Qwen": 8, "Astra": 3},
        "replication": {"Qwen": 8},
    }[kind]
    arms = {"main": Limits()}
    if kind == "budget":
        arms = {
            f"a{a}-t{t}-s{s}": Limits(a, t, s)
            for a, t, s in (
                (16, 4096, 600),
                (16, 8192, 600),
                (32, 4096, 600),
                (32, 8192, 600),
                (32, 8192, 300),
                (32, 8192, 1200),
            )
        }
    ordered = sorted(tasks, key=lambda t: _order(t, seed))
    if (
        type(policies) is not PolicyLocks
        or not all(map(_text, asdict(policies).values()))
        or len(set(asdict(policies).values())) != len(POLICIES)
    ):
        raise ValueError("invalid policy identities")
    contract = _hash(
        "schedule",
        study,
        kind,
        seed,
        [asdict(t) for t in ordered],
        asdict(policies),
        tuple(draws.items()),
        [(a, asdict(v)) for a, v in arms.items()],
        "rotate-task-draw-v1",
        asdict(membership),
    )
    budget_roster = tuple(ordered) if kind == "budget" else ()
    for i, task in enumerate(_selected(kind, ordered)):
        for arm, limits in arms.items():
            for j in range(max(draws.values())):
                order = list(draws)
                shift = (i + j) % len(order)
                for policy in order[shift:] + order[:shift]:
                    if j < draws[policy]:
                        key = _hash("episode", contract, arm, task.task, policy, j)
                        yield Cell(
                            study,
                            kind,
                            arm,
                            task,
                            policy,
                            j,
                            key,
                            limits,
                            seed,
                            contract,
                            policies,
                            budget_roster,
                            membership,
                        )


def _validate(tasks, study, kind, seed):
    if (
        kind not in ("development", "budget", "census", "replication")
        or not _text(study)
        or not _uint(seed)
        or not tasks
    ):
        raise ValueError("missing or invalid study")
    training = kind in ("census", "replication")
    expected = "train" if training else "development"
    families = _TRAINING if training else _DEVELOPMENT
    for t in tasks:
        if (
            type(t) is not Task
            or t.role != expected
            or t.family not in families
            or not all(map(_text, (t.family, t.task, t.tree, t.mechanism)))
            or not _uint(t.family_rank)
            or t.family_rank != families.index(t.family)
        ):
            raise ValueError("unregistered role, source family, rank or task identity")
    counts = Counter(t.family for t in tasks)
    if len({t.tree for t in tasks}) != len(tasks):
        raise ValueError("repeated starter tree within or across families")
    if len({t.task for t in tasks}) != len(tasks):
        raise ValueError("duplicate task")
    if kind == "replication":
        if len(counts) > 5 or max(counts.values()) > 18:
            raise ValueError("replication must be a census subset")
    elif len(counts) != (5 if training else 3) or set(counts.values()) != {18 if training else 10}:
        raise ValueError("incomplete roster")


def _check_registration(study, kind, seed, policies, tasks, registry, census):
    # Resolve by study alone. A task list may never be used to mint its own
    # authorization. Only opaque commitments survive the handoff to the policy.
    reg = registry(study) if callable(registry) else None
    if (
        type(reg) is not StudyRegistration
        or (reg.study, reg.kind, reg.order_seed, reg.policies) != (study, kind, seed, policies)
        or not _uint(reg.order_seed)
        or not _text(reg.signer)
        or not _text(reg.signature)
        or type(reg.members) is not tuple
        or len(reg.members) != 150
        or any(
            type(m) is not Member
            or _ROLES.get(m.family) != m.role
            or any(
                not _text(k) or len(k) != 64 or not set(k) <= set("0123456789abcdef")
                for k in (m.task, m.tree, m.mechanism)
            )
            for m in reg.members
        )
        or reg.assignment != assignment_key(reg.members)
        or Counter(m.family for m in reg.members)
        != {f: _COUNTS[role] for f, role in _ROLES.items()}
        or len({m.task for m in reg.members}) != 150
        or len({m.tree for m in reg.members}) != 150
    ):
        raise ValueError("missing or inconsistent C06 assignment or study receipt")
    role = "train" if kind in ("census", "replication") else "development"
    expected = tuple(m for m in reg.members if m.role == role)
    if kind == "replication":
        if type(census) is not Profile:
            raise ValueError("missing replication census")
        _verify(census)
        if (
            census.kind != "census"
            or not census.complete
            or census.decision_lock != reg.parent
            or census.study == study
            or census.membership.assignment != reg.assignment
            or census.policies.Qwen != policies.Qwen
        ):
            raise ValueError("replication differs from its authenticated parent")
        eligible = {
            member(t)
            for t in census.tasks
            if 2 <= census.by_task[t.task, "Qwen", "main"].successes <= 6
        }
        expected = tuple(m for m in expected if m in eligible)
    elif census is not None or reg.parent is not None:
        raise ValueError("unexpected replication parent")
    if tuple(member(t) for t in tasks) != expected:
        raise ValueError("task identity, tree or order differs from registration")
    return Membership(
        _hash(
            "registered-study",
            reg.study,
            reg.kind,
            reg.order_seed,
            asdict(reg.policies),
            reg.assignment,
            reg.signer,
            reg.signature,
            reg.parent,
        ),
        reg.assignment,
        _cohort(tasks, seed),
        _selected_key(_selected(kind, sorted(tasks, key=lambda t: _order(t, seed)))),
        reg.parent,
    )


def schedule(
    study: str,
    tasks: Iterable[Task],
    kind: str = "development",
    seed: int = 13,
    *,
    policies: PolicyLocks = PolicyLocks(),
    registry: Callable[[str], StudyRegistration | None] | None = None,
    census: "Profile | None" = None,
) -> tuple[Cell, ...]:
    """Expand only the authenticated roster. This does not grant dispatch or spending."""
    families = _TRAINING if kind in ("census", "replication") else _DEVELOPMENT
    tasks = tuple(
        replace(t, family_rank=families.index(t.family))
        if type(t) is Task and t.family_rank is None and t.family in families
        else t
        for t in tasks
    )
    _validate(tasks, study, kind, seed)
    membership = _check_registration(study, kind, seed, policies, tasks, registry, census)
    return tuple(_make_cells(study, tasks, kind, seed, policies, membership))


def ceiling(c: int, n: int) -> bool:
    return _uint(n) and _uint(c) and n > 0 and c == n


def pass_at_k(n: int, c: int, k: int) -> Fraction:
    if not all(map(_uint, (n, c, k))) or not 1 <= k <= n or c > n:
        raise ValueError("invalid draw counts")
    return 1 - Fraction(math.comb(n - c, k), math.comb(n, k))


@dataclass(frozen=True)
class Probe:
    """Receipt projection. The caller must independently verify C04 signatures/nonces."""

    probe: str
    episode: str
    ordinal: int
    tree: str
    passed: bool
    policy: bool
    authenticated: bool
    starter_failed: bool = False
    unchanged_since: bool = False


@dataclass(frozen=True)
class Prefix:
    """Actual and starter are typed result keys. Spans identify traced production edits."""

    ordinal: int
    probe: str
    actual: str
    starter: str
    executed_edits: tuple[str, ...]
    repair: int
    new_edits: tuple[str, ...]
    retained: tuple[str, ...]
    reverted_failure: bool
    replay_matches: bool
    restored: bool = False


@dataclass(frozen=True)
class Draw:
    seed: str
    request: str
    reward: int | None
    reason: str = "graded"
    cached: bool = False
    submitted: str | None = None
    first_edit: int | None = None
    probes: tuple[Probe, ...] = ()
    prefixes: tuple[Prefix, ...] = ()
    resumed: bool = False
    elapsed_ms: int | None = None
    actions: int | None = None
    tokens: int | None = None
    nanodollars: int | None = None
    diagnostics: tuple[str, ...] = ()


def _proofs(row):
    records = [
        p
        for p in row.probes
        if p.authenticated is True
        and p.policy is True
        and p.episode == row.seed
        and type(p.starter_failed) is bool
        and _uint(p.ordinal)
        and _uint(row.actions)
        and row.actions <= 32
        and p.ordinal < row.actions - int(row.submitted is not None)
        and _text(p.probe)
        and _text(p.tree)
    ]
    seen = {}
    for p in records:
        if (
            type(p.passed) is not bool
            or seen.setdefault((p.probe, p.tree), p.passed) != p.passed
            or p.passed is False
            and p.tree == row.submitted
            and row.reward == 1
        ):
            raise ValueError("contradictory authenticated probe results")
    return records


def _final(row):
    return [
        p
        for p in _proofs(row)
        if p.passed is True
        and p.starter_failed is True
        and p.tree == row.submitted
        and p.unchanged_since is True
        and _uint(row.first_edit)
        and p.ordinal > row.first_edit
    ]


@dataclass(frozen=True)
class Recovery:
    eligible: int
    natural: int
    resumed: int
    fraction: Fraction | None
    indices: tuple[tuple[str, int, int, int], ...]
    unresolved: int = 0


@dataclass(frozen=True)
class FailureSlice:
    """Audited dynamic slice for a failed public probe on an edited workspace.

    The supervisor authenticates the slice receipt independently of the draw.
    Executed entries identify production AST spans and their original edit turns.
    An empty slice needs an explicit negative finding from the same audit.
    """

    receipt: str
    observation: str
    finding: str
    executed: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class Step:
    """Controller-bound action and observation IDs with production tree transitions."""

    episode: str
    ordinal: int
    tool: str
    action: str
    observation: str
    before: str
    after: str
    probe: Probe | None = None
    failure: FailureSlice | None = None


@dataclass(frozen=True)
class Replay:
    """Trusted controller projection of a replay and its accepted final grade receipt."""

    authority: str
    episode: str
    request: str
    tree: str
    tools: tuple[str, ...]
    surviving: tuple[tuple[int, str], ...]
    probes: tuple[Probe, ...]
    grade: str
    prefixes: tuple[Prefix, ...]
    trace: tuple[Step, ...] = ()
    submission: str | None = None


type ReplayIndex = Mapping[str, tuple[Replay, Replay]]


def _check_replay_owners(replays, episodes):
    owners = {}
    for episode in episodes:
        for replay in replays.get(episode, ()) if replays else ():
            for key in (replay.authority, replay.grade):
                if owners.setdefault(key, episode) != episode:
                    raise ValueError("physical replay or grade reused across draws")
    return set(owners)


def _matched_original(row, proof, replay):
    if (
        type(proof) is not Terminal
        or proof.draw != row
        or proof.terminal != "submitted"
        or not _text(proof.initial)
        or not _text(proof.submission)
        or proof.tree != row.submitted
        or proof.tree == proof.initial
        or type(proof.trace) is not tuple
        or type(replay.trace) is not tuple
        or len(proof.trace) != row.actions
        or len(proof.tools) != row.actions
        or proof.tools != replay.tools
        or proof.trace != replay.trace
        or proof.surviving != replay.surviving
        or proof.submission != replay.submission
        or len(proof.grades) != 2
        or proof.grade_key != replay.grade
    ):
        return False
    if len({g.invocation for g in proof.grades}) != 2:
        return False
    for i, g in enumerate(proof.grades, 1):
        if (
            not _text(g.invocation)
            or not _uint(g.repeat)
            or g.repeat != i
            or g.submission != proof.submission
            or g.tree != proof.tree
            or (g.task, g.qualification, g.public)
            != (proof.grades[0].task, proof.grades[0].qualification, proof.grades[0].public)
            or not _uint(g.semantic)
            or not _uint(g.reward)
            or g.semantic != 1
            or g.reward != 1
            or not all(_public(g.public).values())
        ):
            return False
    return _valid_trace(row, proof) and _valid_trace(row, replace(proof, trace=replay.trace))


def _valid_slice(step, proof):
    audit = step.failure
    probe = step.probe
    if probe is None or probe.passed or step.before == proof.initial:
        return audit is None
    if (
        type(audit) is not FailureSlice
        or not _text(audit.receipt)
        or audit.observation != step.observation
        or type(audit.executed) is not tuple
        or audit.finding != ("executed" if audit.executed else "no_dependency_edit")
    ):
        return False
    cutoff = _last_reset(proof, step.ordinal)
    seen = set()
    for item in audit.executed:
        if type(item) is not tuple or len(item) != 2:
            return False
        turn, span = item
        if not _uint(turn) or not cutoff < turn < step.ordinal or not _text(span) or span in seen:
            return False
        edit = proof.trace[turn]
        if edit.tool not in ("patch", "run") or edit.before == edit.after:
            return False
        seen.add(span)
    return True


def _valid_trace(row, proof):
    """Check a continuous controller trace, including no-submit and failed episodes."""
    if (
        type(proof.trace) is not tuple
        or len(proof.trace) != row.actions
        or len(proof.tools) != row.actions
        or not _text(proof.initial)
    ):
        return False
    before = proof.initial
    history = {before}
    changes = []
    probes = {p.ordinal: p for p in _proofs(row)}
    if type(proof.surviving) is not tuple or any(
        p.authenticated is True
        and p.policy is True
        and (
            p.episode != row.seed
            or not _uint(p.ordinal)
            or probes.get(p.ordinal) != p
            or type(p.unchanged_since) is not bool
        )
        for p in row.probes
    ):
        return False
    for i, step in enumerate(proof.trace):
        if (
            type(step) is not Step
            or step.episode != row.seed
            or not _uint(step.ordinal)
            or step.ordinal != i
            or step.tool != proof.tools[i]
            or step.before != before
            or not all(map(_text, (step.action, step.observation, step.after)))
            or step.probe != probes.get(i)
        ):
            return False
        if step.probe is not None and (
            step.tool != "run"
            or step.probe.tree != before
            or step.after != before
            or _hash("probe", asdict(step.probe)) != _hash("probe", asdict(probes[i]))
        ):
            return False
        if not _valid_slice(step, proof):
            return False
        if step.tool == "restore" and step.after not in history:
            return False
        if step.after != before:
            if step.tool not in ("run", "patch", "restore"):
                return False
            changes.append(i)
        before = step.after
        history.add(before)
    if (
        before != proof.tree
        or (changes[0] if changes else None) != row.first_edit
        or row.reward == 1
        and not changes
        or any(
            p.ordinal < changes[-1] and p.unchanged_since and p.passed
            for p in probes.values()
            if changes
        )
    ):
        return False
    spans = set()
    for span in proof.surviving:
        if (
            type(span) is not tuple
            or len(span) != 2
            or not _uint(span[0])
            or span[0] not in changes
            or proof.tools[span[0]] not in ("patch", "run")
            or not _text(span[1])
            or span[1] in spans
        ):
            return False
        spans.add(span[1])
    origins = {span: turn for turn, span in proof.surviving}
    for step in proof.trace:
        if step.failure is not None:
            for turn, span in step.failure.executed:
                if origins.setdefault(span, turn) != turn:
                    return False
    return True


def _replayed(row, prefix, replays, verified):
    """Join two authenticated fresh replays to the exact attempt and final span lineage."""
    records = replays.get(row.seed, ()) if replays else ()
    if len(records) != 2:
        return False
    a, b = records
    proof = verified.get(row.seed) if verified else None
    if (
        not _matched_original(row, proof, a)
        or not _matched_original(row, proof, b)
        or {a.authority, b.authority}
        & {row.request, proof.submission, *(g.invocation for g in proof.grades)}
    ):
        return False
    if (
        not all(_text(x) for x in (a.authority, b.authority, a.grade, a.tree))
        or len({a.authority, b.authority, a.grade}) != 3
        or a.prefixes != row.prefixes
        or b.prefixes != row.prefixes
        or not _text(row.request)
        or not _text(row.seed)
        or (a.episode, a.request, a.tree) != (row.seed, row.request, row.submitted)
        or (a.episode, a.request, a.tree, a.tools, a.surviving, a.probes, a.grade)
        != (b.episode, b.request, b.tree, b.tools, b.surviving, b.probes, b.grade)
        or a.probes != row.probes
        or len({p.ordinal for p in a.probes}) != len(a.probes)
        or len(a.tools) != row.actions
        or a.tools[-1] != "submit"
        or "submit" in a.tools[:-1]
        or "restore" in a.tools[prefix.ordinal :]
        or any(
            not _uint(p.ordinal) or p.ordinal >= row.actions - 1 or a.tools[p.ordinal] != "run"
            for p in a.probes
        )
    ):
        return False
    # A restore or a return to the initial workspace breaks the original
    # edit's lineage even if a later edit recreates the same bytes.
    cutoff = _last_reset(proof, row.actions)
    indices = {span: index for index, span in a.surviving}
    if len(indices) != len(a.surviving) or any(
        not _text(span)
        or not _uint(i)
        or not row.first_edit <= i < row.actions - 1
        or a.tools[i] not in ("patch", "run")
        or i in {p.ordinal for p in a.probes}
        for span, i in indices.items()
    ):
        return False
    return (
        a.tools[row.first_edit] in ("patch", "run")
        and any(
            span in indices and cutoff < indices[span] < prefix.ordinal
            for span in set(prefix.retained) & set(prefix.executed_edits)
        )
        and any(
            indices.get(span) == prefix.repair
            for span in set(prefix.new_edits) - set(prefix.executed_edits)
        )
    )


def recovery_yield(
    rows: Iterable[Draw],
    *,
    replays: ReplayIndex | None = None,
    verified: Mapping[str, "Terminal"] | None = None,
    cells: Iterable[Cell] | None = None,
) -> Recovery:
    """Count substantive failures including abandoned ones. Missing replay earns no credit.

    The supervisor owns the replay index and authenticates the C05 grade and execution
    trace. These projections check consistency only and never authorize dispatch.
    """
    rows = tuple(rows)
    if cells is None:
        # Descriptive count of reported substantive failures only. Unscheduled
        # projections cannot establish the task, limits, or any recovery credit.
        _check_replay_owners(replays, (row.seed for row in rows))
        return _recovery(rows, None, None)
    cells = tuple(cells)
    validated, *_ = _validated(cells, rows, replays, verified)
    return _recovery(validated.values(), replays, verified, len(cells) - len(validated))


def _last_reset(proof, end):
    return max(
        (
            i
            for i, step in enumerate(proof.trace[:end])
            if step.tool == "restore" or step.after == proof.initial
        ),
        default=-1,
    )


def _prefix_survived_reset(prefix, proof):
    # Prefix-only edits may later disappear. Any span that also has an
    # authenticated final lineage must have been created on this branch.
    cutoff = _last_reset(proof, prefix.ordinal)
    surviving = {span: i for i, span in proof.surviving}
    return any(
        span not in surviving or cutoff < surviving[span] < prefix.ordinal
        for span in prefix.executed_edits
    )


def _recovery(rows, replays, verified, unobserved=0):
    seen = set()
    requests = set()
    eligible = natural = resumed = 0
    unresolved = unobserved
    indices = []
    for row in rows:
        if row.seed in seen or row.request in requests or row.cached is not False:
            raise ValueError("reused attempt")
        seen.add(row.seed)
        requests.add(row.request)
        proof = verified.get(row.seed) if verified else None
        if row.reward is None:
            unresolved += 1
            if proof is None:
                continue
        failures = {
            (p.ordinal, p.probe)
            for p in _proofs(row)
            if p.passed is False
            and (
                proof is None
                or p.tree != proof.initial
                and any(
                    step.tool in ("patch", "run") and step.before != step.after
                    for step in proof.trace[_last_reset(proof, p.ordinal) + 1 : p.ordinal]
                )
            )
        }
        if proof is None and row.reward is not None and _uint(row.first_edit):
            recorded = {
                (f.ordinal, f.probe)
                for f in row.prefixes
                if f.executed_edits and _result_id(f.actual) and _result_id(f.starter)
            }
            if any(ordinal > row.first_edit for ordinal, _ in failures - recorded):
                unresolved += 1
        substantive = [
            f
            for f in row.prefixes
            if (f.ordinal, f.probe) in failures
            and _uint(row.first_edit)
            and _uint(f.ordinal)
            and f.ordinal > row.first_edit
            and _result_id(f.actual)
            and _result_id(f.starter)
            and f.actual != f.starter
            and f.executed_edits
            and all(map(_text, f.executed_edits))
            and (proof is None or _prefix_survived_reset(f, proof))
        ]
        if not substantive:
            continue
        eligible += 1
        if type(row.reward) is not int or row.reward != 1 or row.reason != "graded":
            continue
        matches = [
            (f.ordinal, f.repair, p.ordinal)
            for f in substantive
            for p in _final(row)
            if f.restored is False
            and f.reverted_failure is True
            and f.replay_matches is True
            and p.probe == f.probe
            and _uint(f.repair)
            and f.ordinal < f.repair < p.ordinal
            and _replayed(row, f, replays, verified)
        ]
        if matches:
            indices.append((row.seed, *min(matches)))
            if row.resumed is False:
                natural += 1
            elif row.resumed is True:
                resumed += 1
    return Recovery(
        eligible,
        natural,
        resumed,
        Fraction(natural + resumed, eligible) if eligible and not unresolved else None,
        tuple(indices),
        unresolved,
    )


@dataclass(frozen=True)
class Stats:
    rewards: tuple[int | None, ...]
    attempted: int
    completed: int
    missing: int
    successes: int
    observed: Fraction | None
    rates: dict[int, Fraction]
    lower: dict[int, Fraction]
    upper: dict[int, Fraction]
    reasons: Counter
    test_backed: int
    compliant: int
    pre_fail: int
    final_pass: int
    costs: dict[str, int | None]
    median_ms: Fraction | None
    p95_ms: int | None
    diagnostics: Counter
    recovery: Recovery

    @property
    def interval(self) -> tuple[Fraction, Fraction] | None:
        return None if self.missing else binomial_interval(self.successes, self.completed)


def _stats(group, results, replays, verified):
    rows = [results[x.seed] for x in group if x.seed in results]
    n = len(group)
    values = tuple(results[x.seed].reward if x.seed in results else None for x in group)
    missing = values.count(None)
    c = values.count(1)
    ks = tuple(k for k in (1, 3, 5) if k <= n)
    lower = {k: pass_at_k(n, c, k) for k in ks}
    upper = {k: pass_at_k(n, c + missing, k) for k in ks}
    reasons = Counter(r.reason for r in rows)
    attempted = len(rows)
    if attempted < n:
        reasons["unobserved"] = n - attempted
    recovery = _recovery(rows, replays, verified, n - attempted)
    rows = [row for row in rows if row.reward is not None]
    backed = compliant = pre = post = 0
    for row in rows:
        before = {
            p.probe
            for p in _proofs(row)
            if p.passed is False
            and p.tree == group[0].task.tree
            and _uint(row.first_edit)
            and p.ordinal < row.first_edit
        }
        after = {p.probe for p in _final(row)}
        pre += bool(before)
        post += bool(after)
        compliant += bool(before & after)
        backed += bool(after and row.reward == 1)
    costs = {}
    for attr in ("actions", "tokens", "elapsed_ms", "nanodollars"):
        amounts = [getattr(r, attr) for r in rows]
        costs[attr] = sum(amounts) if len(amounts) == n and None not in amounts else None
    times = sorted(Fraction(r.elapsed_ms) for r in rows if r.elapsed_ms is not None)
    return Stats(
        values,
        attempted,
        n - missing,
        missing,
        c,
        Fraction(c, n - missing) if missing < n else None,
        {} if missing else lower,
        lower,
        upper,
        reasons,
        backed,
        compliant,
        pre,
        post,
        costs,
        median(times) if times else None,
        int(times[math.ceil(0.95 * len(times)) - 1]) if times else None,
        Counter(d for r in rows for d in r.diagnostics),
        recovery,
    )


@dataclass(frozen=True)
class Profile:
    study: str
    kind: str
    tasks: tuple[Task, ...]
    complete: bool
    by_task: dict[tuple[str, str, str], Stats]
    pairs: dict
    macro: dict
    repositories: dict
    leave_one_out: dict
    lock: str
    requests: frozenset[str]
    decision_lock: str
    policies: PolicyLocks
    consistency: dict[str, str]
    membership: Membership


def _decision_lock(
    study, kind, tasks, complete, stats, lock, requests, policies, consistency, membership
):
    # Bind every input to selection and regeneration. Raw evidence is hashed separately.
    values = [
        [
            k,
            s.rewards,
            s.completed,
            s.missing,
            s.successes,
            s.test_backed,
            s.recovery.eligible,
            s.recovery.natural,
            s.recovery.resumed,
            s.recovery.indices,
        ]
        for k, s in sorted(stats.items())
    ]
    return _hash(
        "decision",
        study,
        kind,
        [asdict(t) for t in tasks],
        complete,
        values,
        lock,
        sorted(requests),
        asdict(policies),
        consistency,
        asdict(membership),
    )


def _verify(profile):
    if type(profile.membership) is not Membership or profile.membership.selected != _selected_key(
        profile.tasks
    ):
        raise ValueError("profile task membership drift")
    if profile.decision_lock != _decision_lock(
        profile.study,
        profile.kind,
        profile.tasks,
        profile.complete,
        profile.by_task,
        profile.lock,
        profile.requests,
        profile.policies,
        profile.consistency,
        profile.membership,
    ):
        raise ValueError("modified profile")


@dataclass(frozen=True)
class Grade:
    """One independently authenticated C05 execution, including all public cases."""

    invocation: str
    repeat: int
    submission: str
    task: str
    tree: str
    qualification: str
    reward: int
    semantic: int
    public: tuple[tuple[str, bool], ...]


def result_key(tagged):
    """Digest an authenticated C04/C05 tagged value, preserving record order and types."""
    return digest(["C07-result", verification._tag(tagged)])


def _result_id(key):
    return type(key) is str and len(key) == 64 and set(key) <= set("0123456789abcdef")


@dataclass(frozen=True)
class Observation:
    """Supervisor projection for one public probe on a particular production tree."""

    probe: str
    tree: str
    expected: str
    actual: str


@dataclass(frozen=True)
class Terminal:
    """Controller-only projection. Never deserialize this registry from policy outputs."""

    contract: str
    draw: Draw
    initial: str
    tree: str
    terminal: str
    submission: str
    tools: tuple[str, ...]
    generated: tuple[int, ...]
    baseline: tuple[tuple[str, bool], ...]
    grades: tuple[Grade, Grade] | tuple[()]
    # All original turns, including errors, probes and submission.
    trace: tuple[Step, ...] = ()
    surviving: tuple[tuple[int, str], ...] = ()
    qualification: str | None = None
    results: tuple[Observation, ...] = ()

    @property
    def grade_key(self):
        return _hash(
            "replay-grades",
            self.contract,
            self.draw.seed,
            self.submission,
            self.qualification,
            [asdict(r) for r in self.results],
            [asdict(g) for g in self.grades],
        )


def _public(entries):
    if (
        not entries
        or len(dict(entries)) != len(entries)
        or any(not _text(key) or type(result) is not bool for key, result in entries)
    ):
        raise ValueError("invalid public inventory")
    return dict(entries)


def _consistent(facts, task, proof):
    """Require one typed answer per registered public probe and tree, even on interruption."""
    qualification = proof.qualification
    if not _text(qualification) or type(proof.results) is not tuple:
        raise ValueError("missing authenticated task or result identity")

    def record(key, value):
        subject = _hash("grade-fact", task, *key)
        outcome = _hash("observed", value)
        if facts.setdefault(subject, outcome) != outcome:
            raise ValueError("quarantine contradictory workspace observations")

    record(("qualification",), qualification)
    actual = {}
    for result in proof.results:
        if (
            type(result) is not Observation
            or not _result_id(result.expected)
            or not _result_id(result.actual)
            or (result.tree, result.probe) in actual
        ):
            raise ValueError("ambiguous or untyped public result")
        record(("expected", qualification, result.probe), result.expected)
        record(("actual", qualification, result.tree, result.probe), result.actual)
        actual[result.tree, result.probe] = result
    required = set()

    def require(tree, probe, passed):
        key = (tree, probe)
        result = actual.get(key)
        if result is None or (result.expected == result.actual) != passed:
            raise ValueError("public outcome is not backed by its typed result")
        required.add(key)

    for name, passed in proof.baseline:
        require(proof.initial, name, passed)
    for g in proof.grades:
        if g.qualification != qualification:
            raise ValueError("grade qualification mismatch")
        record(("semantic", qualification, g.tree), g.semantic)
        for name, passed in g.public:
            require(g.tree, name, passed)
    failures = {}
    for p in _proofs(proof.draw):
        require(p.tree, p.probe, p.passed)
        if not p.passed:
            failures[p.ordinal, p.probe] = p.tree
    if required != actual.keys():
        raise ValueError("unbound public observation")
    seen = set()
    if type(proof.draw.prefixes) is not tuple:
        raise ValueError("invalid prefix evidence")
    for prefix in proof.draw.prefixes:
        if type(prefix) is not Prefix:
            raise ValueError("invalid prefix identity")
        key = prefix.ordinal, prefix.probe
        if (
            not _uint(prefix.ordinal)
            or key in seen
            or key not in failures
            or prefix.actual != actual[failures[key], prefix.probe].actual
            or prefix.starter != actual[proof.initial, prefix.probe].actual
        ):
            raise ValueError("prefix disagrees with authenticated public observation")
        audit = proof.trace[prefix.ordinal].failure
        if audit is not None and prefix.executed_edits != tuple(span for _, span in audit.executed):
            raise ValueError("prefix does not match its audited dependency slice")
        seen.add(key)
    if any(key not in seen and tree != proof.initial for key, tree in failures.items()):
        raise ValueError("unclassified failed probe on an edited workspace")


def _terminal(cell, row, proof, physical, qualified):
    submitted = row.submitted is not None
    partial = row.reward is None
    deadline = row.elapsed_ms == cell.limits.seconds * 1000
    exhausted = deadline or row.actions == cell.limits.actions or row.tokens == cell.limits.tokens
    if (
        type(proof) is not Terminal
        or proof.contract != cell.contract
        or proof.draw != row
        or not _text(proof.submission)
        or not _text(proof.tree)
        or proof.initial != cell.task.tree
        or proof.terminal not in ("submitted", "exhausted", "no_submit", "interrupted")
        or proof.terminal == "interrupted"
        and not partial
        or proof.terminal == "exhausted"
        and not exhausted
        or row.reason == "policy_timeout"
        and (proof.terminal != "exhausted" or not deadline)
        or row.reason == "policy_error"
        and proof.terminal != "no_submit"
        or submitted != (proof.terminal == "submitted")
        or proof.tree != proof.initial
        and row.first_edit is None
        or submitted
        and proof.tree != row.submitted
        or not row.actions
        or not row.elapsed_ms
        or not row.tokens
        or not partial
        and (row.nanodollars is None or cell.policy != "Qwen" and not row.nanodollars)
        or len(proof.tools) != row.actions
        or any(
            tool
            not in (
                "list",
                "read",
                "search",
                "patch",
                "run",
                "restore",
                "locate",
                "submit",
                "malformed",
            )
            for tool in proof.tools
        )
        or any(
            p.authenticated is True
            and p.policy is True
            and p.episode == row.seed
            and (not _uint(p.ordinal) or p.ordinal >= row.actions - int(submitted))
            for p in row.probes
        )
        or len(proof.generated) != row.actions
        or any(not _uint(n) or not 1 <= n <= cell.limits.per_turn for n in proof.generated)
        or sum(proof.generated) != row.tokens
        or (proof.tools[-1] == "submit") != submitted
        or "submit" in proof.tools[:-1]
        or row.first_edit is not None
        and (
            row.first_edit >= row.actions - int(submitted)
            or proof.tools[row.first_edit] not in ("patch", "run")
        )
        or row.reward
        and (not submitted or proof.tree == proof.initial or row.first_edit is None)
        or type(proof.grades) is not tuple
        or len(proof.grades) != (0 if partial else 2)
    ):
        raise ValueError("inconsistent terminal receipt")
    if not _valid_trace(row, proof):
        raise ValueError("missing or inconsistent original workspace trace")
    baseline = _public(proof.baseline)
    if all(baseline.values()):
        raise ValueError("no failing starter reproducer")
    if qualified.setdefault(("baseline", cell.task.task), proof.baseline) != proof.baseline:
        raise ValueError("inconsistent registered baseline")
    public = None
    for i, g in enumerate(proof.grades, 1):
        if (
            type(g) is not Grade
            or not _text(g.invocation)
            or not _text(g.qualification)
            or not _uint(g.repeat)
            or g.repeat != i
            or g.submission != proof.submission
            or g.task != cell.task.task
            or g.tree != proof.tree
            or type(g.reward) is not int
            or g.reward != row.reward
            or not _uint(g.semantic)
            or g.semantic > 1
            or g.reward != (g.semantic if submitted else 0)
            or g.semantic != proof.grades[0].semantic
            or g.public != proof.grades[0].public
        ):
            raise ValueError("inconsistent repeated grade")
        public = _public(g.public)
        lock = (g.qualification, proof.baseline)
        if (
            qualified.setdefault(g.task, lock) != lock
            or public.keys() != baseline.keys()
            or g.semantic
            and not all(public.values())
            or proof.tree == proof.initial
            and public != baseline
        ):
            raise ValueError("contradictory grade or task lock")
    for identity in (
        proof.submission,
        *(g.invocation for g in proof.grades),
        *(step.failure.receipt for step in proof.trace if step.failure is not None),
    ):
        if identity in physical:
            raise ValueError("reused terminal or grade receipt")
        physical.add(identity)
    for p in _proofs(row):
        if (
            p.probe not in baseline
            or p.starter_failed == baseline[p.probe]
            or proof.tools[p.ordinal] != "run"
            or p.ordinal == row.first_edit
            or p.tree == proof.initial
            and p.passed != baseline[p.probe]
            or not partial
            and p.tree == proof.tree
            and p.passed != public[p.probe]
            or (row.first_edit is None or p.ordinal < row.first_edit)
            and p.tree != proof.initial
        ):
            raise ValueError("probe disagrees with registered observations")


def _validate_draw(cell, row):
    if row.reward is None:
        if row.reason not in ("infrastructure", "verifier", "task", "unknown", "integrity"):
            raise ValueError("unexplained missing grade")
    elif (
        type(row.reward) is not int
        or row.reward not in (0, 1)
        or row.reason not in ("graded", "policy_timeout", "policy_error")
        or row.reward
        and row.reason != "graded"
    ):
        raise ValueError("invalid grade")
    if (
        row.cached is not False
        or type(row.resumed) is not bool
        or not _text(row.request)
        or len({p.ordinal for p in row.probes}) != len(row.probes)
        or any(
            v is not None and not _uint(v)
            for v in (row.actions, row.tokens, row.elapsed_ms, row.nanodollars)
        )
        or (row.actions or 0) > cell.limits.actions
        or (row.tokens or 0) > cell.limits.tokens
        or (row.elapsed_ms or 0) > cell.limits.seconds * 1000
        or row.first_edit is not None
        and (not _uint(row.first_edit) or row.first_edit >= cell.limits.actions)
    ):
        raise ValueError("reused, ambiguous or over-budget projection")


def _validated(cells, results, replays, verified):
    """Enforce the frozen schedule and check authenticated projections before scoring."""
    if not cells:
        raise ValueError("missing schedule")
    head = cells[0]
    tasks = tuple(dict.fromkeys(c.task for c in cells))
    roster = head.budget_roster if head.kind == "budget" else tasks
    _validate(roster, head.study, head.kind, head.order_seed)
    if (
        type(head.membership) is not Membership
        or head.membership.cohort != _cohort(roster, head.order_seed)
        or head.membership.selected != _selected_key(tasks)
        or (head.kind == "replication") != (head.membership.parent is not None)
    ):
        raise ValueError("membership drift")
    if any(
        not _uint(c.draw)
        or not _uint(c.order_seed)
        or not all(map(_uint, asdict(c.limits).values()))
        for c in cells
    ) or cells != tuple(
        _make_cells(head.study, roster, head.kind, head.order_seed, head.policies, head.membership)
    ):
        raise ValueError("schedule drift")
    index = {c.seed: c for c in cells}
    requests = set()
    by_seed = {}
    observed = {}
    physical = set()
    qualified = {}
    consistency = {}
    for row in results:
        if row.seed not in index or row.seed in by_seed or row.request in requests:
            raise ValueError("foreign or duplicate result")
        _validate_draw(index[row.seed], row)
        requests.add(row.request)
        observed[row.seed] = row
        proof = verified.get(row.seed) if verified else None
        if row.reward is None:
            if proof is not None:
                # Grade-free C04 receipts can establish that a substantive
                # failure occurred without supplying an inferred C05 outcome.
                _terminal(index[row.seed], row, proof, physical, qualified)
        else:
            if proof is None:
                row = replace(row, reward=None, reason="unknown", probes=(), prefixes=())
            else:
                _terminal(index[row.seed], row, proof, physical, qualified)
                records = replays.get(row.seed, ()) if replays else ()
                if records:
                    if len(records) != 2 or records[0].authority == records[1].authority:
                        raise ValueError("missing or duplicate replay")
                    for replay in records:
                        if (
                            type(replay) is not Replay
                            or not _text(replay.authority)
                            or replay.episode != row.seed
                            or replay.request != row.request
                            or replay.tools != proof.tools
                            or replay.tree != proof.tree
                            or replay.submission != proof.submission
                            or replay.grade != proof.grade_key
                            or replay.surviving != proof.surviving
                            or replay.probes != row.probes
                            or replay.prefixes != row.prefixes
                            or not _valid_trace(row, replace(proof, trace=replay.trace))
                            or replay.trace != proof.trace
                        ):
                            raise ValueError("contradictory replay")
        if proof is not None:
            _consistent(consistency, index[row.seed].task.task, proof)
        by_seed[row.seed] = row
    if requests & physical:
        raise ValueError("request reused as a grade")
    requests.update(physical)
    replay_ids = _check_replay_owners(replays, by_seed)
    if requests & replay_ids:
        raise ValueError("replay identity overlaps an original execution")
    requests.update(replay_ids)
    return by_seed, tasks, observed, requests, consistency


def summarize(
    cells: Iterable[Cell],
    results: Iterable[Draw],
    *,
    replays: ReplayIndex | None = None,
    verified: Mapping[str, Terminal] | None = None,
) -> Profile:
    """Unattested outcomes stay missing. The controller must authenticate the separate
    C04/C05 receipt index, including both C05 grades, before passing it here.
    """
    cells = tuple(cells)
    by_seed, tasks, observed, requests, consistency = _validated(cells, results, replays, verified)
    head = cells[0]
    index = tuple(c.seed for c in cells)
    groups = defaultdict(list)
    for cell in cells:
        groups[cell.task.task, cell.policy, cell.arm].append(cell)
    stats = {key: _stats(group, by_seed, replays, verified) for key, group in groups.items()}
    complete = not any(s.missing for s in stats.values())
    pairs, macro, repos, leave = {}, {}, {}, {}
    if complete and head.kind == "development":
        families = sorted({t.family for t in tasks})
        for a, b in combinations(POLICIES, 2):
            diffs = [
                stats[t.task, a, "main"].successes - stats[t.task, b, "main"].successes
                for t in tasks
            ]
            pairs[a, b] = (sum(x > 0 for x in diffs), diffs.count(0), sum(x < 0 for x in diffs))
        for policy in POLICIES:
            for k in (1, 3, 5):
                for f in families:
                    repos[f, policy, k] = mean(
                        stats[t.task, policy, "main"].rates[k] for t in tasks if t.family == f
                    )
                macro[policy, k] = mean(repos[f, policy, k] for f in families)
                for f in families:
                    leave[f, policy, k] = mean(repos[g, policy, k] for g in families if g != f)
    lock = _hash(
        "profile",
        head.study,
        head.kind,
        head.order_seed,
        head.contract,
        [asdict(t) for t in tasks],
        [asdict(observed[k]) if k in observed else None for k in index],
        [asdict(verified[k]) for k in index if verified and k in verified and k in observed],
        [[asdict(r) for r in replays[k]] for k in index if replays and k in replays],
    )
    return Profile(
        head.study,
        head.kind,
        tasks,
        complete,
        stats,
        pairs,
        macro,
        repos,
        leave,
        lock,
        frozenset(requests),
        _decision_lock(
            head.study,
            head.kind,
            tasks,
            complete,
            stats,
            lock,
            requests,
            head.policies,
            consistency,
            head.membership,
        ),
        head.policies,
        consistency,
        head.membership,
    )


def sft_targets(profile: Profile) -> tuple[str, ...]:
    _verify(profile)
    if profile.kind != "census":
        raise ValueError("training census required")
    if not profile.complete:
        return ()
    return tuple(
        sorted(
            t.task
            for t in profile.tasks
            if profile.by_task[t.task, "Qwen", "main"].successes <= 3
            and profile.by_task[t.task, "Astra", "main"].successes >= 2
            and profile.by_task[t.task, "Astra", "main"].test_backed
        )
    )


def rl_range(first: int, second: int) -> bool:
    return all(_uint(n) and 2 <= n <= 6 for n in (first, second))


def binomial_interval(successes: int, draws: int) -> tuple[Fraction, Fraction]:
    """Two-sided 95% Clopper-Pearson limits, outward-rounded on a 2^-40 grid."""
    if not (_uint(draws) and _uint(successes) and 0 < draws <= 8 and successes <= draws):
        raise ValueError("invalid C07 counts")

    def lower(k):
        if not k:
            return Fraction(0)
        scale = 1 << 40
        lo, hi = 0, scale
        while hi - lo > 1:
            mid = (lo + hi) // 2
            tail = sum(
                math.comb(draws, i) * mid**i * (scale - mid) ** (draws - i)
                for i in range(k, draws + 1)
            )
            if 40 * tail < scale**draws:
                lo = mid
            else:
                hi = mid
        return Fraction(lo, scale)

    return lower(successes), 1 - lower(draws - successes)


@dataclass(frozen=True)
class Signal:
    tasks: tuple[str, ...]
    fraction: Fraction | None
    meets_floors: bool


def rl_targets(census: Profile, replication: Profile) -> Signal:
    """Disjoint request check on census and replication for one frozen policy."""
    _verify(census)
    _verify(replication)
    if (
        census.kind != "census"
        or replication.kind != "replication"
        or census.study == replication.study
        or census.membership.assignment != replication.membership.assignment
        or replication.membership.parent != census.decision_lock
        or census.policies.Qwen != replication.policies.Qwen
        or census.requests & replication.requests
        or any(
            census.consistency[k] != replication.consistency[k]
            for k in census.consistency.keys() & replication.consistency.keys()
        )
        or not set(replication.tasks) <= set(census.tasks)
    ):
        raise ValueError("invalid replication")
    if not census.complete or not replication.complete:
        return Signal((), None, False)
    eligible = {
        t for t in census.tasks if 2 <= census.by_task[t.task, "Qwen", "main"].successes <= 6
    }
    if not eligible <= set(replication.tasks):
        return Signal((), None, False)
    selected = [
        t
        for t in eligible
        if rl_range(
            census.by_task[t.task, "Qwen", "main"].successes,
            replication.by_task[t.task, "Qwen", "main"].successes,
        )
    ]
    floors = (
        len(selected) >= 30
        and len({t.mechanism for t in selected}) >= 10
        and len({t.family for t in selected}) >= 3
    )
    return Signal(
        tuple(sorted(t.task for t in selected)), Fraction(len(selected), len(census.tasks)), floors
    )


@dataclass(frozen=True)
class Feedback:
    mode: str
    mechanisms: tuple[str, ...]
    gaps: dict[str, Fraction]


def feedback(profile: Profile) -> Feedback:
    _verify(profile)
    if profile.kind != "development" or any(t.role != "development" for t in profile.tasks):
        raise ValueError("development only")
    if not profile.complete:
        return Feedback("incomplete", (), {})
    easy = hard = 0
    values = defaultdict(list)
    for t in profile.tasks:
        counts = {p: profile.by_task[t.task, p, "main"].successes for p in POLICIES}
        easy += min(counts.values()) >= 4
        hard += counts["Astra"] <= 1
        values[t.mechanism].append(Fraction(counts["Astra"] - counts["Qwen"], 5))
    if easy >= 24:
        return Feedback("saturation", (), {})
    if hard >= 15:
        return Feedback("ambiguity", (), {})
    gaps = {m: mean(v) for m, v in values.items()}
    top = sorted((m for m in gaps if gaps[m] > 0), key=lambda m: (-gaps[m], m))[:3]
    return Feedback("targeted" if len(top) == 3 else "insufficient", tuple(top), gaps)


@dataclass(frozen=True)
class Localization:
    precision: Fraction
    recall: Fraction
    whole_precision: Fraction
    whole_recall: Fraction
    hit1: bool
    exact: bool
    exact_paths: bool


def insertion_anchor(line: int, function_lines: set[int]) -> int:
    if (
        not function_lines
        or not _uint(line)
        or not line
        or any(not _uint(i) or not i for i in function_lines)
    ):
        raise ValueError("localization unavailable: no valid executable anchor")
    return max((i for i in function_lines if i < line), default=min(function_lines))


def _locations(points):
    """Validate every raw pair before Python can equate True, 1.0 and 1."""
    result = set()
    for point in points:
        if type(point) not in (tuple, list) or len(point) != 2:
            raise ValueError("invalid executable location")
        path, line = point
        if not _path(path) or not _uint(line) or not line:
            raise ValueError("invalid executable location")
        result.add((path, line))
    return result


def localize(predicted, truth, executable, *, before_edit=True) -> Localization:
    """Measure first pre-edit declaration. Union intervals without materializing huge ranges."""
    truth = _locations(truth)
    executable = _locations(executable)
    if not truth or not truth <= executable:
        raise ValueError("missing executable ground truth")
    ranges = tuple(predicted) if before_edit is True else ()
    if len(ranges) > 5 or len(set(ranges)) != len(ranges):
        raise ValueError("invalid locate")
    paths = tuple(dict.fromkeys(p for p, _, _ in ranges))
    intervals = defaultdict(list)
    size = 0
    for path, first, last in sorted(ranges):
        if not _path(path) or not _uint(first) or not _uint(last) or not 1 <= first <= last:
            raise ValueError("invalid locate interval")
        spans = intervals[path]
        if spans and spans[-1][1] >= first:
            first0, last0 = spans.pop()
            size -= last0 - first0 + 1
            first, last = first0, max(last, last0)
        spans.append((first, last))
        size += last - first + 1
    matched = [p for p, i in truth if any(a <= i <= b for a, b in intervals.get(p, ()))]
    whole = {(p, i) for p, i in executable if p in paths}
    true_paths = {p for p, _ in truth}
    exact_paths = set(paths[: len(true_paths)]) == true_paths
    return Localization(
        Fraction(len(matched), size or 1),
        Fraction(len(matched), len(truth)),
        Fraction(len(whole & truth), len(whole) or 1),
        Fraction(len(whole & truth), len(truth)),
        bool(paths and paths[0] in true_paths),
        exact_paths and set(matched) == true_paths,
        exact_paths,
    )


@dataclass(frozen=True)
class SiteRegistry:
    """Signed controller projection of the complete unexposed source and operator pool.

    The resolver verifies the signer, exact source, static AST operator sites and
    eligibility before returning this immutable projection. No resolver is installed
    by discovery and no registration can be inferred from a candidate.
    """

    study: str
    lock: str
    sources: tuple[tuple[str, str, str], ...]
    sites: tuple[str, ...]
    signer: str
    signature: str
    native: tuple[tuple[str, tuple[str, ...]], ...]
    exposed: tuple[str, ...]
    prior: str
    guest_cap: int


@dataclass(frozen=True)
class Site:
    """Unexposed pre-outcome source projection. No candidate or evaluation fields."""

    family: str
    source: str
    tree: str
    spans: tuple[tuple[str, int, int, int, int], ...]
    operators: tuple[str, ...]
    mechanism: str
    role: str = "development"
    invariants: tuple[str, ...] = ()

    @property
    def key(self):
        return _hash("SiteKey", self.source, self.tree, self.spans, self.operators, self.mechanism)

    @property
    def registration(self):
        return _hash("registered-site", asdict(self))


@dataclass(frozen=True)
class Caps:
    proposals: int = 1
    variants: int = 15
    repeats: int = 2
    public_ms: int = 60_000
    checks: int = 4
    check_ms: int = 180_000
    guest_ms: int = 960_000
    delta_bytes: int = 256 * 1024
    model_calls: int = 0
    sites_per_file: int = 64
    substitutions: int = 4
    combinations: int = 10_000


@dataclass(frozen=True)
class Slot:
    study: str
    arm: str
    index: int
    site: Site
    caps: Caps
    seed: int = 13
    inventory: str = ""


@dataclass(frozen=True)
class Allocation:
    study: str
    slots: tuple[Slot, ...]
    prior: str
    guest_cap: int
    exposed: tuple[str, ...]
    mode: str
    pool_lock: str
    allocation_lock: str


def prior_key(records: Iterable[partition.Content]) -> str:
    """Restricted C06 resolver computes this commitment before public allocation."""
    records = tuple(records)
    if any(type(row) is not partition.Content for row in records) or len(
        {row.task for row in records}
    ) != len(records):
        raise ValueError("prior membership requires distinct C06 records")
    return digest(["C06-prior", [asdict(row) for row in sorted(records, key=lambda r: r.task)]])


def _allocation_lock(study, slots, prior, guest_cap, exposed, mode, pool_lock):
    if (
        type(prior) is not str
        or len(prior) != 64
        or not set(prior) <= set("0123456789abcdef")
        or not _uint(guest_cap)
        or not 2 <= guest_cap <= 8
    ):
        raise ValueError("missing index commitment or C12 guest cap")
    return _hash(
        "allocation",
        study,
        [asdict(s) for s in slots],
        prior,
        guest_cap,
        exposed,
        mode,
        pool_lock,
    )


def _path(path):
    return (
        _text(path)
        and not any(c in path for c in "\\:\x00")
        and not {"", ".", "..", ".git"}.intersection(path.casefold().split("/"))
    )


def _valid_site(site, *, native=()):
    if (
        type(site) is not Site
        or site.role != "development"
        or not all(map(_text, (site.source, site.tree, site.mechanism, site.family)))
        or type(site.spans) is not tuple
        or type(site.operators) is not tuple
        or not 1 <= len(site.spans) == len(site.operators) <= 3
        or type(site.invariants) is not tuple
        or not all(map(_text, site.invariants))
        or len(set(site.invariants)) != len(site.invariants)
    ):
        return False
    # mutation.py emits one B edit. coupling.py emits D operators on distinct files.
    # Precommit direction and replacement, never choose a branch after observing outcomes.
    # Diagnostic D slices still carry a public arithmetic marker.
    allowed = (
        ("boundary", "slice:+1", "slice:-1", "argument", "guard")
        if len(site.spans) == 1
        else ("boundary", *("unit:" + n for n in coupling._UNITS))
    )
    if any(not _text(op) or op not in allowed for op in site.operators):
        return False
    # Mask bit i corresponds to the i-th producer-to-consumer unit. File
    # uniqueness prevents overlap without imposing lexical order on the path.
    paths = set()
    for span in site.spans:
        if type(span) is not tuple or len(span) != 5:
            return False
        path, a, b, c, d = span
        if (
            not _path(path)
            or path_role(path, native=native) != "production"
            or not all(map(_uint, (a, b, c, d)))
            or a == 0
            or (a, b) >= (c, d)
            or path.casefold() in paths
        ):
            return False
        paths.add(path.casefold())
    return True


def allocate(
    profile: Profile,
    sites: Iterable[Site],
    *,
    registry: Callable[[str], SiteRegistry | None] | None = None,
) -> Allocation:
    """Freeze a single local successor plan and, only for positive gaps, a diagnostic shadow."""
    choice = feedback(profile)
    if choice.mode not in ("targeted", "saturation"):
        raise ValueError(f"generation held: {choice.mode}")
    families = _DEVELOPMENT
    pool = {}
    caps = Caps()
    starts = defaultdict(set)
    edits = defaultdict(set)
    paths = Counter()
    for s in sites:
        if s.family not in families or not _valid_site(s) or s.key in pool:
            raise ValueError("foreign, ambiguous or duplicate site")
        # C03 caps are applied before any allocation, including for sites that
        # no arm selects. The resolver authenticates actual substitutions and
        # seeded ordering; only their visible projection can be checked here.
        if len(s.spans) > 1:
            paths[s.family] += 1
            if paths[s.family] > caps.combinations:
                raise ValueError("family path budget exceeded")
        for span, operator in zip(s.spans, s.operators, strict=True):
            file = (s.source, span[0].casefold())
            position = span[1:3]
            starts[file].add(position)
            edits[file, position].add((span, operator))
            if (
                len(starts[file]) > caps.sites_per_file
                or len(edits[file, position]) > caps.substitutions
            ):
                raise ValueError("source search budget exceeded")
        pool[s.key] = s
    registered = registry(profile.study) if callable(registry) else None
    sources = tuple(sorted({(s.family, s.source, s.tree) for s in pool.values()}))
    if (
        type(registered) is not SiteRegistry
        or not _text(registered.signature)
        or not _text(registered.signer)
        or registered.study != profile.study
        or registered.lock != profile.lock
        or registered.sources != sources
        or registered.sites != tuple(sorted(s.registration for s in pool.values()))
        or len({source for _, source, _ in sources}) != len(sources)
        or len({tree for _, _, tree in sources}) != len(sources)
        or {tree for _, _, tree in sources} & {t.tree for t in profile.tasks}
        or len({(s.source, s.tree, s.spans, s.operators) for s in pool.values()}) != len(pool)
    ):
        raise ValueError("unverified source or eligible site registry")
    prior = registered.prior
    exposed = registered.exposed
    if (
        type(registered.native) is not tuple
        or len(registered.native) != len(sources)
        or any(type(items) is not tuple or not items for _, items in registered.native)
        or {k for k, _ in registered.native} != {source for _, source, _ in sources}
        or type(exposed) is not tuple
        or not all(map(_text, exposed))
        or len(set(exposed)) != len(exposed)
        or type(prior) is not str
    ):
        raise ValueError("unverified source inventory or prior exposure history")
    inventories = {k: test_files(items) for k, items in registered.native}
    native_locks = {k: digest(items) for k, items in registered.native}
    if any(not _valid_site(s, native=inventories[s.source]) for s in pool.values()):
        raise ValueError("registered tests cannot be mutation targets")
    pool_lock = _hash("pool", [asdict(pool[k]) for k in sorted(pool)], digest(asdict(registered)))
    study = _hash(
        "successor", profile.lock, pool_lock, choice.mode, choice.mechanisms, asdict(Caps()), 13
    )
    arms = ("targeted", "uniform") if choice.mode == "targeted" else ("saturation",)
    queues = defaultdict(list)
    for arm in arms:
        for k, s in pool.items():
            if arm == "saturation" and (
                len({span[0] for span in s.spans}) != 3 or len(set(s.invariants)) < 2
            ):
                continue
            mechanism = s.mechanism if arm == "targeted" else None
            queues[arm, s.family, mechanism].append((_hash("site-order", arm, 13, s.family, k), k))
    for q in queues.values():
        q.sort(reverse=True)
    slots = []
    for j in range(10):
        for i, f in enumerate(families):
            for arm in arms:
                m = choice.mechanisms[(i + j) % 3] if arm == "targeted" else None
                q = queues[arm, f, m]
                if not q:
                    raise ValueError(f"missing site in locked allocation: {f} {j} {arm}")
                site = pool[q.pop()[1]]
                slots.append(Slot(study, arm, j, site, Caps(), inventory=native_locks[site.source]))
    return Allocation(
        study,
        tuple(slots),
        prior,
        registered.guest_cap,
        exposed,
        choice.mode,
        pool_lock,
        _allocation_lock(
            study, slots, prior, registered.guest_cap, exposed, choice.mode, pool_lock
        ),
    )


@dataclass(frozen=True)
class Stage:
    """Supervisor receipt. Stage and slot starts share a monotonic study epoch.

    Each guest ID identifies one physical lease. The approved C12 limit is
    obtained from the authenticated registry before all allocation decisions.
    """

    name: str
    authority: str
    elapsed_ms: int
    guests: tuple[str, ...]
    start_ms: int


@dataclass(frozen=True)
class Evaluation:
    public_ms: int
    checks_ms: tuple[int, ...]
    guest_ms: int
    authority: str | None = None
    stages: tuple[Stage, ...] = ()


@dataclass(frozen=True)
class ControlBinding:
    """Authenticated C03 parent of the exact C05 controls, held by the controller."""

    registration: str
    origin: str
    units: tuple[tuple[tuple[str, int, int, int, int], str], ...]
    starter: str
    control: str
    reference_files: tuple[tuple[str, str], ...]
    content_key: str | None


@dataclass(frozen=True)
class Dependency:
    """Authenticated C03 path and complete execution matrix for a D intervention."""

    registration: coupling.PathRegistration
    observations: tuple[coupling.Observation, ...]
    runs: tuple[coupling.MaskRun, ...]


@dataclass(frozen=True)
class Qualification:
    """Controller-held C05 projection. The caller authenticates the registry and receipts."""

    study: str
    site: str
    cluster: str | None
    lock: ControlLock
    panels: tuple[Panel, ...]
    spent: "Spent | None" = None
    binding: ControlBinding | None = None
    content: partition.Content | None = None
    dependency: Dependency | None = None

    @property
    def key(self):
        return qualification_key(self.lock, self.panels)


@dataclass(frozen=True)
class Spent:
    cpu_ms: int
    wall_ms: int
    nanodollars: int | None
    variants: int = 0
    evaluations: tuple[Evaluation, ...] = ()
    delta_bytes: int = 0
    model_calls: int = 0
    start_ms: int = 0


@dataclass(frozen=True)
class Exclusion:
    """Externally authenticated terminal decision and its invocation measurements.

    A C03 duplicate requires the entire rejected reference projection.
    A C05 survivor cites its complete paired adjudication as the witness.
    """

    study: str
    site: str
    candidate: str
    stage: str
    reason: str
    witness: str
    spent: Spent
    starter: str | None = None
    reference_files: tuple[tuple[str, str], ...] = ()

    @property
    def key(self):
        return _hash("exclusion", asdict(self))


@dataclass(frozen=True)
class Receipt:
    slot: Slot
    candidate: str | None
    cluster: str | None
    spent: Spent
    missing: str | None = None
    qualification: str | None = None
    rejection: str | None = None


@dataclass(frozen=True)
class Comparison:
    attempted: int
    complete: bool
    overlap: int
    novel: dict[str, int]
    difference: int | None
    by_family: dict[tuple[str, str], int]
    costs: dict[str, dict[str, int | None]]
    unique: int
    physical_costs: dict[str, int | None]


def _check_spent(spent, timeline):
    caps = Caps()

    def within(v, cap):
        return _uint(v) and v <= cap

    if (
        not _uint(spent.start_ms)
        or not _uint(spent.cpu_ms)
        or not _uint(spent.wall_ms)
        or spent.nanodollars is not None
        and not _uint(spent.nanodollars)
        or not within(spent.variants, caps.variants)
        or not within(spent.model_calls, 0)
        or not within(spent.delta_bytes, caps.delta_bytes)
        or len(spent.evaluations) != spent.variants * caps.repeats
    ):
        raise ValueError("invalid slot consumption")
    leases = set()
    completed = []
    for i, e in enumerate(spent.evaluations):
        # Reference twice, then alternative twice. All other controls depend
        # on those four runs, and the sealed challenge follows the originals.
        ready = spent.start_ms
        if 0 < i < 4 or i % 2:
            ready = completed[-1]
        elif i >= 4:
            ready = max(completed[:4])
            if i >= len(spent.evaluations) - 4:
                ready = max(completed[: len(spent.evaluations) - 4])
        if (
            not within(e.public_ms, caps.public_ms)
            or not within(e.guest_ms, caps.guest_ms)
            or len(e.checks_ms) != caps.checks
            or not all(within(v, caps.check_ms) for v in e.checks_ms)
            or not _text(e.authority)
            or not e.guest_ms
            or type(e.stages) is not tuple
            or len(e.stages) != 5
            or spent.wall_ms < max(e.public_ms, *e.checks_ms)
        ):
            raise ValueError("control budget exceeded")
        guest_ms = 0
        names = ("public", "native", "proxy", "qualification", "challenge")
        for name, duration, stage in zip(names, (e.public_ms, *e.checks_ms), e.stages, strict=True):
            count = 2 if name == "proxy" else 1
            if (
                type(stage) is not Stage
                or not _uint(stage.start_ms)
                or stage.start_ms < ready
                or stage.start_ms + duration > spent.start_ms + spent.wall_ms
                or stage.name != name
                or stage.authority != e.authority
                or not _uint(stage.elapsed_ms)
                or not duration
                or stage.elapsed_ms != duration
                or type(stage.guests) is not tuple
                or len(stage.guests) != count
                or not all(map(_text, stage.guests))
                or len(set(stage.guests)) != count
                or leases.intersection(stage.guests)
            ):
                raise ValueError("unbound or reused stage receipts")
            leases.update(stage.guests)
            ready = stage.start_ms + duration
            timeline[stage.start_ms] += count
            timeline[ready] -= count
            guest_ms += count * duration
        completed.append(ready)
        if e.guest_ms != guest_ms:
            raise ValueError("unreconciled guest-slot duration")


def content_key(registration, starter, reference, cluster, content):
    """Identity of the controller-authenticated C03 to C06 projection."""
    return digest(["C06-content", registration, starter, reference, cluster, asdict(content)])


def _reconstruct(source, files):
    """Apply precisely the registered edits to the complete source, including untouched files."""
    if (
        type(files) is not tuple
        or any(
            type(item) is not tuple
            or len(item) != 2
            or not _path(item[0])
            or type(item[1]) is not str
            for item in files
        )
        or len(dict(files)) != len(files)
        or digest(dict(files)) != source.tree
    ):
        raise ValueError("unbound C03 source")
    starter = dict(files)
    available = coupling.sites(starter) if len(source.spans) > 1 else ()
    units = []
    for (path, a, b, c, d), op in zip(source.spans, source.operators, strict=True):
        fixed = starter.get(path)
        if not _text(fixed):
            raise ValueError("missing reference file")
        raw = fixed.encode()
        lines = raw.splitlines(keepends=True)
        if (
            c > len(lines)
            or b > len(lines[a - 1].rstrip(b"\r\n"))
            or d > len(lines[c - 1].rstrip(b"\r\n"))
        ):
            raise ValueError("unregistered edit location")
        offsets = mutation._offsets(raw)
        start, end = offsets[a - 1] + b, offsets[c - 1] + d
        kind, _, choice = op.partition(":")
        desired = choice.encode() if kind == "unit" else None
        if kind == "slice":
            if len(source.spans) > 1:
                raise ValueError("publicly marked diagnostic dependency slice")
            desired = mutation.shift_slice(raw[start:end], choice)
        try:
            tree = ast.parse(fixed)
            if len(source.spans) > 1:
                matches = [
                    u
                    for u in available
                    if u.path == path
                    and u.start == start
                    and u.before.encode() == raw[start:end]
                    and {
                        "int": "unit",
                        "str": "slice",
                        "bool": "guard" if u.after == "True" else "boundary",
                    }[u.kind]
                    == kind
                    and (desired is None or u.after.encode() == desired)
                ]
                if len(matches) != 1:
                    raise ValueError("ambiguous dependency edit")
                units.append(matches[0])
                after = matches[0].after.encode()
            else:
                options = {
                    out
                    for node in ast.walk(tree)
                    for x, y, out, name in mutation._operators(node, raw, offsets)
                    if (x, y, name) == (start, end, kind) and (desired is None or out == desired)
                }
                if len(options) != 1:
                    raise ValueError("unregistered C03 substitution")
                after = options.pop()
            changed = (raw[:start] + after + raw[end:]).decode()
            if ast.dump(tree) == ast.dump(ast.parse(changed)):
                raise ValueError("unchanged C03 edit")
            starter[path] = changed
        except SyntaxError as exc:
            raise ValueError("invalid C03 source") from exc
    # The native inventory is an opaque commitment in the B projection.
    # Screen ambiguous production paths too, and never trust exclusions supplied
    # by the candidate. A marker outside the changed file is still public.
    for path, text in starter.items():
        if path_role(path) != "production":
            continue
        try:
            if mutation.slice_markers(text) or mutation.constant_guard_lines(text):
                raise ValueError("publicly marked C03 starter")
        except SyntaxError as exc:
            raise ValueError("unscannable C03 source") from exc
    return starter, tuple(units)


def _edit_hunk(before, fixed):
    """Exclude unchanged siblings and keep the smallest affected function or statement."""
    left, right = dedent(before), dedent(fixed)
    a, b = ast.parse(left), ast.parse(right)
    function = None
    statement = None
    while type(a) is type(b):
        if isinstance(a, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = a, b
        if isinstance(a, ast.stmt):
            statement = a, b
        x, y = list(ast.iter_child_nodes(a)), list(ast.iter_child_nodes(b))
        if len(x) != len(y):
            break
        changes = [(u, v) for u, v in zip(x, y, strict=True) if ast.dump(u) != ast.dump(v)]
        if len(changes) != 1:
            break
        a, b = changes[0]
    if function or statement:
        a, b = function or statement
        return ast.get_source_segment(left, a, padded=True), ast.get_source_segment(
            right, b, padded=True
        )
    return before, fixed


def _repair_content(record):
    """Whole-file proofs remain in the restricted C03/C05 evidence only."""
    if not record.repairs:
        return record
    pairs = tuple(_edit_hunk(*pair) for pair in record.repairs)
    originals = {a for a, _ in record.repairs}
    separate = tuple(s for s in record.sources if s not in originals)
    return replace(record, sources=(*separate, *(a for a, _ in pairs)), repairs=pairs)


def _native_tag(value):
    if type(value) is list:
        return ("list", tuple(map(_native_tag, value)))
    if type(value) is dict:
        return ("record", tuple((k, _native_tag(v)) for k, v in value.items()))
    if type(value) not in (type(None), int, bool, str):
        raise ValueError("unsupported dependency endpoint")
    return ("none" if value is None else type(value).__name__, value)


def _check_matrix(evidence, files, units, inventory):
    dep = evidence.dependency
    if type(dep) is not Dependency or type(dep.registration) is not coupling.PathRegistration:
        raise ValueError("missing C03 dependency evidence")
    reg = dep.registration
    if reg.files != dict(files) or reg.units != units or digest(reg.native) != inventory:
        raise ValueError("wrong dependency registration")
    variants = coupling.interventions(
        reg.files,
        reg.units,
        reg.flows,
        cases=reg.cases,
        executions=reg.executions,
        native=reg.native,
    )
    ep = reg.endpoint
    if not coupling.validate(variants, dep.observations, ep, registration=reg, runs=dep.runs):
        raise ValueError("invalid C03 matrix")
    lock = evidence.lock
    panels = {p.variant: p for p in evidence.panels}
    observations = {o.mask: o for o in dep.observations}
    for variant in variants:
        mask = variant.mask
        obs = observations[mask]
        role = (
            "starter" if not mask else "reference" if mask == len(variants) - 1 else f"mask{mask}"
        )
        if lock.variants[role] != variant.tree or (
            role != "reference" and lock.witnesses[role] != ep.witness
        ):
            raise ValueError("C05 did not grade the registered mask")
        panel = panels[variant.tree]
        for case, expected, value in (
            (ep.witness, ep.expected, obs.actual),
            (ep.preserve, ep.unchanged, obs.kept),
        ):
            i = panel.cases.index(case)
            if verification._tag(panel.expected[i]) != _native_tag(expected) or verification._frame(
                panel.actual[i], panel.authority + "/" + case
            ) != _native_tag(value):
                raise ValueError("C05 and C03 endpoint results disagree")


def _check_intervention(slot, evidence):
    source = slot.site
    binding = evidence.binding
    files = binding.reference_files
    content = evidence.content
    starter, units = _reconstruct(source, files)
    if digest(starter) != binding.starter:
        raise ValueError("registered edit does not reconstruct the graded starter")
    reference = dict(files)
    pairs = tuple((starter[path], reference[path]) for path, *_ in source.spans)
    if content is None:
        if evidence.cluster is not None or binding.content_key is not None:
            raise ValueError("missing qualified repair content")
    elif (
        type(content) is not partition.Content
        or content.task != evidence.lock.task
        or content.family != source.family
        or content.role != "development"
        or content.repairs != pairs
        or content.sources != tuple(before for before, _ in pairs)
        or binding.content_key
        != content_key(source.registration, binding.starter, source.tree, evidence.cluster, content)
    ):
        raise ValueError("unbound C06 graded starter or repair projection")
    if units:
        _check_matrix(evidence, files, units, slot.inventory)
    elif evidence.dependency is not None:
        raise ValueError("unexpected dependency projection")


def _require_controls(row, registry, rejected, physical, starters):
    site = row.slot.site.key
    evidence = registry.get(site) if registry is not None else None
    exclusion = rejected.get(site) if rejected is not None else None
    measured = row.spent
    if row.candidate is not None and not measured.wall_ms:
        raise ValueError("unmeasured terminal attempt")
    if len({e.authority for e in measured.evaluations}) != len(measured.evaluations):
        raise ValueError("duplicate invocation")
    for e in measured.evaluations:
        if physical.setdefault(e.authority, site) != site:
            raise ValueError("reused measurement")
        for stage in e.stages:
            for guest in stage.guests:
                if physical.setdefault(guest, site) != site:
                    raise ValueError("reused guest lease")
    retired = row.cluster is None
    control = row.qualification
    if retired:
        if control is not None:
            raise ValueError("unbound qualification")
        if row.candidate is None:
            if evidence is not None or exclusion is not None or row.rejection is not None:
                raise ValueError("missing candidate has a decision")
            return None
        if (
            type(exclusion) is not Exclusion
            or exclusion.study != row.slot.study
            or exclusion.site != site
            or exclusion.candidate != row.candidate
            or not _text(exclusion.starter)
            or not measured.cpu_ms
            or not _text(exclusion.witness)
            or exclusion.spent != measured
            or exclusion.key != row.rejection
            or physical.setdefault(exclusion.witness, site) != site
        ):
            raise ValueError("unverified rejection")
        if (exclusion.stage, exclusion.reason) == ("C03", "duplicate_starter"):
            if (
                evidence is not None
                or measured.variants
                or exclusion.starter not in starters
                or starters[exclusion.starter][1] != row.slot.site.family
                or measured.start_ms < starters[exclusion.starter][2]
                or digest(_reconstruct(row.slot.site, exclusion.reference_files)[0])
                != exclusion.starter
            ):
                raise ValueError("unverified duplicate starter")
            return None
        if (exclusion.stage, exclusion.reason) != (
            "C05",
            "surviving_control",
        ) or exclusion.reference_files:
            raise ValueError("unsupported rejection")
        control = exclusion.witness
    elif row.rejection is not None or exclusion is not None:
        raise ValueError("contradictory terminal receipts")
    if (
        not isinstance(evidence, Qualification)
        or evidence.spent != measured
        or not measured.cpu_ms
        or not measured.delta_bytes
        or evidence.study != row.slot.study
        or evidence.site != site
        or evidence.cluster != row.cluster
        or evidence.lock.task != row.candidate
        or len(evidence.lock.variants) != row.spent.variants
        or len(evidence.panels) != len(row.spent.evaluations)
        or not _text(control)
        or control != evidence.key
        or qualify(evidence.lock, evidence.panels) != ("survivor" if retired else "killed")
    ):
        raise ValueError("missing or inconsistent paired C05 qualification")
    source = row.slot.site
    n = len(source.spans)
    lock = evidence.lock
    binding = evidence.binding
    units = tuple(zip(source.spans, source.operators, strict=True))
    if (
        not _valid_site(source)
        or lock.units != n
        or lock.dependency is not (n > 1)
        or lock.variants["reference"] != source.tree
        or type(binding) is not ControlBinding
        or binding.registration != source.registration
        or binding.origin != ("D" if n > 1 else "B")
        or binding.units != units
        or _hash("units", binding.units) != _hash("units", units)
        or binding.starter != lock.variants["starter"]
        or binding.control != control
        or retired
        and binding.starter != exclusion.starter
    ):
        raise ValueError("C03 intervention does not match C05 controls")
    _check_intervention(row.slot, evidence)
    # The immutable physical evidence may recur for an overlapping site only.
    for panel, evaluation in zip(evidence.panels, row.spent.evaluations, strict=True):
        if (
            panel.authority != evaluation.authority
            or physical.setdefault(panel.authority, site) != site
            or physical.setdefault(panel.startup, site) != site
        ):
            raise ValueError("reused or unmatched control invocation")
    return evidence


def compare(
    plan: Allocation,
    receipts: Iterable[Receipt],
    *,
    qualified: Mapping[str, Qualification] | None = None,
    rejected: Mapping[str, Exclusion] | None = None,
    prior: Iterable[partition.Content] = (),
) -> Comparison:
    """Require trusted controller registries of adjudicated outcomes and measurements.

    Sum shared physical work once in physical_costs and attribute full costs to each
    arm that uses it. Missing proposals stop both arms. Unknown charges withhold comparison.
    """
    if plan.allocation_lock != _allocation_lock(
        plan.study, plan.slots, plan.prior, plan.guest_cap, plan.exposed, plan.mode, plan.pool_lock
    ):
        raise ValueError("modified plan")
    prior = tuple(prior)
    if prior_key(prior) != plan.prior:
        raise ValueError("missing or mismatched restricted C06 index")
    timeline = Counter()
    rows = tuple(receipts)
    arms = ("targeted", "uniform") if plan.mode == "targeted" else ("saturation",)
    if len(plan.slots) != 30 * len(arms) or len(rows) > len(plan.slots):
        raise ValueError("invalid slot count")
    seen = {arm: set() for arm in arms}
    sites = {arm: set() for arm in arms}
    resolved = {}
    starters = {}
    sources = {s.site.tree for s in plan.slots}
    by_site = {}
    controls = {}
    physical = {}
    totals = {"cpu_ms": 0, "wall_ms": 0, "guest_ms": 0, "nanodollars": 0}
    costs = {arm: totals.copy() for arm in arms}
    by_family = dict.fromkeys(((s.arm, s.site.family) for s in plan.slots), 0)
    stop = None
    for i, r in enumerate(rows):
        s = plan.slots[i]
        if (
            s != r.slot
            or _hash("slot", asdict(s)) != _hash("slot", asdict(r.slot))
            or s.study != plan.study
            or s.seed != 13
            or s.caps != Caps()
            or s.arm != arms[i % len(arms)]
            or s.site.key in sites[s.arm]
            or stop is not None
            and i >= stop
        ):
            raise ValueError("unmatched, duplicated or replenished receipt")
        first = s.site.key not in by_site
        _check_spent(r.spent, timeline if first else Counter())
        outcome = (r.candidate, r.cluster, r.qualification, r.missing, r.rejection, r.spent)
        if by_site.setdefault(s.site.key, outcome) != outcome:
            raise ValueError("contradictory outcome for shared site")
        adjudication = _require_controls(r, qualified, rejected, physical, starters)
        if adjudication is not None:
            controls[s.site.key] = adjudication
            starter = adjudication.binding.starter
            owner = (s.site.key, s.site.family, r.spent.start_ms + r.spent.wall_ms)
            if starter in sources or starters.setdefault(starter, owner) != owner:
                raise ValueError("starter reused across interventions")
        sites[s.arm].add(s.site.key)
        for bucket in [costs[s.arm], totals] if first else [costs[s.arm]]:
            for name, total in bucket.items():
                value = (
                    sum(e.guest_ms for e in r.spent.evaluations)
                    if name == "guest_ms"
                    else getattr(r.spent, name)
                )
                bucket[name] = None if total is None or value is None else total + value
        if r.candidate is None:
            if r.cluster is not None or not _text(r.missing):
                raise ValueError("unexplained missing candidate")
            stop = (i // len(arms) + 1) * len(arms)
            continue
        if (
            not _text(r.candidate)
            or r.missing is not None
            or r.cluster is not None
            and (not _text(r.cluster) or not r.spent.variants)
            or resolved.setdefault(r.candidate, s.site.key) != s.site.key
        ):
            raise ValueError("inconsistent candidate")
    active = 0
    for when in sorted(timeline):
        active += timeline[when]
        if active > plan.guest_cap:
            raise ValueError("simultaneous guest leases exceed C12 capacity")
    # The campaign floor is separate. Include every adjudicated survivor when
    # checking cross-site exposure and physical receipt independence.
    audited = verification.challenge_gate(
        ((e.lock, e.panels) for e in controls.values()), exposed=plan.exposed
    )
    if audited.missing or set(audited.retired) != {
        e.lock.task for e in controls.values() if e.cluster is None
    }:
        raise ValueError("challenge reused across sites or prior exposure")
    # Component digests change when the member set changes. Fit C06 once on
    # the union, including later bridge records, before first-slot attribution.
    records = (*prior, *(ev.content for ev in controls.values() if ev.cluster is not None))
    graph = partition.cluster(_repair_content(record) for record in records)
    known = {graph.components[t.task] for t in prior}
    blocked = set(graph.quarantined)
    for r in rows:
        if r.cluster is None or r.candidate in blocked:
            continue
        component = graph.components[r.candidate]
        s = r.slot
        if component not in seen[s.arm] and component not in known:
            seen[s.arm].add(component)
            by_family[s.arm, s.site.family] += 1
    novel = {k: len(v) for k, v in seen.items()}
    complete = (
        stop is None
        and len(arms) == 2
        and len(rows) == 60
        and all(v["nanodollars"] is not None for v in costs.values())
    )
    return Comparison(
        (len(rows) + len(arms) - 1) // len(arms),
        complete,
        len(sites["targeted"] & sites["uniform"]) if len(arms) == 2 else 0,
        novel,
        novel["targeted"] - novel["uniform"] if complete else None,
        by_family,
        costs,
        len(set.union(*seen.values())),
        totals,
    )
