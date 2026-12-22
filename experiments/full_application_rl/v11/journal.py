"""Single-host SQLite queue with fenced jobs and a killable inference process."""

import json
import math
import multiprocessing
import sqlite3
import time
from contextlib import AbstractContextManager, contextmanager

from ..core import digest, raw


def positive(n):
    if not (math.isfinite(n) and n > 0):
        raise ValueError("bad duration")
    return n


class Worker(AbstractContextManager):
    def __init__(self, target, args, timeout):
        ctx = multiprocessing.get_context("spawn")
        self.pipe, other = ctx.Pipe()
        self.proc = ctx.Process(target=target, args=(other, *args))
        self.proc.start()
        other.close()
        try:
            if self._wait(time.monotonic() + positive(timeout)) != "ready":
                raise RuntimeError("startup")
        except BaseException:
            self.close()
            raise

    def _wait(self, end):
        try:
            if not self.pipe.poll(max(0, end - time.monotonic())):
                raise TimeoutError("worker deadline")
            value = self.pipe.recv()
            if time.monotonic() > end:
                raise TimeoutError("late result")
            return value
        except BaseException:
            self.close()
            raise

    def call(self, item, timeout):
        end = time.monotonic() + positive(timeout)
        self.pipe.send(item)
        return self._wait(end)

    def close(self):
        self.pipe.close()
        if self.proc.is_alive():
            self.proc.terminate()
        self.proc.join(timeout=2)
        if self.proc.is_alive():
            self.proc.kill()
            self.proc.join(timeout=2)
            if self.proc.is_alive():
                raise RuntimeError("worker teardown")

    def __exit__(self, *args):
        self.close()


class Journal(AbstractContextManager):
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS jobs(
          name TEXT PRIMARY KEY, config TEXT NOT NULL, state TEXT NOT NULL, issued REAL NOT NULL,
          lim INTEGER NOT NULL, count INTEGER NOT NULL DEFAULT 0, current TEXT);
        CREATE TABLE IF NOT EXISTS attempts(
          id TEXT PRIMARY KEY, name TEXT NOT NULL REFERENCES jobs(name),
          leased REAL NOT NULL, expires REAL NOT NULL, started REAL, finished REAL,
          error TEXT, result TEXT, seal TEXT);
        CREATE INDEX IF NOT EXISTS active ON jobs(state);
        CREATE UNIQUE INDEX IF NOT EXISTS by_attempt ON jobs(current);
        CREATE INDEX IF NOT EXISTS deadline ON attempts(expires);
        """)

    def __exit__(self, *args):
        self.db.close()

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _job(self, name):
        return self.db.execute("SELECT * FROM jobs WHERE name=?", (name,)).fetchone()

    def queue(self, name, cfg, limit=1):
        if not name or not isinstance(limit, int) or not 1 <= limit <= 3:
            raise ValueError("job")
        blob = raw(cfg)
        with self._transaction():
            j = self._job(name)
            if j:
                if j["config"] != blob or j["lim"] != limit:
                    raise ValueError("job identity drift")
                return
            self.db.execute(
                "INSERT INTO jobs(name,config,state,issued,lim) VALUES(?,?,'queued',?,?)",
                (name, blob, time.time(), limit),
            )

    def state(self, name):
        return self._job(name)["state"]

    def take(self, name, ttl=360, now=None):
        with self._transaction():
            now = time.time() if now is None else now
            j = self._job(name)
            if j["state"] not in ("queued", "retryable"):
                return None
            aid = digest([name, j["config"], j["count"] + 1])
            self.db.execute(
                "INSERT INTO attempts(id,name,leased,expires) VALUES(?,?,?,?)",
                (aid, name, now, now + positive(ttl)),
            )
            self.db.execute(
                "UPDATE jobs SET state='leased',current=?,count=count+1 WHERE name=?", (aid, name)
            )
            return aid

    def _active(self, aid, states, live=True):
        row = self.db.execute(
            """SELECT jobs.*,attempts.expires,attempts.result,attempts.seal
            FROM jobs JOIN attempts ON jobs.current=attempts.id AND jobs.name=attempts.name
            WHERE attempts.id=?""",
            (aid,),
        ).fetchone()
        if not row or row["state"] not in states or (live and row["expires"] <= time.time()):
            raise ValueError("expired or stale lease")
        return row

    def start(self, aid):
        with self._transaction():
            self._active(aid, ("leased",))
            self.db.execute("UPDATE attempts SET started=? WHERE id=?", (time.time(), aid))
            self.db.execute("UPDATE jobs SET state='executing' WHERE current=?", (aid,))

    def beat(self, aid, ttl=360):
        with self._transaction():
            self._active(aid, ("executing",))
            self.db.execute(
                "UPDATE attempts SET expires=max(expires,?) WHERE id=?",
                (time.time() + positive(ttl), aid),
            )

    def grade(self, aid, result):
        blob = raw(result)
        with self._transaction():
            j = self._active(aid, ("executing",))
            seal = digest([aid, j["config"], blob])
            self.db.execute(
                "UPDATE attempts SET result=?,seal=?,finished=? WHERE id=?",
                (blob, seal, time.time(), aid),
            )
            self.db.execute("UPDATE jobs SET state='graded' WHERE current=?", (aid,))

    def _verify(self, j):
        if not j["result"] or j["seal"] != digest([j["current"], j["config"], j["result"]]):
            raise ValueError("corrupt receipt")
        return json.loads(j["result"])

    def commit(self, aid):
        with self._transaction():
            self._verify(self._active(aid, ("graded", "committed"), False))
            self.db.execute("UPDATE jobs SET state='committed' WHERE current=?", (aid,))

    def get(self, name):
        j = self._job(name)
        if not j or j["state"] != "committed":
            raise ValueError("missing commit")
        return self._verify(self._active(j["current"], ("committed",), False))

    def _lose(self, aid, error, now):
        self.db.execute("UPDATE attempts SET error=?,finished=? WHERE id=?", (error, now, aid))
        self.db.execute(
            "UPDATE jobs SET state=CASE WHEN count<lim THEN 'retryable' ELSE 'dead' END "
            "WHERE current=?",
            (aid,),
        )

    def fail(self, aid, error):
        with self._transaction():
            self._active(aid, ("leased", "executing"), False)
            self._lose(aid, error, time.time())

    def reap(self, now=None):
        with self._transaction():
            now = time.time() if now is None else now
            ids = self.db.execute(
                """SELECT current FROM jobs JOIN attempts ON current=id
                WHERE state IN ('leased','executing') AND expires<=?""",
                (now,),
            ).fetchall()
            for row in ids:
                self._lose(row[0], "lease_expired", now)
            return len(ids)
