"""Local single-writer evidence. A lost call keeps its entire reservation."""

import base64
import json
import sqlite3
from contextlib import closing, contextmanager

from . import Reject, digest, key, need, require

CEILING = 25_000_000


@contextmanager
def open_db(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "h11.sqlite3"
    require(not path.is_symlink(), "invalid ledger")
    with closing(sqlite3.connect(path, isolation_level=None, timeout=20)) as db:
        path.chmod(0o600)
        db.executescript("""
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS records(
          edition TEXT, name TEXT, body BLOB NOT NULL, proof TEXT NOT NULL,
          PRIMARY KEY (edition,name));
        CREATE TABLE IF NOT EXISTS charges(
          edition TEXT, slot TEXT, reserved INTEGER NOT NULL, final INTEGER,
          PRIMARY KEY (edition,slot), CHECK(reserved>0 AND final BETWEEN 0 AND reserved));
        """)
        yield db


def _bytes(value):
    if isinstance(value, bytes):
        return {"$binary": base64.b64encode(value).decode()}
    raise TypeError("invalid evidence type")


def _restore(obj):
    if set(obj) == {"$binary"}:
        return base64.b64decode(obj["$binary"], validate=True)
    return obj


def put(db, edition, name, value):
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"), default=_bytes, allow_nan=False
    ).encode()
    proof = key("h11/record", [edition, name, digest(raw)])
    try:
        db.execute("INSERT INTO records VALUES (?,?,?,?)", (edition, name, raw, proof))
    except sqlite3.IntegrityError:
        raise Reject("record exists") from None
    return proof


def exists(db, edition, name):
    return (
        db.execute("SELECT 1 FROM records WHERE edition=? AND name=?", (edition, name)).fetchone()
        is not None
    )


def get(db, edition, name):
    row = db.execute(
        "SELECT body,proof FROM records WHERE edition=? AND name=?", (edition, name)
    ).fetchone()
    need(row is not None, "missing evidence")
    raw, proof = row
    require(proof == key("h11/record", [edition, name, digest(raw)]), "evidence drift")
    return json.loads(raw, object_hook=_restore)


def used(db, edition=None):
    sql = "SELECT COALESCE(SUM(COALESCE(final,reserved)),0) FROM charges"
    if edition is None:
        return db.execute(sql).fetchone()[0]
    return db.execute(sql + " WHERE edition=?", (edition,)).fetchone()[0]


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def reserve(db, edition, slot, amount, limit):
    require(
        type(limit) is int and type(amount) is int and 0 < amount <= limit <= CEILING,
        "budget bounds",
    )
    with write(db):
        require(
            not db.execute(
                "SELECT 1 FROM charges WHERE edition=? AND slot=?", (edition, slot)
            ).fetchone(),
            "draw reserved",
        )
        need(
            used(db, edition) + amount <= limit and used(db) + amount <= CEILING, "budget exhausted"
        )
        db.execute("INSERT INTO charges VALUES (?,?,?,NULL)", (edition, slot, amount))


def settle(db, edition, slot, result):
    amount = result["cost_micros"]
    with write(db):
        row = db.execute(
            "SELECT reserved FROM charges WHERE edition=? AND slot=? AND final IS NULL",
            (edition, slot),
        ).fetchone()
        require(row and type(amount) is int and 0 <= amount <= row[0], "invalid settlement")
        put(db, edition, "attempt/" + slot, result)
        db.execute("UPDATE charges SET final=? WHERE edition=? AND slot=?", (amount, edition, slot))
