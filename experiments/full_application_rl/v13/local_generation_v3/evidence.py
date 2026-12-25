"""Bounded, append-only private evidence storage for local-generation v3."""

import contextlib
import hashlib
import os
import shutil
import sqlite3
import stat
from dataclasses import dataclass
from pathlib import Path

from . import Hold, Reject, decode, digest, encode, key, need, require, valid_id

MIB = 1024 * 1024
GIB = 1024 * MIB
MAX_TOTAL = 8 * GIB
MAX_EVENT = 16 * MIB
MAX_REQUEST = 64 * 1024
CHUNK = MIB
PAGE = 4096
PAGE_CHARGE = 8256
_BINDING_FIELDS = (
    "study",
    "producer",
    "catalogue",
    "grants",
    "roles",
    "parent",
    "phase",
    "lane",
    "actor",
    "permit",
)
_REQUEST_FIELDS = {"kind", "subject", "nonce", "parents", "salt"}


def budget(quotas, external):
    require(type(quotas) is list and len(quotas) == 15, "fifteen ledger shares required")
    require(type(external) is int and external >= 0, "invalid external share")
    for share in quotas:
        require(type(share) is int and share >= 8 * MIB, "ledger share below minimum")
    total = sum(quotas) + external
    need(total <= MAX_TOTAL, "study storage budget exceeds 8 GiB")
    return total


def recompute_reuse_aggregate(phase_inputs, declared=None):
    """Rebuild reuse populations and workload before accepting aggregate claims.

    Each phase input must contain the raw stage rows and join, plus the frozen
    selection, prompt views, and complete proposal matrix. The query and donor
    rosters are rebuilt with the inherited V13 reducers; a caller-supplied
    population summary is never used as an input to those reducers.

    ``declared`` is the exact aggregate projection this reducer owns:
    ``{"counts": ..., "checks": ...}``. Keeping this projection explicit
    lets the cold aggregate verifier compare the rebuilt scientific values to
    the signed declaration without allowing the declaration to steer them.
    """
    from .assembly import reuse_population, reuse_workload

    require(
        type(phase_inputs) is list and len(phase_inputs) == 2,
        "both reuse phase inputs required",
    )
    require(
        declared is None or (type(declared) is dict and set(declared) == {"counts", "checks"}),
        "invalid declared reuse aggregate",
    )
    rebuilt = []
    for phase, item in zip(("7a", "7b"), phase_inputs, strict=True):
        require(
            type(item) is dict
            and set(item) == {"phase", "rows", "joined", "selected", "views", "proposals"},
            "invalid cold reuse phase input",
        )
        need(item["phase"] == phase, "cold reuse phase order mismatch")
        population = reuse_population(
            item["rows"], item["joined"], phase, item["views"], item["selected"]
        )
        workload = reuse_workload(population, item["proposals"])
        source_root = key(
            "reuse-phase-source-evidence",
            [item["rows"], item["joined"], item["selected"], item["views"]],
        )
        rebuilt.append((population, workload, source_root))

    counts = {
        "queries": sum(
            len(population["modes"][mode]["query_ids"])
            for population, _, _ in rebuilt
            for mode in ("primary", "comparison")
        ),
        "donor_pairs": sum(
            sum(len(donors) for donors in population["modes"][mode]["donors"].values())
            for population, _, _ in rebuilt
            for mode in ("primary", "comparison")
        ),
        "logical_proposals": sum(workload["logical_proposals"] for _, workload, _ in rebuilt),
        "unique_grade_keys": sum(workload["unique_grade_keys"] for _, workload, _ in rebuilt),
        "physical_receipts": sum(workload["physical_receipts"] for _, workload, _ in rebuilt),
    }
    checks = {
        phase: {
            "query_population_root": key(
                "reuse-query-populations",
                [
                    phase,
                    population["populations"]["primary"],
                    population["populations"]["comparison"],
                    source_root,
                ],
            ),
            "workload_root": workload["roster_root"],
            "proposal_root": workload["proposal_root"],
            "grade_key_root": workload["grade_key_root"],
        }
        for phase, (population, workload, source_root) in zip(("7a", "7b"), rebuilt, strict=True)
    }
    recomputed = {"counts": counts, "checks": checks}
    if declared is not None:
        need(
            type(declared["counts"]) is dict and encode(declared["counts"]) == encode(counts),
            "aggregate reuse counts differ from cold recomputation",
        )
        need(
            type(declared["checks"]) is dict and encode(declared["checks"]) == encode(checks),
            "aggregate reuse checks differ from cold recomputation",
        )
    return recomputed


