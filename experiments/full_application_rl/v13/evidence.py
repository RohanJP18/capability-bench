"""Single-writer discovery ledger. The final lock is the local visibility marker."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .records import canonical, digest


def encode(x):
    return canonical(x)


def _write(path, content):
    temp = path.with_suffix(path.suffix + ".stage")
    with temp.open("xb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def fingerprint():
    base = Path(__file__).resolve().parents[3]
    folders = [
        Path(__file__).parent,
        base / "tests/full_application_rl/v13",
        base / "specs/008-production-repair/generation-v1",
    ]
    paths = [
        p
        for d in folders
        for p in d.iterdir()
        if p.suffix in (".py", ".md") and p.name != "review.md"
    ]
    paths.extend(
        base / "specs/008-production-repair" / (name + ".md")
        for name in ("spec", "contracts", "checklist", "plan", "tasks")
    )
    paths.extend(
        base / "experiments/full_application_rl/v12" / s for s in ["sandbox.py", "sources.py"]
    )
    return {
        p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(paths)
    }


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Journal:
    """Create once, durable attempts even if a later operation or process dies."""

    def __init__(self, run):
        self.run = Path(run)

    def __enter__(self):
        self.run.mkdir(exist_ok=False, parents=True)
        self.db = sqlite3.connect(self.run / "evidence.sqlite3")
        if self.db.execute("pragma journal_mode=WAL").fetchone()[0] != "wal":
            self.db.close()
            raise RuntimeError("WAL unavailable")
        self.db.execute("pragma synchronous=FULL")
        self.db.execute("CREATE TABLE objects(id TEXT PRIMARY KEY,body TEXT NOT NULL)")
        self.db.execute(
            "CREATE TABLE attempts(seq INTEGER PRIMARY KEY,k TEXT,phase TEXT,payload TEXT,"
            " UNIQUE(k,phase))"
        )
        return self

    def __call__(self, phase, key, data):
        identity = digest(data)
        with self.db as db:
            present = db.execute(
                "select 1 from attempts where k=? and phase='begin'", (key,)
            ).fetchone()
            if phase not in ("begin", "observed") or (phase == "observed") != bool(present):
                raise ValueError("unbound attempt")
            db.execute("INSERT OR IGNORE INTO objects VALUES(?,?)", (identity, encode(data)))
            db.execute(
                "INSERT INTO attempts(k,phase,payload) VALUES(?,?,?)", (key, phase, identity)
            )

    def __exit__(self, *args):
        self.db.close()


def inspect_attempts(run, *, inputs=None):
    path = (Path(run) / "evidence.sqlite3").resolve()
    # An unfinished run may still have committed frames in WAL.
    mode = "?mode=ro" if not (path.parent / "manifest.json").is_file() else "?mode=ro&immutable=1"
    with closing(sqlite3.connect(path.as_uri() + mode, uri=True)) as db:
        out = {}
        for key, phase, h, body in db.execute(
            "SELECT k,phase,payload,body FROM attempts LEFT JOIN objects ON id=payload ORDER BY seq"
        ):
            item = json.loads(body) if body else None
            if not body or encode(item) != body or digest(item) != h:
                raise ValueError("invalid attempt payload")
            if phase == "begin" and key not in out:
                if inputs is not None and (key not in inputs or digest(inputs[key]) != h):
                    raise ValueError("attempt input drift")
                out[key] = (key, "unknown", None)
            elif phase == "observed" and key in out and out[key][1] == "unknown":
                out[key] = (key, "observed", item)
            else:
                raise ValueError("attempt order")
    if inputs is not None and set(inputs) != set(out):
        raise ValueError("missing attempt")
    return list(out.values())


def record(run, events, summary, journal=None):
    run = Path(run)
    if journal is None:
        run.mkdir(exist_ok=False, parents=True)
    elif journal.run != run or (run / "manifest.json").exists():
        raise ValueError("journal identity")
    previous = "0" * 64
    names = set()
    with closing(sqlite3.connect(run / "evidence.sqlite3")) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL unavailable")
        db.execute("PRAGMA synchronous=FULL")
        db.execute(
            "CREATE TABLE evidence(seq INTEGER PRIMARY KEY,name TEXT UNIQUE,body TEXT,hash TEXT)"
        )
        db.execute("CREATE TABLE summary(body TEXT NOT NULL)")
        with db:
            for seq, (name, value) in enumerate(events, 1):
                if not isinstance(name, str) or not name or name in names:
                    raise ValueError("invalid or repeated event")
                names.add(name)
                previous = digest([previous, seq, name, value])
                db.execute(
                    "INSERT INTO evidence VALUES(?,?,?,?)", (seq, name, encode(value), previous)
                )
            db.execute("INSERT INTO summary VALUES(?)", (encode(summary),))
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    _write(run / "report.json", (encode(summary) + "\n").encode())
    lock = {
        "chain": previous,
        "database": file_hash(run / "evidence.sqlite3"),
        "events": len(names),
        "report": digest(summary),
        "files": fingerprint(),
        "version": "pr13.gen.1",
        "scope": "discovery",
    }
    _write(run / "manifest.json", (encode(lock) + "\n").encode())
    return digest(lock)


def read(run):
    run = Path(run)
    url = (run / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1"
    lock = json.loads((run / "manifest.json").read_bytes())
    previous = "0" * 64
    out = []
    with closing(sqlite3.connect(url, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("ledger corruption")
        for seq, name, body, h in db.execute("SELECT * FROM evidence ORDER BY seq"):
            value = json.loads(body)
            if (
                seq != len(out) + 1
                or encode(value) != body
                or digest([previous, seq, name, value]) != h
            ):
                raise ValueError("chain mismatch")
            previous = h
            out.append((name, value))
        rows = db.execute("SELECT body FROM summary").fetchall()
    if previous != lock["chain"] or len(out) != lock["events"] or len(rows) != 1:
        raise ValueError("incomplete evidence")
    report = rows[0][0]
    if (
        encode(json.loads(report)) != report
        or digest(json.loads(report)) != lock["report"]
        or (run / "report.json").read_bytes() != (report + "\n").encode()
    ):
        raise ValueError("report divergence")
    return out
