"""Disposable, local synthetic service workload against the real V11 SQLite journal."""

import hashlib
import json
import math
import os
import platform
import sqlite3
import tempfile
import time
import tracemalloc
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier

from ..core import ROOT, digest, raw
from .journal import Journal, Worker


def _require(ok, message):
    if not ok:
        raise RuntimeError(message)


class FencedJournal(Journal):
    """Opt-in local recovery for new runs. Never creates an attempt during recovery."""

    def fail(self, aid, error):
        if not isinstance(error, str) or not error:
            raise ValueError("missing failure class")
        with self._transaction():
            self._active(aid, ("leased", "executing"))
            self._lose(aid, error, time.time())

    def recover(self, name, cfg, limit=1):
        """Reconcile one known job with its manifest under a single writer lock."""
        config = raw(cfg)
        with self._transaction():
            job = self._job(name)
            if not job or config != job["config"] or limit != job["lim"]:
                raise ValueError("job identity drift")
            count, aid, state = job["count"], job["current"], job["state"]
            if not 0 <= count <= limit <= 3 or (state == "queued") != (count == 0):
                raise ValueError("job count drift")
            expected = [digest([name, config, i + 1]) for i in range(count)]
            attempts = {
                row["id"]: row
                for row in self.db.execute("SELECT * FROM attempts WHERE name=? LIMIT 4", (name,))
            }
            if set(attempts) != set(expected) or aid != (expected[-1] if count else None):
                raise ValueError("attempt history drift")
            for key in expected if state in ("retryable", "dead") else expected[:-1]:
                r = attempts[key]
                if not r["error"] or r["finished"] is None or r["result"] or r["seal"]:
                    raise ValueError("missing failure")
            if state == "queued":
                return state
            if state in ("retryable", "dead"):
                if (state == "dead") != (count == limit):
                    raise ValueError("attempt budget drift")
                return state
            r = attempts[aid]
            if r["error"] is not None or (r["started"] is None) != (state == "leased"):
                raise ValueError("attempt state drift")
            if state in ("graded", "committed"):
                if r["finished"] is None:
                    raise ValueError("unfinished grade")
                self._verify(self._active(aid, (state,), False))
                if state == "graded":
                    self.db.execute("UPDATE jobs SET state='committed' WHERE current=?", (aid,))
                return "committed"
            if state not in ("leased", "executing") or any(
                r[k] is not None for k in ("result", "finished", "seal")
            ):
                raise ValueError("inconsistent active lease")
            now = time.time()
            if r["expires"] <= now:
                self._lose(aid, "lease_expired", now)
            return self.state(name)


def _job(index):
    # Fixed mixture independent of completion order. Service times are milliseconds.
    delay = 40 if index % 50 == 0 else 6 if index % 10 == 0 else 1
    return dict(schema="synthetic-v1", index=index, seed=(17, 29, 43)[index % 3], delay=delay)


def _service(job):
    start = time.perf_counter()
    time.sleep(job["delay"] / 1000)
    return start, time.perf_counter(), {"synthetic": digest(job)}


def _percentiles(values):
    data = sorted(values)
    return {f"p{p}": data[math.ceil(len(data) * p / 100) - 1] for p in (50, 95, 99)}


