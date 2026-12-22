"""Single-writer, bounded-process generation and counterfactual task selection."""

import ast
import hashlib
import importlib
import json
import math
import multiprocessing
import sqlite3
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import contextmanager
from pathlib import Path

from .package import digest, raw

FAMILIES = ("systems", "data")
SPLITS = ("dev",) * 5 + ("validation", "confirmation", "test")


def proposals(n, cohort):
    """Rotate all 48 design cells once per block, before any outcomes are known."""
    if not 0 <= n <= 10_000_000:
        raise ValueError("invalid cohort size")
    for i in range(n):
        family = FAMILIES[i % 2]
        variant, level = (i // 6) % 8, 3 - (i // 2) % 3
        seed = int(digest([cohort, i])[:15], 16)
        yield dict(
            id=i, seed=seed, family=family, variant=variant, level=level, split=SPLITS[variant]
        )


def canonical(files):
    """Conservative syntactic diversity proxy, insensitive to local identifier spelling."""
    trees = []
    for src in files.values():
        tree = ast.parse(src)
        symbols = {}
        for node in ast.walk(tree):
            for field in ("id", "arg", "attr", "name", "asname"):
                old = getattr(node, field, None)
                if isinstance(old, str):
                    setattr(node, field, symbols.setdefault(old, str(len(symbols))))
        trees.append(ast.dump(tree))
    return digest(sorted(trees))


def cover(masks):
    """Greedy set cover with smallest case index breaking ties. Keep all release tests."""
    todo = {int(m): set(ids) for m, ids in masks.items() if int(m)}
    if not all(todo.values()):
        raise ValueError("unobserved defect")
    out = []
    while todo:
        counts = Counter(i for ids in todo.values() for i in ids)
        best = min(counts, key=lambda x: (-counts[x], x))
        out.append(best)
        todo = {m: ids for m, ids in todo.items() if best not in ids}
    return out


def reject(a, defects):
    reasons = list(a["reasons"])
    if not a["ok"] or a["compared"] <= 0:
        reasons.append("incomplete agreement")
    if len(set(defects)) < 2:
        reasons.append("single defect")
    if not a["interaction"]:
        reasons.append("no coupled witness")
    if set(a["witnesses"]) != set(defects):
        reasons.append("missing isolating case")
    masks = a["masks"]
    if (
        set(masks) != set(map(str, range(2 ** len(defects))))
        or masks.get("0")
        or not all(cases for key, cases in masks.items() if key != "0")
    ):
        reasons.append("incomplete repair discrimination")
    return reasons


def module(job):
    if (
        job["family"] not in FAMILIES
        or job["variant"] not in range(8)
        or job["split"] != SPLITS[job["variant"]]
    ):
        raise ValueError("unexpected domain or split")
    return importlib.import_module("." + job["family"], __package__)


def args(job):
    return (job["seed"], job["level"], job["variant"])


def evaluate(job):
    started = time.perf_counter()
    family = module(job)
    task = family.make(*args(job))
    audit = family.audit(*args(job))
    defects = task["defects"]
    reasons = reject(audit, defects)
    result = dict(
        status="excluded" if reasons else "eligible",
        reasons=reasons,
        audit=audit,
        algorithm=task["algorithm"],
        rules=task["rules"],
        defects=defects,
        semantic=digest([job["family"], task["algorithm"], task["rules"], sorted(defects)]),
        program=canonical(task["starter"]),
        public=digest([task["starter"], task["instruction"]]),
        composition=digest([job["family"], task["algorithm"], sorted(defects)]),
        version=digest(task),
        screening=[] if reasons else cover(audit["masks"]),
    )
    return job, result, time.perf_counter() - started


def parallel(jobs, workers):
    if type(workers) is not int or not 1 <= workers <= 64:
        raise ValueError("workers outside 1..64")
    src = iter(jobs)
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        pending = set()
        while True:
            while len(pending) < 2 * workers:
                task = next(src, None)
                if task is None:
                    break
                pending.add(pool.submit(evaluate, task))
            if not pending:
                return
            ready, pending = wait(pending, return_when=FIRST_COMPLETED)
            for item in ready:
                yield item.result()


def fingerprint():
    base = Path(__file__).parent
    return digest(
        {
            p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.rglob("*.py"))
            if p.relative_to(base).parts[0] in FAMILIES
            or p.name in ("engine.py", "harness.py", "package.py")
        }
    )


