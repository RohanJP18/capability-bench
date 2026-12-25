import sqlite3

import pytest


def test_persistence(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "Ledger", None))
    path = tmp_path / "crash"
    with a.Ledger(path, {"study": "example"}) as db:
        job = db.intent("native", {"source": "test"})
        with pytest.raises(ValueError):
            db.seal()
    with pytest.raises(a.Incomplete):
        a.verify(path, "0" * 64)
    with pytest.raises(FileExistsError):
        a.Ledger(path, {})
    with sqlite3.connect(path / "evidence.sqlite3") as con:
        con.execute("update events set seq=9 where kind='intent' and job=?", (job,))
    con.close()
    with pytest.raises(ValueError):
        a.verify(path, "0" * 64)


def test_atomic_release(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "verify", None))
    path = tmp_path / "ok"
    with a.Ledger(path, {"study": "example"}) as db:
        job = db.intent("source", {"value": "plain"})
        db.end(job, {"n": 1})
        with pytest.raises(ValueError):
            db.end(job, {"n": 2})
        lock = db.seal()
    assert a.verify(path, lock)["production"] == "BLOCKED"
    with pytest.raises(ValueError):
        a.verify(path, "1" * 64)
    data = path / "report.json"
    src = data.read_bytes()
    data.write_bytes(src + b" ")
    with pytest.raises(ValueError):
        a.verify(path, lock)
    data.write_bytes(src)
    with sqlite3.connect(path / "evidence.sqlite3") as con:
        con.execute("update events set body='{}' where kind='result'")
    con.close()
    with pytest.raises(ValueError):
        a.verify(path, lock)


def test_disk_reservation():
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "reserve", None))
    assert a.pack(32) == [6, 6, 6, 6, 6, 2]
    assert a.pack(2, True) == [1, 1]
    m = 1 << 20
    assert a.reserve((8192 - 17) * m, 0, (1024 + 16) * m) == 16 * m
    for used, pending, free in [
        ((8192 - 17) * m + 1, 0, 9999 * m),
        (0, 0, 1040 * m - 1),
        (8175 * m, 1, 9999 * m),
    ]:
        with pytest.raises(a.Incomplete):
            a.reserve(used, pending, free)


def test_capacity():
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "capacity", None))
    assert a.capacity(4, 1536, 1536, 2) == 2
    assert a.capacity(4, 1024, 1536, 2) == 1
    assert a.capacity(4, 1023, 1536, 2) == 0
    with pytest.raises(ValueError):
        a.capacity(4, 4000, 4000, 4)


def test_matched_schedule(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "schedule", None))
    # Each process needs a measurable workload on coarse Windows CPU clocks.
    jobs = [(str(i), b"def f(v):return v<=3\n" * 320) for i in range(6)]
    with a.Ledger(tmp_path / "bench", {"study": "test"}) as db:
        results = a.schedule(jobs, db, 2)
        assert len(results) == 16 and [x["workers"] for x in results[::2]] == [
            1,
            2,
            2,
            1,
            1,
            2,
            2,
            1,
        ]
        assert len(set(r["semantic"] for r in results)) == 1
        assert all(
            r["high"] <= r["workers"] * 2 and r["peak"] > 0 and r["cpu"] > 0 for r in results
        )
        assert len({r["attempt"] for r in results}) == 16
        db.seal()


def test_cold_manifest(tmp_path):
    from experiments.full_application_rl.v13.local_generation import __main__ as m

    assert callable(getattr(m, "validate_plan", None))
    from experiments.full_application_rl.v13.local_generation import sources as s

    from .test_runtime import load_source

    src = load_source()
    item = dict(src.record["plan"], approval=src.id)
    plan = m.make_plan([item], ["baseline"], 1)
    lock = s.key("input", plan)
    m.validate_plan(plan, lock, "discovery")
    for digest, profile in ((lock, "scored"), ("a" * 64, "discovery")):
        with pytest.raises(ValueError):
            m.validate_plan(plan, digest, profile)
    with pytest.raises(ValueError):
        m.validate_plan(dict(plan, seed=11), lock, "discovery")
    with pytest.raises(ValueError):
        m.directory("../escape")


def test_protected_flow():
    from experiments.full_application_rl.v13.local_generation import __main__ as m

    assert callable(getattr(m, "validate_plan", None))
    from experiments.full_application_rl.v13.local_generation import audit
    from experiments.full_application_rl.v13.local_generation import sources as s

    from .test_runtime import load_source

    x = load_source()
    plan = m.make_plan([dict(x.record["plan"], approval=x.id)], ["baseline"], 1)
    plan.update(profile="scored", operations=m.OPS)
    with pytest.raises(audit.Incomplete):
        m.validate_plan(plan, s.key("input", plan), "scored")


