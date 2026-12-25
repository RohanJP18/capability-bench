import copy

import pytest


def load_source(i=0):
    from experiments.full_application_rl.v13.local_generation import sources as s

    path = s.ROOT / "intake/c7a2a8b31c6a5dad58e25b2e0a25e5e64506df896cfb6ffb8d39ac99af5c791d.json"
    if not path.exists():
        pytest.skip("local pinned bare input unavailable")
    return s.intake(s.decode(path.read_bytes())[i])


def test_native_repeats():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "execute", None))
    src = load_source()
    a = r.execute(src)
    b = r.execute(src, repeat=1)
    assert r.healthy(a, b), (a["data"]["error"], b["data"]["error"])
    assert not r.healthy(a, a)
    bad = copy.deepcopy(b)
    bad["data"]["imports"] = []
    assert not r.healthy(a, bad)


def test_observation_protocol():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "validate", None))
    src = load_source()
    a = r.execute(src)
    for k, v in (
        ("teardown", False),
        ("size", 8388609),
        ("shared", True),
        ("nonce", "spoof"),
        ("after", "changed"),
        ("stdout", "pass"),
        ("proxy", True),
        ("rows", []),
    ):
        bad = copy.deepcopy(a)
        bad["data"][k] = v
        with pytest.raises(ValueError):
            r.validate(bad)


def test_isolated_variant():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "execute", None))
    src = load_source()
    a = r.execute(src, marker=True)
    b = r.execute(src, repeat=1)
    assert a["data"]["fresh"] and b["data"]["fresh"] and r.healthy(a, b)
    assert a["request"]["marker"] and not b["request"]["marker"]


def test_trace_cap():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "bounded", None))
    result = {"trace": {"calls": ["x" * 1024] * 8200, "lines": [], "overflow": False}}
    import json

    raw = r.bounded(result)
    assert len(raw) < 8 << 20 and json.loads(raw)["trace"]["overflow"]
    with pytest.raises(ValueError):
        r.bounded({"trace": None, "error": "x" * (8 << 20)})


def test_historical_request():
    from experiments.full_application_rl.v13.local_generation import runtime as r
    from experiments.full_application_rl.v13.local_generation import sources as s

    item = s.REGRESSION[0]
    if not s.repo(item["origin"]).exists():
        pytest.skip("local input unavailable")
    src = s.intake(s.prepare(item))
    old, left = r.request(src, history=True)
    new, right = r.request(src)
    assert left["variant"] != right["variant"] and left["source"] == right["source"]
    assert all(old[n] == new[n] for n in left["suite"])
    with pytest.raises(ValueError):
        r.request(load_source(), history=True)


def test_empty_child_receipt():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "empty_receipt", None))
    data = r.empty_receipt("nonce", 2, "ImportError")
    assert data["code"] == 2 and not data["nodes"] and data["error"]
    assert not r.empty_receipt("other", 0, "")["rows"]
    assert r.empty_receipt("other", 0, "")["error"]


def test_probe_request():
    from experiments.full_application_rl.v13.local_generation import runtime as r
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(r, "control", None))
    item = next(p for p in s.REGRESSION if p["origin"] == "python-validators/validators")
    if not s.repo(item["origin"]).exists():
        pytest.skip("archived input unavailable")
    x = s.intake(s.prepare(item))
    a, q = r.control(x, "public_only", 0, True)
    assert q["probe"] and not q["suite"] and not any(k.startswith("tests/") for k in a)
    assert not any(k in q for k in ("expected", "verdict"))
    with pytest.raises(ValueError):
        r.control(x, "foreign", 1, True)
    with pytest.raises(ValueError):
        r.control(load_source(), "public_only", 1, True)


def test_dispatch_binding(monkeypatch):
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "_claim", None))
    src = load_source()
    files, req = r.request(src)
    with pytest.raises(ValueError):
        r._claim(files, dict(req, suite=["tests/other.py"]))
    files, req = r.request(src)
    r._claim(files, req)
    with pytest.raises(ValueError):
        r._claim(files, req)
    files, req = r.request(src)
    with pytest.raises(ValueError):
        r._claim(dict(files, other=b""), req)
    src.files["other"] = b""
    src.record["included"]["other"] = r.sha(b"")
    with pytest.raises(ValueError):
        r.request(src)


