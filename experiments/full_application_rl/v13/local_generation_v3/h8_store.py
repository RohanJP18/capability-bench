"""SQLite single-writer ledger. An interrupted physical operation stays consumed."""

import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from . import decode, digest, encode, key, need, require, valid_id


class Store:
    def __init__(self, root, limit=None):
        self.root = Path(root)
        self.root.mkdir(exist_ok=True, parents=True, mode=0o700)
        self.limit = limit
        self._lease = None
        self.blobs = self.root / "artifacts"
        self.blobs.mkdir(mode=0o700, exist_ok=True)
        path = self.root / "study.sqlite3"
        fresh = not path.exists()
        self.conn = sqlite3.connect(path, timeout=5)
        if fresh:
            # Readers inspecting the campaign must never stall a physical receipt.
            need(
                self.conn.execute("pragma journal_mode=wal").fetchone()[0] == "wal",
                "WAL unavailable",
            )
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS jobs (
              kind TEXT, slot TEXT, request BLOB NOT NULL, state TEXT NOT NULL,
              result BLOB, proof TEXT, started INTEGER NOT NULL, ended INTEGER,
              PRIMARY KEY(kind,slot));
            CREATE TABLE IF NOT EXISTS blobs(
              id TEXT PRIMARY KEY, size INTEGER NOT NULL);
        """)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.conn.close()
        if self._lease is not None:
            self._lease.close()

    def _writer(self):
        # A separate SQLite write lock spans guest calls while keeping status readable.
        # SQLite releases it automatically on process death, including on Windows.
        if self._lease is None:
            lease = sqlite3.connect(self.root / "writer.sqlite3", timeout=0)
            try:
                lease.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError:
                lease.close()
                need(False, "live writer or unavailable campaign lock")
            self._lease = lease

    def _budget(self, n):
        need(shutil.disk_usage(self.root).free > max(n * 2, 128 << 20), "disk reserve")
        if self.limit:
            used = self.conn.execute("select coalesce(sum(size),0) from blobs").fetchone()[0]
            need(
                used + sum(p.stat().st_size for p in self.root.glob("*.sqlite3*")) + n
                <= self.limit,
                "campaign storage budget",
            )

    def put(self, data):
        self._writer()
        address = digest(data)
        path = self.blobs / address
        if not path.exists():
            self._budget(len(data))
            with tempfile.NamedTemporaryFile(dir=self.blobs, delete=False) as out:
                tmp = Path(out.name)
                try:
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
                    out.close()
                    os.link(tmp, path)
                finally:
                    out.close()
                    tmp.unlink(missing_ok=True)
        require(
            path.is_file() and not path.is_symlink() and path.read_bytes() == data, "artifact drift"
        )
        with self.conn:
            self.conn.execute("insert or ignore into blobs values(?,?)", (address, len(data)))
        return address

    def get(self, address):
        require(valid_id(address), "invalid artifact")
        path = self.blobs / address
        require(path.is_file() and not path.is_symlink(), "missing artifact")
        data = path.read_bytes()
        require(digest(data) == address, "corrupt artifact")
        return data

    def reserve(self, kind, slot, request):
        self._writer()
        raw = encode(request)
        self._budget(len(raw) + 4096)
        try:
            with self.conn:
                self.conn.execute(
                    "insert into jobs(kind,slot,request,state,started) values(?,?,?,'pending',?)",
                    (kind, slot, raw, time.time_ns()),
                )
        except sqlite3.IntegrityError as e:
            raise ValueError("slot already reserved") from e

    def record(self, kind, slot, result, *, interrupted=False):
        self._writer()
        state = "interrupted" if interrupted else "complete"
        raw = encode(result)
        self._budget(len(raw) + 4096)
        job = self.read(kind, slot)
        require(job and job["state"] == "pending", "not pending")
        proof = key("h8/v1/job", [kind, slot, job["request"], state, result])
        with self.conn:
            cur = self.conn.execute(
                "update jobs set state=?,result=?,proof=?,ended=? "
                "where kind=? and slot=? and state='pending'",
                (state, raw, proof, time.time_ns(), kind, slot),
            )
            require(cur.rowcount == 1, "lost reservation")
        return result

    def read(self, kind, slot):
        row = self.conn.execute(
            "select request,state,result,proof from jobs where kind=? and slot=?", (kind, slot)
        ).fetchone()
        if row is None:
            return None
        request, state, raw, proof = row
        request = decode(request)
        result = None
        if state != "pending":
            result = decode(raw)
            require(
                proof == key("h8/v1/job", [kind, slot, request, state, result]), "receipt drift"
            )
        return dict(kind=kind, slot=slot, request=request, state=state, result=result)

    def entries(self, kind):
        high = self.conn.execute("select coalesce(max(rowid),0) from jobs").fetchone()[0]
        current = 0
        while current < high:
            page = self.conn.execute(
                "select rowid,slot from jobs where kind=? and rowid>? and rowid<=? "
                "order by rowid limit 128",
                (kind, current, high),
            ).fetchall()
            if not page:
                break
            current = page[-1][0]
            for _, slot in page:
                yield self.read(kind, slot)

    def perform(self, kind, slot, request, fn):
        job = self.read(kind, slot)
        if job is not None:
            require(job["request"] == request, "changed request")
            need(job["state"] == "complete", "unresolved or interrupted slot")
            return job["result"]
        self.reserve(kind, slot, request)
        try:
            result = fn()
        except Exception as exc:
            # A caught guest error is terminal, even if its parent decides to continue.
            self.record(kind, slot, dict(error=type(exc).__name__), interrupted=True)
            raise
        return self.record(kind, slot, result)

    def resume(self):
        self._writer()
        pending = self.conn.execute("select kind,slot from jobs where state='pending'").fetchall()
        for kind, slot in pending:
            self.record(kind, slot, {}, interrupted=True)
        return len(pending)

    def replay(self):
        count = 0
        for kind, slot in self.conn.execute("select kind,slot from jobs"):
            require(self.read(kind, slot)["state"] != "pending", "unresolved slot")
            count += 1
        for addr, n in self.conn.execute("select id,size from blobs"):
            require(len(self.get(addr)) == n, "wrong size")
        return count