def test_replay(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import oracle

    assert callable(getattr(a, "compare", None))
    results = []
    for i in range(3):
        z = [("z", 1), ("a", 2)]
        with a.Ledger(tmp_path / str(i), {"study": "test"}) as db:
            db.end(db.intent("frame", {}), oracle.frame([dict(z if i < 2 else reversed(z))]))
            results.append((db.root, db.seal()))
    assert a.compare(results[0], results[1])
    assert not a.compare(results[0], results[2])


def test_phase_succession(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(a, "stage", None))
    import hmac

    def sign(lane, body):
        return hmac.digest(lane.encode(), s.encode(body), "sha256").hex()

    def authenticate(lane, body, sig):
        s.require(sign(lane, body) == sig)
        return True

    def walk(phase, previous, count=3, break_after=None, wrong=False):
        scopes = {}
        lanes = a.lanes(phase)
        for lane in lanes:
            expected = [s.key("subject", [lane, i]) for i in range(count if lane == "open" else 2)]
            scopes[lane] = expected
        plan = {"study": "fixture", "scope": scopes, "registry": "test-only"}
        ready = {}
        for lane, keys in scopes.items():
            parent = a.PHASES[a.PHASES.index(phase) - 1]
            local = s.key("out", [parent, "intake" if phase == 2 else lane]) if phase != 0 else None
            payloads = [
                ["fixture", phase, lane, previous, local, i, k] for i, k in enumerate(keys, 1)
            ]
            ready[lane] = [(p, sign(lane, p)) for p in payloads]
        if wrong:
            ready[lanes[-1]].pop()

        def child(lane, permit):
            if break_after == lane:
                raise a.Incomplete("child interrupted")
            data = dict(
                permit=permit,
                coverage=s.key("inputs", scopes[lane]),
                output=s.key("out", [phase, lane]),
                ledger=s.key("ledger", permit),
            )
            return data, sign(lane, ["completion", data])

        return a.stage(plan, phase, previous, ready, tmp_path, authenticate, child)

    last = None
    for phase in a.PHASES:
        if phase == 2:
            with pytest.raises(ValueError):
                walk(phase, last, wrong=True)
        prior = last
        last = walk(phase, last)
        with pytest.raises(FileExistsError):
            walk(phase, prior)
    assert last
    assert a.replay_joins(tmp_path, "fixture", authenticate) == last
    tmp_path = tmp_path / "crash"
    last = walk(0, None)
    last = walk(1, last)
    with pytest.raises(a.Incomplete):
        walk(2, last, break_after="evaluation")
    with pytest.raises(FileExistsError):
        walk(2, last)
    with pytest.raises(a.Incomplete):
        a.replay_joins(tmp_path, "fixture", authenticate)


def test_diagnostic_replay():
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(a, "audit_pilots", None))
    if not (s.ROOT / "baseline-pilot-01").exists():
        pytest.skip("local study not present")
    stats = a.audit_pilots(
        s.ROOT,
        {
            "baseline-pilot-01": "53196724aedaf0d17adf9eec41017b9ab2d92ed8d524978a253baf8c387bbc32",
            "trace-pilot-02": "4afe430af2ea176979d7412927fd293599679888b325d40cfe3f00b4cdb5f951",
            "history-open-01": "ab7c67fa2ca5b91eb615fe5864cb993b31219446acb590d3c2ee285a17692bb1",
            "history-overlays-01": (
                "2163f5ea954446531b5843f8049adbc86e975e1ff4a8c9297eefce01b9cdcd6f"
            ),
            "history-replay-02": "f4a31e43f47486a1743c8ac3f144c2cd498b2bfbf5bf5195addbd82fa7b1aeba",
            "discovery-screen-01": (
                "735114daa16ff79cc3a6d8adb134c69cc8772d00aafdb086078317b5d044fc35"
            ),
            "open-controls-01": "1954f3c31772898cb8f45eebb13fc1aa93f765e69f8ad04ae7922640434390fc",
            "worker-pairs-01": "18ccae778903e1de0dacb8bad07d94d313a76cbf1609f04453d8a13c1cec5e70",
        },
    )
    assert stats["baseline"]["passed"] == 6684
    assert stats["controls"]["public_only"] == [0, 14]
    assert stats["history"]["distinct"] == 747
    assert stats["screen"]["native_hit"] == 15
    assert stats["replay"]["native_hit"] == 4


