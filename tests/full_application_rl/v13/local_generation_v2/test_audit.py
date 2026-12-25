"""Adversarial transport, worker and intervention checks."""

import copy
import sqlite3

import pytest

from experiments.full_application_rl.v13.local_generation import audit as old
from experiments.full_application_rl.v13.local_generation import sources as s


def test_replay(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    plan = {"trial": "example"}
    with a.Writer(tmp_path / "lost", plan) as writer:
        writer.intent("lost", {})
        with pytest.raises(ValueError):
            writer.intent("overlap", {})
        with pytest.raises(a.Incomplete):
            list(a.stream(writer.conn, writer.run))
    with a.Writer(tmp_path / "bad", plan) as writer:
        request = {"mask": 0}
        writer.end(writer.intent("observation", request), [1, 0])
        stages = list(a.stream(writer.conn, writer.run))
        assert stages[-1][1]["payload"] == [1, 0]
        with pytest.raises(ValueError):
            list(a.stream(writer.conn, "a" * 64))
        with pytest.raises(sqlite3.IntegrityError):
            writer.conn.execute(
                "INSERT INTO events SELECT 50,kind,job,body,hash FROM events WHERE seq=1"
            )
        writer.conn.execute("UPDATE events SET body='{}' WHERE seq=2")
        with pytest.raises(ValueError):
            list(a.stream(writer.conn, writer.run))
    with pytest.raises(FileExistsError):
        a.Writer(tmp_path / "bad", plan)


def test_scheduler(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    assert a.sequence(dict(cpu=3, ram=1536, disk=1536), 2) == [1, 2, 2, 1, 1, 2, 2, 1]
    assert a.sequence(dict(cpu=3, ram=1024, disk=1536), 2) == [1]
    with pytest.raises(a.Incomplete):
        a.sequence(dict(cpu=1, ram=16000, disk=10000), 2)
    with pytest.raises(ValueError):
        a.sequence(dict(cpu=3, ram=1536, disk=1536), True)
    jobs = [("a.py", b"def a(v): return v < 2"), ("b.py", b"def b(v): return v*2")]
    result = [a.worker(j) for j in jobs]
    expected = [a.work(j) for j in jobs]
    detail = a.resources(result, expected, 1, 2, set())
    assert detail["cpu_interval"] >= detail["cpu"] >= 0
    with pytest.raises(ValueError):
        a.resources(result, expected, 1, 3, set())
    with pytest.raises(ValueError):
        a.resources(result, expected, 1, 2, {result[0][1]})
    for i in (0, 2, 3, 4, 5):
        bad = copy.deepcopy(result)
        bad[0][i] = -1
        with pytest.raises(ValueError):
            a.resources(bad, expected, 1, 2, set())
    with pytest.raises(old.Incomplete):
        old.reserve(8192 << 20, 1, 5000 << 20)
    with a.Writer(tmp_path / "disk", {}) as writer:
        monkeypatch.setattr(writer, "_admit", lambda n: (_ for _ in ()).throw(a.Incomplete()))
        with pytest.raises(a.Incomplete):
            writer.intent("full", {})
        assert writer.pending is None


def test_profiles():
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = s._read(s.OPEN[10])
    by_domain = {}
    for domain in ("raw", *t.HOOKS):
        probes = []
        for mask in range(4):
            files = t.variant(x, mask)
            donors = (
                [t.frame(t.normalized(mask ^ 2, c)) for c in t.CASES]
                if domain == "crossover"
                else None
            )
            req = t.request(x, files, "flow", domain, mask, 0, "a" * 64, donors)
            pos = t.maps(files, domain in t.HOOKS)
            probes.append(
                dict(maps=pos, cases=[t._expected(pos, files, req, None, c) for c in t.CASES])
            )
        by_domain[domain] = probes
    assert a.effects(by_domain)["red"] == [0, 0, 15, 255]
    for domain in by_domain:
        bad = copy.deepcopy(by_domain)
        bad[domain][0]["cases"][0]["result"][-1] = t.frame((7, 7, 7))
        with pytest.raises(ValueError):
            a.effects(bad)
    incomplete = copy.deepcopy(by_domain)
    incomplete["raw"][1]["cases"][0]["events"] = []
    with pytest.raises(ValueError):
        a.effects(incomplete)


def test_docker_gate():
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    ok = dict(version="test", ram=1024 << 20, cpu=1, host=dict(cpu=3, ram=2500, disk=4000))
    a.admit(ok)
    for key, value in [("ram", 1023 << 20), ("cpu", 0)]:
        with pytest.raises(a.Incomplete):
            a.admit(dict(ok, **{key: value}))
    with pytest.raises(ValueError):
        a.admit(dict(ok, cpu=True))


def test_interrupted_writer(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    monkeypatch.setattr(a, "ROOT", tmp_path)
    run = "interrupted"
    root = a._run(run)
    with a.Writer(root, {"study": "demo"}) as writer:
        writer.intent("raw", {"n": 1})
    with pytest.raises(a.Incomplete):
        a.verify(run, "a" * 64)
    path = root / "evidence.sqlite3"
    before = path.read_bytes()
    with sqlite3.connect(path) as db:
        db.execute("UPDATE events SET hash='tampered' WHERE seq=2")
    db.close()
    invalid = path.read_bytes()
    assert before != invalid
    with pytest.raises(ValueError):
        a.verify(run, "a" * 64)
    assert path.read_bytes() == invalid
    with pytest.raises(FileExistsError):
        a.Writer(root, {})


def test_native_join(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v2 import interventions as m

    x = intake.load(intake.rows("flow")[0])
    graph = m.paths(x)
    route = a.route(x)
    assert route["profile"] == "extended"
    assert route["enumeration"]["visits"] == [[0, 0, a.t.edits(x)]]
    assert route["enumeration"] == m.expand(
        x.record["plan"]["origin"], [route["path"]], a.t.edits(x)
    )
    assert route["path"] in graph["paths"] and route["id"] == a.key("D-static", route["path"])
    for mask in range(4):
        assert route["public"][mask] == intake.starter(x, a.t.variant(x, mask))
    assert len(set(route["public"])) == 4
    path = copy.deepcopy(route["path"])
    path[2][0][2] += 1
    monkeypatch.setattr(m, "paths", lambda _: dict(graph, paths=[path]))
    with pytest.raises(ValueError):
        a.route(x)


def test_replay_attempts():
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    def observations():
        yield (
            {"op": "observe", "params": {"mask": False}},
            {"ns": 3, "payload": 0, "status": "observed"},
        )

    for params in ({"mask": 0}, {"mask": False}):
        io = a.Exchange({}, events=a.Cursor(observations()))
        with pytest.raises(ValueError):
            io.bind("observe", params, False)
    io = a.Exchange({}, events=a.Cursor(iter(())))
    with pytest.raises(a.Incomplete):
        io.bind("observe", {}, 0)


def test_publication(tmp_path, monkeypatch):
    """A replay mismatch may not publish even a syntactically valid root."""
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    monkeypatch.setattr(a, "ROOT", tmp_path)
    monkeypatch.setattr(a, "derive", lambda *_: dict(ok=1))
    root = a._run("changed")
    with a.Writer(root, dict(test=True)) as writer:
        with pytest.raises(ValueError):
            writer.seal(dict(ok=True))
    assert not (root / "manifest.json").exists()
    other = a._run("pristine")
    with a.Writer(other, dict(test=True)) as writer:
        lock = writer.seal(dict(ok=1))
    assert a.verify("pristine", lock) == {"ok": 1}
    with pytest.raises(ValueError):
        a.verify("pristine", "a" * 64)
    (other / "report.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        a.verify("pristine", lock)
    manifest = a.read(other / "manifest.json")
    manifest["files"] = a.artifacts(other)
    (other / "manifest.json").write_bytes(s.encode(manifest))
    with pytest.raises(ValueError):
        a.verify("pristine", a.key("release", manifest))


def test_crosscheck_physical_site():
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a
    from experiments.full_application_rl.v13.local_generation_v2 import intake

    t = a.t
    x = intake.load(intake.rows("flow")[0])
    pos = t.maps(x.files, False)
    node = t.SELECTOR + "[white-three-digit]"
    case = t._expected(pos, x.files, {"domain": "native-traced", "mask": -1}, node, "#fff")
    raw = dict(maps=pos, cases=[case])
    reg = dict(route=a.route(x), sites=t.anchors(x, raw, "native-traced"))
    clean = [dict(request_id=str(i) * 64) for i in (1, 2)]
    tracked = [dict(request_id=str(i) * 64, data=dict(trace=copy.deepcopy(raw))) for i in (3, 4)]
    a.witness(x, reg, clean, tracked)
    step = copy.deepcopy(reg)
    step["sites"][0][4] += 2
    with pytest.raises(ValueError):
        a.witness(x, step, clean, tracked)
    tracked[1]["data"]["trace"]["cases"][0]["events"].pop()
    with pytest.raises(ValueError):
        a.witness(x, reg, clean, tracked)


@pytest.mark.parametrize(
    ("finish", "reason"), [("spill", "unresolved intent"), ("commit", "unpublished prefix")]
)
def test_actual_worker_crash(tmp_path, monkeypatch, finish, reason):
    """An abrupt exit on either side of COMMIT must never create a verified release."""
    import subprocess
    import sys

    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    monkeypatch.setattr(a, "ROOT", tmp_path)
    root = a._run("crash")
    child = """
import os,sys
from pathlib import Path
from experiments.full_application_rl.v13.local_generation_v2 import audit as a
db=a.Writer(Path(sys.argv[1]),{"name":"crash"})
job=db.intent("native",{"trial":7})
wal=db.root/"evidence.sqlite3-wal"
size=wal.stat().st_size
db.conn.execute("PRAGMA cache_size=5")
db.conn.execute("PRAGMA cache_spill=1")
db.conn.execute("BEGIN IMMEDIATE")
db.end(job,{"value":"a"*(256*1024)})
assert db.conn.in_transaction and wal.stat().st_size>size
if sys.argv[2]=="commit":
    db.conn.commit()
os._exit(73)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", child, str(root), finish], timeout=15, check=False
    )
    assert result.returncode == 73
    wal = root / "evidence.sqlite3-wal"
    assert wal.is_file() and wal.stat().st_size > 32
    before = a.artifacts(root)
    with pytest.raises(a.Incomplete, match=reason):
        a.verify("crash", "1" * 64)
    with pytest.raises(FileExistsError):
        a.Writer(root, {})
    assert a.artifacts(root) == before