def _check_db(q):
    _require(q.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite integrity")
    _require(q.db.execute("PRAGMA foreign_key_check").fetchone() is None, "orphaned row")


def _audit(path, count):
    by_seed = Counter()
    with Journal(path) as q:
        _check_db(q)
        jobs = q.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        attempts = q.db.execute("SELECT count(*) FROM attempts").fetchone()[0]
        _require(jobs == attempts == count, "load census")
        for i in range(count):
            name, cfg = str(i), _job(i)
            row = q.db.execute("SELECT * FROM jobs WHERE name=?", (name,)).fetchone()
            _require(row["config"] == raw(cfg) and row["count"] == row["lim"] == 1, "job drift")
            _require(row["current"] == digest([name, raw(cfg), 1]), "attempt drift")
            _require(q.get(name) == {"synthetic": digest(cfg)}, "receipt mismatch")
            by_seed[str(cfg["seed"])] += 1
        return attempts, dict(by_seed)


def measure(out: Path, workers: int, count: int):
    """One writer, bounded ready deque and at most one outstanding future per worker."""
    if (
        type(workers) is not int
        or workers not in (1, 2, 4)
        or type(count) is not int
        or not 1 <= count <= 20_000
    ):
        raise ValueError("unbounded load")
    path = out / f"w{workers}.sqlite"
    path.touch(exist_ok=False)
    timings = {k: [] for k in ("queue", "service", "writer_wait", "grade", "commit", "total")}
    pending, active = deque(), {}
    peak_pending = peak_active = pressure = issued = completed = 0
    clock = time.perf_counter
    with (
        path.with_suffix(".jsonl").open("x", encoding="utf8") as log,
        FencedJournal(path) as q,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        _require(q.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal", "WAL disabled")
        _require(q.db.execute("PRAGMA synchronous").fetchone()[0] == 2, "FULL disabled")
        begin = clock()
        cpu = time.process_time()
        while completed < count:
            while issued < count and len(pending) < 2 * workers:
                admitted = clock()
                job = _job(issued)
                q.queue(str(issued), job)
                pending.append((job, admitted))
                issued += 1
            peak_pending = max(peak_pending, len(pending))
            if issued < count:
                pressure += 1
            while pending and len(active) < workers:
                job, admitted = pending.popleft()
                aid = q.take(str(job["index"]))
                _require(aid, "unexpected duplicate")
                q.start(aid)
                active[pool.submit(_service, job)] = (job, admitted, aid)
            peak_active = max(peak_active, len(active))
            done, _ = wait(active, timeout=10, return_when=FIRST_COMPLETED)
            _require(done, "synthetic service stalled")
            for future in done:
                job, admitted, aid = active.pop(future)
                start, end, result = future.result()
                received = clock()
                q.grade(aid, result)
                graded = clock()
                q.commit(aid)
                committed = clock()
                sample = dict(job=job, attempt=aid)
                for metric, seconds in (
                    ("queue", start - admitted),
                    ("service", end - start),
                    ("writer_wait", received - end),
                    ("grade", graded - received),
                    ("commit", committed - graded),
                    ("total", committed - admitted),
                ):
                    sample[f"{metric}_ms"] = seconds * 1000
                    timings[metric].append(seconds * 1000)
                log.write(raw(sample) + "\n")
                completed += 1
        elapsed = clock() - begin
        cpu = time.process_time() - cpu
    attempts, seeds = _audit(path, count)
    return dict(
        workers=workers,
        peak_pending=peak_pending,
        peak_active=peak_active,
        backpressure=pressure,
        committed=completed,
        attempts=attempts,
        synthetic_committed_by_seed=seeds,
        seconds=elapsed,
        cpu_seconds=cpu,
        db_bytes=path.stat().st_size,
        jobs_per_second=completed / elapsed,
        ms={name: _percentiles(samples) for name, samples in timings.items()},
    )


CHECKPOINTS = ("queue", "take", "start", "beat", "grade", "commit", "fail", "reap", "partial")


def _hold_for_disconnect(pipe, path):
    """One isolated child, one job per boundary. Hold a partial write open at teardown."""
    with FencedJournal(path) as q:
        for name in CHECKPOINTS:
            q.queue(name, {"case": name}, limit=1 if name == "reap" else 2)
            if name == "queue":
                continue
            if name == "reap":
                q.take(name, now=1, ttl=1)
                _require(q.reap(now=2) == 1, "reap")
                continue
            aid = q.take(name, ttl=120)
            if name == "take":
                continue
            q.start(aid)
            if name == "start":
                continue
            q.beat(aid, ttl=240)
            if name == "beat":
                continue
            if name == "fail":
                q.fail(aid, "synthetic_service_error")
                continue
            if name == "partial":
                q.db.execute("BEGIN IMMEDIATE")
                q.db.execute("UPDATE attempts SET result='incomplete' WHERE id=?", (aid,))
                break
            q.grade(aid, {"receipt": name})
            if name == "commit":
                q.commit(aid)
        pipe.send("ready")
        time.sleep(30)


def _restart(path):
    with Worker(_hold_for_disconnect, (path,), timeout=15) as child:
        _require(child.proc.is_alive(), "unexpected process exit")
    _require(not child.proc.is_alive(), "orphan")
    with FencedJournal(path) as q:
        _check_db(q)
        # Jump only the reaper's explicit test clock. Do not change the system clock.
        last = q.db.execute("SELECT max(expires) FROM attempts").fetchone()[0]
        _require(q.reap(now=last) == 4 and q.reap(now=last) == 0, "lost lease")
        states = {}
        for name in CHECKPOINTS:
            cfg = {"case": name}
            limit = 1 if name == "reap" else 2
            previous = q.db.execute("SELECT current FROM jobs WHERE name=?", (name,)).fetchone()[0]
            states[name] = q.recover(name, cfg, limit)
            if states[name] == "dead":
                _require(name == "reap" and not q.take(name), "unexpected dead job")
                continue
            if states[name] != "committed":
                aid = q.take(name)
                _require(aid and aid != previous, "missing fresh lease")
                q.start(aid)
                if previous:
                    for action, args in (
                        (q.start, ()),
                        (q.beat, ()),
                        (q.fail, ("late",)),
                        (q.grade, ({"late": True},)),
                        (q.commit, ()),
                    ):
                        try:
                            action(previous, *args)
                        except ValueError:
                            continue
                        raise RuntimeError("stale attempt accepted")
                q.grade(aid, {"receipt": name})
                q.commit(aid)
            _require(q.recover(name, cfg, limit) == "committed", "lost commit")
            _require(q.get(name) == {"receipt": name} and not q.take(name), "duplicate result")
        return states


def _duplicate_claims(path):
    barrier = Barrier(4)

    def claim():
        with FencedJournal(path) as q:
            barrier.wait(timeout=10)
            q.queue("race", {"case": "race"})
            return q.take("race")

    with ThreadPoolExecutor(max_workers=4) as pool:
        contenders = [pool.submit(claim) for _ in range(4)]
        winners = [aid for f in contenders if (aid := f.result())]
    _require(len(winners) == 1, "concurrent claims")
    with FencedJournal(path) as q:
        q.start(winners[0])
        q.grade(winners[0], {"winner": True})
        q.commit(winners[0])
        q.commit(winners[0])
        _require(q.get("race") == {"winner": True}, "duplicate acknowledgement")
    return len(winners)


def _storage_fault(path):
    # Exercise SQLite's real FULL error without filling the filesystem.
    data = {"synthetic": "x" * 131072}
    cfg = {"case": "disk", "payload": digest(data)}
    with FencedJournal(path) as q:
        q.queue("disk", cfg)
        aid = q.take("disk")
        q.start(aid)
        pages = q.db.execute("PRAGMA page_count").fetchone()[0]
        q.db.execute(f"PRAGMA max_page_count={pages}")
        try:
            q.grade(aid, data)
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_FULL:
                raise
            code = exc.sqlite_errorname
        else:
            raise RuntimeError("missing disk limit fault")
    with FencedJournal(path) as q:
        _require(q.recover("disk", cfg) == "executing", "partial result after FULL")
        q.grade(aid, data)
        q.commit(aid)
        _require(q.get("disk") == data, "lost in-memory receipt")
    return code


def _unavailable(pipe):
    pipe.send("ready")
    if pipe.recv() == "hang":
        time.sleep(10)
    pipe.close()


def _outage(path, case):
    timeout = 0.1 if case == "hang" else 3
    with FencedJournal(path) as q, Worker(_unavailable, (), timeout=15) as child:
        q.queue(case, {"case": case})
        aid = q.take(case)
        q.start(aid)
        start = time.perf_counter()
        try:
            child.call(case, timeout)
        except (EOFError, TimeoutError) as exc:
            elapsed = time.perf_counter() - start
            error = type(exc).__name__
            q.fail(aid, error)
        else:
            raise RuntimeError("unexpected service reply")
        _require(q.state(case) == "dead" and not q.take(case), "outage retry")
        _require(error == ("TimeoutError" if case == "hang" else "EOFError"), "outage type")
        return dict(
            error=error,
            elapsed_ms=elapsed * 1000,
            timeout_ms=timeout * 1000,
            alive_after=child.proc.is_alive(),
        )


def faults(out: Path):
    path = out / "faults.sqlite"
    path.touch(exist_ok=False)
    states = _restart(path)
    winners = _duplicate_claims(path)
    storage = _storage_fault(path)
    outages = {name: _outage(path, name) for name in ("drop", "hang")}
    with FencedJournal(path) as q:
        _check_db(q)
        counts = dict(q.db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
        errors = dict(
            q.db.execute(
                "SELECT error,count(*) FROM attempts WHERE error IS NOT NULL GROUP BY error"
            )
        )
        total = q.db.execute("SELECT count(*) FROM attempts").fetchone()[0]
        _require(counts == {"committed": 10, "dead": 3} and total == 18, "fault census")
    return dict(
        on_restart=states,
        claim_winners=winners,
        storage_error=storage,
        outages=outages,
        jobs=counts,
        errors=errors,
        attempts=total,
    )


def _sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(root=ROOT / "v11/load", count=6750):
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="run-", dir=root))
    started = datetime.now(UTC).isoformat()
    incidents = faults(out)
    tracing = tracemalloc.is_tracing()
    if not tracing:
        tracemalloc.start()
    try:
        runs = [measure(out, workers, count) for workers in (1, 2, 4)]
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        if not tracing:
            tracemalloc.stop()
    slo = dict(
        zero_lost_or_duplicate=all(r["attempts"] == r["committed"] == count for r in runs),
        commit_p99_under_100ms=all(r["ms"]["commit"]["p99"] < 100 for r in runs),
        total_p99_under_1s=all(r["ms"]["total"]["p99"] < 1000 for r in runs),
        hang_returned_under_4100ms=incidents["outages"]["hang"]["elapsed_ms"] < 4100,
        no_surviving_workers=all(not v["alive_after"] for v in incidents["outages"].values()),
    )
    source = Path(__file__)
    report = dict(
        synthetic_service=True,
        paid_calls=0,
        started=started,
        finished=datetime.now(UTC).isoformat(),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        os=platform.platform(),
        arch=platform.machine(),
        logical_cpus=os.cpu_count(),
        python_traced_peak_bytes=peak,
        load=runs,
        faults=incidents,
        slo=slo,
        sha256={p.name: _sha(p) for p in (source, source.with_name("journal.py"), *out.iterdir())},
    )
    with (out / "report.json").open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    _require(all(slo.values()), f"local objective missed, inspect {out}")
    return out


if __name__ == "__main__":
    print(run())
