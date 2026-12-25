"""One writer, offline re-derivation and bounded resource admission."""

import os
import platform
import secrets
import shutil
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

from .. import benchmark, evidence
from .sources import decode, encode, key, regular, require, sha

M = 1 << 20
ZERO = "0" * 64


class Incomplete(Exception):
    """Prerequisite or completion evidence unavailable."""


def reserve(used, pending, free):
    require(all(type(n) is int and n >= 0 for n in (used, pending, free)))
    if used + pending + 17 * M > 8192 * M or free - pending - 16 * M < 1024 * M:
        raise Incomplete("disk resource gate")
    return 16 * M


def pack(n, scored=False):
    require(type(n) is int and 0 <= n <= 32)
    limit = 1 if scored else min(32, (600 - 60) // 90)
    return [min(n - i, limit) for i in range(0, n, limit)]


def producer():
    root = Path(__file__).resolve().parents[4]
    paths = evidence.fingerprint()
    for d in (
        Path(__file__).parent,
        root / "tests/full_application_rl/v13/local_generation",
        root / "specs/008-production-repair/local-generation-v1",
    ):
        for p in sorted(d.iterdir()):
            if p.suffix in {".py", ".md"} and p.name != "review.md":
                paths[p.resolve().relative_to(root).as_posix()] = sha(p.read_bytes())
    from .runtime import WHEELS, sandbox

    return dict(
        files=paths,
        python=sys.version,
        sqlite=sqlite3.sqlite_version,
        host=platform.platform(),
        wheels=WHEELS,
        base=sandbox.BASE,
    )


def write(path, data):
    raw = encode(data)
    require(len(raw) <= 16 * M)
    if path.name != "manifest.json":
        _sync_bytes(path, raw)
        return
    # Publish the final name once, only after sync. Retain any failed attempt.
    if path.exists():
        raise FileExistsError(path)
    pending = path.with_name(".manifest-" + secrets.token_hex(16) + ".pending")
    _sync_bytes(pending, raw)
    if os.name == "nt":
        # On Windows rename fails on a concurrent destination.
        pending.rename(path)
    else:
        # POSIX rename can clobber another writer's manifest. Link exclusively.
        os.link(pending, path)
        pending.unlink()
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _sync_bytes(path, raw):
    with path.open("xb") as f:
        require(f.write(raw) == len(raw))
        f.flush()
        os.fsync(f.fileno())


def read(path):
    require(regular(path).is_file() and path.stat().st_size <= 16 * M and path.stat().st_nlink == 1)
    return decode(path.read_bytes())


def artifacts(root):
    files = {}
    for f in regular(root).iterdir():
        require(regular(f).is_file() and f.stat().st_nlink == 1)
        if f.name != "manifest.json":
            files[f.name] = evidence.file_hash(f)
    return files


def chain(conn, run):
    tip = ZERO
    pending = {}
    used = set()
    for idx, row in enumerate(conn.execute("SELECT * FROM events ORDER BY seq"), 1):
        seq, kind, job, text, h = row
        body = decode(text.encode())
        require(idx == seq and h == key("event", [tip, seq, kind, job, body]), "event chain")
        tip = h
        if kind == "intent":
            require(job == key("job", [run, body]) and job not in used and not pending)
            used.add(job)
            pending[job] = body
        else:
            require(kind == "result" and job in pending)
            require(body["status"] in ("observed", "infra", "rejected", "quarantine"))
            yield pending.pop(job), body
    if pending:
        raise Incomplete("unresolved intent")


PILOT_LOCKS = {
    "baseline-pilot-01": "53196724aedaf0d17adf9eec41017b9ab2d92ed8d524978a253baf8c387bbc32",
    "trace-pilot-02": "4afe430af2ea176979d7412927fd293599679888b325d40cfe3f00b4cdb5f951",
    "history-open-01": "ab7c67fa2ca5b91eb615fe5864cb993b31219446acb590d3c2ee285a17692bb1",
    "history-overlays-01": "2163f5ea954446531b5843f8049adbc86e975e1ff4a8c9297eefce01b9cdcd6f",
    "history-replay-02": "f4a31e43f47486a1743c8ac3f144c2cd498b2bfbf5bf5195addbd82fa7b1aeba",
    "discovery-screen-01": "735114daa16ff79cc3a6d8adb134c69cc8772d00aafdb086078317b5d044fc35",
    "open-controls-01": "1954f3c31772898cb8f45eebb13fc1aa93f765e69f8ad04ae7922640434390fc",
    "worker-pairs-01": "18ccae778903e1de0dacb8bad07d94d313a76cbf1609f04453d8a13c1cec5e70",
}


def derive(conn, plan, run, *, archived=None):
    if "schema" not in plan and plan.get("profile") != "test-only":
        if "profile" in plan or "operations" in plan:
            require(
                archived is not None
                and plan.get("profile") == "discovery"
                and PILOT_LOCKS.get(plan.get("study")) == archived,
                "unbound legacy study",
            )
        else:
            require(set(plan) == {"study"}, "unrecognized ledger")
    counts = Counter()
    semantic = []
    summary = {}
    if "schema" in plan:
        from .__main__ import validate_plan

        validate_plan(plan, key("input", plan), "discovery")
        complete_plan(conn, plan, run)
    # One immutable pilot predates semantic/physical separation. Bind the
    # old projection to its original producer and non-CLI record type.
    legacy = (
        "schema" not in plan
        and plan.get("profile") == "discovery"
        and plan.get("study") == "worker-pairs-01"
        and key("producer", plan.get("producer"))
        == "157261ccd33950d6b93b83c4aa843d65e839585630e9842178901677d51fa187"
    )
    events = chain(conn, run)
    for n, (request, body) in enumerate(events):
        op = request["op"]
        payload = body["payload"]
        counts[op + "/" + body["status"]] += 1
        if n == 0:
            require(op == "start" and request["params"] == plan and payload == run)
        if op == "summary":
            summary = payload
        if op == "native" and body["status"] == "observed":
            from .runtime import validate

            require(request["params"] == payload["request"])
            data = payload["data"]
            if plan.get("schema") == "lg1" and data.get("error"):
                from .runtime import collection

                collection(payload)
                semantic.append(
                    key("collection", [payload["request"]["variant"], data["code"], data["error"]])
                )
                continue
            validate(payload)
            semantic.append(
                key(
                    "native-outcome",
                    [
                        payload["request"]["variant"],
                        data["nodes"],
                        data["rows"],
                        data["imports"],
                        data["trace"],
                    ],
                )
            )
        elif op == "cpu" and not legacy:
            semantic.append(key("cpu", [v[0] for v in payload]))
        elif op not in {"start", "capacity", "summary"} and (op != "timing" or legacy):
            semantic.append(key("observation", [op, body["status"], payload]))
    require(counts["start/observed"] == 1)
    return dict(
        counts=dict(counts),
        outcomes=key("semantic", semantic),
        summary=summary,
        production="BLOCKED",
        qualification="HOLD",
        paid_calls=0,
    )


class Ledger:
    def __init__(self, root, plan):
        self.root = Path(root)
        self.root.mkdir(exist_ok=False, parents=True)
        reserve(0, 0, shutil.disk_usage(root).free)
        self.plan = plan
        write(self.root / "input.json", plan)
        self.run = key("study", [plan, secrets.token_hex(16), self.root.name])
        self.conn = sqlite3.connect(self.root / "evidence.sqlite3", isolation_level=None)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.execute(
            "CREATE TABLE events(seq INTEGER PRIMARY KEY,kind TEXT,job TEXT,"
            "body TEXT,hash TEXT UNIQUE,UNIQUE(kind,job))"
        )
        self.seq = 0
        self.tip = ZERO
        self.pending = None
        self.end(self.intent("start", plan), self.run)

    def _append(self, kind, job, body):
        seq = self.seq + 1
        raw = encode(body)
        require(len(raw) <= 16 * M)
        # Reserve space for database pages, WAL frames, checkpoint and per-row indices.
        # Count the full pending result before recording a dispatchable intent.
        logical = len(raw) + (16 * M if kind == "intent" else 0)
        physical = 3 * logical + M
        self._admit(physical)
        h = key("event", [self.tip, seq, kind, job, body])
        self.conn.execute("INSERT INTO events VALUES(?,?,?,?,?)", (seq, kind, job, raw.decode(), h))
        self.seq = seq
        self.tip = h

    def _admit(self, additional):
        used = sum(p.stat().st_size for p in self.root.iterdir())
        if (
            used + additional > 8192 * M
            or shutil.disk_usage(self.root).free - additional < 1024 * M
        ):
            raise Incomplete("physical disk limit")

    def intent(self, op, params):
        require(self.pending is None)
        used = sum(p.stat().st_size for p in self.root.iterdir())
        reserve(used, 0, shutil.disk_usage(self.root).free)
        body = dict(op=op, params=params, nonce=secrets.token_hex(16))
        job = key("job", [self.run, body])
        self._append("intent", job, body)
        self.pending = job
        self._admit(49 * M)
        self.start = time.perf_counter_ns()
        return job

    def end(self, job, payload, status="observed"):
        require(self.pending == job and job is not None)
        elapsed = time.perf_counter_ns() - self.start
        self._append("result", job, dict(status=status, payload=payload, ns=elapsed))
        self.pending = None
        return time.perf_counter_ns() - self.start

    def seal(self):
        require(self.pending is None)
        report = derive(self.conn, self.plan, self.run)
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        require(self.conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        self.close()
        self._admit(len(encode(report)) + M)
        write(self.root / "report.json", report)
        manifest = dict(run=self.run, files=artifacts(self.root), tip=self.tip)
        write(self.root / "manifest.json", manifest)
        return key("release", manifest)

    def close(self):
        if self.conn:
            self.conn.close()
        self.conn = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _recover(db):
    """Inspect a stable copy including committed WAL frames. Never resume a dispatch."""
    import tempfile

    wal = regular(db.with_name(db.name + "-wal"))
    paths = [db] + ([wal] if wal.exists() else [])
    require(all(p.is_file() and p.stat().st_nlink == 1 for p in paths))
    n = sum(p.stat().st_size for p in paths)
    if n > 8192 * M or shutil.disk_usage(db.parent).free < 1024 * M + 3 * n + M:
        raise Incomplete("recovery disk gate")
    before = {p: evidence.file_hash(p) for p in paths}
    with tempfile.TemporaryDirectory(dir=db.parent.parent) as scratch:
        for p, h in before.items():
            target = Path(scratch) / p.name
            shutil.copyfile(p, target)
            require(evidence.file_hash(target) == h == evidence.file_hash(p))
        require(wal.exists() == (wal in before))
        con = sqlite3.connect(Path(scratch) / db.name)
        try:
            require(con.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
            row = con.execute("SELECT body FROM events WHERE seq=2").fetchone()
            if row:
                for _ in chain(con, decode(row[0].encode())["payload"]):
                    pass
        except sqlite3.Error as err:
            raise Incomplete("unreadable recovery") from err
        finally:
            con.close()
    raise Incomplete("unpublished")


def verify(root, lock, *, pilot=False):
    root = regular(Path(root))
    if not root.exists():
        raise Incomplete("missing run")
    plan = read(root / "input.json")
    manifest = root / "manifest.json"
    db = regular(root / "evidence.sqlite3")
    if not db.exists():
        raise Incomplete("missing ledger")
    sealed = manifest.exists()
    if sealed:
        m = read(manifest)
        require(key("release", m) == lock and artifacts(root) == m["files"], "release mismatch")
        require(set(m["files"]) == {"input.json", "report.json", "evidence.sqlite3"})
    if not sealed:
        _recover(db)
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        require(con.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        report = derive(con, plan, m["run"], archived=lock if pilot else None)
        require(
            con.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            == (m["tip"],)
        )
        require(encode(report) == encode(read(root / "report.json")))
        return report
    finally:
        con.close()


def capacity(cpu, ram, disk, workers):
    require(type(workers) is int and workers in (1, 2))
    return benchmark.capacity(cpu, ram, disk, workers, 512)


def _cpu(job):
    from .generators import sites

    name, data = job
    start = time.process_time_ns()
    identity = sha(data)
    ids = [key("site", [identity, e]) for e in sites(name, data)]
    semantic = [name, identity, len(data), len(data.splitlines()), ids]
    return [
        semantic,
        secrets.token_hex(16),
        time.process_time_ns() - start,
        benchmark.peak_bytes(),
        os.getpid(),
    ]


def _shutdown(executor, failed):
    """Bound teardown on the pinned CPython 3.12 pool, including failed futures."""
    children = list(executor._processes.values())
    manager = getattr(executor, "_executor_manager_thread", None)
    executor.shutdown(wait=False, cancel_futures=True)
    if manager and not failed:
        manager.join(3)
    if failed or (manager and manager.is_alive()):
        for child in children:
            if child.is_alive():
                child.terminate()
        for child in children:
            child.join(timeout=1)
            if child.is_alive():
                child.kill()
                child.join(timeout=1)
        if manager:
            manager.join(2)
        if (
            not failed
            or any(child.is_alive() for child in children)
            or (manager and manager.is_alive())
        ):
            raise Incomplete("unresolved worker teardown")


def schedule(jobs, ledger, workers):
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    require(jobs and len({n for n, _ in jobs}) == len(jobs))
    jobs = sorted(jobs)
    width = capacity(**benchmark.detect(ledger.root), workers=workers)
    if not width:
        raise Incomplete("no worker slot")
    reference = None
    runs = []
    for w in [1, 2, 2, 1, 1, 2, 2, 1] if width == 2 else [1]:
        if capacity(**benchmark.detect(ledger.root), workers=w) != w:
            raise Incomplete("worker capacity changed")
        executor = None
        failed = True
        try:
            for cold in [True, False]:
                params = dict(
                    workers=w,
                    cold=cold,
                    host=benchmark.detect(ledger.root),
                    inputs=[[n, sha(d)] for n, d in jobs],
                )
                job = ledger.intent("cpu", params)
                deadline = time.monotonic() + 180

                def remaining(end=deadline):
                    left = end - time.monotonic()
                    if left <= 0:
                        raise TimeoutError("cpu deadline")
                    return left

                if cold:
                    executor = ProcessPoolExecutor(
                        w,
                        mp_context=get_context("spawn"),
                        initializer=benchmark._limit,
                        initargs=(512,),
                    )
                from collections import deque

                pending = deque()
                values = []
                high = 0
                for args in jobs:
                    pending.append(executor.submit(_cpu, args))
                    high = max(high, len(pending))
                    if len(pending) == 2 * w:
                        values.append(pending.popleft().result(timeout=remaining()))
                while pending:
                    values.append(pending.popleft().result(timeout=remaining()))
                remaining()
                semantic = key("cpu", [v[0] for v in values])
                if reference is None:
                    reference = semantic
                require(semantic == reference and len(values) == len(jobs), "worker mismatch")
                require(len({v[1] for v in values}) == len(values))
                elapsed = ledger.end(job, values)
                result = dict(
                    workers=w,
                    cold=cold,
                    wall=elapsed,
                    cpu=sum(v[2] for v in values),
                    peak=max(v[3] for v in values),
                    pids=sorted({v[4] for v in values}),
                    high=high,
                    attempt=job,
                    semantic=semantic,
                    files=len(values),
                )
                if not cold:
                    require(result["pids"] == runs[-1]["pids"], "warm pool changed")
                ledger.end(ledger.intent("timing", dict(job=job, commit=elapsed)), result)
                runs.append(result)
            failed = False
        except TimeoutError as err:
            raise Incomplete("worker deadline") from err
        finally:
            if executor:
                _shutdown(executor, failed)
    return runs


def compare(x, y):
    """Only separately verified (root, external lock) pairs support replay equality."""
    if any(type(p) is not tuple or len(p) != 2 for p in (x, y)) or x[1] == y[1]:
        return False
    seen = set()
    observed = []
    for root, lock in (x, y):
        root = regular(Path(root))
        report = verify(root, lock)
        m = read(root / "manifest.json")
        if key("release", m) != lock or m["files"] != artifacts(root):
            return False
        plan = read(root / "input.json")
        db = sqlite3.connect(
            (root / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
        )
        try:
            ids = set()
            for request, out in chain(db, m["run"]):
                if request["op"] in ("native", "probe"):
                    fresh(ids, request["params"]["nonce"])
                if request["op"] == "cpu":
                    for value in out["payload"]:
                        fresh(ids, value[1])
            if (plan.get("schema") == "lg1" and not ids) or ids.intersection(seen):
                return False
            seen.update(ids)
        finally:
            db.close()
        observed.append((m["run"], encode(plan), encode(report)))
    return observed[0][0] != observed[1][0] and observed[0][1:] == observed[1][1:]


PHASES = (0, 1, 2, 3, 4, 5, 6, "7a", "7b", 8)


def lanes(phase):
    require(phase in PHASES and type(phase) in (str, int))
    if phase in (0, 1):
        return ["intake"]
    if phase in (2, 3, 4, 5, 6):
        return ["open", "evaluation"]
    return ["evaluation"]


def _root(store, study):
    return regular(Path(store) / key("registry", study))


def _check_join(data, phase, previous, authenticate, local=None):
    require(
        type(data["phase"]) is type(phase) and data["phase"] == phase and data["parent"] == previous
    )
    require(list(sorted(data["children"])) == sorted(lanes(phase)))
    for lane in lanes(phase):
        permit, body, signature = data["children"][lane]
        from .sources import HEX

        require(
            set(permit) == set("study phase previous local lane index ready input nonce".split())
        )
        require(local is not None and permit["local"] == local[lane])
        require(type(permit["nonce"]) is str and HEX.fullmatch(permit["nonce"]))
        require(permit["index"] == lanes(phase).index(lane) and type(permit["index"]) is int)
        for val in (
            permit["ready"],
            permit["input"],
            body["coverage"],
            body["output"],
            body["ledger"],
        ):
            require(type(val) is str and HEX.fullmatch(val))
        require(permit["previous"] == previous and permit["lane"] == lane)
        require(
            type(permit["phase"]) is type(phase)
            and permit["phase"] == phase
            and permit["study"] == data["study"]
        )
        require(encode(body["permit"]) == encode(permit) and body["coverage"] == permit["input"])
        require(set(body) == {"permit", "coverage", "ledger", "output"})
        require(authenticate(lane, ["completion", body], signature) is True, "unsigned completion")
    return key("join", data)


def replay_joins(store, study, authenticate, until=None, *, details=False):
    outputs = {}
    parent = None
    root = _root(store, study)
    for phase in PHASES:
        if until == phase:
            break
        path = regular(root / key("claim", [study, parent])) / "join.json"
        if not path.exists():
            raise Incomplete("uncommitted interval")
        data = read(path)
        require(data["study"] == study)
        expected = {lane: outputs.get(lane, outputs.get("intake")) for lane in lanes(phase)}
        parent = _check_join(data, phase, parent, authenticate, expected)
        for lane in lanes(phase):
            permit, body, _ = data["children"][lane]
            require(read(path.parent / (lane + ".permit")) == permit)
            require(read(path.parent / (lane + ".receipt")) == data["children"][lane])
            outputs[lane] = body["output"]
    return (parent, outputs) if details else parent


def stage(plan, phase, previous, envelopes, custody, authenticate, dispatch):
    """Exercise the coordinator transport with test actors. No scored authority is supplied here."""
    require(plan["registry"] == "test-only", "no live authority in the local harness")
    study = plan["study"]
    latest, outputs = replay_joins(custody, study, authenticate, phase, details=True)
    require(previous == latest)
    order = lanes(phase)
    local = {lane: outputs.get(lane, outputs.get("intake")) for lane in order}
    require(set(envelopes) == set(plan["scope"]) == set(order))
    ready = {}
    for lane in order:
        expected = plan["scope"][lane]
        require(type(expected) is list and expected, "empty lane subjects")
        require(len(set(expected)) == len(expected) and len(envelopes[lane]) == len(expected))
        for i, ((message, sig), subject) in enumerate(
            zip(envelopes[lane], expected, strict=True), 1
        ):
            require(
                encode(message) == encode([study, phase, lane, previous, local[lane], i, subject])
            )
            require(authenticate(lane, message, sig) is True, "unsigned entry")
        ready[lane] = key("ready", [secrets.token_hex(32), [list(e) for e in envelopes[lane]]])
    claim = _root(custody, study) / key("claim", [study, previous])
    claim.mkdir(exist_ok=False, parents=True)
    children = {}
    for index, lane in enumerate(order):
        permit = dict(
            study=study,
            phase=phase,
            previous=previous,
            local=local[lane],
            lane=lane,
            index=index,
            ready=ready[lane],
            input=key("inputs", plan["scope"][lane]),
            nonce=secrets.token_hex(32),
        )
        write(claim / (lane + ".permit"), permit)
        body, signature = dispatch(lane, decode(encode(permit)))
        from .sources import HEX

        require(type(body) is dict and set(body) == {"permit", "coverage", "output", "ledger"})
        require(encode(body["permit"]) == encode(permit) and body["coverage"] == permit["input"])
        require(
            all(
                type(body[k]) is str and HEX.fullmatch(body[k])
                for k in ("coverage", "output", "ledger")
            )
        )
        require(authenticate(lane, ["completion", body], signature) is True, "unsigned completion")
        children[lane] = [permit, body, signature]
        write(claim / (lane + ".receipt"), children[lane])
    data = dict(study=study, phase=phase, parent=previous, children=children)
    root = _check_join(data, phase, previous, authenticate, local)
    write(claim / "join.json", data)
    return root


def fresh(seen, nonce):
    import re

    require(re.fullmatch("[0-9a-f]{32}", nonce) and nonce not in seen, "physical replay")
    seen.add(nonce)


def audit_pilots(root, locks):
    """Cold read of the eight diagnostic journals, including outcomes excluded from yield."""
    from statistics import median

    from . import generators, oracle, runtime

    seen = set()
    cpu_ids = set()
    observed = {}

    def stream(name):
        folder = root / name
        report = verify(folder, locks[name], pilot=True)
        observed[name] = report["summary"]
        manifest = read(folder / "manifest.json")
        plan = read(folder / "input.json")
        require(plan["study"] == name and plan["profile"] == "discovery")
        for path, digest in plan["producer"]["files"].items():
            p = root / "snapshots" / name / path if "local_generation/" in path else Path(path)
            require(evidence.file_hash(p) == digest, "producer changed " + str(path))
        conn = sqlite3.connect(
            (folder / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
        )
        try:
            for request, body in chain(conn, manifest["run"]):
                op = request["op"]
                data = body["payload"]
                if op in ("native", "probe"):
                    fresh(seen, request["params"]["nonce"])
                    require(request["params"] == data["request"])
                    if op == "probe":
                        runtime.validate_probe(data, archived=True)
                yield op, data, request["params"]
        finally:
            conn.close()

    base = {}
    counts = Counter()
    wall = 0
    for op, v, params in stream("baseline-pilot-01"):
        if op == "source":
            require(key("source", v) == params["approval"])
        if op == "native":
            sid = params["source"]
            wall += v["wall"]
            if sid in base:
                require(runtime.healthy(base[sid], v))
                counts.update(runtime.validate(v).values())
            else:
                base[sid] = v
    require(len(base) == 11 and len(seen) == 22)
    counts.update(families=len(base), wall_ns=wall)
    trace = Counter()
    for op, v, params in stream("trace-pilot-02"):
        if op == "native":
            require(v["data"]["rows"] == base[params["source"]]["data"]["rows"])
            trace["overflow" if v["data"]["trace"]["overflow"] else "complete"] += 1
    history = Counter()
    ids = set()
    for op, v, _params in stream("history-open-01"):
        if op == "history":
            history["commits"] += v["visited"]
            history["leads"] += len(v["leads"])
            require(v["visited"] == sum(v["skipped"].values()) + len(v["leads"]))
            ids.update((x["fix"], x["parent"]) for x in v["leads"])
    trees = set()
    for op, v, _params in stream("history-overlays-01"):
        if op == "history":
            for row in v:
                ids.remove((row["fix"], row["parent"]))
                if "starter" in row:
                    require(row["starter"] != row["reference"] and row["inverse"] != row["forward"])
                    trees.add(row["starter"])
                    history["reconstructed"] += 1
                    history["linked"] += int(bool(row["links"]))
                    history["feature_hints"] += int(row["feature_hint"])
    require(not ids)
    history["distinct"] = len(trees)
    replay = Counter()
    batch = []
    for op, v, _params in stream("history-replay-02"):
        if op == "native":
            batch.append(v)
        if op == "screen":
            require(len(batch) == 4)
            label = "incomplete"
            checks = []
            if runtime.healthy(*batch[:2]):
                checks = [generators.screen(batch[i], batch[i + 2]) for i in range(2)]
                label = checks[0]["status"] if checks[0] == checks[1] else "mismatch"
            require(v == dict(label=label, comparisons=checks))
            replay[label] += 1
            batch = []
    require(not batch)
    screen = Counter()
    pool = {}
    for op, v, params in stream("discovery-screen-01"):
        if op == "rank" and "pool" in v:
            screen["proposed"] += len(v["pool"])
            pool.update({c["cid"]: c for c in v["pool"] if c["cid"] not in v["excluded"]})
        if op == "native":
            batch.append(v)
        if op == "screen":
            candidate = pool.pop(params["candidate"])
            require(
                len(batch) == 2
                and all(k["request"]["variant"] == candidate["starter"] for k in batch)
            )
            checks = [generators.screen(base[candidate["source"]], k) for k in batch]
            status = checks[0]["status"] if checks[0] == checks[1] else "mismatch"
            require(dict(status=status, results=checks) == v)
            screen[status] += 1
            screen["eligible"] += 1
            batch = []
    require(not pool and not batch and screen == observed["discovery-screen-01"])
    expected = oracle.range_panel()
    frame_values = [
        ["bool", True] if ok else ["str", "validators.utils.ValidationError"]
        for ok in expected.values()
    ]
    controls = {}
    for op, v, params in stream("open-controls-01"):
        if op == "lock":
            require(v == dict(inputs=[list(z) for z in expected], expected=frame_values))
        if op == "native":
            batch.append(
                dict(native=[n for n, val in runtime.validate(v).items() if val != "passed"])
            )
        if op == "probe":
            require(params["probe"] == [list(z) for z in expected])
            batch[-1]["misses"] = [
                i
                for i, (x, y) in enumerate(zip(frame_values, v["data"]["values"], strict=True))
                if x != y
            ]
        if op == "comparison":
            require(len(batch) == 2 and batch[0] == batch[1] and batch == v)
            controls[params["label"]] = [len(batch[0][k]) for k in ("native", "misses")]
            batch = []
    require(not batch and controls == observed["open-controls-01"])
    trials = []
    for op, v, _params in stream("worker-pairs-01"):
        if op == "cpu":
            for row in v:
                fresh(cpu_ids, row[1])
            raw = v
        if op == "timing":
            require(v["semantic"] == key("cpu", [row[0] for row in raw]))
            require(
                v["peak"] == max(row[3] for row in raw) and v["cpu"] == sum(row[2] for row in raw)
            )
            require(len(v["pids"]) == v["workers"])
            trials.append(v)
    require(len(trials) == 16 and len({v["semantic"] for v in trials}) == 1)
    metrics = {}
    for workers in [1, 2]:
        for cold in [True, False]:
            matches = [r for r in trials if r["workers"] == workers and r["cold"] == cold]
            require(len(matches) == 4)
            name = str(workers) + ("cold" if cold else "warm")
            metrics[name] = {
                k: int(median(m[k] for m in matches)) for k in ("wall", "cpu", "peak", "high")
            }
            require(metrics[name] == observed["worker-pairs-01"][name])
    return dict(
        baseline=dict(counts),
        trace=dict(trace),
        history=dict(history),
        replay=dict(replay),
        screen=dict(screen),
        controls=controls,
        panel_size=len(expected),
        worker_trials=metrics,
        docker_requests=len(seen),
        worker_jobs=len(cpu_ids),
        production="BLOCKED",
        qualified=0,
    )


def register(src, baseline, traced):
    """Freeze nomination, assertion candidates and one untouched control before any runs."""
    from . import generators as g
    from . import runtime as r

    r.validate(baseline)
    r.validate(traced)
    for proof in (baseline, traced):
        require(
            proof["request"]["source"] == src.id
            and proof["request"]["files"] == src.record["included"]
        )
    require(not baseline["request"]["trace"] and traced["request"]["trace"])
    require(baseline["data"]["rows"] == traced["data"]["rows"])
    data = traced["data"]["trace"]
    proposals = [] if data["overflow"] else g.propose(src, data, "B") + g.propose(src, data, "D")
    candidates, rejections = g.ranked(proposals)
    bindings = []
    for row in candidates:
        binding = g.bind(src, row, data, baseline)
        blocked = None
        if not binding["assertions"]:
            blocked = "unresolved_assertion"
        elif len(binding["assertions"]) > 1:
            blocked = "ambiguous_assertion"
        if not binding["preserve"]:
            blocked = "no_preservation"
        if row["origin"] != "B":
            blocked = "dependency_evidence_required"
        for e in row["edits"]:
            line = src.files[e["path"]].splitlines()[e["line"] - 1]
            if e["path"].endswith(
                ("_state.py", "_readers.py", "_writers.py", "_util.py", "_html5.py", "utils.py")
            ) or any(token in line for token in (b"while", b"assert", b"environ", b"os.name")):
                blocked = "outside_reviewed_mutation_surface"
        bindings.append(
            dict(
                binding,
                blocked=blocked,
                source_only=g.copied_guard(src, row) if not blocked else False,
            )
        )
    history = g.history_leads(src)
    return dict(
        history=history,
        overlays=g.restore(src, history["leads"]),
        candidates=candidates,
        dropped=rejections,
        bindings=bindings,
        trace_status="overflow" if data["overflow"] else "complete",
    )


def paired_result(x, baseline, candidate, binding, runs):
    from . import generators as g
    from . import runtime as r

    require(len(runs) == 2 and binding["candidate"] == candidate["cid"] and not binding["blocked"])
    expected = g.apply(x, candidate["edits"])
    require(sha(encode({n: sha(v) for n, v in expected.items()})) == candidate["starter"])
    answers = []
    for rep, y in enumerate(runs):
        q = y["request"]
        require(q["variant"] == candidate["starter"] and q["source"] == x.id and q["repeat"] == rep)
        require(not q["trace"] and not q["marker"] and y["request_id"] == key("native", q))
        require(q["files"] == {n: sha(v) for n, v in expected.items()})
        require(
            q["suite"] == x.record["plan"]["suite"]
            and q["production"] == baseline["request"]["production"]
        )
        if y["data"]["error"] or y["data"]["code"] not in (0, 1):
            r.collection(y)
            answers.append(["collection_error"])
            continue
        outcomes = r.validate(y)
        target = g.target(baseline, y, candidate)
        if (
            target
            and target[2] in binding["assertions"]
            and outcomes.get(binding["preserve"]) == "passed"
        ):
            answers.append(["named_assertion", target, binding["preserve"]])
        else:
            label = g.screen(baseline, y)["status"]
            answers.append(["off_target" if label == "native_hit" else label])
    require(len({y["request"]["nonce"] for y in runs}) == 2)
    if len(binding["assertions"]) != 1:
        return ["ambiguous_assertion"]
    if not repeat_equal(*runs) or answers[0] != answers[1]:
        return ["drift"]
    if answers[0][0] == "named_assertion":
        changed = {e["path"] for e in candidate["edits"]}
        if not repeated_modules([baseline, *runs], changed):
            return ["unobserved_module"]
        if binding.get("source_only"):
            return ["known_shortcut", *answers[0][1:]]
    return answers[0]


def repeated_modules(results, changed):
    return bool(results and changed) and all(changed <= set(v["data"]["imports"]) for v in results)


def repeat_equal(first, second):
    fields = ("imports", "rows", "nodes", "code", "error", "trace")
    return all(encode(first["data"][k]) == encode(second["data"][k]) for k in fields)


def complete_plan(conn, plan, run):
    """Re-expand one CLI discovery study from raw authoritative records on seal and replay."""
    from . import runtime as r
    from . import sources as s

    events = iter(chain(conn, run))
    require(plan["profile"] == "discovery")
    nonces = set()

    last_job = last_duration = None

    def take(op, params=None):
        nonlocal last_job, last_duration
        row = next(events, None)
        if row is None:
            raise Incomplete("unfinished " + op)
        intent, terminal = row
        last_job = key("job", [run, intent])
        last_duration = terminal["ns"]
        require(
            intent["op"] == op and terminal["status"] == "observed", "unrequested or failed job"
        )
        if params is not None:
            require(encode(intent["params"]) == encode(params))
        return intent["params"], terminal["payload"]

    require(take("start", plan)[1] == run)
    _, system = take("capacity", {})
    require(system["ram"] >= 1024 * M and system["cpu"] >= 1 and system["version"])
    sources = []
    ancestry = set()
    for p in plan["sources"]:
        _, data = take("source", p)
        x = s.intake(p)
        require(encode(x.record) == encode(data) and not ancestry.intersection(x.ancestry))
        ancestry.update(x.ancestry)
        sources.append(x)

    def native(x, repeat, marker=False, trace=False, edit=None):
        params, result = take("native")
        require(params == result["request"] and params["source"] == x.id)
        require(
            params["repeat"] == repeat and params["marker"] is marker and params["trace"] is trace
        )
        fresh(nonces, params["nonce"])
        require(params["suite"] == x.record["plan"]["suite"])
        require(
            params["production"]
            == sorted(k for k in x.files if s.production(k, x.record["plan"]["roots"]))
        )
        if edit is None:
            require(params["files"] == x.record["included"])
            r.validate(result)
        return result

    summary = {}
    jobs = []
    for x in sources:
        name = x.record["plan"]["origin"]
        first = native(x, 0, marker=True)
        second = native(x, 1)
        require(r.healthy(first, second))
        item = dict(nodes=len(first["data"]["nodes"]))
        summary[name] = item
        if "trace" in plan["operations"]:
            traced = native(x, 0, trace=True)
            trace = traced["data"]["trace"]
            require(traced["data"]["rows"] == first["data"]["rows"])
            item["trace_status"] = "overflow" if trace["overflow"] else "complete"
            item["lines"] = len(trace["lines"])
            if "generate" in plan["operations"]:
                group = register(x, first, traced)
                require(encode(take("generate", dict(source=x.id))[1]) == encode(group))
                result = Counter()
                for c, b in zip(group["candidates"], group["bindings"], strict=True):
                    if b["blocked"]:
                        result[b["blocked"]] += 1
                        continue
                    trials = [native(x, i, edit=c) for i in (0, 1)]
                    actual = paired_result(x, first, c, b, trials)
                    require(encode(take("intervention", b)[1]) == encode(actual))
                    result[actual[0]] += 1
                item.update(
                    history_leads=len(group["history"]["leads"]),
                    static_trees=len({z["starter"] for z in group["overlays"] if "starter" in z}),
                    reconstructions={},
                    nominations=len(group["candidates"]),
                    outcomes=dict(result),
                )
        jobs.extend(
            (name + "/" + n, v)
            for n, v in x.files.items()
            if s.production(n, x.record["plan"]["roots"])
        )
    if "generate" in plan["operations"]:
        for registration in registrations(summary):
            params, data = take("historical_source", registration)
            src = s.intake(params)
            require(encode(src.record) == encode(data))
            trials = []
            for _ in range(4):
                q, result = take("native")
                require(q == result["request"])
                fresh(nonces, q["nonce"])
                trials.append(result)
            actual = history_result(src, trials)
            require(encode(take("historical_screen", dict(source=src.id))[1]) == encode(actual))
            summary[params["origin"]]["reconstructions"][params["revision"]] = actual["status"]
    if "benchmark" in plan["operations"]:
        prospective = next(events, None)
        if prospective is None:
            raise Incomplete("benchmark required")
        first_params = prospective[0]["params"]
        limit = capacity(**first_params["host"], workers=plan["workers"])
        require(limit > 0)
        ordered = sorted(jobs)
        expected = [_cpu(j)[0] for j in ordered]
        for w in [1, 2, 2, 1, 1, 2, 2, 1] if limit == 2 else [1]:
            pool = None
            for cold in (True, False):
                if prospective is not None:
                    require(
                        prospective[0]["op"] == "cpu" and prospective[1]["status"] == "observed"
                    )
                    params, values = first_params, prospective[1]["payload"]
                    last_job = key("job", [run, prospective[0]])
                    last_duration = prospective[1]["ns"]
                    prospective = None
                else:
                    params, values = take("cpu")
                require(params["inputs"] == [[n, sha(d)] for n, d in ordered])
                require(params["workers"] == w and params["cold"] is cold)
                require([v[0] for v in values] == expected)
                for v in values:
                    fresh(nonces, v[1])
                require(capacity(**params["host"], workers=w) == w)
                job, duration = last_job, last_duration
                meta, timing = take("timing")
                committed = meta.get("commit")
                require(
                    type(committed) is int and type(duration) is int and committed >= duration > 0
                )
                require(meta == dict(job=job, commit=committed))
                timing_receipt(
                    job,
                    dict(job=job),
                    timing,
                    values,
                    w,
                    cold,
                    elapsed=committed,
                    cold_pids=None if cold else pool,
                )
                if cold:
                    pool = timing["pids"]
    require(encode(take("summary", {})[1]) == encode(summary))
    require(next(events, None) is None, "trailing operation")
    return summary


# Discovery-only revision and suite approvals from history-replay-02. These do not
# approve a source for the independent scored lane.
HISTORY_APPROVALS = [
    "6d0fd9a8f09b9b65b9d75a3239c51df41b2c7c558bcd3a6d4b33e17642aeb211",
    "85f58f5ebf20242e44aefc493905c5422711a5e6dc5be05e22887d1cdbc2bfe2",
    "98bb6f5d75cace7788d2b6f0951ed113b4d9d36db34b8f6850822ee7ab8026d1",
    "25f37a84f03cf0d44fa977012bf9ce485f1e843229eb6a5f01e2e866be6e9155",
    "11577a508ecc12c11d6bfa80c48ad8276773ad79415c47c7ae54bd45a79d317c",
    "6b2bb8534a47ab50383b506dbc82c00fe70273b2e3e18953566a01b42a0b2f28",
    "1a0d7fa18ee39195487d3bcc93960ae7f19a9311b694f3f654a0d73164e5d958",
    "000396dfa47c78b2117efa74e29f9a79f334ef80223269be192b4ad61c655d96",
    "a31eea8747568a68bb541eff17edda73c8cd108ac9a2d9535ceec11db9bb3697",
    "b25add2349f302b82e9a6dd96b6977d80d9b40f1769d64c9ca19a2a3e1735547",
    "b213d2a6689b427cb4018f15008fafdb186a0ff89c8881c5c1e2d993e5f5c364",
    "e05a2df7742037130a32f166c3919344bf2af8a4d22bc9dcf254ac430de7e107",
]


def registrations(origins):
    from .sources import REGRESSION

    plans = [
        dict(p, approval=approval)
        for p, approval in zip(REGRESSION, HISTORY_APPROVALS, strict=True)
    ]
    require(
        key("regressions", plans)
        == "0975b21a85849c59af2c9b3534556de0531f49592db13476193335d4fe9c18a0"
    )
    return [p for p in plans if p["origin"] in origins]


def history_result(x, trials):
    """A reconstructed failing test indicates a lead only, never issue eligibility."""
    from . import generators as g
    from . import runtime as r
    from . import sources as s

    require(len(trials) == 4)
    prior = s.historical(x)
    nonces = set()
    suites = x.record["plan"]["suite"]
    prod = sorted(n for n in x.files if s.production(n, x.record["plan"]["roots"]))
    for index, result in enumerate(trials):
        q = result["request"]
        fresh(nonces, q["nonce"])
        require(q["source"] == x.id and q["repeat"] == index % 2)
        require(
            not q["marker"] and not q["trace"] and q["suite"] == suites and q["production"] == prod
        )
        expected = x.files if index < 2 else prior.files
        require(q["files"] == {n: sha(v) for n, v in expected.items()})
        r.validate(result)
    status = "invalid_reference"
    observed = []
    if r.healthy(*trials[:2]):
        observed = [g.screen(trials[i], trials[i + 2]) for i in (0, 1)]
        status = (
            observed[0]["status"]
            if observed[0] == observed[1] and repeat_equal(*trials[2:])
            else "drift"
        )
    if status == "native_hit" and not all(
        g.valid_assertion(x, node, reason) for node, reason in observed[0]["witnesses"]
    ):
        status = "unbound_assertion"
    if status == "native_hit":
        changed = {k for k, v in prior.files.items() if v != x.files[k]}
        if not repeated_modules(trials, changed):
            status = "unobserved_module"
    return dict(
        status=status,
        comparisons=observed,
        revision=x.record["oid"],
        source=x.id,
        starter=trials[2]["request"]["variant"],
        reference=trials[0]["request"]["variant"],
    )


def timing_receipt(job, meta, timing, values, w, cold, *, elapsed=None, cold_pids=None):
    require(type(cold) is bool)
    if not cold:
        require(
            cold_pids is not None and encode(cold_pids) == encode(timing["pids"]),
            "different warm pool",
        )
    if elapsed is not None:
        require(type(elapsed) is int and timing["wall"] == elapsed)
    require(meta == dict(job=job))
    for v in values:
        require(len(v) == 5 and all(type(k) is int for k in v[2:]))
        require(v[2] >= 0 and 0 < v[3] <= 512 * M and v[4] > 0)
    pids = sorted({v[4] for v in values})
    require(len(pids) == w)
    wall = timing["wall"]
    require(type(wall) is int and wall > 0)
    expected = dict(
        workers=w,
        cold=cold,
        wall=wall,
        cpu=sum(v[2] for v in values),
        peak=max(v[3] for v in values),
        pids=pids,
        high=min(len(values), 2 * w),
        attempt=job,
        semantic=key("cpu", [v[0] for v in values]),
        files=len(values),
    )
    require(encode(timing) == encode(expected))