def _validate_binding(binding):
    require(type(binding) is dict and set(binding) == set(_BINDING_FIELDS), "invalid binding")
    for field in _BINDING_FIELDS:
        value = binding[field]
        if field in ("phase", "lane"):
            require(type(value) is str and bool(value), "invalid binding scope")
        else:
            require(valid_id(value), "invalid binding ID")


def _validate_request(request):
    require(type(request) is dict and set(request) == _REQUEST_FIELDS, "invalid request")
    require(type(request["kind"]) is str and bool(request["kind"]), "invalid operation kind")
    require(valid_id(request["subject"]), "invalid subject ID")
    nonce = request["nonce"]
    require(
        type(nonce) is str and len(nonce) == 32 and all(c in "0123456789abcdef" for c in nonce),
        "invalid nonce",
    )
    require(type(request["parents"]) is list, "invalid parents")
    require(all(valid_id(parent) for parent in request["parents"]), "invalid parent ID")
    require(valid_id(request["salt"]), "invalid salt ID")
    require(len(encode(request)) <= MAX_REQUEST, "request exceeds 64 KiB")


def _safe_directory(directory):
    require(isinstance(directory, (Path, str)), "invalid directory")
    path = Path(directory)
    require(path.is_absolute(), "ledger directory must be absolute")
    need(path.exists() and path.is_dir(), "ledger directory unavailable")
    current = path
    while True:
        try:
            mode = current.lstat().st_mode
        except OSError as exc:
            raise Hold("ledger directory unavailable") from exc
        need(not stat.S_ISLNK(mode), "symlink in ledger path")
        if current.parent == current:
            break
        current = current.parent
    require(path.resolve(strict=True) == path, "noncanonical ledger directory")
    return path


def _regular_single_link(path, must_exist=True):
    try:
        info = path.lstat()
    except FileNotFoundError:
        need(not must_exist, "required ledger file missing")
        return False
    need(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode), "unsafe ledger file")
    need(info.st_nlink == 1, "ledger file has multiple links")
    return True


def _quota_pages(quota):
    return (quota - MIB) // PAGE_CHARGE


