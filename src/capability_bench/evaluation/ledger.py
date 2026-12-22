"""All methods run on one dedicated thread. A local SQLite lease excludes other writers."""

import hashlib
import os
import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile

from .result_store import encode, now

DDL = """
CREATE TABLE run(protocol TEXT, started TEXT, requests INTEGER, spent INTEGER, halted TEXT);
CREATE TABLE jobs(id TEXT PRIMARY KEY, descriptor TEXT, status TEXT, started TEXT,
    updated TEXT);
CREATE TABLE attempts(job TEXT REFERENCES jobs, turn INTEGER, physical INTEGER,
    started TEXT, ended TEXT, status TEXT, reserved INTEGER, cost INTEGER, tokens INTEGER,
    response TEXT, latency REAL, PRIMARY KEY(job,turn,physical));
CREATE TABLE results(job TEXT PRIMARY KEY REFERENCES jobs, status TEXT, reward INTEGER,
    reason TEXT, artifact TEXT, elapsed REAL, ended TEXT,
    CHECK((status='completed' AND reward IS NOT NULL AND reward IN (0,1)) OR
          (status!='completed' AND reward IS NULL)));
CREATE TABLE telemetry(id INTEGER PRIMARY KEY, stats TEXT);
PRAGMA user_version=4;
"""


