"""Single-writer synthetic broker. There is no network or provider transport.

One isolated fixture study per database. An occupied writer retains its SQLite
exclusive lock across commits. Only a new owner may recover a previous boot.
"""

import hmac
import os
import sqlite3
import sys
import threading
import time
import uuid
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import evidence, operations
from .grading import verify_fixture_effect
from .records import Blob, Receipt, canonical, content_id, decode_strict, require_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS study(
 id TEXT PRIMARY KEY, config TEXT NOT NULL, epoch INTEGER NOT NULL, revoked INTEGER NOT NULL,
 cap INTEGER NOT NULL, spent INTEGER NOT NULL, held INTEGER NOT NULL, clock INTEGER NOT NULL,
 CHECK(held>=0 AND spent>=0 AND spent+held<=cap)
);
CREATE TABLE IF NOT EXISTS stops(id TEXT PRIMARY KEY, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(
 physical TEXT PRIMARY KEY, job TEXT NOT NULL, fence INTEGER NOT NULL,
 lease TEXT NOT NULL, state TEXT NOT NULL, bound INTEGER NOT NULL DEFAULT 0,
 request TEXT, sent INTEGER, cost INTEGER NOT NULL DEFAULT 0, result TEXT UNIQUE,
 UNIQUE(job,fence)
);
CREATE INDEX IF NOT EXISTS episode ON attempts(json_extract(lease,'$.seed'));
CREATE INDEX IF NOT EXISTS attempt_state ON attempts(state);
CREATE INDEX IF NOT EXISTS request_window ON attempts(sent);
CREATE TABLE IF NOT EXISTS artifacts(sha TEXT PRIMARY KEY, size INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS late(
 physical TEXT PRIMARY KEY REFERENCES attempts, disposition TEXT, proof TEXT,
 artifact TEXT REFERENCES artifacts NOT NULL
);
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY, at_ms INTEGER NOT NULL, physical TEXT REFERENCES attempts,
 action TEXT NOT NULL, body TEXT NOT NULL, chain TEXT UNIQUE NOT NULL
);
CREATE INDEX IF NOT EXISTS clock_status ON events(seq)
 WHERE action IN ('CLOCK_HOLD','CLOCK_CLEAR');
CREATE INDEX IF NOT EXISTS host_status ON events(seq)
 WHERE action IN ('HOST_HOLD','HOST_CLEAR');
CREATE INDEX IF NOT EXISTS by_attempt ON events(physical,action);
CREATE TRIGGER IF NOT EXISTS keep_events BEFORE DELETE ON events
 BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER IF NOT EXISTS no_rewrite BEFORE UPDATE ON events
 BEGIN SELECT RAISE(ABORT,'immutable'); END;
"""
ACTIVE = ("CLAIMED", "RESERVED", "SEND_INTENT")
TERMINAL = ("SETTLED", "RECONCILED", "LOSS", "LOCAL", "QUARANTINE")
LEASE_MS = 45_000
CONNECT_MS = 10_000
IDLE = content_id("empty", [])
FIXTURE = "fixture"


def _int(x, lo=0, hi=2**62):
    if type(x) is not int or not lo <= x <= hi:
        raise ValueError("invalid integer or out of range")
    return x


@dataclass(frozen=True)
class Config:
    scope: str = "fixture"
    cap: int = 100
    expires: int = 2**62
    rpm: int = 60
    tpm: int = 4096
    concurrency: int = 4
    model: str = "fixture-v1"
    endpoint: str = "fixture://in-process"
    role: str = "controller"
    tariff: str = "one-unit-per-token"
    source: str = IDLE
    tool: str = IDLE
    grade: str = IDLE
    split: str = IDLE
    seed: int = 13
    mode: str = "accounting"

    def __post_init__(self):
        if (self.scope, self.model, self.endpoint, self.role, self.tariff) != (
            FIXTURE,
            "fixture-v1",
            "fixture://in-process",
            "controller",
            "one-unit-per-token",
        ):
            raise ValueError("only inert fixture authority is supported")
        for field in (self.source, self.grade, self.split, self.tool):
            require_id(field)
        for value in (self.tpm, self.rpm, self.expires):
            _int(value, 1)
        _int(self.cap)
        _int(self.concurrency, 1, 8)
        _int(self.seed)
        if (
            self.mode not in ("accounting", "episode", "controls")
            or self.mode != "accounting"
            and self.cap
        ):
            raise ValueError("invalid fixture mode")

    def wire(self):
        return {
            **asdict(self),
            "service": "local-simulation",
            "permissions": ["fixture"],
            "signer": "fixture-owner",
            "start": 0,
            "remote_data": False,
            "arms": {
                "main": {
                    "policy_ids": [content_id("policy", self.model)],
                    "purpose": "audit",
                    "draws": 4096,
                    "actions": 32,
                    "seconds": 600,
                    "tokens": 8192,
                    "concurrency": self.concurrency,
                }
            },
        }


@dataclass(frozen=True)
class Lease:
    study: str
    job: str
    physical: str
    fence: int
    boot: str
    worker: str
    epoch: int
    expires_ms: int
    draw: int
    task: str
    turn: int
    action: str
    seed: str
    until_ms: int


def _deadline(row, lease):
    if row["sent"] is not None:
        return min(lease.until_ms, row["sent"] + 180_000)
    return lease.until_ms


_WATCHDOG = {"tool": 60000, "control": 30000, "grade": 180000}


def _cutoff(lease, admitted_at):
    if admitted_at is None:
        return lease.until_ms
    return min(lease.until_ms, admitted_at + _WATCHDOG[lease.action])


def _cleanup(lease, at, chain, admitted_at):
    return {
        "reclaimed": lease.physical,
        "boot": lease.boot,
        "event": chain,
        "before": min(at, lease.expires_ms, _cutoff(lease, admitted_at)) + 15000,
    }


class FixtureSigner:
    """Simulate the independent disposition role. No external trust is conferred."""

    def __init__(self, key):
        if type(key) is not bytes or len(key) != 32:
            raise ValueError("invalid fixture signer")
        self._key = key

    def sign(self, lease, record):
        identity = asdict(lease) if type(lease) is Lease else ["restore-clock", require_id(lease)]
        message = canonical(["fixture-disposition", identity, record]).encode()
        return hmac.digest(self._key, message, "sha256").hex()

    def verify(self, lease, record, proof):
        return (
            type(proof) is str
            and proof.isascii()
            and hmac.compare_digest(self.sign(lease, record), proof)
        )


def _now():
    return time.time_ns() // 1_000_000


def _request(config, lease, amount):
    return content_id("request", [config.wire(), asdict(replace(lease, expires_ms=0)), amount])


def _key(lease, request):
    return content_id("idempotency", [lease.study, lease.physical, request])


class _Dispute(ValueError):
    """Reject delivery after recording both competing results."""


class _IntegrityFault(ValueError):
    """A previously committed or durable object no longer matches its identity."""


def _check_blob(blob, raw):
    try:
        blob.verify(raw)
    except ValueError as exc:
        raise _IntegrityFault("corrupt artifact") from exc


class _FlushExpired(ValueError):
    """Carry a failed post-write deadline check outside the rolled-back transaction."""

    def __init__(self, physical, observed):
        super().__init__("lease lost during flush")
        self.physical, self.observed = physical, observed


def _accounting_payload(payload):
    # This opaque test lane cannot carry a task, policy score or live role.
    if type(payload) is not dict:
        raise ValueError("invalid accounting object")
    stack = [decode_strict(canonical(payload).encode("ascii"))]
    while stack:
        item = stack.pop()
        if type(item) is dict:
            if any(item.get(k, "fixture") != "fixture" for k in ("scope", "role")) or any(
                k in item for k in ("terminal", "workspace", "reward", "policy_score")
            ):
                raise ValueError("mixed fixture authority")
            stack.extend(item.values())
        elif type(item) is list:
            stack.extend(item)


def _predecessor(lease, prior, links, *, expired=False):
    """Only a committed prefix can supply the immutable input to this action."""
    if lease.action == "control":
        return () if prior is None else None
    if prior is None:
        return None
    previous, payload, _ = links[prior]
    if (previous.study, previous.task, previous.draw, previous.seed) != (
        lease.study,
        lease.task,
        lease.draw,
        lease.seed,
    ):
        return None
    if lease.action == "grade":
        ok = (previous.action == "tool" and "submission" in payload) or (
            expired and previous.action in ("control", "tool")
        )
    elif lease.action == "tool":
        ok = (
            previous.action == "control"
            if lease.turn == 0
            else previous.action == "tool"
            and previous.turn == lease.turn - 1
            and not payload.get("reason")
            and "submission" not in payload
        )
    else:
        ok = False
    return (prior,) if ok else None


class Ledger:
    def __init__(self, root: Path, *, clock=_now, adjudicator=None):
        self.root = Path(root).resolve()
        self.clock = clock
        self.adjudicator = adjudicator
        self.boot = uuid.uuid4().hex
        self._lock = threading.RLock()
        self._db = None
        self.study = None
        self.timings = []

    def __enter__(self):
        if self._db is not None:
            raise ValueError("already opened")
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "fixture.sqlite3"
        if path.is_symlink() or path.is_junction():
            raise ValueError("untrusted fixture path")
        self._db = sqlite3.connect(
            path, timeout=0.25, check_same_thread=False, isolation_level=None
        )
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA locking_mode=EXCLUSIVE")
            if self._db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise ValueError("no durable WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.executescript(SCHEMA)
            self.boot = uuid.uuid4().hex
            self._blocked = False
            self._scheduled = {}
            self._scheduler = None
            self.study = None
            return self
        except BaseException:
            self._db.close()
            self._db = None
            raise

    def __exit__(self, *exc):
        with self._lock:
            self._db.close()
            self._db = None
            self.study = None

    @contextmanager
    def _tx(self):
        with self._lock:
            db = self._db
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                start = time.perf_counter_ns()
                db.commit()
                self.timings.append(time.perf_counter_ns() - start)
            except BaseException:
                db.rollback()
                raise

    def _event(self, action, physical=None, body=None):
        tail = self._db.execute("SELECT seq,chain FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        i, prev = (tail[0] + 1, tail[1]) if tail else (1, IDLE)
        at = self._account()["clock"]
        key = content_id("event", [self.study, i, prev, at, physical, action, body])
        self._db.execute(
            "INSERT INTO events VALUES(?,?,?,?,?,?)",
            (i, at, physical, action, canonical(body), key),
        )

    def _account(self):
        if self.study is None:
            raise ValueError("study not frozen")
        row = self._db.execute("SELECT * FROM study WHERE id=?", (self.study,)).fetchone()
        if (
            row is None
            or type(self.config) is not Config
            or row["config"] != self._wire
            or self._wire != canonical(self.config.wire())
            or row["cap"] != self.config.cap
        ):
            raise ValueError("study drift")
        return row

    def freeze(self, config=None, parents=()):
        config = Config() if config is None else config
        if type(config) is not Config or parents != ():
            raise ValueError("fixture root must have no external parents")
        config.__post_init__()
        wire = canonical(config.wire())
        sid = content_id("study", [config.wire(), parents])
        with self._lock:
            if self.study:
                self._account()
                if self.study != sid:
                    raise ValueError("frozen configuration changed")
                return self.study
            auditing = False
            try:
                with self._tx() as db:
                    self.study, self.config, self._wire = sid, config, wire
                    try:
                        now = _int(self.clock())
                    except Exception:
                        now = -1
                    if db.execute("SELECT 1 FROM study").fetchone() is None:
                        _int(now)
                        db.execute(
                            "INSERT INTO study VALUES(?,?,1,0,?,0,0,?)",
                            (sid, wire, config.cap, now),
                        )
                        self._event("FREEZE", body=sid)
                    if db.execute("SELECT 1 FROM study WHERE id=?", (sid,)).fetchone() is None:
                        raise ValueError("wrong study configuration")
                    auditing = True
                    self.audit()
                    if db.execute("SELECT 1 FROM stops WHERE id=?", (sid,)).fetchone():
                        self._revoke_in_tx()
                    bad = now < self._account()["clock"]
                    if bad:
                        self._hold_clock()
                    else:
                        self._sweep(now, new_boot=True)
                        self._event("BOOT", body=self.boot)
                auditing = False
                if bad:
                    raise ValueError("invalid boot clock")
                return sid
            except BaseException:
                self.study = None
                if auditing:
                    with self._tx() as db:
                        db.execute(
                            "INSERT OR IGNORE INTO stops VALUES(?, 'cold-integrity')", (sid,)
                        )
                raise

    def _admitted_at(self, lease):
        row = self._db.execute(
            "SELECT at_ms FROM events WHERE physical=? AND action='ADMITTED'", (lease.physical,)
        ).fetchone()
        return row[0] if row else None

    def _due(self, row, lease):
        if lease.action in _WATCHDOG:
            return _cutoff(lease, self._admitted_at(lease))
        return _deadline(row, lease)

    def _sweep(self, now, new_boot=False):
        row = self._account()
        if now < row["clock"]:
            raise ValueError("clock rollback")
        db = self._db
        db.execute("UPDATE study SET clock=?", (now,))
        for v in db.execute(
            "SELECT * FROM attempts WHERE state IN ('CLAIMED','RESERVED','SEND_INTENT') "
            "ORDER BY state,physical"
        ).fetchall():
            lease = Lease(**json_to_map(v["lease"]))
            if (
                new_boot
                or row["revoked"]
                or now >= self.config.expires
                or now >= min(lease.expires_ms, self._due(v, lease))
            ):
                self._interrupt(v)

    def _pending(self):
        return self._db.execute("SELECT 1 FROM attempts WHERE state='RECLAIM_PENDING'").fetchone()

    def _interrupt(self, v, *, refused=False):
        status = "UNKNOWN" if v["state"] == "SEND_INTENT" else "UNSENT"
        if (
            not refused
            and v["state"] == "CLAIMED"
            and self._db.execute(
                "SELECT 1 FROM events WHERE physical=? AND action='ADMITTED'", (v["physical"],)
            ).fetchone()
        ):
            status = "RECLAIM_PENDING"
        if status == "UNSENT":
            self._db.execute("UPDATE study SET held=held-?", (v["bound"],))
        self._db.execute("UPDATE attempts SET state=? WHERE physical=?", (status, v["physical"]))
        self._event(status, v["physical"])

    def cleanup_request(self, lease):
        """Bind simulated reclamation to this attempt and this incident."""
        with self._lock:
            self._get(lease, "RECLAIM_PENDING")
            at, chain = self._db.execute(
                "SELECT at_ms,chain FROM events WHERE physical=? AND action='RECLAIM_PENDING'",
                (lease.physical,),
            ).fetchone()
            return _cleanup(lease, at, chain, self._admitted_at(lease))

    def confirm_cleanup(self, lease, proof):
        with self._ready() as db:
            req = self.cleanup_request(lease)
            if (
                self.clock_hold()
                or self._account()["clock"] >= req["before"]
                or not self.adjudicator
                or self.adjudicator(lease, req, proof) is not True
            ):
                raise ValueError("invalid or late reclamation")
            try:
                self._replay()
            except Exception as err:
                raise _IntegrityFault("cleanup byte verification failed") from err
            db.execute("UPDATE attempts SET state='UNSENT' WHERE physical=?", (lease.physical,))
            self._event("RECLAIMED", lease.physical, [req, proof])

    def clock_hold(self):
        with self._lock:
            rec = self._db.execute("""SELECT action,chain FROM events
                WHERE action IN ('CLOCK_HOLD','CLOCK_CLEAR')
                ORDER BY seq DESC LIMIT 1""").fetchone()
            return rec[1] if rec and rec[0] == "CLOCK_HOLD" else None

    def _hold_clock(self):
        self._event("CLOCK_HOLD")
        self._sweep(self._account()["clock"], new_boot=True)

    def restore_clock(self, proof):
        with self._ready():
            hold = self.clock_hold()
            if (
                not hold
                or not self.adjudicator
                or self.adjudicator(self.study, hold, proof) is not True
            ):
                raise ValueError("missing clock adjudication")
            self._event("CLOCK_CLEAR", body=[hold, proof])

    @contextmanager
    def _ready(self):
        with self._lock:
            with self._tx():
                watermark = self._account()["clock"]
                try:
                    now = _int(self.clock())
                except Exception:
                    now = -1
                if now < watermark:
                    self._hold_clock()
                else:
                    self._sweep(now)
            if now < watermark:
                raise ValueError("clock requires reconciliation")
            conflict = False
            try:
                with self._tx() as db:
                    try:
                        yield db
                    except _Dispute:
                        conflict = True
                if conflict:
                    raise ValueError("quarantined conflicting receipts")
            except (_IntegrityFault, OSError, sqlite3.DatabaseError):
                self.revoke()
                raise
            except _FlushExpired as failure:
                with self._tx() as db:
                    if failure.observed < self._account()["clock"]:
                        self._hold_clock()
                    else:
                        self._sweep(failure.observed)
                    old = db.execute(
                        "SELECT * FROM attempts WHERE physical=?", (failure.physical,)
                    ).fetchone()
                    if old["state"] in ACTIVE:
                        self._interrupt(old)
                raise

    def _host_hold(self):
        row = self._db.execute("""SELECT action,body FROM events
                 WHERE action IN ('HOST_HOLD','HOST_CLEAR') ORDER BY seq DESC LIMIT 1""").fetchone()
        return json_to_map(row[1]) if row and row[0] == "HOST_HOLD" else None

    def _report_host(self, boot, reasons, clear):
        """Persist faults before the queue returns. A new boot has no power to reconcile them."""
        with self._lock:
            if boot != self.boot or self._db is None:
                raise ValueError("expired supervisor")
            held = self._host_hold()
            if not clear and held == [boot, reasons]:
                return
            if clear and (
                held != [boot, reasons] or {"stale_backup", "cordon"}.intersection(reasons)
            ):
                raise ValueError("invalid host recovery")
            if held and (held[0] != boot or not set(held[1]) <= set(reasons)):
                raise ValueError("scheduler hold or predecessor unavailable")
            try:
                with self._tx():
                    self._event("HOST_CLEAR" if clear else "HOST_HOLD", body=[boot, reasons])
            except BaseException:
                self._blocked = True
                raise

    def _grant(self):
        row = self._account()
        blocked = self._db.execute("SELECT 1 FROM attempts WHERE state='UNKNOWN'").fetchone()
        if (
            self._blocked
            or self.clock_hold()
            or row["revoked"]
            or row["clock"] >= self.config.expires
            or blocked
            or self._host_hold()
            or self._pending()
        ):
            raise ValueError("grant unavailable")
        return row

    def _get(self, lease, *states):
        if type(lease) is not Lease:
            raise ValueError("bad lease")
        row = self._db.execute(
            "SELECT * FROM attempts WHERE physical=?", (lease.physical,)
        ).fetchone()
        if (
            type(lease) is not Lease
            or row is None
            or row["lease"] != canonical(asdict(lease))
            or row["state"] not in states
            or lease.study != self.study
        ):
            raise ValueError("stale lease or illegal transition")
        if row["state"] in ACTIVE:
            a = self._account()
            if (
                lease.boot != self.boot
                or lease.epoch != a["epoch"]
                or lease.expires_ms <= a["clock"]
            ):
                raise ValueError("fenced")
        return row

    def historical(self, draw, *, job=None):
        """Only return an unambiguous logical job's latest physical lease."""
        _int(draw, 0, 4095)
        if job is not None:
            require_id(job)
        with self._lock:
            self._account()
            matches = {}
            for row in self._db.execute("SELECT lease FROM attempts ORDER BY fence DESC"):
                lease = Lease(**json_to_map(row[0]))
                if lease.draw == draw and (job is None or job == lease.job):
                    matches.setdefault(lease.job, lease)
            if len(matches) != 1:
                raise ValueError("unknown or ambiguous draw")
            return next(iter(matches.values()))

    def _episode(self, seed, now, action="inference"):
        # The boot watchdog ends at the first durable public observation.
        # Standalone fixture jobs without a boot start on their first claim.
        grading = action == "grade"
        start, charged = self._db.execute(
            """
        SELECT MIN(at_ms),COALESCE(SUM(CASE WHEN state IN ('RESERVED','SEND_INTENT','UNKNOWN')
           THEN bound ELSE cost END),0)
        FROM attempts JOIN events USING(physical)
        WHERE json_extract(lease,'$.seed')=?
          AND action=CASE WHEN json_extract(lease,'$.action')='control'
                         THEN 'LOCAL' ELSE 'CLAIMED' END
          AND (json_extract(lease,'$.action')='grade')=?""",
            (seed, grading),
        ).fetchone()
        return (now if start is None else start) + (180_000 if grading else 600_000), charged

    def _episode_limit(self, seed):
        baseline = self._db.execute(
            """SELECT e.at_ms FROM attempts a JOIN events e USING(physical)
               WHERE json_extract(a.lease,'$.seed')=?
               AND json_extract(a.lease,'$.action')='control'
               AND e.action='LOCAL' AND a.state='LOCAL'""",
            (seed,),
        ).fetchone()
        return baseline[0] + 600000 if baseline else self.config.expires

    def _cap_at_admission(self, lease):
        if self.config.mode != "episode" or lease.action != "grade":
            return False
        admitted = self._admitted_at(lease)
        return admitted is not None and admitted >= self._episode_limit(lease.seed)

    def grade_source(self, lease):
        """Rebuild an admitted policy grade input from the durable prefix only."""
        with self._ready() as db:
            self._get(lease, "CLAIMED")
            if (
                self.config.mode != "episode"
                or lease.action != "grade"
                or self._pending()
                or lease.physical not in self._scheduled
                or self.clock_hold()
                or self._host_hold()
            ):
                raise ValueError("no admitted grade")
            row = db.execute(
                "SELECT body FROM events WHERE physical=? AND action='ADMITTED'", (lease.physical,)
            ).fetchone()
            if not row:
                raise ValueError("missing admission")
            parents = tuple(json_to_map(row[0])["parents"])
            links = self._parents(parents)
            return verify_fixture_effect(
                "episode",
                lease,
                None,
                links,
                parents,
                expired=self._cap_at_admission(lease),
                source_only=True,
            )

    def _workflow_deadline(self, seed, action, key):
        """A claim is not a launch. Inherit only real attempts and the first observation."""
        cutoff = self.config.expires
        if action == "tool":
            cutoff = min(cutoff, self._episode_limit(seed))
        # Only interrupted dispatches with attested cleanup are genuine retries.
        previous = self._db.execute(
            """SELECT e.at_ms FROM attempts a JOIN events e USING(physical)
                   WHERE a.job=? AND e.action='ADMITTED' AND EXISTS
                   (SELECT 1 FROM events WHERE physical=e.physical AND action='RECLAIMED')""",
            (key,),
        ).fetchone()
        if previous:
            cutoff = min(cutoff, previous[0] + _WATCHDOG[action])
        return cutoff

    def _workflow_job(self, draw, action, task):
        if self.config.mode == "accounting":
            return True
        if task != self.config.source:
            return False
        if self.config.mode == "controls":
            return action == "grade" and draw % 5 in (0, 1, 2, 4)
        return action in ("tool", "grade", "control")

    def claim(self, draw, *, task=IDLE, turn=0, action="inference", worker="fixture", arm="main"):
        _int(draw, 0, 4095)
        _int(turn, 0, 31)
        require_id(task)
        if (
            action not in ("control", "grade", "tool", "inference", "replay")
            or arm != "main"
            or action in ("control", "grade", "replay")
            and turn
            or type(worker) is not str
            or not worker.strip()
            or worker != worker.strip()
        ):
            raise ValueError("unauthorized fixture job")
        with self._ready() as db:
            if not self._workflow_job(draw, action, task):
                raise ValueError("foreign workflow job")
            a = self._grant() if action == "inference" else self._account()
            if (
                self._blocked
                or self.clock_hold()
                or a["revoked"]
                or self._host_hold()
                or self._pending()
                or a["clock"] >= self.config.expires
            ):
                raise ValueError("paused, revoked or expired study")
            block = [self.study, arm, task, content_id("policy", self.config.model), draw]
            seed = content_id("seed", [*block, self.config.seed])
            key = content_id("job", [*block, turn, action])
            if self.config.mode == "accounting":
                deadline, _ = self._episode(seed, a["clock"], action)
                deadline = min(
                    deadline, a["clock"] + _WATCHDOG.get(action, 600000), self.config.expires
                )
            else:
                deadline = self._workflow_deadline(seed, action, key)
            if a["clock"] >= deadline:
                raise ValueError("episode expired")
            old = db.execute(
                "SELECT * FROM attempts WHERE job=? ORDER BY fence DESC LIMIT 1", (key,)
            ).fetchone()
            if old and (
                old["state"] != "UNSENT"
                or old["fence"] >= 2
                or (
                    json_to_map(old["lease"])["worker"] == worker
                    and db.execute(
                        "SELECT 1 FROM events WHERE physical=? AND action='RECLAIMED'",
                        (old["physical"],),
                    ).fetchone()
                )
            ):
                raise ValueError("ineligible retry")
            active = db.execute(
                "SELECT COUNT(*) FROM attempts WHERE state IN ('CLAIMED','RESERVED','SEND_INTENT')"
            ).fetchone()[0]
            if active >= self.config.concurrency:
                raise ValueError("capacity")
            fence = 2 if old else 1
            physical = content_id("physical", [key, fence])
            lease = Lease(
                self.study,
                key,
                physical,
                fence,
                self.boot,
                worker,
                a["epoch"],
                min(a["clock"] + LEASE_MS, self.config.expires, deadline),
                draw,
                task,
                turn,
                action,
                content_id("seed", [*block, self.config.seed]),
                deadline,
            )
            db.execute(
                "INSERT INTO attempts(physical,job,fence,lease,state) VALUES(?,?,?,?,'CLAIMED')",
                (physical, key, fence, canonical(asdict(lease))),
            )
            self._event("CLAIMED", physical, asdict(lease))
            return lease

    def dispatch_local(self, lease, now, queue, ticket, sample):
        """Serialize admission and dispatch. A crash between them requires reclamation."""
        with self._lock:
            if (
                type(lease) is not Lease
                or type(ticket) is not operations.Job
                or type(queue) is not operations.Scheduler
                or type(sample) is not operations.Sample
            ):
                raise ValueError("dispatch binding")
            operation = {"control": "boot", "tool": "tool", "grade": "grade"}.get(lease.action)
            if not operation:
                raise ValueError("dispatch binding")
            # This broker has one fixture routing profile. Reconstruct all fields
            # instead of forwarding caller-controlled scheduling metadata.
            required = operations.Job(lease.physical, operation, episode_until=lease.until_ms)
            if ticket != required:
                raise ValueError("dispatch binding")
            if self._scheduler is not None and self._scheduler is not queue:
                raise ValueError("another scheduler already owns this boot")
            # Bind the queue and accept job-supplied signals only after
            # validating the complete workflow, even on an established queue.
            decision = self._admit(lease, now)
            if decision is None:
                raise ValueError("invalid workflow predecessor")
            admitted_at, allowed = decision
            if not allowed:
                # A current claim may report a concurrent incident on its
                # existing supervisor. A hold cannot delegate new authority.
                if self._scheduler is queue:
                    queue.signals(sample)
                raise ValueError("unresolved host incident")
            try:
                if self._scheduler is None:
                    queue.supervise(self.boot, self._report_host)
                    self._scheduler = queue
                # single() records quota and host incidents before dispatch.
                handle = queue.single(required, admitted_at, sample)
            except (ValueError, RuntimeError):
                if self._scheduler is None or queue.never_started(lease.physical):
                    self._refused(lease)
                raise
            self._scheduled[lease.physical] = (queue, handle)
            return handle

    def _admit(self, lease, observed_at):
        """Only the broker's sample controls admission, expiry and watchdogs."""
        watermark = self._account()["clock"]
        with self._ready() as db:
            self._get(lease, "CLAIMED")
            if (
                self._blocked
                or self.clock_hold()
                or self._pending()
                or lease.action not in ("control", "tool", "grade")
            ):
                raise ValueError("paused or unavailable job")
            if db.execute(
                "SELECT 1 FROM events WHERE physical=? AND action='ADMITTED'", (lease.physical,)
            ).fetchone():
                raise ValueError("duplicate admission")
            now = self._account()["clock"]
            _int(observed_at, watermark, now)
            record = now
            if self.config.mode == "episode":
                row = db.execute(
                    """SELECT result FROM attempts JOIN events USING(physical)
                         WHERE json_extract(lease,'$.seed')=? AND state='LOCAL' AND action='LOCAL'
                         ORDER BY seq DESC LIMIT 1""",
                    (lease.seed,),
                ).fetchone()
                prior = row[0] if row else None
                inputs = self._parents((prior,)) if prior else {}
                parents = _predecessor(
                    lease,
                    prior,
                    inputs,
                    expired=lease.action == "grade" and now >= self._episode_limit(lease.seed),
                )
                if parents is None or lease.until_ms != self._workflow_deadline(
                    lease.seed, lease.action, lease.job
                ):
                    self._interrupt(self._get(lease, "CLAIMED"), refused=True)
                    return None
                record = {"at_ms": now, "parents": list(parents)}
            if self._host_hold():
                self._interrupt(self._get(lease, "CLAIMED"), refused=True)
                return now, False
            self._event("ADMITTED", lease.physical, record)
            return now, True

    def _refused(self, lease):
        with self._ready():
            self._interrupt(self._get(lease, "CLAIMED"), refused=True)

    def heartbeat(self, lease):
        with self._ready() as db:
            row = self._get(lease, "CLAIMED", "RESERVED", "SEND_INTENT")
            now = self._account()["clock"]
            end = min(now + LEASE_MS, self._due(row, lease))
            fresh = replace(lease, expires_ms=end)
            db.execute(
                "UPDATE attempts SET lease=? WHERE physical=?",
                (canonical(asdict(fresh)), lease.physical),
            )
            self._event("HEARTBEAT", lease.physical, asdict(fresh))
            return fresh

    def revoke(self):
        # A stop decision is authoritative even if the clock source has failed.
        with self._lock:
            self._blocked = True
            with self._tx():
                self._revoke_in_tx()

    def _revoke_in_tx(self):
        account = self._account()
        if not account["revoked"]:
            self._db.execute("UPDATE study SET epoch=epoch+1,revoked=1")
            self._event("REVOKE")
            self._sweep(account["clock"])

    def _quota(self, amount):
        now = self._account()["clock"]
        n, tokens = self._db.execute(
            "SELECT COUNT(*),COALESCE(SUM(bound),0) FROM attempts WHERE sent>?", (now - 60_000,)
        ).fetchone()
        if n >= self.config.rpm or tokens + amount > self.config.tpm:
            raise ValueError("quota")

    def reserve(self, lease, amount):
        _int(amount, 1)
        with self._ready() as db:
            a = self._grant()
            self._get(lease, "CLAIMED")
            if lease.action != "inference" or a["spent"] + a["held"] + amount > a["cap"]:
                raise ValueError("no authorized budget")
            self._quota(amount)
            if self._episode(lease.seed, a["clock"])[1] + amount > 8192:
                raise ValueError("episode token limit")
            request = _request(self.config, lease, amount)
            db.execute("UPDATE study SET held=held+?", (amount,))
            db.execute(
                "UPDATE attempts SET state='RESERVED',bound=?,request=? WHERE physical=?",
                (amount, request, lease.physical),
            )
            self._event("RESERVED", lease.physical, [amount, request])
            return request

    def send(self, lease, amount, **overrides):
        """Simulated handoff. No callable, socket, key or reusable permit leaves this writer."""
        if overrides:
            raise ValueError("dispatch fields are immutable")
        _int(amount, 1)
        with self._lock:
            with self._ready() as db:
                a = self._grant()
                v = self._get(lease, "RESERVED")
                self._quota(amount)
                if (
                    _request(self.config, lease, amount) != v["request"]
                    or amount != v["bound"]
                    or min(lease.expires_ms, self.config.expires) - a["clock"] < CONNECT_MS
                ):
                    raise ValueError("dispatch mismatch or deadline")
                db.execute(
                    "UPDATE attempts SET state='SEND_INTENT',sent=? WHERE physical=?",
                    (a["clock"], lease.physical),
                )
                self._event("SEND_INTENT", lease.physical, _key(lease, v["request"]))
            try:
                with self._ready():
                    a = self._grant()
                    self._get(lease, "SEND_INTENT")
                    if lease.expires_ms - a["clock"] < CONNECT_MS:
                        raise ValueError("insufficient handoff window")
                    # Single writer: start with the intent, extend quota to actual delivery.
                    self._db.execute(
                        "UPDATE attempts SET sent=? WHERE physical=?", (a["clock"], lease.physical)
                    )
                    self._event("FIXTURE_HANDOFF", lease.physical)
            except BaseException:
                # The only safe clock here is the durable watermark. A fresh
                # clock read can itself be the cause of this failure.
                self._blocked = True
                with self._tx() as db:
                    sent = db.execute(
                        "SELECT * FROM attempts WHERE physical=? AND state='SEND_INTENT'",
                        (lease.physical,),
                    ).fetchone()
                    if sent is not None:
                        self._interrupt(sent)
                self._blocked = False
                raise

    def response(self, lease, used):
        with self._lock:
            # Replay must validate all original observations even after a signed loss.
            row = self._get(
                lease, "SEND_INTENT", "UNKNOWN", "SETTLED", "RECONCILED", "LOSS", "QUARANTINE"
            )
            _int(used, 0, row["bound"])
            return {
                "request": row["request"],
                "key": _key(lease, row["request"]),
                "used": used,
                "physical": lease.physical,
                "role": "fixture-provider",
            }

    def _store(self, record):
        raw = canonical(record).encode("ascii")
        blob = Blob.of(raw)
        folder = self.root / "objects"
        folder.mkdir(exist_ok=True)
        path = folder / blob.sha
        if folder.is_symlink() or folder.is_junction() or path.is_symlink():
            raise _IntegrityFault("unexpected artifact link")
        if not path.exists():
            if self._db.execute("SELECT 1 FROM artifacts WHERE sha=?", (blob.sha,)).fetchone():
                raise _IntegrityFault("missing committed object")
            staging = folder / (".stage-" + uuid.uuid4().hex)
            with staging.open("xb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(staging, path)
        _check_blob(blob, path.read_bytes())
        self._db.execute("INSERT OR IGNORE INTO artifacts VALUES(?,?)", (blob.sha, blob.size))
        return blob

    def _parents(self, parents):
        """Check only this ancestry. A damaged sibling cannot taint an independent branch."""
        stack = list(parents)
        visited = set()
        links = {}
        while stack:
            key = require_id(stack.pop())
            if key in visited:
                continue
            visited.add(key)
            event = self._db.execute(
                """
                SELECT body,job,fence,lease FROM attempts JOIN events USING(physical)
                WHERE result=? AND action=state AND state IN ('SETTLED','LOCAL','RECONCILED')""",
                (key,),
            ).fetchone()
            if event is None:
                raise ValueError("missing ledger parent")
            receipt = Receipt.read(json_to_map(event["body"]))
            if (
                receipt.id != key
                or receipt.study != self.study
                or receipt.state != "ACCEPT"
                or receipt.subject != event["job"]
                or receipt.attempt != event["fence"]
            ):
                raise _IntegrityFault("ledger parent mismatch")
            for artifact in receipt.artifacts:
                path = self.root / "objects" / artifact.sha
                row = self._db.execute(
                    "SELECT size FROM artifacts WHERE sha=?", (artifact.sha,)
                ).fetchone()
                if (
                    row is None
                    or row[0] != artifact.size
                    or path.is_symlink()
                    or path.parent.is_symlink()
                    or path.parent.is_junction()
                ):
                    raise _IntegrityFault("invalid ledger artifact")
                data = path.read_bytes()
                _check_blob(artifact, data)
                if self.config.mode != "accounting":
                    links[key] = (
                        Lease(**json_to_map(event["lease"])),
                        decode_strict(data),
                        receipt.parents,
                    )
            stack.extend(receipt.parents)
        return links

    def _dispute(self, row, receipt, proof):
        # Prior rows form a topological order because parents precede a commit.
        # Keep the original events; exclude the transitive closure from consumption.
        affected = {row["result"]}
        for (text,) in self._db.execute("""
                SELECT body FROM events WHERE action IN ('LOCAL','SETTLED','RECONCILED')
                ORDER BY seq"""):
            item = Receipt.read(json_to_map(text))
            if affected.intersection(item.parents):
                affected.add(item.id)
        self._db.executemany(
            "UPDATE attempts SET state='QUARANTINE' WHERE result=?", ((key,) for key in affected)
        )
        self._event("CONFLICT", row["physical"], [receipt.wire(), sorted(affected), proof])
        # A rejected grade was never consumable. Preserve opposing evidence
        # without revoking unrelated draws in that case.
        if row["state"] != "QUARANTINE":
            self._revoke_in_tx()
        raise _Dispute

    def _flush(self, lease, row, payload):
        """Account for durable writes before publishing any observation."""
        start = self._account()["clock"]
        blob = self._store(payload)
        try:
            now = _int(self.clock())
        except Exception as err:
            raise _FlushExpired(lease.physical, -1) from err
        deadline = start + 30000
        if row["state"] in ACTIVE:
            deadline = min(deadline, lease.expires_ms, self._due(row, lease))
        if not start <= now < deadline:
            raise _FlushExpired(lease.physical, now)
        self._db.execute("UPDATE study SET clock=?", (now,))
        return blob

    def _finish(self, lease, status, record, used, parents=(), *, proof=None, stored=None):
        row = self._get(
            lease,
            status,
            "QUARANTINE" if status == "LOCAL" else status,
            "UNKNOWN"
            if status in ("RECONCILED", "LOSS")
            else "CLAIMED"
            if status == "LOCAL"
            else "SEND_INTENT",
        )
        links = self._parents(parents)
        if status == "LOCAL" and self.config.mode == "accounting":
            _accounting_payload(record)
        state, reason = ("REJECT", "LOSS") if status == "LOSS" else ("ACCEPT", "OK")
        if self.config.mode != "accounting":
            failure = verify_fixture_effect(
                self.config.mode,
                lease,
                record,
                links,
                parents,
                expired=self._cap_at_admission(lease),
            )
            if failure is not None:
                status = state = "QUARANTINE"
                reason = failure
        if row["state"] == "QUARANTINE":
            # A disputed success also has state QUARANTINE. Only a committed
            # failure with identical bytes permits an idempotent replay.
            prior = self._db.execute(
                "SELECT body FROM events WHERE physical=? AND action='QUARANTINE'",
                (lease.physical,),
            ).fetchone()
            if not prior:
                raise ValueError("terminal result cannot be replaced")
            saved = Receipt.read(json_to_map(prior[0]))
            if saved.id != row["result"]:
                raise _IntegrityFault("failure receipt drift")
            if status == "QUARANTINE":
                if saved.reason != reason:
                    raise ValueError("conflicting failure")
                saved.artifacts[0].verify(canonical(record).encode("ascii"))
            elif self._db.execute(
                "SELECT 1 FROM events WHERE physical=? AND action='CONFLICT'", (lease.physical,)
            ).fetchone():
                raise ValueError("already quarantined")
        blob = self._flush(lease, row, record) if stored is None else stored
        if stored is not None:
            blob.verify(canonical(record).encode("ascii"))
        receipt = Receipt(
            "C01",
            self.study,
            lease.job,
            parents,
            self.config.tool,
            self.study,
            (blob,),
            state,
            reason,
            "controller",
            lease.fence,
        )
        if row["result"] is not None:
            if receipt.id != row["result"]:
                self._dispute(row, receipt, proof)
            return receipt
        if (
            status == "SETTLED"
            and not self._db.execute(
                "SELECT 1 FROM events WHERE physical=? AND action='FIXTURE_HANDOFF'",
                (lease.physical,),
            ).fetchone()
        ):
            raise ValueError("handoff was never observed")
        self._db.execute(
            "UPDATE attempts SET state=?,cost=?,result=? WHERE physical=?",
            (status, used, receipt.id, lease.physical),
        )
        self._db.execute("UPDATE study SET held=held-?,spent=spent+?", (row["bound"], used))
        self._event(status, lease.physical, receipt.wire())
        return receipt

    def _provider(self, lease, record):
        if type(record) is not dict or len(record) != 5:
            raise ValueError("unexpected response")
        row = record.copy()
        expected = self.response(lease, row.get("used"))
        if (
            not all(type(k) is str for k in row)
            or row.keys() != expected.keys()
            or any(type(row[k]) is not type(v) or row[k] != v for k, v in expected.items())
        ):
            raise ValueError("mismatched provider response")
        return expected

    def settle(self, lease, record):
        with self._ready():
            row = self._get(lease, "SEND_INTENT", "SETTLED")
            try:
                clean = self._provider(lease, record)
            except (ValueError, TypeError):
                if row["state"] == "SEND_INTENT":
                    self._interrupt(row)
            else:
                return self._finish(lease, "SETTLED", clean, clean["used"])
        raise ValueError("usage missing or invalid")

    def commit_local(self, lease, payload, parents=()):
        with self._ready():
            row = self._get(lease, "CLAIMED", "LOCAL", "QUARANTINE")
            if (
                lease.action == "inference"
                or type(payload) is not dict
                or type(parents) is not tuple
            ):
                raise ValueError("invalid local effect")
            admitted = self._db.execute(
                "SELECT at_ms,body FROM events WHERE physical=? AND action='ADMITTED'",
                (lease.physical,),
            ).fetchone()
            if self.config.mode != "accounting" and (
                not admitted or payload.get("scope", "fixture") != "fixture"
            ):
                raise ValueError("integrated workflow requires scheduled fixture work")
            if self.config.mode == "episode":
                _expect(
                    json_to_map(admitted["body"]), {"at_ms": admitted[0], "parents": list(parents)}
                )
            if row["state"] == "CLAIMED" and admitted:
                dispatch = self._scheduled.get(lease.physical)
                if not dispatch:
                    raise ValueError("no scheduler handoff")
                queue, handle = dispatch
                at = _int(queue.completion_time(handle), admitted[0], self._account()["clock"])
                self._event("COMPLETED", lease.physical, at)
            return self._finish(lease, "LOCAL", payload, 0, parents)

    def _deposits(self, lease):
        """All deposited observations in writer order, including contradictions."""
        return [
            json_to_map(v[0])
            for v in self._db.execute(
                "SELECT body FROM events WHERE physical=? AND action='LATE' ORDER BY seq",
                (lease.physical,),
            )
        ]

    @staticmethod
    def _decision(deposits, record):
        # Preserve the original single-receipt and no-evidence loss protocol.
        if len(deposits) > 1 or deposits and record is None:
            return {"observations": deposits, "resolution": record}
        return record

    def disposition(self, lease, record):
        """Payload for the independent fixture signer. It grants no authority."""
        with self._lock:
            self._get(lease, "UNKNOWN", "LOSS", "RECONCILED")
            clean = None if record is None else self._provider(lease, record)
            return self._decision(self._deposits(lease), clean)

    def queue_late(self, lease, record):
        with self._ready() as db:
            row = self._get(lease, "UNKNOWN", "RECONCILED", "LOSS")
            clean = self._provider(lease, record)
            digest = Blob.of(canonical(clean).encode("ascii")).sha
            deposits = self._deposits(lease)
            if row["state"] != "UNKNOWN" and digest not in deposits:
                raise ValueError("closed reconciliation")
            artifact = self._flush(lease, row, clean)
            if artifact.sha not in deposits:
                db.execute(
                    "INSERT OR IGNORE INTO late(physical,artifact) VALUES(?,?)",
                    (lease.physical, artifact.sha),
                )
                self._event("LATE", lease.physical, artifact.sha)
            return artifact.sha

    def reconcile(self, lease, record, proof):
        with self._ready() as db:
            status = "LOSS" if record is None else "RECONCILED"
            row = self._get(lease, "UNKNOWN", status)
            clean = None if record is None else self._provider(lease, record)
            deposits = self._deposits(lease)
            decision = self._decision(deposits, clean)
            if (
                row["state"] == "RECONCILED"
                and deposits
                and Blob.of(canonical(clean).encode()).sha not in deposits
            ):
                # A signed disagreement after final settlement triggers quarantine.
                decision = clean
            if not self.adjudicator or self.adjudicator(lease, decision, proof) is not True:
                raise ValueError("unsigned or invalid disposition")
            if row["state"] == "RECONCILED":
                return self._finish(lease, status, clean, clean["used"], proof=proof)
            if clean is not None and Blob.of(canonical(clean).encode()).sha not in deposits:
                raise ValueError("missing late deposit")
            if deposits:
                # Do not release a hold if earlier observations have been lost.
                try:
                    self._replay()
                except Exception as err:
                    raise _IntegrityFault("late evidence cannot be verified") from err
            stored = self._flush(lease, row, clean)
            if row["state"] == "UNKNOWN":
                db.execute(
                    """INSERT INTO late(physical,disposition,proof,artifact) VALUES(?,?,?,?)
                    ON CONFLICT(physical) DO UPDATE SET disposition=excluded.disposition,
                    proof=excluded.proof,artifact=excluded.artifact""",
                    (lease.physical, status, proof, stored.sha),
                )
                # Without a handoff marker, no earlier timestamp is defensible for quota.
                if not db.execute(
                    "SELECT 1 FROM events WHERE action='FIXTURE_HANDOFF' AND physical=?",
                    (lease.physical,),
                ).fetchone():
                    db.execute(
                        "UPDATE attempts SET sent=? WHERE physical=?",
                        (self._account()["clock"], lease.physical),
                    )
                self._event("DISPOSITION", lease.physical, [status, stored.sha, proof])
            used = row["bound"] if clean is None else clean["used"]
            return self._finish(lease, status, clean, used, stored=stored)

    def audit(self):
        """Revoke a damaged open study. A cold open must pass audit before any use."""
        with self._lock:
            try:
                return self._replay()
            except Exception:
                if self.study and self._db is not None:
                    self._blocked = True
                    if not self._db.in_transaction:
                        self.revoke()
                raise

    def _replay(self):
        """Replay the event chain, independently check materialized rows and object bytes."""
        with self._lock:
            a = self._account()
            db = self._db
            if db.execute("SELECT COUNT(*) FROM study").fetchone()[0] != 1:
                raise ValueError("foreign study")
            states = {}
            known = set()
            handoffs = set()
            admissions = {}
            tails = {}
            limits = {}
            cap_grades = set()
            predecessors = {}
            completions = set()
            pending = {}
            late = {}
            deposits = {}
            hold = None
            host_hold = current_boot = None
            ancestors = {}
            failed_grades = set()
            links = {}
            uncertain = questioned = 0
            rev = spent = held = sends = n = clock = 0
            prev = IDLE
            objects = {}
            for key, size in db.execute("SELECT * FROM artifacts"):
                blob = Blob(key, size)
                path = self.root / "objects" / key
                if path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction():
                    raise ValueError("unexpected artifact link")
                raw = path.read_bytes()
                blob.verify(raw)
                objects[key] = decode_strict(raw)
            referenced = set()
            for i, at, p, action, text, key in db.execute("SELECT * FROM events ORDER BY seq"):
                body = json_to_map(text)
                if (
                    i != n + 1
                    or at < clock
                    or at > a["clock"]
                    or key != content_id("event", [self.study, i, prev, at, p, action, body])
                ):
                    raise ValueError("event chain drift")
                n, clock, prev = i, at, key
                if i == 1:
                    if p or action != "FREEZE" or body != self.study:
                        raise ValueError("missing study root")
                    continue
                if not p:
                    if action == "REVOKE":
                        rev = 1
                    elif action == "CLOCK_HOLD":
                        hold = key
                    elif action == "CLOCK_CLEAR":
                        if (
                            not hold
                            or not self.adjudicator
                            or body[0] != hold
                            or self.adjudicator(self.study, hold, body[1]) is not True
                        ):
                            raise ValueError("invalid clock restoration")
                        hold = None
                    elif action == "BOOT":
                        current_boot = body
                    elif action in ("HOST_HOLD", "HOST_CLEAR"):
                        boot, signals = body
                        if (
                            boot != current_boot
                            or not signals
                            or sorted(set(signals)) != signals
                            or set(signals)
                            - {
                                "quota",
                                "clock",
                                "cordon",
                                "stale_backup",
                                "corrupt_blob",
                                "lost_dependency",
                            }
                        ):
                            raise ValueError("invalid host status")
                        if action == "HOST_HOLD":
                            if host_hold and (
                                host_hold[0] != boot or not set(host_hold[1]) <= set(signals)
                            ):
                                raise ValueError("omitted incident")
                            host_hold = body
                        else:
                            if host_hold != body or {"cordon", "stale_backup"}.intersection(
                                signals
                            ):
                                raise ValueError("unreconciled host")
                            host_hold = None
                    else:
                        raise ValueError("invalid control event")
                    continue
                if host_hold and action in (
                    "CLAIMED",
                    "RESERVED",
                    "SEND_INTENT",
                    "FIXTURE_HANDOFF",
                    "ADMITTED",
                ):
                    raise ValueError("effect during host stop")
                if action == "CLAIMED":
                    lease = Lease(**body)
                    if (
                        pending
                        or p in states
                        or lease.physical != p
                        or lease.study != self.study
                        or not self._workflow_job(lease.draw, lease.action, lease.task)
                        or rev
                    ):
                        raise ValueError("invalid claim")
                    states[p] = dict(
                        physical=p,
                        job=lease.job,
                        fence=lease.fence,
                        lease=text,
                        state=action,
                        bound=0,
                        request=None,
                        sent=None,
                        cost=0,
                        result=None,
                    )
                    continue
                if p not in states:
                    raise ValueError("missing attempt")
                v = states[p]
                source = v["state"]
                lease = Lease(**json_to_map(v["lease"]))
                if action == "CONFLICT" and (
                    source in ("SETTLED", "LOCAL", "RECONCILED") or p in failed_grades
                ):
                    proposal = Receipt.read(body[0])
                    (blob,) = proposal.artifacts
                    if (
                        proposal.id == v["result"]
                        or proposal.subject != lease.job
                        or proposal.study != self.study
                        or proposal.attempt != lease.fence
                        or blob.sha not in objects
                        or proposal.stage != "C01"
                        or proposal.config != self.study
                        or proposal.producer != self.config.tool
                        or set(proposal.parents) - known
                    ):
                        raise ValueError("invalid dispute")
                    blob.verify(canonical(objects[blob.sha]).encode())
                    if self.config.mode != "accounting":
                        if proposal.parents != predecessors.get(p, ()):
                            raise ValueError("changed dispute parents")
                        failure = verify_fixture_effect(
                            self.config.mode,
                            lease,
                            objects[blob.sha],
                            links,
                            proposal.parents,
                            expired=p in cap_grades,
                        )
                        if source == "LOCAL":
                            # Two different tool actions can each reproduce from
                            # the same checkpoint. Neither wins the disputed slot.
                            if lease.action == "tool" and failure is None:
                                expected = ("ACCEPT", "OK")
                            elif lease.action == "grade" and failure:
                                expected = ("QUARANTINE", failure)
                            else:
                                raise ValueError("unverified contradiction")
                            if (proposal.state, proposal.reason) != expected:
                                raise ValueError("wrong dispute disposition")
                        elif p not in failed_grades or failure or proposal.state != "ACCEPT":
                            raise ValueError("invalid counterclaim")
                        failed_grades.discard(p)
                    elif proposal.state != "ACCEPT":
                        raise ValueError("invalid dispute status")
                    elif source == "LOCAL":
                        _accounting_payload(objects[blob.sha])
                    if source == "RECONCILED":
                        if (
                            not self.adjudicator
                            or self.adjudicator(
                                lease,
                                self._decision(deposits[p], objects[blob.sha])
                                if blob.sha in deposits[p]
                                else objects[blob.sha],
                                body[2],
                            )
                            is not True
                        ):
                            raise ValueError("unsigned dispute")
                    elif body[2] is not None:
                        raise ValueError("unexpected dispute evidence")
                    referenced.add(blob.sha)
                    affected = {v["result"]}
                    for rid, (owner, parents) in ancestors.items():
                        if rid in affected or affected.intersection(parents):
                            affected.add(rid)
                            known.discard(rid)
                            states[owner]["state"] = "QUARANTINE"
                    _expect(body[1], sorted(affected))
                    uncertain += v["bound"]
                    questioned += v["cost"]
                    continue
                if action == "ADMITTED" and source == "CLAIMED" and p not in admissions:
                    if pending or at >= lease.expires_ms:
                        raise ValueError("admission unavailable")
                    if self.config.mode == "episode":
                        if (
                            lease.action == "grade"
                            and lease.seed in limits
                            and at >= limits[lease.seed]
                        ):
                            cap_grades.add(p)
                        parents = _predecessor(
                            lease, tails.get(lease.seed), links, expired=p in cap_grades
                        )
                        if parents is None or set(parents) - known:
                            raise ValueError("admission before parent")
                        _expect(body, {"at_ms": at, "parents": list(parents)})
                        predecessors[p] = parents
                        admissions[p] = at
                    else:
                        admissions[p] = _int(body, at, at)
                    continue
                if (
                    action == "COMPLETED"
                    and source == "CLAIMED"
                    and p in admissions
                    and p not in completions
                ):
                    if at >= min(lease.expires_ms, _cutoff(lease, admissions[p])):
                        raise ValueError("expired dispatch")
                    _int(body, admissions[p], min(at, lease.expires_ms - 1))
                    completions.add(p)
                    continue
                if action == "HEARTBEAT" and source in ACTIVE:
                    v["lease"] = text
                    continue
                if action == "RESERVED" and source == "CLAIMED":
                    amount, request = body
                    if _request(self.config, lease, _int(amount, 1)) != request:
                        raise ValueError("request drift")
                    held += amount
                    v.update(request=request, bound=amount)
                elif (
                    action == "SEND_INTENT"
                    and source == "RESERVED"
                    and body == _key(lease, v["request"])
                ):
                    sends += 1
                    v["sent"] = at
                elif action == "FIXTURE_HANDOFF" and source == "SEND_INTENT" and p not in handoffs:
                    v["sent"] = at
                    handoffs.add(p)
                    continue
                elif action == "RECLAIM_PENDING" and source == "CLAIMED" and p in admissions:
                    pending[p] = _cleanup(lease, at, key, admissions[p])
                elif action == "RECLAIMED" and source == "RECLAIM_PENDING":
                    request = pending.pop(p)
                    _expect(body[0], request)
                    if (
                        at >= request["before"]
                        or not self.adjudicator
                        or self.adjudicator(lease, request, body[1]) is not True
                    ):
                        raise ValueError("unverified reclamation")
                    v["state"] = "UNSENT"
                    continue
                elif action == "UNSENT" and source in ("CLAIMED", "RESERVED"):
                    held -= v["bound"]
                elif action == "UNKNOWN" and source == "SEND_INTENT":
                    pass
                elif action == "LATE" and source == "UNKNOWN":
                    seen = deposits.setdefault(p, [])
                    if body in seen or p in late and late[p][1] is not None:
                        raise ValueError("duplicate or closed deposit")
                    seen.append(body)
                    referenced.add(body)
                    if body not in objects or self._provider(lease, objects[body]) != objects[body]:
                        raise ValueError("bad late receipt")
                    late.setdefault(p, (p, None, None, body))
                    continue
                elif action == "DISPOSITION" and source == "UNKNOWN":
                    disposition, sha, proof = body
                    if (
                        sha not in objects
                        or not self.adjudicator
                        or self.adjudicator(
                            lease, self._decision(deposits.get(p, []), objects[sha]), proof
                        )
                        is not True
                    ):
                        raise ValueError("invalid disposition")
                    if objects[sha] is not None and sha not in deposits.get(p, ()):
                        raise ValueError("missing late deposit")
                    if p not in handoffs:
                        v["sent"] = at
                    late[p] = (p, disposition, proof, sha)
                    continue
                elif (action, source) in (
                    ("SETTLED", "SEND_INTENT"),
                    ("LOSS", "UNKNOWN"),
                    ("RECONCILED", "UNKNOWN"),
                    ("LOCAL", "CLAIMED"),
                    ("QUARANTINE", "CLAIMED"),
                ):
                    if (
                        action in ("LOCAL", "QUARANTINE")
                        and (self.config.mode != "accounting" or p in admissions)
                        and p not in completions
                    ):
                        raise ValueError("missing completion event")
                    receipt = Receipt.read(body)
                    if self.config.mode == "episode":
                        if receipt.parents != predecessors[p]:
                            raise ValueError("admitted ancestry changed")
                        tails[lease.seed] = receipt.id
                        if lease.action == "control":
                            limits[lease.seed] = at + 600000
                    (blob,) = receipt.artifacts
                    if (
                        blob.sha not in objects
                        or receipt.study != self.study
                        or receipt.subject != lease.job
                        or receipt.attempt != lease.fence
                        or set(receipt.parents) - known
                        or receipt.config != self.study
                        or receipt.producer != self.config.tool
                        or receipt.stage != "C01"
                    ):
                        raise ValueError("orphan receipt")
                    payload = objects[blob.sha]
                    failure = None
                    if self.config.mode != "accounting":
                        if action not in ("LOCAL", "QUARANTINE"):
                            raise ValueError("nonlocal fixture effect")
                        failure = verify_fixture_effect(
                            self.config.mode,
                            lease,
                            payload,
                            links,
                            receipt.parents,
                            expired=p in cap_grades,
                        )
                        if failure is None:
                            links[receipt.id] = (lease, payload, receipt.parents)
                    elif action == "LOCAL":
                        _accounting_payload(payload)
                    if (action == "QUARANTINE") != (failure is not None):
                        raise ValueError("wrong failure disposition")
                    disposition = ("REJECT", "LOSS") if action == "LOSS" else ("ACCEPT", "OK")
                    if failure is not None:
                        disposition = ("QUARANTINE", failure)
                    if (receipt.state, receipt.reason) != disposition:
                        raise ValueError("wrong receipt disposition")
                    blob.verify(canonical(payload).encode())
                    referenced.add(blob.sha)
                    if action in ("LOSS", "RECONCILED") and (
                        p not in late or late[p][1] != action or late[p][3] != blob.sha
                    ):
                        raise ValueError("disposition mismatch")
                    if action == "QUARANTINE":
                        failed_grades.add(p)
                        cost = 0
                    elif action == "LOSS":
                        if payload is not None:
                            raise ValueError("loss has provider payload")
                        cost = v["bound"]
                    else:
                        if action == "SETTLED" and p not in handoffs:
                            raise ValueError("unobserved send")
                        cost = 0 if action == "LOCAL" else self._provider(lease, payload)["used"]
                        known.add(receipt.id)
                        ancestors[receipt.id] = (p, receipt.parents)
                    held -= v["bound"]
                    spent += cost
                    v.update(result=receipt.id, cost=cost)
                else:
                    raise ValueError("illegal history")
                v["state"] = action
                if held < 0 or spent + held > a["cap"]:
                    raise ValueError("historical balance mismatch")
            if (
                not n
                or referenced != set(objects)
                or (spent, held, rev, rev + 1) != (a["spent"], a["held"], a["revoked"], a["epoch"])
                or {x["physical"]: dict(x) for x in db.execute("SELECT * FROM attempts")} != states
                or {tuple(x) for x in db.execute("SELECT * FROM late")} != set(late.values())
            ):
                raise ValueError("ledger mismatch")
            return {
                "balances": [a["cap"], spent - questioned, held + uncertain],
                "sends": sends,
                "handoffs": len(handoffs),
                "states": dict(Counter(v["state"] for v in states.values())),
                "events": n,
                "tip": prev,
                "objects": len(objects),
            }


def json_to_map(text):
    return decode_strict(text.encode("ascii"))


def trace(db):
    return {
        "events": [
            [i, t, p, act, json_to_map(b), h]
            for i, t, p, act, b, h in db._db.execute("SELECT * FROM events ORDER BY seq")
        ],
        "audit": db.audit(),
        "commits_ns": list(db.timings),
    }


CUTS = ("claim", "reserve", "intent", "handoff", "flush", "settle")


def fixture_inputs():
    return {
        "files": evidence.fingerprint(),
        "python": sys.version,
        "platform": sys.platform,
        "sqlite": sqlite3.sqlite_version,
        "scope": "fixture",
        "phase": "P1",
    }


def _accounting_config():
    producer = content_id("producer", fixture_inputs())
    return Config(tool=producer, grade=producer)


def _cut(directory, cut):
    """Child deliberately dies without closing SQLite or flushing application buffers."""
    with Ledger(Path(directory), clock=lambda: 100) as db:
        db.freeze(_accounting_config())
        lease = db.claim(0)
        if cut == "claim":
            os._exit(77)
        db.reserve(lease, 50)
        if cut == "reserve":
            os._exit(77)
        if cut == "intent":
            original = db._grant
            count = 0

            def die_before_handoff():
                nonlocal count
                count += 1
                if count == 2:
                    os._exit(77)
                return original()

            db._grant = die_before_handoff
        db.send(lease, 50)
        if cut == "handoff":
            os._exit(77)
        if cut == "flush":
            save = db._store

            def die_before_settle(record):
                save(record)
                os._exit(77)

            db._store = die_before_settle
        db.settle(lease, db.response(lease, 20))
        if cut == "settle":
            os._exit(77)
        raise ValueError("unknown cut")


def _denied(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return "denied"
    raise ValueError("unauthorized success")


def _one_cut(cut):
    import subprocess
    import sys
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as folder:
        program = "from experiments.full_application_rl.v13.ledger import _cut; "
        program += "import sys; _cut(*sys.argv[1:])"
        # The child has no access to provider clients or request data in its arguments.
        result = subprocess.run(
            [sys.executable, "-B", "-c", program, folder, cut], timeout=15, check=False
        )
        if result.returncode != 77:
            raise ValueError("kill point not reached")
        with Ledger(Path(folder), clock=lambda: 200) as db:
            db.freeze(_accounting_config())
            lease = db.historical(0)
            _denied(db.send, lease, 50)
            if cut in ("handoff", "flush", "intent"):
                _denied(db.claim, 0)
                _denied(db.claim, 1)
            snapshot = trace(db)
            return {
                **snapshot.pop("audit"),
                **snapshot,
                "exit": result.returncode,
                "flushed": len(list((Path(folder) / "objects").glob("[a-f0-9]" * 64))),
            }


def validate_trace(study, events):
    prior = IDLE
    clock = 0
    for index, (i, t, p, action, body, key) in enumerate(events, 1):
        _int(t, clock)
        if _int(i, 1) != index or key != content_id("event", [study, i, prior, t, p, action, body]):
            raise ValueError("trace chain")
        prior, clock = key, t
    if not events or events[0][2:5] != [None, "FREEZE", study]:
        raise ValueError("missing freeze")
    return prior


def _expect(actual, expected):
    if canonical(actual) != canonical(expected):
        raise ValueError("contradictory fixture history")


def _boot(value):
    if type(value) is not str or uuid.UUID(value, version=4).hex != value:
        raise ValueError("invalid boot")
    return value


def _test_signer():
    """Public test vector only, so the offline checker can reproduce dispositions."""
    return FixtureSigner(bytes.fromhex(content_id("fixture-only", "test-disposition")))


def _expected(study, boot, draw, worker, bound, used, cfg):
    block = [study, "main", IDLE, content_id("policy", cfg.model), draw]
    job = content_id("job", [*block, 0, "inference"])
    physical = content_id("physical", [job, 1])
    lease = Lease(
        study,
        job,
        physical,
        1,
        boot,
        worker,
        1,
        45100,
        draw,
        IDLE,
        0,
        "inference",
        content_id("seed", [*block, cfg.seed]),
        600100,
    )
    req = _request(cfg, lease, bound)
    key = _key(lease, req)
    payload = dict(request=req, key=key, used=used, physical=physical, role="fixture-provider")
    blob = Blob.of(canonical(payload).encode())
    receipt = Receipt(
        "C01", study, job, (), cfg.tool, study, (blob,), "ACCEPT", "OK", "controller", 1
    )
    return lease, req, key, receipt


def _check_snapshot(data, cfg):
    study = data["study"]
    _expect(study, content_id("study", [cfg.wire(), []]))
    _expect(
        sorted(data),
        sorted(
            ["study", "winners", "denied", "receipt_ids", "snapshots", "balances", "crash_cuts"]
        ),
    )
    _expect(data["winners"], 1)
    first, last = data["snapshots"]
    rows = last["events"]
    _expect(rows[:12], first["events"])
    boot = _boot(rows[1][4])
    fresh = _boot(rows[14][4])
    owner = rows[2][4]["worker"]
    if owner not in ("A", "B") or fresh == boot:
        raise ValueError("bad boot or worker")
    a, aq, ak, ar = _expected(study, boot, 0, owner, 40, 40, cfg)
    b, bq, bk, br = _expected(study, boot, 1, "fixture", 50, 20, cfg)
    c, _, _, _ = _expected(study, boot, 2, "fixture", 0, 0, cfg)
    artifact = br.artifacts[0].sha
    proof = require_id(rows[16][4][2])
    expected_late = dict(request=bq, key=bk, used=20, physical=b.physical, role="fixture-provider")
    _expect(proof, _test_signer().sign(b, expected_late))
    expected = [
        (None, "FREEZE", study),
        (None, "BOOT", boot),
        (a, "CLAIMED", asdict(a)),
        (a, "RESERVED", [40, aq]),
        (a, "SEND_INTENT", ak),
        (a, "FIXTURE_HANDOFF", None),
        (a, "SETTLED", ar.wire()),
        (b, "CLAIMED", asdict(b)),
        (b, "RESERVED", [50, bq]),
        (c, "CLAIMED", asdict(c)),
        (b, "SEND_INTENT", bk),
        (b, "FIXTURE_HANDOFF", None),
        (c, "UNSENT", None),
        (b, "UNKNOWN", None),
        (None, "BOOT", fresh),
        (b, "LATE", artifact),
        (b, "DISPOSITION", ["RECONCILED", artifact, proof]),
        (b, "RECONCILED", br.wire()),
    ]
    _expect(
        [row[1:5] for row in rows],
        [
            [100 + int(i >= 12), v.physical if v else None, act, value]
            for i, (v, act, value) in enumerate(expected)
        ],
    )
    _expect(data["receipt_ids"], [br.id, br.id])
    for i, snapshot in enumerate([first, last]):
        _expect(sorted(snapshot), ["audit", "commits_ns", "events"])
        states = (
            {"SETTLED": 1, "SEND_INTENT": 1, "CLAIMED": 1}
            if not i
            else {"SETTLED": 1, "UNSENT": 1, "RECONCILED": 1}
        )
        _expect(
            snapshot["audit"],
            dict(
                balances=[[100, 40, 50], [100, 60, 0]][i],
                sends=2,
                handoffs=2,
                states=states,
                objects=i + 1,
                tip=validate_trace(study, snapshot["events"]),
                events=len(snapshot["events"]),
            ),
        )
        _expect(len(snapshot["commits_ns"]), [23, 11][i])
        for t in snapshot["commits_ns"]:
            _int(t)


def _check_cut(study, v, cut, boots, cfg):
    _expect(
        sorted(v),
        sorted(
            (
                "balances",
                "sends",
                "handoffs",
                "states",
                "events",
                "tip",
                "objects",
                "exit",
                "flushed",
                "commits_ns",
            )
        ),
    )
    # Each denied retry still commits its independent deadline sweep.
    _expect(len(v["commits_ns"]), 4 if cut in ("intent", "handoff", "flush") else 2)
    for t in v["commits_ns"]:
        _int(t)
    rows = v["events"]
    boot, fresh = _boot(rows[1][4]), _boot(rows[-1][4])
    if fresh == boot or boot in boots or fresh in boots:
        raise ValueError("reused boot")
    boots.update((boot, fresh))
    a, req, key, receipt = _expected(study, boot, 0, "fixture", 50, 20, cfg)
    expected = {
        "CLAIMED": asdict(a),
        "RESERVED": [50, req],
        "SEND_INTENT": key,
        "SETTLED": receipt.wire(),
        "UNSENT": None,
        "UNKNOWN": None,
        "FIXTURE_HANDOFF": None,
    }
    _expect(rows[0][1:5], [100, None, "FREEZE", study])
    _expect(rows[1][1:5], [100, None, "BOOT", boot])
    _expect(rows[-1][1:5], [200, None, "BOOT", fresh])
    for row in rows[2:-1]:
        action = row[3]
        _expect(
            row[1:5],
            [200 if action in ("UNSENT", "UNKNOWN") else 100, a.physical, action, expected[action]],
        )


def validate_fixture(data):
    cfg = _accounting_config()
    _check_snapshot(data, cfg)
    boots = set()
    rows = data["crash_cuts"]
    if set(rows) != set(CUTS):
        raise ValueError("missing cut")
    tips = set()
    for cut in CUTS:
        if len(rows[cut]) != 10:
            raise ValueError("incomplete crash series")
        sent = cut not in ("claim", "reserve")
        complete = cut == "settle"
        state = "SETTLED" if complete else "UNKNOWN" if sent else "UNSENT"
        actions = ["FREEZE", "BOOT", "CLAIMED"]
        if cut != "claim":
            actions.append("RESERVED")
        if sent:
            actions.append("SEND_INTENT")
        handoff = sent and cut != "intent"
        if handoff:
            actions.append("FIXTURE_HANDOFF")
        actions.extend([state, "BOOT"])
        for v in rows[cut]:
            tip = validate_trace(data["study"], v["events"])
            observed = [
                v[x]
                for x in (
                    "exit",
                    "balances",
                    "sends",
                    "states",
                    "handoffs",
                    "flushed",
                    "objects",
                    "tip",
                )
            ]
            target = [
                77,
                [100, 20 if complete else 0, 50 if state == "UNKNOWN" else 0],
                int(sent),
                {state: 1},
                int(handoff),
                int(cut in ("settle", "flush")),
                int(complete),
                tip,
            ]
            if (
                canonical(observed) != canonical(target)
                or tip in tips
                or [row[3] for row in v["events"]] != actions
            ):
                raise ValueError("crash proof mismatch")
            _check_cut(data["study"], v, cut, boots, cfg)
            tips.add(tip)
    for row in data["snapshots"]:
        if validate_trace(data["study"], row["events"]) != row["audit"]["tip"]:
            raise ValueError("invalid checkpoint")
    if (
        [x["audit"]["balances"] for x in data["snapshots"]] != data["balances"]
        or data["balances"] != [[100, 40, 50], [100, 60, 0]]
        or data["snapshots"][-1]["audit"]["states"] != {"SETTLED": 1, "RECONCILED": 1, "UNSENT": 1}
        or data["snapshots"][-1]["audit"]["sends"] != 2
        or data["winners"] != 1
        or data["denied"] != ["denied"] * 12
        or data["receipt_ids"][0] != data["receipt_ids"][1]
    ):
        raise ValueError("bad reconciliation evidence")


def fixture_check():
    from concurrent.futures import ThreadPoolExecutor
    from tempfile import TemporaryDirectory

    signer = _test_signer()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with Ledger(root, clock=lambda: 100) as db:
            denials = [_denied(db.claim, 0)]
            study = db.freeze(_accounting_config())

            def claim(worker):
                try:
                    return db.claim(0, worker=worker)
                except ValueError:
                    return None

            with ThreadPoolExecutor(2) as pool:
                wins = list(filter(None, pool.map(claim, ("A", "B"))))
            (first,) = wins
            db.reserve(first, 40)
            db.send(first, 40)
            db.settle(first, db.response(first, 40))
            second = db.claim(1)
            db.reserve(second, 50)
            denials.append(_denied(db.reserve, db.claim(2), 11))
            for key in ("model", "request", "tariff", "scope", "role", "endpoint"):
                denials.append(_denied(db.send, second, 50, **{key: "changed"}))
            db.send(second, 50)
            snapshots = [trace(db)]
        with Ledger(root, clock=lambda: 101, adjudicator=signer.verify) as db:
            db.freeze(_accounting_config())
            late = db.response(second, 20)
            denials.extend(
                [
                    _denied(db.send, second, 50),
                    _denied(db.claim, 3),
                    _denied(db.settle, second, late),
                    _denied(db.reconcile, second, late, "bad"),
                ]
            )
            db.queue_late(second, late)
            signature = signer.sign(second, late)
            ids = [db.reconcile(second, late, signature).id for _ in range(2)]
            snapshots.append(trace(db))
    data = {
        "study": study,
        "winners": len(wins),
        "denied": denials,
        "receipt_ids": ids,
        "snapshots": snapshots,
        "balances": [r["audit"]["balances"] for r in snapshots],
        "crash_cuts": {cut: [_one_cut(cut) for _ in range(10)] for cut in CUTS},
    }
    validate_fixture(data)
    return data