def _reservation_pages(limit):
    return 128 + 64 * ((limit + MIB - 1) // MIB) + (limit + 3999) // 4000


def reservation_pages(limit):
    """Return the writer's worst-case page reservation for one operation."""
    require(type(limit) is int and 0 < limit <= MAX_EVENT, "invalid operation limit")
    return _reservation_pages(limit)


def quota_page_capacity(quota):
    """Return pages available under the ledger's 1 MiB safety reserve."""
    require(type(quota) is int and quota >= 8 * MIB, "invalid ledger quota")
    return _quota_pages(quota)


def _safe_int(value, minimum=0):
    require(type(value) is int and value >= minimum, "invalid integer")


class Ledger:
    """Single-writer SQLite event ledger with immutable sealed replay."""

    def __init__(self, directory, binding, quota, connection):
        self.directory = directory
        self.path = directory / "evidence.sqlite3"
        self.binding = dict(binding)
        self.quota = quota
        self.binding_id = key("binding", [self.binding, quota])
        self.connection = connection
        self.active = None
        self.logical_charge = 0
        self.pairs = 0
        self.previous = "0" * 64
        self.sequence = 0
        self.poisoned = False
        self.closed = False
        self.sealed = False

    @classmethod
    def create(cls, directory, binding, quota):
        path = _safe_directory(directory)
        _validate_binding(binding)
        require(type(quota) is int and quota >= 8 * MIB, "invalid quota")
        need(quota <= MAX_TOTAL, "ledger quota exceeds 8 GiB")
        need(shutil.disk_usage(str(path)).free >= quota + GIB, "insufficient free disk space")
        database = path / "evidence.sqlite3"
        sidecars = (path / "evidence.sqlite3-wal", path / "evidence.sqlite3-shm")
        need(
            not database.exists() and all(not sidecar.exists() for sidecar in sidecars),
            "ledger already exists",
        )
        need(not any(path.iterdir()), "ledger directory is not empty")
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            descriptor = os.open(str(database), flags, 0o600)
            os.close(descriptor)
            _regular_single_link(database)
            connection = sqlite3.connect(str(database), isolation_level=None)
            connection.execute("PRAGMA page_size=4096")
            mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            require(mode.lower() == "wal", "WAL mode unavailable")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA temp_store=MEMORY")
            connection.execute("PRAGMA cache_size=-2048")
            connection.execute("PRAGMA cache_spill=OFF")
            connection.execute("PRAGMA wal_autocheckpoint=0")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute(f"PRAGMA max_page_count={_quota_pages(quota)}")
            connection.executescript(
                "CREATE TABLE events("
                "seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, job TEXT NOT NULL, "
                "body BLOB NOT NULL, tip TEXT NOT NULL UNIQUE, UNIQUE(kind,job)) STRICT;"
                "CREATE TABLE attempts("
                "job TEXT PRIMARY KEY, nonce TEXT NOT NULL UNIQUE, "
                "salt TEXT NOT NULL UNIQUE) STRICT;"
                "CREATE TABLE chunks("
                "digest TEXT PRIMARY KEY, data BLOB NOT NULL) STRICT;"
                "CREATE TABLE links("
                "job TEXT NOT NULL, ordinal INTEGER NOT NULL, length INTEGER NOT NULL, "
                "digest TEXT NOT NULL, PRIMARY KEY(job,ordinal), "
                "FOREIGN KEY(job) REFERENCES attempts(job), "
                "FOREIGN KEY(digest) REFERENCES chunks(digest)) STRICT;"
                "CREATE INDEX links_digest ON links(digest);"
            )
            connection.execute("PRAGMA user_version=3")
            return cls(path, binding, quota, connection)
        except Exception:
            try:
                if "connection" in locals():
                    connection.close()
            finally:
                for item in (database,) + sidecars:
                    try:
                        item.unlink()
                    except FileNotFoundError:
                        pass
            raise

    def _assert_live(self):
        need(not self.closed and not self.sealed and not self.poisoned, "ledger is not writable")

    def _check_storage(self):
        _regular_single_link(self.path)
        total = self.path.stat().st_size
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.path) + suffix)
            if sidecar.exists():
                _regular_single_link(sidecar)
                total += sidecar.stat().st_size
        need(total <= self.quota, "ledger physical quota exceeded")
        need(shutil.disk_usage(str(self.directory)).free >= GIB, "free-space floor lost")

    def _checkpoint(self):
        result = self.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        need(result is not None and result[0] == 0, "busy WAL checkpoint")
        self._check_storage()

    def _event(self, kind, job, body):
        encoded = encode(body)
        need(len(encoded) <= MAX_EVENT, "event exceeds 16 MiB")
        sequence = self.sequence + 1
        tip = key("event", [self.previous, sequence, kind, job, body])
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                "INSERT INTO events(seq,kind,job,body,tip) VALUES(?,?,?,?,?)",
                (sequence, kind, job, encoded, tip),
            )
            self.connection.execute("COMMIT")
            self.sequence = sequence
            self.previous = tip
            self._checkpoint()
        except Exception:
            try:
                self.connection.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self.poisoned = True
            raise
        return tip

    def intent(self, request, limit):
        self._assert_live()
        need(self.active is None, "previous operation is unfinished")
        _validate_request(request)
        require(type(limit) is int and limit > 0, "invalid operation limit")
        need(self.logical_charge + limit <= self.quota, "logical ledger quota exceeded")
        reservation = _reservation_pages(limit)
        page_count = self.connection.execute("PRAGMA page_count").fetchone()[0]
        need(page_count + reservation <= _quota_pages(self.quota), "page reservation failed")
        copied = decode(encode(request))
        body = [self.binding_id, copied, limit]
        job = key("job", body)
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            self.connection.execute(
                "INSERT INTO attempts(job,nonce,salt) VALUES(?,?,?)",
                (job, copied["nonce"], copied["salt"]),
            )
            tip = key("event", [self.previous, self.sequence + 1, "intent", job, body])
            self.connection.execute(
                "INSERT INTO events(seq,kind,job,body,tip) VALUES(?,?,?,?,?)",
                (self.sequence + 1, "intent", job, encode(body), tip),
            )
            self.connection.execute("COMMIT")
            self.sequence += 1
            self.previous = tip
            self.logical_charge += limit
            self.active = {
                "job": job,
                "request": copied,
                "limit": limit,
                "reservation": reservation,
                "streamed": False,
                "intent_tip": tip,
            }
            self._checkpoint()
            return job
        except Exception:
            try:
                self.connection.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self.poisoned = True
            raise

    def stream(self, chunks):
        self._assert_live()
        need(self.active is not None and not self.active["streamed"], "no pending stream")
        pending = bytearray()
        count = 0
        total = 0
        rolling = key("start", [self.binding_id, self.active["job"]])
        job = self.active["job"]

        def consume(data):
            nonlocal count, total, rolling
            raw_digest = digest(data)
            existing = self.connection.execute(
                "SELECT data FROM chunks WHERE digest=?", (raw_digest,)
            ).fetchone()
            if existing is None:
                self.connection.execute(
                    "INSERT INTO chunks(digest,data) VALUES(?,?)", (raw_digest, data)
                )
            else:
                need(existing[0] == data, "digest collision or changed raw bytes")
            ordinal = count
            self.connection.execute(
                "INSERT INTO links(job,ordinal,length,digest) VALUES(?,?,?,?)",
                (job, ordinal, len(data), raw_digest),
            )
            rolling = key("chunk", [rolling, ordinal, len(data), raw_digest])
            count += 1
            total += len(data)

        try:
            self.connection.execute("BEGIN IMMEDIATE")
            for fragment in chunks:
                require(
                    type(fragment) is bytes and 0 < len(fragment) <= CHUNK,
                    "invalid stream fragment",
                )
                need(
                    total + len(pending) + len(fragment) <= self.active["limit"],
                    "stream limit exceeded",
                )
                pending.extend(fragment)
                while len(pending) >= CHUNK:
                    data = bytes(pending[:CHUNK])
                    del pending[:CHUNK]
                    consume(data)
            if pending:
                consume(bytes(pending))
            require(total > 0, "empty stream")
            manifest = key("manifest", [job, rolling, count, total])
            body = [manifest, count, total]
            encoded = encode(body)
            need(len(encoded) <= MAX_EVENT, "event exceeds 16 MiB")
            sequence = self.sequence + 1
            tip = key("event", [self.previous, sequence, "stream", job, body])
            self.connection.execute(
                "INSERT INTO events(seq,kind,job,body,tip) VALUES(?,?,?,?,?)",
                (sequence, "stream", job, encoded, tip),
            )
            self.connection.execute("COMMIT")
            self.sequence = sequence
            self.previous = tip
            self.active.update(manifest=manifest, count=count, total=total, streamed=True)
            self._checkpoint()
            return manifest
        except Exception:
            try:
                self.connection.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self.poisoned = True
            raise

    def message(self, status, elapsed_ns, output):
        self._assert_live()
        need(self.active is not None and self.active["streamed"], "stream required before message")
        require(status in ("observed", "rejected", "infra"), "invalid status")
        _safe_int(elapsed_ns)
        require(valid_id(output), "invalid output ID")
        item = self.active
        item.update(status=status, elapsed_ns=elapsed_ns, output=output)
        item["message"] = encode(
            [
                "lg3",
                "finish",
                self.binding_id,
                item["job"],
                item["intent_tip"],
                item["manifest"],
                item["count"],
                item["total"],
                status,
                elapsed_ns,
                output,
            ]
        )
        return item["message"]

    def finish(self, signature):
        self._assert_live()
        need(
            self.active is not None and self.active.get("status") is not None,
            "message required before finish",
        )
        require(type(signature) is bytes and 0 < len(signature) <= 16 * 1024, "invalid signature")
        try:
            signature_text = signature.decode("ascii")
        except UnicodeDecodeError as exc:
            raise Reject("signature must be ASCII") from exc
        item = self.active
        body = [
            item["manifest"],
            item["count"],
            item["total"],
            item["status"],
            item["elapsed_ns"],
            item["output"],
            signature_text,
        ]
        self._event("finish", item["job"], body)
        self.pairs += 1
        status = item["status"]
        self.active = None
        if status == "infra":
            self.poisoned = True
            raise Hold("infrastructure result permanently blocks sealing")
        return self.previous

    def seal(self):
        self._assert_live()
        need(self.active is None and self.pairs > 0, "complete operation required before seal")
        self._checkpoint()
        result = self.connection.execute("PRAGMA integrity_check").fetchone()
        need(result == ("ok",), "ledger integrity check failed")
        need(
            self.connection.execute("PRAGMA foreign_key_check").fetchone() is None,
            "ledger foreign-key check failed",
        )
        self.connection.close()
        self.closed = True
        _regular_single_link(self.path)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.path) + suffix)
            if sidecar.exists():
                _regular_single_link(sidecar)
                if suffix == "-wal":
                    need(sidecar.stat().st_size == 0, "nonempty WAL remains after seal")
                sidecar.unlink()
        root = key("ledger", [self.binding_id, self.previous, self.pairs, _file_digest(self.path)])
        self.sealed = True
        return root

    def close(self):
        if self.closed:
            return
        try:
            self.connection.close()
        finally:
            self.closed = True


