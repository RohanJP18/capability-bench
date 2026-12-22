"""Versioned claims guard interrupted model turns and prevent duplicate samples."""

import json
import sqlite3
import time
from contextlib import AbstractContextManager

from .core import ROOT, digest, raw


class Ledger(AbstractContextManager):
    def __init__(self, root=ROOT):
        root.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(root / "jobs.sqlite", timeout=90)
        self.db.execute("pragma journal_mode=wal")
        self.db.execute("""CREATE TABLE IF NOT EXISTS runs(
        name TEXT PRIMARY KEY,config TEXT NOT NULL,started REAL NOT NULL,
        result TEXT,finished REAL,seal TEXT)""")

    def __exit__(self, *exc):
        self.db.close()

    def start(self, name, config):
        with self.db:
            try:
                self.db.execute(
                    "INSERT INTO runs VALUES (?,?,?,NULL,NULL,NULL)",
                    (name, raw(config), time.time()),
                )
            except sqlite3.IntegrityError as e:
                raise ValueError("duplicate or incomplete job") from e

    def finish(self, name, result):
        payload = raw(result)
        with self.db:
            config = self.db.execute("SELECT config FROM runs WHERE name=?", (name,)).fetchone()
            if (
                not config
                or self.db.execute(
                    "UPDATE runs SET result=?,finished=?,seal=? WHERE name=? AND result IS NULL",
                    (payload, time.time(), digest([name, config[0], payload]), name),
                ).rowcount
                != 1
            ):
                raise ValueError("no unfinished claim")

    def get(self, name):
        row = self.db.execute(
            "SELECT config,result,seal FROM runs WHERE name=?", (name,)
        ).fetchone()
        if not row:
            return None
        if row[1] is None or digest([name, *row[:2]]) != row[2]:
            raise ValueError("partial or corrupt " + name)
        return json.loads(row[1])

    def group(self, prefix):
        for (n,) in self.db.execute(
            "SELECT name FROM runs WHERE name LIKE ? ORDER BY name", (prefix + "%",)
        ):
            yield n, self.get(n)