class Ledger:
    def __init__(self, path: Path, protocol, campaign=None):
        self.campaign = campaign
        self.root = path.with_name(path.name + ".artifacts")
        self.root.mkdir(exist_ok=True)
        self.continuation = getattr(campaign, "continuation", None)
        if self.continuation and (
            path != campaign.experiment_path or not campaign.experiment_lock.in_transaction
        ):
            raise ValueError("Continuation requires original experiment lease")
        self.lease = None if self.continuation else sqlite3.connect(str(path) + ".lease", timeout=0)
        self.db = None
        try:
            if self.lease is not None:
                self.lease.execute("BEGIN EXCLUSIVE")
            self.db = sqlite3.connect(path)
            db = self.db
            db.execute("PRAGMA foreign_keys=ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != 4 and (version or db.execute("SELECT 1 FROM sqlite_master").fetchone()):
                raise ValueError("Wrong ledger")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            if not version:
                db.executescript("BEGIN;" + DDL)
                db.execute("INSERT INTO run VALUES(?,?,0,0,NULL)", (encode(protocol), now()))
                db.commit()
            if db.execute("SELECT protocol FROM run").fetchone() != (encode(protocol),):
                raise ValueError("Protocol conflict")
            if self.continuation:
                self.continuation.inspect(campaign.db, self.db, path)
            self.limit = protocol["limits"]
            self.recover()
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.db is not None:
            self.db.close()
        if self.lease is not None:
            self.lease.close()

    def recover(self):
        if self.campaign:
            self.campaign.recover()
        with self.db as db:
            db.execute(
                """UPDATE attempts SET status='uncertain',ended=?
                     WHERE status='pending'""",
                (now(),),
            )
            db.execute(
                """UPDATE jobs SET status='uncertain',updated=?
                WHERE status='running' AND EXISTS(
                    SELECT 1 FROM attempts WHERE job=jobs.id)""",
                (now(),),
            )
            db.execute("UPDATE jobs SET status='ready' WHERE status='running'")
            for job, h in db.execute("SELECT job,artifact FROM results"):
                path = self.root / (job + ".json")
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != h:
                    db.execute("UPDATE jobs SET status='corrupt' WHERE id=?", (job,))
                    db.execute("UPDATE run SET halted='corrupt'")
            if (
                db.execute("SELECT 1 FROM jobs WHERE status='uncertain'").fetchone()
                and not self.only_acknowledged()
            ):
                db.execute("UPDATE run SET halted='uncertain'")

    def only_acknowledged(self):
        if not self.continuation and not getattr(self.campaign, "fault_tolerant", False):
            return False
        unknown = {r[0] for r in self.db.execute("SELECT id FROM jobs WHERE status='uncertain'")}
        return unknown == set(self.campaign.excluded) and not self.campaign.state()[2]

    def acknowledge_timeout(self, key):
        # Called only after finish has committed the artifact hash and null result.
        return self.campaign.isolate(self.db, self.root, key)

    def state(self):
        n, cost, halt = self.db.execute("SELECT requests,spent,halted FROM run").fetchone()
        # Keep the original incident recorded. Only this leased session can project it.
        if halt == "uncertain" and self.only_acknowledged():
            halt = None
        return n, cost, halt

    def reserve(self, key, descriptor):
        with self.db as db:
            row = db.execute("SELECT status,descriptor FROM jobs WHERE id=?", (key,)).fetchone()
            if row and row[1] != encode(descriptor):
                raise ValueError("Conflicting descriptor")
            if row and row[0] != "ready":
                return False
            if self.state()[2]:
                return False
            if (self.root / (key + ".json")).exists():
                raise ValueError("Orphan artifact requires review")
            if row:
                db.execute("UPDATE jobs SET status='running' WHERE id=?", (key,))
            else:
                db.execute(
                    "INSERT INTO jobs VALUES(?,?,'running',?,?)",
                    (key, encode(descriptor), now(), now()),
                )
            return True

    def admit(self, identity, tokens, cost, binding=None):
        with self.db as db:
            n, spent, stop = self.state()
            if stop:
                return False
            if n >= self.limit.requests or spent + cost > self.limit.budget:
                db.execute("UPDATE run SET halted='budget'")
                return False
            if (
                tokens <= 0
                or cost < 0
                or db.execute("SELECT status FROM jobs WHERE id=?", (identity[0],)).fetchone()
                != ("running",)
            ):
                raise ValueError("Invalid admission")
            if self.campaign and not self.campaign.reserve(identity, tokens, cost, binding):
                db.execute("UPDATE run SET halted='campaign'")
                return False
            db.execute(
                "INSERT INTO attempts VALUES(?,?,?,?,NULL,'pending',?,?,?,NULL,NULL)",
                (*identity, now(), cost, cost, tokens),
            )
            db.execute("UPDATE run SET requests=requests+1,spent=spent+?", (cost,))
            return True

    def reconcile(self, identity, status, reply, actual, elapsed):
        with self.db as db:
            row = db.execute(
                """SELECT reserved FROM attempts WHERE job=? AND turn=?
                AND physical=? AND status='pending'""",
                identity,
            ).fetchone()
            if not row:
                raise ValueError("Missing reservation")
            if self.campaign:
                status = self.campaign.settle(identity, status, actual)
            cost = row[0] if actual is None else actual
            if self.campaign and status != "ok":
                cost = max(cost, row[0])
            if cost < 0:
                raise ValueError("Negative spend")
            if cost > row[0]:
                status = "overrun"
            db.execute(
                """UPDATE attempts SET ended=?,status=?,cost=?,response=?,latency=?
                WHERE job=? AND turn=? AND physical=?""",
                (now(), status, cost, encode(reply) if reply else None, elapsed, *identity),
            )
            db.execute("UPDATE run SET spent=spent+?", (cost - row[0],))
            if status not in ("ok", "safe_retry"):
                db.execute("UPDATE run SET halted=?", (status,))
            return status

    def finish(self, key, status, reward, reason, events, elapsed):
        raw = encode(events).encode()
        target = self.root / (key + ".json")
        if target.exists():
            raise ValueError("Artifact conflict")
        with NamedTemporaryFile(dir=self.root, delete=False) as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, target)
        with self.db as db:
            if status == "invalid_task":
                db.execute("UPDATE run SET halted='invalid_task'")
            if (
                db.execute(
                    """UPDATE jobs SET status=?,updated=? WHERE id=?
                AND status='running'""",
                    (status, now(), key),
                ).rowcount
                != 1
            ):
                raise ValueError("Invalid terminal transition")
            db.execute(
                "INSERT INTO results VALUES(?,?,?,?,?,?,?)",
                (key, status, reward, reason, hashlib.sha256(raw).hexdigest(), elapsed, now()),
            )

    def stats(self, values):
        with self.db as db:
            db.execute("INSERT INTO telemetry(stats) VALUES(?)", (encode(values),))

    def recent(self):
        if self.campaign:
            return self.campaign.recent()
        # A restart cannot reuse a previous process's monotonic clock.
        from datetime import UTC, datetime, timedelta

        since = (datetime.now(UTC) - timedelta(seconds=60)).isoformat()
        return self.db.execute(
            "SELECT tokens FROM attempts WHERE ended IS NULL OR ended>=?", (since,)
        ).fetchall()