def _file_digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(CHUNK)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


@dataclass
class Record:
    request: dict
    limit: int
    job: str
    manifest: str
    status: str
    elapsed_ns: int
    output: str
    message: bytes
    signature: bytes
    _connection: object
    _binding_id: str
    _count: int
    _total: int
    _current: object
    _used: bool = False
    _drained: bool = False

    def chunks(self):
        need(not self._used, "chunk iterator already consumed")
        need(self._current(), "record is no longer current")
        self._used = True

        def iterator():
            rolling = key("start", [self._binding_id, self.job])
            total = 0
            rows = self._connection.execute(
                "SELECT links.ordinal,links.length,links.digest,chunks.data "
                "FROM links JOIN chunks ON chunks.digest=links.digest "
                "WHERE links.job=? ORDER BY links.ordinal",
                (self.job,),
            )
            seen = 0
            for ordinal, length, chunk_digest, data in rows:
                need(ordinal == seen, "chunk ordinal mismatch")
                need(type(data) is bytes and len(data) == length, "chunk length mismatch")
                need(digest(data) == chunk_digest, "chunk digest mismatch")
                rolling = key("chunk", [rolling, ordinal, length, chunk_digest])
                total += length
                seen += 1
                yield data
            need(seen == self._count and total == self._total, "stream count mismatch")
            need(
                key("manifest", [self.job, rolling, seen, total]) == self.manifest,
                "manifest mismatch",
            )
            self._drained = True

        return iterator()


