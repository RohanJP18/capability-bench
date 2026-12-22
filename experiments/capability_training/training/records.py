"""Atomic ledger for model runs. Never treat a partial run as a fresh independent sample."""

import json
import sqlite3
import time
from contextlib import AbstractContextManager

from experiments.coding_rl_v2.package import digest, raw

from ..pilot import ROOT


class Study(AbstractContextManager):
    def __init__(self, root=ROOT):
        self.db = sqlite3.connect(root / "study.sqlite", timeout=60)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS jobs(
             name TEXT PRIMARY KEY, config TEXT NOT NULL,started REAL,completed REAL,
             result TEXT,hash TEXT)""")

    def __exit__(self, *exc):
        self.db.close()

    def claim(self, name, config):
        try:
            with self.db:
                self.db.execute(
                    "INSERT INTO jobs VALUES(?,?,?,NULL,NULL,NULL)",
                    (name, raw(config), time.time()),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("existing job, including unfinished attempts") from exc

    def commit(self, name, res):
        payload = raw(res)
        with self.db:
            prev = self.db.execute(
                "SELECT config FROM jobs WHERE name=? AND result IS NULL", (name,)
            ).fetchone()
            if not prev:
                raise ValueError("no pending job")
            n = self.db.execute(
                "UPDATE jobs SET result=?,hash=?,completed=? WHERE name=? AND result IS NULL",
                (payload, digest([name, prev[0], payload]), time.time(), name),
            ).rowcount
            if n != 1:
                raise ValueError("no claim")

    def done(self, name):
        return (
            self.db.execute(
                "SELECT completed FROM jobs WHERE name=? AND completed IS NOT NULL", (name,)
            ).fetchone()
            is not None
        )

    def read(self, name):
        row = self.db.execute(
            "SELECT config,result,hash FROM jobs WHERE name=?", (name,)
        ).fetchone()
        if not row or row[1] is None or digest([name, row[0], row[1]]) != row[2]:
            raise ValueError("missing or altered " + name)
        return json.loads(row[1])
