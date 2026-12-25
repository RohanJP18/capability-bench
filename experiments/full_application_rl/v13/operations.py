"""Local fixture admission. No host, grant, transport or clearance is issued here."""

from collections import deque
from dataclasses import asdict, dataclass, replace
from fractions import Fraction

from . import benchmark
from .records import canonical


def _counts(*values):
    if any(type(n) is not int or n < 0 for n in values):
        raise ValueError("nonnegative counts required")


def _labels(*ids):
    if any(type(s) is not str or not s.strip() for s in ids):
        raise ValueError("missing identity")
    canonical(ids)


@dataclass(frozen=True)
class Host:
    cpu: int
    ram: int
    disk: int
    cap: int


@dataclass(frozen=True)
class Quota:
    requests: int
    tokens: int
    concurrency: int

    def __post_init__(self):
        _counts(self.requests, self.tokens, self.concurrency)


@dataclass(frozen=True)
class Sample:
    quota: Quota
    disk: int
    heartbeat_age: int
    writer_events: int
    writer_lag: int
    incident: str | None = None

    def __post_init__(self):
        _counts(self.disk, self.heartbeat_age, self.writer_events, self.writer_lag)
        if type(self.quota) is not Quota:
            raise ValueError("missing quota")
        if self.incident not in (None, "corrupt_blob", "lost_dependency", "stale_backup"):
            raise ValueError("invalid fixture incident")


@dataclass(frozen=True)
class Limits:
    workers: int
    bytes: int
    requests: int
    tokens: int


def capacity(host: Host, grant: Quota, queue: Sample) -> Limits:
    """Physical slots at preflight, using MiB after reserving inference memory.

    A one-workflow concurrency limit can still need a two-slot native proxy.
    Sample disk is current free space. Recheck before every new dispatch.
    """
    if type(host) is not Host or type(grant) is not Quota or type(queue) is not Sample:
        raise ValueError("invalid preflight")
    width = benchmark.capacity(host.cpu, host.ram, host.disk, host.cap, 2560, production=True)
    free = max(0, min(host.disk, queue.disk) - 10240) * benchmark.MiB
    if (
        grant != queue.quota
        or not grant.concurrency
        or queue.incident is not None
        or queue.writer_events >= 100
        or queue.writer_lag > 5000
        or queue.heartbeat_age >= 45000
        or not width
        or free < 1024**3
    ):
        return Limits(0, 0, 0, 0)
    return Limits(width, free, grant.requests, grant.tokens)


_CEILING = {
    "boot": 30000,
    "link": 10000,
    "connect": 10000,
    "transfer": 30000,
    "flush": 30000,
    "teardown": 15000,
    "writer": 5000,
    "build": 900000,
    "tool": 60000,
    "probe": 60000,
    "grade": 180000,
    "native": 180000,
    "proxy": 180000,
    "response": 180000,
}


@dataclass(frozen=True)
class Job:
    """One operation. Pass absolute inherited deadlines through checkpoint transitions."""

    id: str
    operation: str = "boot"
    study: str = "fixture"
    repo: str = "local"
    tokens: int = 0
    episode_until: int | None = None
    tool_until: int | None = None
    workflow: str | None = None

    @property
    def slots(self):
        return 2 if self.operation == "proxy" else 1

    def __post_init__(self):
        _labels(self.id, self.operation, self.study, self.repo)
        if self.workflow is not None:
            _labels(self.workflow)
        _counts(self.tokens)
        _counts(*(d for d in (self.episode_until, self.tool_until) if d is not None))
        if self.operation in ("tool", "probe") and self.episode_until is None:
            raise ValueError("missing episode deadline")
        if self.operation == "response":
            if not self.tokens or self.episode_until is None:
                raise ValueError("missing token bound or episode deadline")
        elif self.operation not in _CEILING or self.tokens:
            raise ValueError("invalid operation")


def deadline(job: Job, now: int) -> int:
    _counts(now)
    bounds = (now + _CEILING[job.operation], job.episode_until, job.tool_until)
    return min(n for n in bounds if n is not None)


@dataclass(frozen=True)
class Lease:
    """Fixture slot allocation only. C01 owns durable, transport-fenced claims."""

    id: str
    fence: int
    slots: int
    deadline: int


@dataclass
class _Running:
    lease: Lease
    job: Job
    expires: int
    reclaim_by: int | None = None