class _Records:
    def __init__(self, connection, binding_id, quota, root, file_hash):
        self.connection = connection
        self.binding_id = binding_id
        self.quota = quota
        self.root = root
        self.file_hash = file_hash
        self.events = connection.execute("SELECT seq,kind,job,body,tip FROM events ORDER BY seq")
        self.sequence = 0
        self.previous = "0" * 64
        self.pairs = 0
        self.current = None
        self.done = False

    def __iter__(self):
        return self

    def _event(self, expected_kind):
        row = self.events.fetchone()
        need(row is not None, "incomplete operation record")
        seq, kind, job, raw, tip = row
        need(seq == self.sequence + 1 and kind == expected_kind, "event order mismatch")
        body = decode(raw)
        expected = key("event", [self.previous, seq, kind, job, body])
        need(expected == tip, "event chain mismatch")
        self.sequence = seq
        self.previous = tip
        return job, body

    def __next__(self):
        if self.done:
            raise StopIteration
        need(self.current is None or self.current._drained, "previous record was not drained")
        self.current = None
        row = self.events.fetchone()
        if row is None:
            self._complete()
            self.done = True
            raise StopIteration
        # Push back the row without materializing the ledger: use a tiny chained iterator.
        self.events = _PrefetchedRows(row, self.events)
        job, intent = self._event("intent")
        require(type(intent) is list and len(intent) == 3, "invalid intent body")
        supplied_binding, request, limit = intent
        need(supplied_binding == self.binding_id, "binding mismatch")
        _validate_request(request)
        require(type(limit) is int and limit > 0, "invalid intent limit")
        need(key("job", intent) == job, "job ID mismatch")
        attempt = self.connection.execute(
            "SELECT nonce,salt FROM attempts WHERE job=?", (job,)
        ).fetchone()
        need(attempt == (request["nonce"], request["salt"]), "attempt mismatch")
        stream_job, stream = self._event("stream")
        need(
            stream_job == job and type(stream) is list and len(stream) == 3, "invalid stream event"
        )
        manifest, count, total = stream
        require(valid_id(manifest), "invalid manifest ID")
        require(type(count) is int and count > 0, "invalid chunk count")
        require(type(total) is int and 0 < total <= limit, "invalid stream total")
        finish_job, finish = self._event("finish")
        need(
            finish_job == job and type(finish) is list and len(finish) == 7, "invalid finish event"
        )
        f_manifest, f_count, f_total, status, elapsed_ns, output, signature = finish
        need((f_manifest, f_count, f_total) == (manifest, count, total), "finish stream mismatch")
        require(status in ("observed", "rejected"), "unsealable status")
        _safe_int(elapsed_ns)
        require(valid_id(output), "invalid output ID")
        require(
            type(signature) is str and 0 < len(signature.encode("ascii")) <= 16 * 1024,
            "invalid signature",
        )

        def current_check():
            return self.current is record

        record = Record(
            decode(encode(request)),
            limit,
            job,
            manifest,
            status,
            elapsed_ns,
            output,
            encode(
                [
                    "lg3",
                    "finish",
                    self.binding_id,
                    job,
                    self.connection.execute(
                        "SELECT tip FROM events WHERE seq=?", (self.sequence - 2,)
                    ).fetchone()[0],
                    manifest,
                    count,
                    total,
                    status,
                    elapsed_ns,
                    output,
                ]
            ),
            signature.encode("ascii"),
            self.connection,
            self.binding_id,
            count,
            total,
            current_check,
        )
        self.current = record
        self.pairs += 1
        return record

    def _complete(self):
        need(self.current is None or self.current._drained, "final record was not drained")
        need(
            self.connection.execute("SELECT count(*) FROM attempts").fetchone()[0] == self.pairs,
            "orphan attempt",
        )
        need(
            self.connection.execute("SELECT count(*) FROM events").fetchone()[0] == self.sequence,
            "orphan event",
        )
        need(
            self.connection.execute("SELECT count(*) FROM chunks").fetchone()[0]
            == self.connection.execute("SELECT count(DISTINCT digest) FROM links").fetchone()[0],
            "orphan chunk",
        )
        need(
            key("ledger", [self.binding_id, self.previous, self.pairs, self.file_hash])
            == self.root,
            "sealed root mismatch",
        )


