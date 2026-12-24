"""Local discovery. Live collection and read-only replay share a fixed experiment order."""

import os
import re
import secrets
import shutil
import sqlite3
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from statistics import median

from .. import benchmark, evidence
from ..local_generation import audit as old
from ..local_generation import generators
from ..local_generation import sources as s
from ..local_generation.audit import Incomplete, M, artifacts, read, write
from ..local_generation.sources import decode, encode, regular, require, sha
from . import intake
from . import tracing as t
from .intake import key

ROOT = intake.ROOT
OPS = {
    "flow": ["intake", "baseline", "traced", "registration", "masks", "interventions"],
    "open": ["intake", "baseline", "census", "capacity", "cpu", "timing"],
}
NONCE = re.compile("[0-9a-f]{32}")


def producer():
    base = Path(__file__).resolve().parents[4]
    info = old.producer()
    for folder, ext in [
        (Path(__file__).parent, ".py"),
        (base / "tests/full_application_rl/v13/local_generation_v2", ".py"),
        (base / "specs/008-production-repair/local-generation-v2", ".md"),
    ]:
        for path in sorted(regular(folder).glob("*" + ext)):
            if path.name != "review.md":
                info["files"][regular(path).resolve().relative_to(base).as_posix()] = (
                    evidence.file_hash(path)
                )
    info["docker"] = evidence.file_hash(Path(t.legacy.sandbox.DOCKER))
    return info


def _dir():
    path = ROOT.absolute()
    for p in reversed(path.parents):
        regular(p)
    return regular(path)


def _payload(name):
    require(name in OPS)
    return dict(name=name, producer=key("producer", producer()), rows=intake.rows(name))


def prepare(name):
    payload = _payload(name)
    lock = key("input", payload)
    dest = regular(_dir() / "intake")
    dest.mkdir(parents=True, exist_ok=True)
    path = regular(dest / (lock + ".json"))
    if path.exists():
        require(encode(read(path)) == encode(payload))
    else:
        write(path, payload)
    return lock


def registered(name, lock):
    if lock is None:
        raise Incomplete("missing input lock")
    payload = _payload(name)
    require(key("input", payload) == lock, "input drift")
    path = regular(regular(_dir() / "intake") / (lock + ".json"))
    if not path.exists():
        raise Incomplete("no prepared input")
    require(encode(read(path)) == encode(payload))
    return payload