class Scheduler:
    """Serialized P1 decisions, with one Sample per start and no automatic retries.

    The ready list contains at most 2W jobs and active guests at most W.
    The rolling ledger has at most requests/minute entries. Completed IDs stay
    in a separate O(n) fixture audit index for population checks and deduplication.
    """

    def __init__(self, host: Host, quota: Quota):
        self.host = host
        self.quota = quota
        self.width = capacity(host, quota, Sample(quota, host.disk, 0, 0, 0)).workers
        self._ready: list[Job] = []
        self._turns: dict[str, dict[str, None]] = {}
        self._running: dict[str, _Running] = {}
        self._recovered: dict[str, Job] = {}
        self._retried = set()
        self._ledger_owned = set()
        self._states: dict[str, str] = {}
        self._completions: dict[str, tuple[Lease, int]] = {}
        self._charges: deque[tuple[int, int]] = deque()
        self._tokens = self._now = self._serial = 0
        self._holds = set()
        self._unknown = False
        self.cordoned = False
        self._supervisor = None

    def supervise(self, boot, report):
        if self._supervisor is not None and self._supervisor != (boot, report):
            raise ValueError("foreign scheduler binding")
        self._supervisor = (boot, report)
        self._report_holds()

    def _report_holds(self, *, clear=False):
        if self._supervisor and (self._holds or self.cordoned):
            boot, report = self._supervisor
            reasons = self._holds | ({"cordon"} if self.cordoned else set())
            report(boot, sorted(reasons), clear)

    def states(self) -> dict[str, str]:
        return self._states.copy()

    @property
    def occupied(self) -> int:
        return sum(item.lease.slots for item in self._running.values())

    def prepare(self, job: Job) -> bool:
        if type(job) is not Job or job.id in self._states:
            raise ValueError("invalid or duplicate job")
        if self.cordoned or self._holds or len(self._ready) >= 2 * self.width:
            return False
        self._enqueue(job)
        return True

    def _enqueue(self, job):
        self._turns.setdefault(job.study, {})[job.repo] = None
        self._states[job.id] = "QUEUED"
        self._ready.append(job)

    def _remove(self, job, *, served):
        self._ready.remove(job)
        repos = self._turns[job.study]
        more = any(j.study == job.study and j.repo == job.repo for j in self._ready)
        if served or not more:
            del repos[job.repo]
            if more:
                repos[job.repo] = None
        if served or not repos:
            del self._turns[job.study]
            if repos:
                self._turns[job.study] = repos

    def never_started(self, key: str) -> bool:
        """A different occupied ticket says nothing about this handoff."""
        return key not in self._running and self._states.get(key) in (None, "UNSENT", "EXPIRED")

    def single(self, job, now, sample):
        """P1 synchronous handoff, with no other active or waiting workflow."""
        self._observe(now, sample)
        if self._ready or self._running or not self.prepare(job):
            raise ValueError("single-workflow admission refused")
        try:
            lease = self.dispatch(now, sample)
            if lease is None:
                raise ValueError("single-workflow dispatch refused")
            self._ledger_owned.add(job.id)
            return lease
        finally:
            if job in self._ready:
                self._remove(job, served=False)
                self._states[job.id] = "UNSENT"

    def _advance(self, now):
        if type(now) is not int or now < self._now:
            self._holds.add("clock")
            self._report_holds()
            raise ValueError("invalid or regressing clock")
        self._now = now
        while self._charges and self._charges[0][0] <= now - 60000:
            self._tokens -= self._charges.popleft()[1]

    def poll(self, now: int) -> None:
        """Supervisor tick, also applied before any result or heartbeat is accepted.

        Fencing represents out-of-band cancellation in the fixture. A fenced
        guest still consumes its full allocation pending verified reclamation.
        """
        self._advance(now)
        for key, item in self._running.items():
            cutoff = min(item.expires, item.lease.deadline)
            if now >= cutoff and item.reclaim_by is None:
                self._states[key] = "UNKNOWN" if item.job.tokens else "INFRA"
                if item.job.tokens:
                    self._unknown = True
                item.reclaim_by = cutoff + 15000
                if item.job.operation == "teardown":
                    self._cordon()
            if item.reclaim_by is not None and now >= item.reclaim_by:
                self._cordon()

    def _current(self, lease):
        # P1 handles never cross a process boundary. Only the issuing scheduler
        # owns this object, even if another controller restarts its ordinal at 1.
        if type(lease) is not Lease:
            return None
        item = self._running.get(lease.id)
        return item if item and item.lease is lease and not self.cordoned else None

    def heartbeat(self, lease: Lease, now: int) -> bool:
        self.poll(now)
        item = self._current(lease)
        if not item or item.reclaim_by is not None:
            return False
        item.expires = now + 45000
        return True

    def cancel_local(self, lease: Lease, now: int) -> bool:
        """Fence a local slot on restart, retaining occupancy until verified cleanup."""
        self.poll(now)
        item = self._current(lease)
        if not item or item.job.tokens or item.reclaim_by is not None:
            return False
        self._states[lease.id] = "INFRA"
        item.reclaim_by = now + 15000
        return True

    def reclaim(self, lease: Lease, now: int, *, verified: bool) -> bool:
        # Fence the entire host before clock validation can discard a failed
        # cleanup report. Stale and foreign handles cannot assert host loss.
        if verified is not True and self._current(lease) is not None:
            self._cordon()
        self.poll(now)
        item = self._current(lease)
        if not item or item.reclaim_by is None:
            return False
        del self._running[lease.id]
        if (
            not item.job.tokens
            and lease.id not in self._retried
            and lease.id not in self._ledger_owned
        ):
            # One public action or clean build spans both physical attempts.
            # A fresh boot has its own watchdog but inherits enclosing limits.
            job = item.job
            if job.operation in ("probe", "tool", "build"):
                job = replace(job, tool_until=lease.deadline)
            self._recovered[lease.id] = job
        return True

    def retry(self, key: str) -> bool:
        if (
            self.cordoned
            or self._holds
            or key not in self._recovered
            or deadline(self._recovered[key], self._now) <= self._now
            or len(self._ready) >= 2 * self.width
        ):
            return False
        self._enqueue(self._recovered.pop(key))
        self._retried.add(key)
        return True

    def signals(self, sample: Sample):
        # Both dispatch and reconciliation can discover new incidents. Record
        # every signal before a clock failure or capacity hold can mask it.
        if type(sample) is Sample:
            if sample.incident:
                self._holds.add(sample.incident)
            if sample.quota != self.quota:
                self._holds.add("quota")
        self._report_holds()

    def _observe(self, now: int, sample: Sample) -> Limits:
        self.signals(sample)
        self.poll(now)
        return capacity(self.host, self.quota, sample)

    def resume(self, now: int, sample: Sample, resolved: set[str]) -> None:
        """Explicit fixture reconciliation never restores a cordoned host or refunds usage."""
        limits = self._observe(now, sample)
        if (
            self.cordoned
            or not limits.workers
            or not self._holds
            or "stale_backup" in self._holds
            or self._holds != resolved
        ):
            raise ValueError("unreconciled incident")
        self._report_holds(clear=True)
        self._holds.clear()

    def _choose(self, now, limits):
        """Stable FIFO within priority, without letting a blocked head stall the queue."""
        for job in self._ready.copy():
            if deadline(job, now) <= now:
                self._remove(job, served=False)
                self._states[job.id] = "EXPIRED"
        order = {
            (study, repo): (i, j)
            for i, (study, repos) in enumerate(self._turns.items())
            for j, repo in enumerate(repos)
        }
        # Conservative even if a disk sample already includes some guest writes.
        slots = min(limits.workers, limits.bytes // 1024**3) - self.occupied
        active = {x.job.workflow or x.job.id for x in self._running.values()}

        def available(j):
            if j.slots > slots or (j.workflow or j.id) in active:
                return False
            return not j.tokens or (
                not self._unknown
                and len(self._charges) < limits.requests
                and self._tokens + j.tokens <= limits.tokens
            )

        def priority(j):
            return (
                j.operation != "teardown",
                order[j.study, j.repo],
                j.operation not in ("grade", "native", "proxy"),
            )

        return min(filter(available, self._ready), key=priority, default=None)

    def dispatch(self, now: int, sample: Sample) -> Lease | None:
        limits = self._observe(now, sample)
        if (
            self.cordoned
            or self._holds
            or any(item.reclaim_by is not None for item in self._running.values())
            or sample.writer_events + len(self._running) >= 100
            or self.occupied >= limits.workers
            or len(self._running) >= self.quota.concurrency
            or not self._ready
        ):
            return None
        job = self._choose(now, limits)
        if job is None:
            return None
        until = deadline(job, now)
        if job.tokens:
            self._charges.append((now, job.tokens))
            self._tokens += job.tokens
        self._remove(job, served=job.operation != "teardown")
        self._serial += 1
        lease = Lease(job.id, self._serial, job.slots, until)
        self._running[job.id] = _Running(lease, job, now + 45000)
        self._states[job.id] = "ACTIVE"
        return lease

    def complete(self, lease: Lease, now: int) -> bool:
        self.poll(now)
        item = self._current(lease)
        if not item or item.reclaim_by is not None or self._holds:
            return False
        del self._running[lease.id]
        self._states[lease.id] = "DONE"
        self._completions[lease.id] = (lease, now)
        return True

    def completion_time(self, lease: Lease) -> int:
        completed = self._completions.get(lease.id)
        if not completed or completed[0] is not lease or self.cordoned or self._holds:
            raise ValueError("missing verified scheduler completion")
        return completed[1]

    def host_lost(self, now: int) -> None:
        # Loss is authoritative even when the supervisor's timestamp is unusable.
        self._cordon()
        self._advance(now)

    def _cordon(self):
        self.cordoned = True
        self._report_holds()
        for key, item in self._running.items():
            self._states[key] = "UNKNOWN" if item.job.tokens else "INFRA"


@dataclass(frozen=True)
class Result:
    """One fixture logical outcome and its aggregated C01 telemetry in nanodollars."""

    id: str
    state: str
    cost: int
    liability: int = 0

    def __post_init__(self):
        _labels(self.id)
        _counts(self.cost, self.liability)
        if self.state not in ("ACCEPT", "REJECT", "UNKNOWN", "INFRA", "QUARANTINE"):
            raise ValueError("invalid outcome")
        if (self.state == "UNKNOWN") != bool(self.liability):
            raise ValueError("unreconciled liability")


def reconcile(events: tuple[Result, ...], registry: tuple[str, ...]) -> dict:
    """Separate absent, unresolved, infrastructure and task outcomes in registry order."""
    if type(events) is not tuple or type(registry) is not tuple:
        raise ValueError("expected ordered outcomes and registry")
    _labels(*registry)
    if any(type(r) is not Result for r in events):
        raise ValueError("invalid outcome")
    seen = {r.id: r.state for r in events}
    keys = set(registry)
    if len(keys) != len(registry) or len(seen) != len(events) or seen.keys() - keys:
        raise ValueError("duplicate or foreign job")
    admitted = sum(s == "ACCEPT" for s in seen.values())
    cost = sum(row.cost for row in events)
    liability = sum(row.liability for row in events)
    return dict(
        input=len(registry),
        attempted=len(events),
        admitted=admitted,
        completed=sum(s in ("ACCEPT", "REJECT") for s in seen.values()),
        missing=[k for k in registry if k not in seen],
        unresolved=[k for k in registry if seen.get(k) == "UNKNOWN"],
        infrastructure=[k for k in registry if seen.get(k) == "INFRA"],
        quarantined=[k for k in registry if seen.get(k) == "QUARANTINE"],
        cost=cost,
        liability=liability,
        upper=cost + liability,
        per_admitted=str(Fraction(cost, admitted)) if admitted else None,
    )


_HOST = Host(8, 16384, 51200, 8)
_SAMPLE = Sample(Quota(0, 0, 4), 51200, 0, 0, 0)


def fixture_dispatch(jobs: tuple[str, ...]) -> list[str]:
    """Schedule the ordered single-slot P1 inputs against an offline zero-send quota."""
    if type(jobs) is not tuple:
        raise ValueError("ordered job IDs required")
    queue = Scheduler(_HOST, _SAMPLE.quota)
    admitted = []
    for key in jobs:
        now = len(admitted)
        if not queue.prepare(Job(key)):
            raise RuntimeError("fixture queue blocked")
        lease = queue.dispatch(now, _SAMPLE)
        if not lease or not queue.complete(lease, now + 1):
            raise RuntimeError("fixture lease blocked")
        admitted.append(lease.id)
    return admitted


def _cutpoint(fault, trial, sample):
    """Inject supervisor signals only. No real DB, blob, host or process is touched."""
    queue = Scheduler(_HOST, _SAMPLE.quota)
    queue.prepare(Job("test"))
    if fault in ("host_loss", "watchdog"):
        lease = queue.dispatch(trial, sample)
        if fault == "host_loss":
            queue.host_lost(trial + 1)
        else:
            for tick in (10000, 20000, 29999):
                if not queue.heartbeat(lease, trial + tick):
                    raise ValueError("unexpected lease loss")
            queue.poll(lease.deadline)
            queue.reclaim(lease, lease.deadline + 1, verified=False)
        accepted = queue.complete(lease, trial + 30002)
        if not queue.cordoned or queue.occupied != 1:
            raise ValueError("lost guest slot released")
        expected = "INFRA"
    else:
        if fault == "clock":
            queue.poll(trial + 1)
            try:
                queue.dispatch(trial, sample)
            except ValueError:
                pass
            else:
                raise ValueError("clock regression accepted")
        accepted = queue.dispatch(trial + 1, sample) is not None
        expected = "QUEUED"
    state = queue.states()["test"]
    if accepted or state != expected:
        raise ValueError("unexpected fixture dispatch or result")
    return dict(trial=trial, accepted=accepted, state=state, occupied=queue.occupied)


def fixture_check() -> dict:
    """Reproducible admission proof. All inputs are synthetic, including timing and costs."""
    limits = capacity(_HOST, _SAMPLE.quota, _SAMPLE)
    queue = Scheduler(_HOST, _SAMPLE.quota)
    prepared = sum(queue.prepare(Job(str(i))) for i in range(8))
    overflow = queue.prepare(Job("overflow"))
    if limits.workers != 4 or prepared != 8 or overflow:
        raise ValueError("admission bound")
    dispatched = []
    starts = []
    for batch in (0, 1):
        leases = [queue.dispatch(batch, _SAMPLE) for _ in range(4)]
        if queue.occupied != 4 or queue.dispatch(batch, _SAMPLE):
            raise ValueError("physical allocation")
        for lease in leases:
            if not queue.complete(lease, batch + 1):
                raise ValueError("fixture recovery")
            dispatched.append(lease.id)
            starts.append(batch)
    if dispatched != list(map(str, range(8))) or queue.occupied:
        raise ValueError("incomplete fixture drain")
    signals = {
        "disk_full": replace(_SAMPLE, disk=0),
        "writer_busy": replace(_SAMPLE, writer_lag=5001),
        "writer_full": replace(_SAMPLE, writer_events=100),
        "heartbeat": replace(_SAMPLE, heartbeat_age=45000),
        "quota": replace(_SAMPLE, quota=Quota(1, 1, 4)),
        "corrupt_blob": replace(_SAMPLE, incident="corrupt_blob"),
        "lost_dependency": replace(_SAMPLE, incident="lost_dependency"),
        "stale_backup": replace(_SAMPLE, incident="stale_backup"),
        "clock": _SAMPLE,
        "host_loss": _SAMPLE,
        "watchdog": _SAMPLE,
    }
    cuts = {
        name: [_cutpoint(name, trial, sample) for trial in range(10)]
        for name, sample in signals.items()
    }
    registry = tuple(map(str, range(150)))
    events = tuple(Result(k, "ACCEPT" if i < 50 else "REJECT", 10) for i, k in enumerate(registry))
    cost = reconcile(events, registry)
    if cost["per_admitted"] != "30" or cost["missing"]:
        raise ValueError("incorrect fixture totals")
    return dict(
        scope="fixture",
        phase="P1",
        live="BLOCKED",
        restore="BLOCKED",
        host=asdict(_HOST),
        admission=asdict(limits),
        queue=dict(prepared=prepared, overflow=overflow, dispatch=dispatched),
        latency=dict(source="fixture-clock", queue_ms=starts, live_speedup=None),
        signals={k: asdict(v) for k, v in signals.items()},
        chaos=cuts,
        simulated_costs=[asdict(event) for event in events],
        cost=cost,
        blockers=dict(
            P2="Signed host, backup restore, process faults and native capacity",
            P5="Grading capacity, release and pointer fault evidence",
            P6="Signed checkpoint rename and resume evidence",
        ),
    )


def audit_fixture(payload: dict) -> None:
    """Regenerate from pinned fixture inputs. No path to host or training authorization."""
    if type(payload) is not dict or canonical(payload) != canonical(fixture_check()):
        raise ValueError("inconsistent P1 fixture evidence")