def frozen_sample(name="paired-open-b", kind="native", trace=False):
    import sqlite3

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    root = s.ROOT / name
    if not (root / "manifest.json").exists():
        pytest.skip("cold diagnostic not present")
    con = sqlite3.connect(
        (root / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        for req, b in a.chain(con, a.read(root / "manifest.json")["run"]):
            if req["op"] == kind and req["params"].get("trace") == trace:
                return b["payload"]
    finally:
        con.close()


def test_untrusted_transcript():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    trace = frozen_sample(trace=True)
    trace["data"]["trace"] = {"bogus": True}
    with pytest.raises(ValueError):
        r.validate(trace)
    row = frozen_sample()
    row["data"]["imports"] = ["ghost.py"]
    row["request"]["production"].append("ghost.py")
    row["request_id"] = r.key("native", row["request"])
    with pytest.raises(ValueError):
        r.validate(row)
    row = frozen_sample()
    row["data"]["rows"][1][2:4] = [
        "failed",
        ["assertion", row["request"]["suite"][0], -1, "assert"],
    ]
    row["data"]["code"] = row["data"]["status"] = 1
    with pytest.raises(ValueError):
        r.validate(row)


def test_probe_runtime_drift():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    result = frozen_sample("open-controls-01", "probe")
    result["request"]["base"] = "foreign"
    result["request_id"] = r.key("native", result["request"])
    with pytest.raises(ValueError):
        r.validate_probe(result)


def test_collection_outcome():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    assert callable(getattr(r, "collection", None))
    import sqlite3

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import sources as s

    folder = s.ROOT / "discovery-screen-01"
    if not folder.exists():
        pytest.skip("pilot unavailable")
    db = sqlite3.connect(
        (folder / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        bad = next(
            body["payload"]
            for _, body in a.chain(db, a.read(folder / "manifest.json")["run"])
            if body["status"] == "infra"
        )
    finally:
        db.close()
    assert r.collection(bad)
    bad["data"]["before"] = "x"
    with pytest.raises(ValueError):
        r.collection(bad)


def test_exact_receipt_types():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    sample = frozen_sample()
    for field, bad in [
        ("code", False),
        ("error", False),
        ("cpu", -1),
        ("peak", 513 << 20),
        ("ns", 0),
    ]:
        v = copy.deepcopy(sample)
        v["data"][field] = bad
        with pytest.raises(ValueError):
            r.validate(v)
    for bad in (0, None):
        v = copy.deepcopy(sample)
        v["data"]["rows"][0][4] = bad
        with pytest.raises(ValueError):
            r.validate(v)
    with pytest.raises(ValueError):
        r.validate(dict(sample, approved=True))
    v = copy.deepcopy(sample)
    v["data"]["imports"] *= 2
    with pytest.raises(ValueError):
        r.validate(v)


def test_builder_cordon(tmp_path):
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import runtime as r

    def launch(q):
        with pytest.raises(a.Incomplete):
            r.guarded_build(tmp_path, "2" * 32, lambda: None)
        return {"nonce": q, "teardown": True}

    q = "1" * 32
    assert r.guarded_build(tmp_path, q, lambda: launch(q))["nonce"] == q
    with pytest.raises(TimeoutError):
        r.guarded_build(tmp_path, "3" * 32, lambda: (_ for _ in ()).throw(TimeoutError()))
    with pytest.raises(a.Incomplete):
        r.guarded_build(tmp_path, "4" * 32, lambda: None)


def test_typed_probe():
    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import oracle as o
    from experiments.full_application_rl.v13.local_generation import runtime as r
    from experiments.full_application_rl.v13.local_generation import sources as s

    load_source()
    x = s.intake(a.registrations(["python-validators/validators"])[0])
    files, q = r.control(x, "alternate", 0, True)
    r._claim(files, q)
    assert q["probe"] == [o.frame(inputs) for inputs in o.range_panel()]


def test_frozen_roster_loss():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    a = frozen_sample(name="scale-06")
    b = copy.deepcopy(a)
    b["request"]["nonce"] = "1" * 32
    b["request"]["repeat"] = 1
    b["request"]["marker"] = False
    b["request_id"] = r.key("native", b["request"])
    b["data"]["nonce"] = b["request"]["nonce"]
    assert r.healthy(a, b)
    for v in (a, b):
        v["data"]["nodes"] = v["data"]["nodes"][:1]
        v["data"]["rows"] = v["data"]["rows"][:3]
    assert not r.healthy(a, b)


def test_impossible_trace():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    for field, index, value in (
        ("lines", 2, 10**7),
        ("calls", 5, 1 << 24),
        ("calls", 9, -100),
        ("calls", 9, 999998),
    ):
        a = frozen_sample(name="screen-06a", trace=True)
        r.validate(a)
        a["data"]["trace"][field][-1][index] = value
        with pytest.raises(ValueError):
            r.validate(a)


def test_acquisition_domain():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    for field, value in (
        (7, {"invented": ["int", 1]}),
        (7, {"wrong": ["record", []]}),
        (8, ["tuple", []]),
        (8, ["str", "x" * 256]),
    ):
        item = frozen_sample("screen-07a", trace=True)
        item["data"]["trace"]["calls"][0][field] = value
        with pytest.raises(ValueError):
            r.validate(item)


def test_skip_drift():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    item = frozen_sample("scale-07")
    rows = item["data"]["rows"]
    rows[0][2] = "skipped"
    del rows[1]
    with pytest.raises(ValueError):
        r.validate(item)


def test_collection_boundary():
    # Reuse a real collector failure. Change one existing observation field per copy.
    import sqlite3

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import runtime as r
    from experiments.full_application_rl.v13.local_generation import sources as s

    root = s.ROOT / "discovery-screen-01"
    if not (root / "manifest.json").exists():
        pytest.skip("cold diagnostic not present")
    db = sqlite3.connect(
        (root / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        receipt = next(
            y["payload"]
            for _, y in a.chain(db, a.read(root / "manifest.json")["run"])
            if y["status"] == "infra"
        )
    finally:
        db.close()
    assert r.collection(receipt)
    for patch in (
        dict(extra=1),
        dict(imports=["unknown"]),
        dict(trace={}),
        dict(nodes=["unknown"]),
        dict(nodes=receipt["data"]["nodes"] * 2),
        dict(error=[""]),
        dict(error=["x" * 451]),
    ):
        with pytest.raises(ValueError):
            r.collection(dict(receipt, data=dict(receipt["data"], **patch)))


def test_open_receipt_integrity():
    import sqlite3

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import runtime as r
    from experiments.full_application_rl.v13.local_generation import sources as s

    root = s.ROOT / "trace-pilot-02"
    if not (root / "manifest.json").exists():
        pytest.skip("cold diagnostic not present")
    db = sqlite3.connect(
        (root / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    truncated = 0
    try:
        for x, y in a.chain(db, a.read(root / "manifest.json")["run"]):
            if x["op"] != "native":
                continue
            receipt = y["payload"]
            trace = receipt["data"]["trace"]
            if trace and trace["overflow"]:
                r.validate(receipt)
                trace["overflow"] = False
                with pytest.raises(ValueError):
                    r.validate(receipt)
                truncated += 1
    finally:
        db.close()
    assert truncated == 4
    clean = frozen_sample()
    assert len(clean["data"]["imports"]) > 1
    clean["data"]["imports"].pop()
    with pytest.raises(ValueError):
        r.validate(clean)


def test_assertion_prefix():
    from experiments.full_application_rl.v13.local_generation import runtime as r

    item = frozen_sample("scale-07")
    data = item["data"]
    row = data["rows"][1]
    row[2] = "failed"
    data["code"] = data["status"] = 1
    row[3] = ["assertion", row[0].split("::")[0], 5, "AssertionErrorProxy: broken"]
    with pytest.raises(ValueError):
        r.validate(item)