def _run(name):
    require(type(name) is str and re.fullmatch("[a-z][a-z0-9-]{0,47}", name))
    require(not re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", name))
    return regular(regular(_dir() / "runs") / name)


def fresh(seen, nonce):
    require(type(nonce) is str and NONCE.fullmatch(nonce) and nonce not in seen, "physical reuse")
    seen.add(nonce)


class Writer(old.Ledger):
    """LG1 single-writer protocol with LG2 event and job domain separation."""

    def __init__(self, root, plan):
        self.root = Path(root)
        self.root.mkdir(exist_ok=False, parents=True)
        old.reserve(0, 0, shutil.disk_usage(root).free)
        self.plan = plan
        write(self.root / "input.json", plan)
        self.run = key("study", [plan, self.root.name])
        self.conn = sqlite3.connect(self.root / "evidence.sqlite3", isolation_level=None)
        require(self.conn.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",))
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.execute(
            "CREATE TABLE events(seq INTEGER PRIMARY KEY,kind TEXT,job TEXT,"
            "body TEXT,hash TEXT UNIQUE,UNIQUE(kind,job))"
        )
        self.seq = 0
        self.tip = old.ZERO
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

    def intent(self, op, params):
        require(self.pending is None)
        used = sum(p.stat().st_size for p in self.root.iterdir())
        old.reserve(used, 0, shutil.disk_usage(self.root).free)
        body = dict(op=op, params=params, nonce=secrets.token_hex(16))
        job = key("job", [self.run, body])
        self._append("intent", job, body)
        self.pending = job
        self._admit(49 * M)
        self.start = time.perf_counter_ns()
        return job

    def seal(self, live):
        require(self.pending is None)
        report = derive(self.conn, self.plan, self.run)
        require(encode(report) == encode(live), "collection and replay disagree")
        require(self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0))
        require(self.conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        self.close()
        self._admit(len(encode(report)) + M)
        write(self.root / "report.json", report)
        manifest = dict(run=self.run, files=artifacts(self.root), tip=self.tip)
        write(self.root / "manifest.json", manifest)
        return key("release", manifest)


def stream(conn, run):
    tip = old.ZERO
    pending = None
    seen = set()
    for idx, row in enumerate(conn.execute("SELECT * FROM events ORDER BY seq"), 1):
        seq, kind, job, text, h = row
        body = decode(text.encode())
        require(seq == idx and h == key("event", [tip, idx, kind, job, body]), "event chain")
        tip = h
        if kind == "intent":
            require(not pending and set(body) == {"op", "params", "nonce"})
            fresh(seen, body["nonce"])
            require(job == key("job", [run, body]))
            pending = (job, body)
        else:
            require(kind == "result" and pending and pending[0] == job)
            require(
                set(body) == {"ns", "status", "payload"}
                and type(body["ns"]) is int
                and body["ns"] > 0
            )
            require(body["status"] in ("observed", "infra", "rejected"))
            yield pending[1], body
            pending = None
    if pending:
        raise Incomplete("unresolved intent")


class Exchange:
    """One order of operations. Offline mode never calls dispatch or trusts a verdict."""

    def __init__(self, plan, writer=None, events=None):
        require((writer is None) != (events is None))
        self.writer = writer
        self.events = events
        self.plan = plan
        self.seen = set()
        self.attempts = []
        self.elapsed = None

    def take(self, op, params, dispatch):
        if self.writer:
            job = self.writer.intent(op, params)
            try:
                raw = dispatch()
            except Exception as exc:
                # Keep the original attempt. Never serialize ambient credentials.
                self.writer.end(job, dict(error=type(exc).__name__), "infra")
                raise
            self.elapsed = self.writer.end(job, raw)
            return raw
        event = next(self.events, None)
        if event is None:
            raise Incomplete("missing observation")
        intent, out = event
        require(
            intent["op"] == op and encode(intent["params"]) == encode(params), "request mismatch"
        )
        if out["status"] != "observed":
            raise Incomplete("unresolved outcome")
        self.elapsed = out["ns"]
        return out["payload"]

    def bind(self, op, params, value):
        observed = self.take(op, params, lambda: value)
        require(encode(observed) == encode(value), "derived decision changed")

    def native(self, x, domain, mask, r, donors=None):
        name = self.plan["input"]["name"]
        files = x.files if mask == -1 else t.variant(x, mask)
        nonce = secrets.token_hex(16) if self.writer else self.events.peek()["nonce"]
        fresh(self.seen, nonce)
        q = t.request(
            x, files, name, domain, mask, r, self.plan["input"]["producer"], donors, nonce
        )
        require(intake.workspace(x, files) == q["tree"])
        raw = self.take(domain, q, lambda: t.execute(x, files, q))
        require(t.verify(x, files, q, raw))
        require(self.elapsed >= raw["wall"])
        self.attempts.append([q["nonce"], raw["request_id"], raw["wall"], raw["data"]["ns"]])
        return raw


class Cursor:
    def __init__(self, events):
        self.events = iter(events)
        self.buffered = None

    def __next__(self):
        if self.buffered is not None:
            pair, self.buffered = self.buffered, None
            return pair
        return next(self.events)

    def peek(self):
        if self.buffered is None:
            self.buffered = next(self.events, None)
        if self.buffered is None:
            raise Incomplete("missing recorded job")
        return self.buffered[0]["params"]


def sequence(host, workers):
    width = old.capacity(**host, workers=workers)
    if not width:
        raise Incomplete("worker gate")
    return [1, 2, 2, 1, 1, 2, 2, 1] if width == 2 else [1]


def work(job):
    path, content = job
    digest = sha(content)
    ids = [key("site", [digest, edit]) for edit in generators.sites(path, content)]
    return [path, digest, len(content), len(content.splitlines()), ids]


def worker(job):
    start = time.process_time_ns()
    result = work(job)
    return [
        result,
        secrets.token_hex(16),
        start,
        time.process_time_ns(),
        benchmark.peak_bytes(),
        os.getpid(),
    ]


def resources(values, expected, w, high, seen):
    require(type(high) is int and high == min(len(expected), 2 * w))
    intervals = {}
    cpu = peak = 0
    require(len(values) == len(expected))
    for row, wanted in zip(values, expected, strict=True):
        require(type(row) is list and len(row) == 6 and encode(row[0]) == encode(wanted))
        _, nonce, start, stop, rss, pid = row
        fresh(seen, nonce)
        require(all(type(n) is int for n in (start, stop, rss, pid)))
        require(0 <= start <= stop and 0 < rss <= 512 * M and pid > 0)
        pair = intervals.setdefault(pid, [start, start])
        require(pair[1] <= start)
        pair[1] = stop
        cpu += stop - start
        peak = max(peak, rss)
    require(len(intervals) == w)
    return dict(
        cpu_interval=sum(b - a for a, b in intervals.values()),
        cpu=cpu,
        peak=peak,
        pids=sorted(intervals),
        high=high,
        semantic=key("cpu", expected),
        files=len(values),
    )


def _median(values):
    # Keep durations integral including even-sized matched samples.
    return int(median(values))


def schedule(io, jobs):
    jobs = sorted(jobs)
    require(jobs and len(set(n for n, _ in jobs)) == len(jobs))
    inputs = [[n, sha(b)] for n, b in jobs]
    expected = [work(j) for j in jobs]
    settings = io.plan["workers"]
    host = io.take("capacity", dict(requested=settings), lambda: benchmark.detect(io.writer.root))
    order = sequence(host, settings)
    results = []
    for i, w in enumerate(order):
        pool = None
        failed = True
        try:

            def run_batch(width=w):
                nonlocal pool
                deadline = time.monotonic() + 180
                if pool is None:
                    pool = ProcessPoolExecutor(
                        width,
                        mp_context=get_context("spawn"),
                        initializer=benchmark._limit,
                        initargs=(512,),
                    )
                pending = deque()
                high = 0
                values = []

                def collect():
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise Incomplete("worker timeout")
                    values.append(pending.popleft().result(timeout=left))

                for job in jobs:
                    pending.append(pool.submit(worker, job))
                    high = max(high, len(pending))
                    if len(pending) == 2 * width:
                        collect()
                while pending:
                    collect()
                require(time.monotonic() <= deadline)
                return dict(values=values, high=high)

            for cold in (True, False):
                cfg = dict(block=i, workers=w, cold=cold)
                now = io.take("capacity", cfg, lambda: benchmark.detect(io.writer.root))
                if old.capacity(**now, workers=w) != w:
                    raise Incomplete("capacity changed")
                receipt = io.take("cpu", dict(cfg, inputs=inputs), run_batch)
                elapsed = io.elapsed
                require(set(receipt) == {"values", "high"})
                bound = key("batch", [cfg, receipt])
                wall = io.take("timing", dict(cfg, attempt=bound), lambda e=elapsed: e)
                require(type(wall) is int and elapsed <= wall <= 180_000_000_000)
                summary = resources(receipt["values"], expected, w, receipt["high"], io.seen)
                if not cold:
                    require(summary["pids"] == results[-1]["pids"], "different warm pool")
                results.append(dict(summary, **cfg, wall=wall, attempt=bound))
            failed = False
        finally:
            if pool is not None:
                old._shutdown(pool, failed)
    medians = {
        f"{w}-{'cold' if cold else 'warm'}": _median(
            [r["wall"] for r in results if r["workers"] == w and r["cold"] == cold]
        )
        for w in sorted(set(order))
        for cold in (True, False)
    }
    return dict(host=host, medians_ns=medians, paired=len(order) == 8, measurements=results)


def _operation(trace, case):
    """Read z at the executed int_value store and tie all three reads to that store."""
    index = {op[0]: op[1:] for op in trace["maps"][t.END][3]}
    values = []
    for ordinal, offset, value in case["events"]:
        if ordinal == 1:
            op, _, name = index[offset]
            if name == "int_value":
                values.append((op, value))
    require([v[0] for v in values] == ["STORE_FAST", "LOAD_FAST", "LOAD_FAST", "LOAD_FAST"])
    observed = values[0][1]
    require(observed[0] == "int" and type(observed[1]) is int)
    require(all(encode(v) == encode(observed) for _, v in values))
    return observed[1]


def _mapped(original, hooked):
    """Match each source operation by opcode and translated UTF-8 span, never offset."""
    for name in (t.PROD, t.GEN):
        require(original[name] == hooked[name])
    start, end = 20, 44
    for _, code, loc, local in original[t.END][3]:
        if loc[0] != 179:
            continue
        a, b = loc[2:]
        prefix = len("_lg_use(")
        left = a + (prefix + 1 if a >= end else prefix if a >= start and b <= end else 0)
        right = b + (prefix + 1 if b > end else prefix if b > start else 0)
        matches = [o for o in hooked[t.END][3] if o[1:] == [code, [179, 179, left, right], local]]
        require(len(matches) == 1, "unmapped use")


def effects(by_domain):
    require(set(by_domain) == {"raw", *t.HOOKS} and all(len(v) == 4 for v in by_domain.values()))
    zs = []
    red = []
    rgb = []
    for m, plain in enumerate(by_domain["raw"]):
        for n, input_value in enumerate(t.CASES):
            case = plain["cases"][n]
            raw = case["raw"]
            donor = by_domain["raw"][m ^ 2]["cases"][n]
            require(raw == t.frame(t.normalized(m, input_value)))
            require((raw == donor["raw"]) == (n == 1))
            for mode, items in by_domain.items():
                trace = items[m]
                seen = trace["cases"][n]
                require(seen["raw"] == raw and seen["input"] == t.frame(input_value))
                if mode != "raw":
                    _mapped(plain["maps"], trace["maps"])
                    require(seen["hook"][0] == raw)
                operand = raw if mode == "raw" else seen["hook"][1]
                z = _operation(trace, seen)
                z_expected, fields = t.interpret(m, operand[1])
                require(z == z_expected and encode(seen["result"][-1]) == encode(t.frame(fields)))
                if mode == "raw":
                    if n == 0:
                        zs.append(z)
                        red.append(fields[0])
                        rgb.append(list(fields))
                        require((fields == (255, 255, 255)) == (m == 3))
                    else:
                        require(fields == (0, 0, 128))
                elif mode == "crossover":
                    require(operand == donor["raw"] and seen["result"] == donor["result"])
                    require(z == _operation(by_domain["raw"][m ^ 2], donor))
                else:
                    require((seen["result"] != case["result"]) == (mode == "relevant"))
                    require((operand == raw) == (mode == "identity"))
    first = zs[3] - zs[2] - zs[1] + zs[0]
    terminal = red[3] - red[2] - red[1] + red[0]
    require(first and terminal and zs[0] != zs[2] and zs[1] != zs[3] and zs[2] != zs[3])
    return dict(integer=zs, red=red, rgb=rgb, delta_integer=first, delta_red=terminal)


def _view(trial, trace=False):
    keys = ["nodes", "rows", "imports", "code"] + (["trace"] if trace else [])
    return {k: trial["data"][k] for k in keys}


def _join(native, raw):
    require(native["maps"] == raw["maps"])
    for n, index in enumerate((0, 2)):
        native_call = native["cases"][index]
        require(
            encode(dict(native_call, node=None)) == encode(raw["cases"][n]), "native call mismatch"
        )


def route(x):
    """Join the registered expression to its original, static D path before dispatch."""
    from . import interventions as m

    graph = m.paths(x)
    require(not graph["overflow"])
    spot = x.files[t.CONV].index(t.SLICED)
    linked = []
    for path in graph["paths"]:
        profile, endpoint, steps = path
        if profile != 1 or endpoint[:3] != [x.id, t.CONV, t.END] or len(steps) != 2:
            continue
        start = steps[0]
        if start[0][:3] != [x.id, t.NORM, t.PROD]:
            continue
        if start[1:] != [t.CONV, spot, spot + len(t.CALL), -1]:
            continue
        require(steps[1] == [endpoint, t.CONV, *endpoint[3:], -1])
        linked.append(path)
    require(len(linked) == 1, "registered use absent or ambiguous")
    path = linked[0]
    public = []
    for mask in range(4):
        generic = m.variant(x, "D", t.edits(x), mask)
        require(generic == t.variant(x, mask))
        public.append(intake.starter(x, generic))
    require(len(set(public)) == 4)
    # One pre-registered path and one substitution per file. Do not adapt to outcomes.
    chosen = t.edits(x)
    _, extended = m._inventory(x)
    require(all(e in extended[tuple(e[:3])] for e in chosen))
    enumeration = m.expand(x.record["plan"]["origin"], [path], chosen)
    require(encode(enumeration["visits"]) == encode([[0, 0, chosen]]))
    return dict(
        profile="extended",
        path=path,
        id=key("D-static", path),
        public=public,
        enumeration=enumeration,
    )


def witness(x, reg, clean, traced):
    """Run the generic opcode and call-graph validator on the verified flow pair too."""
    from types import SimpleNamespace

    from . import interventions

    path = reg["route"]["path"]
    record = dict(
        path=path,
        site=[site[:5] for site in reg["sites"]],
        native=[r["request_id"] for r in clean],
        traced=[r["request_id"] for r in traced],
        node=t.SELECTOR + "[white-three-digit]",
        arg=t.frame("#fff"),
    )
    require(len(clean) == len(traced) == 2)
    require(len(set(record["native"] + record["traced"])) == 4)

    def lookup(query, native, observed, repeat, requested):
        require(query == reg["route"]["id"] and encode(requested) == encode(path))
        require(clean[repeat]["request_id"] == native and traced[repeat]["request_id"] == observed)
        trace = traced[repeat]["data"]["trace"]
        return trace["maps"], trace["cases"][0]

    interventions._witness(x, reg["route"]["id"], record, SimpleNamespace(trace=lookup))


def _flow(io, x, inventory, clean):
    traced = [io.native(x, "native-traced", -1, r) for r in range(2)]
    require(all(_view(v) == _view(clean[0]) for v in traced))
    require(encode(_view(traced[0], True)) == encode(_view(traced[1], True)))
    registration = dict(
        source=x.id,
        profile="flow",
        route=route(x),
        sites=t.anchors(x, traced[0]["data"]["trace"], "native-traced"),
        selectors=[t.SELECTOR],
        edge=t.edits(x),
        before=key("healthy", _view(traced[0], True)),
        inputs=[t.frame(c) for c in t.CASES],
        functions=[t.PROD, t.END],
        field="red",
        operation="int(slice,16)",
        radix=16,
        control=list(t.HOOKS),
        trees=[intake.workspace(x, t.variant(x, i)) for i in range(4)],
    )
    require(len(set(registration["trees"])) == 4)
    witness(x, registration, clean, traced)
    io.bind("registration", dict(source=x.id), registration)
    first = None
    for repeat in (0, 1):
        per_domain = {k: [] for k in ("raw", *t.HOOKS)}
        native = []
        for mask in range(4):
            a = io.native(x, "native", mask, repeat)
            b = io.native(x, "native-traced", mask, repeat)
            p = io.native(x, "raw", mask, repeat)
            require(encode(_view(a)) == encode(_view(b)))
            for name in ("nodes", "imports"):
                require(a["data"][name] == inventory[name])
            if mask == 3:
                require(encode(_view(b, True)) == encode(_view(traced[0], True)))
            _join(b["data"]["trace"], p["data"]["trace"])
            native.append(_view(b, True))
            per_domain["raw"].append(p["data"]["trace"])
        for mask in range(4):
            donor = [c["raw"] for c in per_domain["raw"][mask ^ 2]["cases"]]
            for mode in t.HOOKS:
                trial = io.native(x, mode, mask, repeat, donor if mode == "crossover" else None)
                per_domain[mode].append(trial["data"]["trace"])
        table = effects(per_domain)
        from .interventions import interaction

        require(interaction(table["integer"], table["red"], 2))
        semantic = key("path", [registration, native, per_domain, table])
        if repeat:
            require(semantic == first, "trial drift")
        first = semantic
        summary = dict(
            table,
            semantic=semantic,
            registration=registration,
            failed_nodes=[[row[0] for row in d["rows"] if row[2] == "failed"] for d in native],
        )
        io.bind("interventions", dict(repeat=repeat), summary)
    require(len(io.attempts) == 60)
    return summary


def _engine(root):
    import subprocess

    version, ram, cpu = (
        subprocess.check_output(
            [
                t.legacy.sandbox.DOCKER,
                "info",
                "--format",
                "{{.ServerVersion}} {{.MemTotal}} {{.NCPU}}",
            ],
            timeout=15,
        )
        .decode()
        .split()
    )
    return dict(version=version, ram=int(ram), cpu=int(cpu), host=benchmark.detect(root))


def admit(info):
    require(set(info) == {"version", "ram", "cpu", "host"})
    require(type(info["version"]) is str and info["version"])
    require(all(type(info[k]) is int for k in ("ram", "cpu")))
    if info["ram"] < 1024 * M or info["cpu"] < 1:
        raise Incomplete("insufficient Docker resources")
    if old.capacity(**info["host"], workers=1) == 0:
        raise Incomplete("host admission")


def _measure(io):
    plan = io.plan
    spec = plan["input"]
    name = spec["name"]
    engine = io.take("engine", {}, lambda: _engine(io.writer.root))
    admit(engine)
    sources = [intake.load(row) for row in spec["rows"]]
    ancestors = intake.ancestry(sources)
    jobs = []
    families = {}
    for x in sources:
        p = x.record["plan"]
        origin = p["origin"]
        io.bind(
            "intake",
            dict(source=x.id),
            dict(
                record=x.record,
                modes=intake.modes(x),
                revisions=sorted(x.ancestry),
                family=ancestors[origin],
                starter=intake.starter(x, x.files),
            ),
        )
        pair = [io.native(x, "native", -1, r) for r in range(2)]
        inv = intake.inventory(x, pair[0]["request"]["selectors"], pair)
        item = dict(
            source=x.id,
            origin=origin,
            nodes=len(inv["nodes"]),
            inventory=key("inventory", inv),
            skipped=sum(row[2] == "skipped" for row in inv["rows"]),
        )
        families[origin] = item
        io.bind("baseline", dict(source=x.id), item)
        if name == "flow":
            item["flow"] = _flow(io, x, inv, pair)
        else:
            from .interventions import census

            index = census(x)
            io.bind("census", dict(source=x.id), index)
            item["census"] = key("census", index)
            item["static"] = index["summary"]
            jobs.extend(
                (origin + "/" + n, b) for n, b in x.files.items() if s.production(n, p["roots"])
            )
    timing = None
    if name == "open":
        require(len(io.attempts) == 2 * len(sources) == 22 and len(jobs) == 118)
        timing = schedule(io, jobs)
    return dict(
        profile="discovery",
        study=name,
        diagnostic="observed",
        engine=engine,
        qualification="HOLD",
        authorized_rollouts=0,
        semantic=key("diagnostic", [spec, families]),
        families=families,
        builds=len(io.attempts),
        physical=io.attempts,
        cpu=timing,
        nonces=sorted(io.seen),
    )


def _plan(name, lock, workers, nonce, started):
    require(type(workers) is int and workers in (1, 2))
    require(type(nonce) is str and NONCE.fullmatch(nonce))
    require(type(started) is int and 0 < started <= int(time.time()))
    spec = registered(name, lock)
    manifest = producer()
    require(spec["producer"] == key("producer", manifest))
    return dict(
        input=spec,
        lock=lock,
        producer=manifest,
        operations=OPS[name],
        profile="discovery",
        workers=workers,
        nonce=nonce,
        started=started,
    )


def derive(conn, plan, run):
    current = _plan(
        plan["input"]["name"], plan["lock"], plan["workers"], plan["nonce"], plan["started"]
    )
    require(encode(plan) == encode(current), "producer or input drift")
    cursor = Cursor(stream(conn, run))
    io = Exchange(plan, events=cursor)
    io.bind("start", plan, run)
    report = _measure(io)
    require(next(cursor, None) is None, "surplus receipt")
    return report


def check(name, lock, run, workers=2):
    root = _run(run)
    plan = _plan(name, lock, workers, secrets.token_hex(16), int(time.time()))
    with Writer(root, plan) as writer:
        live = _measure(Exchange(plan, writer=writer))
        publication = writer.seal(live)
        require(encode(live) == encode(read(root / "report.json")))
        return publication


def verify(run, lock):
    root = _run(run)
    if not regular(root / "manifest.json").exists():
        _unpublished(root)
    if not lock:
        raise Incomplete("missing release lock")
    require(sum(regular(p).stat().st_size for p in root.iterdir()) <= 8192 * M)
    seal = read(root / "manifest.json")
    require(set(seal) == {"files", "run", "tip"} and key("release", seal) == lock, "wrong lock")
    require(set(seal["files"]) == {"input.json", "report.json", "evidence.sqlite3"})
    require(seal["files"] == artifacts(root), "artifact drift")
    plan = read(root / "input.json")
    require(seal["run"] == key("study", [plan, run]))
    path = root / "evidence.sqlite3"
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        conn.execute("PRAGMA trusted_schema=OFF")
        require(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        require(
            conn.execute("SELECT hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            == (seal["tip"],)
        )
        report = derive(conn, plan, seal["run"])
    finally:
        conn.close()
    require(encode(report) == encode(read(root / "report.json")))
    require(seal["files"] == artifacts(root) and seal == read(root / "manifest.json"))
    return report


def compare(first, second):
    require(first[0] != second[0] and first[1] != second[1])
    a, b = (verify(*pair) for pair in (first, second))
    require(a["semantic"] == b["semantic"] and a["builds"] == b["builds"])
    require(not set(a["nonces"]).intersection(b["nonces"]))
    return dict(semantic=a["semantic"], builds=[a["builds"], b["builds"]], disjoint=True)


def _unpublished(root):
    """Check the committed prefix including the WAL. Never continue a dispatch."""
    import tempfile

    db = regular(root / "evidence.sqlite3")
    if not db.exists():
        raise Incomplete("missing ledger")
    plan = read(root / "input.json")
    run = key("study", [plan, root.name])
    wal = regular(root / "evidence.sqlite3-wal")
    paths = [db, wal] if wal.exists() else [db]
    require(all(p.is_file() and p.stat().st_nlink == 1 for p in paths))
    n = sum(p.stat().st_size for p in paths)
    if n > 8192 * M or shutil.disk_usage(root).free < 1025 * M + 3 * n:
        raise Incomplete("recovery disk gate")
    hashes = {p: evidence.file_hash(p) for p in paths}
    with tempfile.TemporaryDirectory(dir=root.parent) as scratch:
        for p, h in hashes.items():
            target = Path(scratch) / p.name
            shutil.copyfile(p, target)
            if evidence.file_hash(target) != h or evidence.file_hash(p) != h:
                raise Incomplete("changing ledger")
        if wal.exists() != (wal in paths):
            raise Incomplete("changing WAL")
        conn = sqlite3.connect(Path(scratch) / db.name)
        try:
            conn.execute("PRAGMA trusted_schema=OFF")
            require(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
            for i, (intent, output) in enumerate(stream(conn, run)):
                if not i:
                    require(
                        intent["op"] == "start"
                        and intent["params"] == plan
                        and output["payload"] == run
                    )
        finally:
            conn.close()
    raise Incomplete("unpublished prefix")