def test_probe_replay_rejects_duplicates():
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "fresh", None))
    seen = set()
    a.fresh(seen, "a" * 32)
    with pytest.raises(ValueError):
        a.fresh(seen, "a" * 32)
    with pytest.raises(ValueError):
        a.fresh(seen, "xx")


def test_truncated_plan(tmp_path):
    from experiments.full_application_rl.v13.local_generation import __main__ as main
    from experiments.full_application_rl.v13.local_generation import audit as a

    from .test_runtime import load_source

    x = load_source()
    plan = main.make_plan([dict(x.record["plan"], approval=x.id)], ["baseline"], 1)
    with a.Ledger(tmp_path / "short", plan) as db:
        with pytest.raises((ValueError, a.Incomplete)):
            db.seal()
    with a.Ledger(tmp_path / "false", plan) as db:
        db.end(db.intent("summary", {}), {"false": 1})
        with pytest.raises(ValueError):
            db.seal()


def test_physical_cpu_identity(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    results = []
    for rep in (0, 1):
        with a.Ledger(tmp_path / str(rep), {"study": "cpu-test"}) as db:
            db.end(
                db.intent("cpu", {}),
                [[["unit", "h", 5, 2, []], "a" * 31 + str(rep), 12 + rep, 1, 10]],
            )
            db.end(db.intent("timing", {}), dict(wall=15 + rep))
            results.append((db.root, db.seal()))
    assert a.compare(*results)


def test_prespecified_execution():
    from experiments.full_application_rl.v13.local_generation import audit as a

    assert callable(getattr(a, "register", None))
    from .test_runtime import frozen_sample, load_source

    src = load_source()
    plan = a.register(src, frozen_sample(), frozen_sample(trace=True))
    assert len(plan["candidates"]) == 16 and len(plan["bindings"]) == 16
    assert all(
        v["candidate"] == c["cid"]
        for v, c in zip(plan["bindings"], plan["candidates"], strict=True)
    )


def test_announced_history():
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    from .test_runtime import load_source

    load_source()
    inventories = a.registrations([p["origin"] for p in s.OPEN])
    assert (
        len(inventories) == 12
        and s.key("regressions", inventories)
        == "0975b21a85849c59af2c9b3534556de0531f49592db13476193335d4fe9c18a0"
    )
    assert a.registrations(["hukkin/tomli"]) == []
    (item,) = a.registrations(["python-validators/validators"])
    assert item in inventories and item["approval"] == s.intake(item).id


def test_history_exact_replays():
    import copy

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    path = s.ROOT / "history-replay-02"
    if not path.exists():
        pytest.skip("local history absent")
    with sqlite3.connect(
        (path / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    ) as con:
        trials = []
        use = False
        for req, out in a.chain(con, a.read(path / "manifest.json")["run"]):
            if req["op"] == "source":
                use = req["params"]["revision"].startswith("f7aa5930")
                if use:
                    x = s.intake(req["params"])
            elif use and req["op"] == "native":
                trials.append(out["payload"])
    con.close()
    assert a.history_result(x, trials)["status"] == "native_hit"
    for dup in (trials[:3], trials[:3] + [trials[2]], trials[::-1]):
        with pytest.raises(ValueError):
            a.history_result(x, dup)
    changed = copy.deepcopy(trials)
    v = changed[-1]
    q = v["request"]
    q["files"][q["suite"][0]] = "a" * 64
    q["variant"] = v["data"]["before"] = v["data"]["after"] = s.sha(s.encode(q["files"]))
    v["request_id"] = s.key("native", q)
    with pytest.raises(ValueError):
        a.history_result(x, changed)


def test_timing_binding():
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    vals = [[["x"], "1" * 32, 10, 300, 1], [["y"], "2" * 32, 20, 400, 2]]
    job = "3" * 64
    meta = dict(job=job)
    sample = dict(
        attempt=job,
        semantic=s.key("cpu", [["x"], ["y"]]),
        workers=2,
        cold=False,
        pids=[1, 2],
        peak=400,
        wall=5,
        cpu=30,
        files=2,
        high=2,
    )
    a.timing_receipt(job, meta, sample, vals, 2, False, cold_pids=[1, 2])
    with pytest.raises(ValueError):
        a.timing_receipt(job, meta, sample, vals, 2, False, cold_pids=[3, 4])
    for k, v in [
        ("attempt", "other"),
        ("cpu", 0),
        ("wall", False),
        ("pids", [1]),
        ("high", 0),
        ("high", 3),
        ("files", 3),
        ("workers", True),
        ("cold", 0),
    ]:
        with pytest.raises(ValueError):
            a.timing_receipt(job, meta, dict(sample, **{k: v}), vals, 2, False)
    with pytest.raises(ValueError):
        a.timing_receipt("4" * 64, meta, sample, vals, 2, False)


def test_reject_unknown_job_schema(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    for i, plan in enumerate(
        [dict(profile="discovery", schema="lg0"), dict(profile="scored", schema="lg1")]
    ):
        with a.Ledger(tmp_path / str(i), plan) as db:
            with pytest.raises(ValueError):
                db.seal()


def test_trace_overflow_abstains():
    import copy

    from experiments.full_application_rl.v13.local_generation import audit as a

    from .test_runtime import frozen_sample, load_source

    x = load_source()
    clean = frozen_sample()
    traced = copy.deepcopy(frozen_sample(trace=True))
    traced["data"]["trace"]["overflow"] = True
    plan = a.register(x, clean, traced)
    assert plan["trace_status"] == "overflow"
    assert plan["candidates"] == plan["bindings"] == []
    assert len(plan["history"]["leads"]) == len(plan["overlays"]) == 14
    assert len({p["starter"] for p in plan["overlays"]}) == 14
    assert all(p["qualified"] is False for p in plan["overlays"])
    traced["data"]["rows"].pop()
    with pytest.raises(ValueError):
        a.register(x, clean, traced)


def test_registration_drift():
    import copy

    from experiments.full_application_rl.v13.local_generation import audit as a

    from .test_runtime import frozen_sample, load_source

    src = load_source()
    clean = frozen_sample()
    traced = copy.deepcopy(frozen_sample(trace=True))
    traced["request"]["source"] = "0" * 64
    with pytest.raises(ValueError):
        a.register(src, clean, traced)


def test_complete_repeat_binding():
    from copy import deepcopy

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    path = s.ROOT / "screen-02a"
    if not path.exists():
        pytest.skip("retained intervention panel absent")
    manifest = a.read(path / "manifest.json")
    assert (
        s.key("release", manifest)
        == "8a3380cbdeaf56c27536ce78b945436783132f94fae4566e4f64e8d71e063d34"
    )
    sources = {}
    base = {}
    batch = []
    hits = 0
    db = sqlite3.connect(
        (path / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        for req, out in a.chain(db, manifest["run"]):
            v = out["payload"]
            if req["op"] == "source":
                sources[req["params"]["approval"]] = req["params"]
            if req["op"] == "generate":
                pool = {row["cid"]: row for row in v["candidates"]}
            if req["op"] == "native":
                if req["params"]["marker"]:
                    base[req["params"]["source"]] = v
                batch = (batch + [v])[-2:]
            if req["op"] != "intervention" or v[0] != "named_assertion":
                continue
            b = req["params"]
            c = pool[b["candidate"]]
            x = s.intake(sources[c["source"]])
            hits += 1

            def observe(pair, x=x, c=c, b=b):
                return a.paired_result(x, base[x.id], c, b, pair)[0]

            if len(b["assertions"]) != 1:
                assert observe(batch) == "ambiguous_assertion"
                continue
            assert observe(batch) == "named_assertion"
            for fault in ("import", "message", "other"):
                bad = deepcopy(batch)
                d = bad[1]["data"]
                if fault == "import":
                    d["imports"].remove(c["edits"][0]["path"])
                if fault == "message":
                    next(row for row in d["rows"] if row[2] == "failed")[3][3] = (
                        "assert something_else"
                    )
                if fault == "other":
                    other = next(
                        (row for row in d["rows"] if row[2] == "failed" and row[0] != b["witness"]),
                        None,
                    )
                    if not other:
                        continue
                    other[2:4] = ["passed", None]
                try:
                    verdict = observe(bad)
                except ValueError:
                    continue
                assert verdict != "named_assertion"
    finally:
        db.close()
    assert hits == 13


def test_emergency_wal(tmp_path):
    import subprocess
    import sys

    from experiments.full_application_rl.v13.local_generation import audit as a

    folder = tmp_path / "abrupt"
    script = """import os,sys
from experiments.full_application_rl.v13.local_generation import audit as a
db=a.Ledger(sys.argv[1],dict(study="crash"))
db.intent("native",{"input":"committed"})
os._exit(42)
"""
    assert (
        subprocess.run([sys.executable, "-B", "-c", script, str(folder)], timeout=20).returncode
        == 42
    )
    assert (folder / "evidence.sqlite3-wal").stat().st_size > 0
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(a.Incomplete, match="unresolved intent"):
        a.verify(folder, "0" * 64)
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}


def test_full_write_reservation(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation import audit as a

    with a.Ledger(tmp_path / "quota", {"study": "cap"}) as db:
        free = (1024 + 16 + 1) * a.M

        class Disk:
            def __init__(self):
                self.free = free

        monkeypatch.setattr(a.shutil, "disk_usage", lambda f: Disk())
        index = db.seq
        with pytest.raises(a.Incomplete):
            db.intent("native", {"oversize": "a" * (2 * a.M)})
        assert db.seq == index and db.pending is None


def test_durable_wall(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    vals = [[["x"], "1" * 32, 10, 300, 1]]
    job = "3" * 64
    sample = dict(
        attempt=job,
        semantic=s.key("cpu", [["x"]]),
        workers=1,
        cold=False,
        pids=[1],
        peak=300,
        wall=50,
        cpu=10,
        files=1,
        high=1,
    )
    a.timing_receipt(job, dict(job=job), sample, vals, 1, False, elapsed=50, cold_pids=[1])
    with pytest.raises(ValueError):
        a.timing_receipt(job, dict(job=job), dict(sample, wall=1), vals, 1, False, elapsed=50)


def test_exact_history_provenance():
    import copy

    from experiments.full_application_rl.v13.local_generation import audit as a

    from .test_runtime import frozen_sample

    left = frozen_sample()
    right = copy.deepcopy(left)
    assert a.repeated_modules([left, right], set(left["data"]["imports"]))
    right["data"]["imports"].pop()
    assert not a.repeated_modules([left, right], set(left["data"]["imports"]))
    assert not a.repeated_modules([left, left], {"ghost.py"})


def test_bare_discovery(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    with a.Ledger(
        tmp_path / "bare", dict(profile="discovery", producer="xx", operations=["baseline"])
    ) as db:
        with pytest.raises(ValueError):
            db.seal()


def test_time_includes_commit(tmp_path, monkeypatch):
    import time

    from experiments.full_application_rl.v13.local_generation import audit as a

    with a.Ledger(tmp_path / "delay", dict(study="probe")) as db:
        original = db._append

        def delayed(kind, job, body):
            time.sleep(0.04)
            original(kind, job, body)

        monkeypatch.setattr(db, "_append", delayed)
        result = db.end(db.intent("cpu", {}), [])
        assert result >= 40_000_000


def test_null_commitments():
    from experiments.full_application_rl.v13.local_generation import audit as a

    permit = dict(study="a", previous=None, lane="intake", input=None, phase=0)
    receipt = dict(permit=permit, coverage=None, output=None, ledger=None)
    data = dict(study="a", phase=0, parent=None, children=dict(intake=[permit, receipt, "invalid"]))
    with pytest.raises(ValueError):
        a._check_join(data, 0, None, lambda *_: None)


def test_history_assertion_forgery():
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    root = s.ROOT / "history-replay-02"
    if not root.exists():
        pytest.skip("missing discovery study")
    db = sqlite3.connect(
        (root / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    active = False
    count = 0
    try:
        for req, out in a.chain(db, a.read(root / "manifest.json")["run"]):
            if req["op"] == "source":
                active = req["params"]["revision"][:8] in ("f7aa5930", "9631d16c")
                if active:
                    src = s.intake(req["params"])
                    trials = []
            if active and req["op"] == "native":
                trials.append(out["payload"])
                if len(trials) == 4:
                    for trial in trials[2:]:
                        for row in trial["data"]["rows"]:
                            if row[2] == "failed":
                                row[3][2] = 999999999
                    assert a.history_result(src, trials)["status"] != "native_hit"
                    count += 1
        assert count == 2
    finally:
        db.close()


def test_independent_replays(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    releases = []
    for i, (study, nonce) in enumerate(
        [("cpu-test", "a"), ("cpu-test", "a"), ("cpu-test", "b"), ("test", "c")]
    ):
        with a.Ledger(tmp_path / str(i), {"study": study}) as db:
            db.end(db.intent("cpu", {}), [[["unit", "h", 5, 2, []], nonce * 32, 12, 1, 10]])
            releases.append((db.root, db.seal()))
    plain = a.verify(*releases[0])
    assert not a.compare(plain, plain)
    assert not a.compare(releases[0], releases[0])
    assert not a.compare(releases[0], releases[1])
    assert a.compare(releases[0], releases[2])
    assert not a.compare(releases[0], releases[3])


def test_foreign_ready(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    # An old message can be validly signed and yet belong to another study.
    message = [0, "intake", None, 1, "x"]
    record = {"intake": [(message, "previously-verified")]}
    for study in ("one", "two"):
        with pytest.raises(ValueError):
            a.stage(
                dict(study=study, registry="test-only", scope={"intake": ["x"]}),
                0,
                None,
                record,
                tmp_path,
                lambda *_: None,
                lambda *_: pytest.fail("foreign dispatch"),
            )


def test_child_before_dispatch(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    seen = []
    previous = None
    parents = {}
    for phase in (0, 1, 2):
        lanes = a.lanes(phase)
        scope = {k: ["id"] for k in lanes}
        messages = {
            lane: [
                (
                    [
                        "test",
                        phase,
                        lane,
                        previous,
                        parents.get(lane, parents.get("intake")),
                        1,
                        "id",
                    ],
                    "test",
                )
            ]
            for lane in lanes
        }

        def dispatch(lane, permit):
            seen.append(lane)
            parents[lane] = s.key("child", permit)
            return dict(
                permit=permit,
                coverage=permit["input"],
                output=parents[lane],
                ledger="bad" if lane == "open" else s.key("ledger", permit),
            ), "test"

        args = (
            dict(study="test", registry="test-only", scope=scope),
            phase,
            previous,
            messages,
            tmp_path,
            lambda *_: True,
            dispatch,
        )
        if phase == 2:
            with pytest.raises(ValueError):
                a.stage(*args)
            assert seen == ["intake", "intake", "open"]
        else:
            previous = a.stage(*args)


def test_denied_authenticator(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    plan = dict(study="one", scope={"intake": ["x"]}, registry="test-only")
    msg = ["one", 0, "intake", None, None, 1, "x"]
    with pytest.raises(ValueError):
        a.stage(
            plan,
            0,
            None,
            {"intake": [(msg, "bad")]},
            tmp_path,
            lambda *_: False,
            lambda *_: pytest.fail("denied dispatch"),
        )
    with pytest.raises(ValueError):
        a._check_join(dict(phase=False, parent=None), 0, None, lambda *_: True)


def test_worker_deadline(monkeypatch, tmp_path):
    import concurrent.futures as cf

    from experiments.full_application_rl.v13.local_generation import audit as a

    closed = []

    class Child:
        def is_alive(self):
            return False

        def join(self, timeout):
            assert timeout >= 0

    class Busy:
        _processes = {1: Child()}

        def __init__(self, *args, **kwargs):
            pass

        def submit(self, *_):
            return self

        def result(self, timeout):
            raise TimeoutError("worker hung")

        def shutdown(self, wait, cancel_futures):
            closed.append(wait)

    monkeypatch.setattr(cf, "ProcessPoolExecutor", Busy)
    with a.Ledger(tmp_path / "deadline", {"study": "timeout"}) as ledger:
        with pytest.raises((a.Incomplete, TimeoutError)):
            a.schedule([("x", b"x=1")], ledger, 1)
    assert closed == [False]


def test_manifest_barrier(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation import audit as a

    path = tmp_path / "manifest.json"
    with monkeypatch.context() as patch:

        def fail(fd):
            raise OSError("injected sync failure")

        patch.setattr(a.os, "fsync", fail)
        with pytest.raises(OSError, match="injected"):
            a.write(path, dict(state="incomplete"))
    assert not path.exists()
    assert len(list(tmp_path.iterdir())) == 1
    clean = tmp_path / "new-run"
    clean.mkdir()
    target = clean / "manifest.json"
    a.write(target, dict(state="first"))
    with pytest.raises(FileExistsError):
        a.write(target, dict(state="second"))
    assert a.read(target) == dict(state="first")
    assert list(clean.iterdir()) == [target]


def test_empty_scope_refused(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a

    scope = {lane: [] for lane in a.lanes(0)}
    plan = dict(study="fixture", registry="test-only", scope=scope)
    with pytest.raises(ValueError):
        a.stage(plan, 0, None, scope, tmp_path, lambda *_: True, lambda *_: pytest.fail("dispatch"))
    assert not list(tmp_path.rglob("*.permit"))