class _PrefetchedRows:
    def __init__(self, first, remainder):
        self.first = first
        self.remainder = remainder

    def fetchone(self):
        if self.first is not None:
            row = self.first
            self.first = None
            return row
        return self.remainder.fetchone()


@contextlib.contextmanager
def replay(directory, binding, quota, root):
    path = _safe_directory(directory)
    _validate_binding(binding)
    require(type(quota) is int and quota >= 8 * MIB and quota <= MAX_TOTAL, "invalid quota")
    require(valid_id(root), "invalid ledger root")
    database = path / "evidence.sqlite3"
    need(_regular_single_link(database), "ledger database unavailable")
    for suffix in ("-wal", "-shm"):
        need(not Path(str(database) + suffix).exists(), "sealed ledger sidecar exists")
    need(shutil.disk_usage(str(path)).free >= GIB, "free-space floor lost")
    uri = database.as_uri() + "?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True)
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA trusted_schema=OFF")
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        need(
            connection.execute("PRAGMA integrity_check").fetchone() == ("ok",),
            "integrity check failed",
        )
        need(
            connection.execute("PRAGMA foreign_key_check").fetchone() is None,
            "foreign-key check failed",
        )
        need(connection.execute("PRAGMA user_version").fetchone() == (3,), "wrong ledger version")
        binding_id = key("binding", [binding, quota])
        file_hash = _file_digest(database)
        records = _Records(connection, binding_id, quota, root, file_hash)
        yield records
        need(records.done, "replay context left before exhaustion")
    finally:
        connection.close()