@contextmanager
def ledger(path, n, cohort):
    """Writes occur only in the parent. Each result is durable before more work is queued."""
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS run(id INTEGER PRIMARY KEY CHECK(id=1), config TEXT);
            CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY REFERENCES proposals(id),
                    body TEXT NOT NULL, seconds REAL NOT NULL, checksum TEXT NOT NULL);
        """)
        config = raw([n, cohort, fingerprint()])
        row = db.execute("SELECT config FROM run").fetchone()
        if row is None:
            with db:
                db.execute("INSERT INTO run VALUES(1,?)", (config,))
                db.executemany(
                    "INSERT INTO proposals VALUES(?,?)",
                    ((p["id"], raw(p)) for p in proposals(n, cohort)),
                )
        elif row[0] != config:
            raise ValueError("run contract changed")
        else:
            for (i, body), p in zip(
                db.execute("SELECT id,body FROM proposals ORDER BY id"),
                proposals(n, cohort),
                strict=True,
            ):
                if i != p["id"] or raw(p) != body:
                    raise ValueError("proposal drift")
            for i, body, elapsed, checksum in db.execute("SELECT * FROM audits"):
                if digest([i, body, elapsed]) != checksum:
                    raise ValueError("audit drift")
        yield db
    finally:
        db.close()


def queue(db, limit):
    for (body,) in db.execute(
        """SELECT p.body FROM proposals p LEFT JOIN audits a USING(id)
                        WHERE p.id<? AND a.id IS NULL ORDER BY p.id""",
        (limit,),
    ):
        yield json.loads(body)


def record(db, job, result, seconds):
    body = raw(result)
    seconds = float(seconds)
    i = job["id"]
    if (
        not math.isfinite(seconds)
        or seconds < 0
        or db.execute("SELECT body FROM proposals WHERE id=?", (i,)).fetchone() != (raw(job),)
    ):
        raise ValueError("invalid audit")
    with db:
        db.execute(
            "INSERT INTO audits VALUES (?,?,?,?)", (i, body, seconds, digest([i, body, seconds]))
        )


def outcomes(db, limit):
    rows = db.execute(
        """SELECT p.body,a.body,a.seconds FROM proposals p JOIN audits a USING(id)
                        WHERE p.id<? ORDER BY p.id""",
        (limit,),
    )
    return [dict(job=json.loads(p), result=json.loads(a), seconds=s) for p, a, s in rows]


def select(rows):
    """Select dev only. Never score holdouts when ranking development proposals."""
    if len({r["job"]["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate audit")
    ranked = sorted((dict(r) for r in rows), key=lambda r: (-r["job"]["level"], r["job"]["id"]))
    split_by_semantic = {}
    seen = set()
    chosen = {}
    for r in ranked:
        job, result = r["job"], r["result"]
        key = result["semantic"]
        family = job["family"]
        if split_by_semantic.setdefault(key, job["split"]) != job["split"]:
            raise ValueError("semantic lineage crossed splits")
        if result["status"] != "eligible":
            r["decision"] = "rejected"
        elif key in seen:
            r["decision"] = "duplicate"
        elif job["split"] != "dev":
            r["decision"] = "reserved"
        elif family in chosen:
            r["decision"] = "reserve"
        else:
            chosen[family] = r
            r["decision"] = "selected"
        if result["status"] == "eligible":
            seen.add(key)
    if set(chosen) != set(FAMILIES):
        raise ValueError("missing development candidate")
    return sorted(ranked, key=lambda r: r["job"]["id"]), [chosen[f] for f in FAMILIES]
