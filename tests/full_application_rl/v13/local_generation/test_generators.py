import pytest


def test_reached_mutation():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "sites", None))
    src = b"# comment\ndef f(x):\n    return x<=3\ndef unused(x):\n    return x>3\n"
    found = g.sites("f.py", src, {3: ["test"]})
    assert {s["line"] for s in found} == {3}
    assert len(found) == 3
    for e in found:
        alt = g.transform(src, e)
        assert g.transform(alt, e, True) == src
        with pytest.raises(ValueError):
            g.transform(alt, e)


def test_proposal_order():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "ranked", None))
    rows = [
        dict(origin="B", edits=[i], starter=str(i), behavior="b", witness="node", cid=str(i))
        for i in range(120)
    ]
    rows.append(dict(rows[30], behavior="a", cid="winner"))
    a, b = g.ranked(rows, lambda _: "tie")
    assert (a, b) == g.ranked(rows[::-1], lambda _: "tie")
    assert len(a) == 100 and len(b) == 21
    assert next(x for x in a if x["starter"] == "30")["cid"] == "winner"
    assert not any(x["cid"] == "30" for x in a)


def test_history_restore():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "history_delta", None))
    change = g.history_delta("a.py", b"a=3\n", b"a=2\n")
    assert g.transform(b"a=2\n", change, True) == b"a=3\n"
    with pytest.raises(ValueError):
        g.history_delta("a.py", b"a=3\n", b"(=\n")


def test_history_batch_rejects_only_commits_with_unsafe_paths():
    from collections import Counter

    from experiments.full_application_rl.v13.local_generation import generators as g

    def edit_reader(_repo, ids):
        if "unsafe" in ids:
            raise ValueError("unsafe path")
        return {oid: [] for oid in ids}

    skipped = Counter()
    changes = g._history_edits("repo", ["safe-a", "unsafe", "safe-b"], edit_reader, skipped)

    assert set(changes) == {"safe-a", "safe-b"}
    assert skipped["unsafe_path"] == 1


def test_mask_endpoint():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "masks", None))
    rows = [
        dict(mask=i, witness=["str", "same"], status="observed", preserved=True, passed=i == 7)
        for i in range(8)
    ]
    assert g.masks(3, rows)
    for key, value in (("passed", True), ("witness", "wrong"), ("preserved", False)):
        changed = rows.copy()
        changed[4] = dict(rows[4], **{key: value})
        assert not g.masks(3, changed)
    assert not g.masks(3, rows[1:])


def test_independent_origins():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "history_leads", None))
    from .test_runtime import load_source

    src = load_source()
    out = g.history_leads(src)
    assert out["visited"] == len(src.ancestry) > 200 and out["leads"]
    assert g.history_leads(src, max_production_files=3)["leads"] == out["leads"]
    with pytest.raises(ValueError):
        g.history_leads(src, max_production_files=9)
    assert all(not h["qualified"] for h in out["leads"])
    p = "src/tomli/_parser.py"
    e = g.sites(p, src.files[p])[0]
    obs = {"lines": [["test", p, e["line"]]], "calls": [], "overflow": False}
    candidates = g.propose(src, obs, "B")
    assert candidates and g.propose(src, obs, "D") == []
    assert not g.propose(src, dict(obs, lines=[]), "B")
    assert all(c["origin"] == "B" for c in candidates)
    with pytest.raises(ValueError):
        g.propose(src, dict(obs, overflow=True), "B")


def test_screen():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "screen", None))
    from experiments.full_application_rl.v13.local_generation import runtime as r

    from .test_runtime import load_source

    x = load_source()
    a = r.execute(x)
    assert g.screen(a, a)["status"] == "unresolved"
    import copy

    b = copy.deepcopy(a)
    b["data"]["nodes"].pop()
    assert g.screen(a, b)["status"] == "unresolved"


def test_feature_history():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "restore", None))
    from .test_runtime import load_source

    src = load_source()
    results = g.restore(src, g.history_leads(src)["leads"])
    assert len(results) > 0 and any("starter" in r for r in results)
    assert all("qualified" not in r or not r["qualified"] for r in results)
    assert all(r.get("inverse") != r.get("forward") for r in results if "starter" in r)


def test_stateful_reduction():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "sequence", None))
    from experiments.full_application_rl.v13.stateful import Machine

    model = Machine(
        "a" * 64,
        "b" * 64,
        "reads retain previous value",
        ("read", "write"),
        lambda: 0,
        lambda *_: True,
        lambda s, a: (1, None) if a == "write" else (s, s),
    )

    def obs(seq):
        return tuple(None if x == "write" else 0 for x in seq)

    witness = g.sequence(model, obs)
    assert witness.reduced == ("write", "read")
    assert g.sequence(model, lambda seq: tuple(99 for _ in seq)) is None


def test_coupled_masks():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "paired_masks", None))
    rows = [
        dict(
            mask=i,
            witness=["str", "x"],
            status="observed",
            preserved=True,
            passed=i == 3,
            attempt="a" + str(i),
        )
        for i in range(4)
    ]
    other = [dict(q, attempt="b" + str(q["mask"])) for q in rows]
    assert g.paired_masks(2, rows, other)
    assert not g.paired_masks(2, rows, rows)
    other[1]["passed"] = True
    assert not g.paired_masks(2, rows, other)


def test_requirement_ties():
    from experiments.full_application_rl.v13.local_generation import generators as g

    assert callable(getattr(g, "associate", None))
    row = dict(
        source="s",
        origin="B",
        starter="starter",
        healthy=["node"],
        edits=[{"path": "p", "line": 1, "span": [1, 0, 1, 2]}],
        cid="c",
    )
    routes = [(b, "s", "B", "abc", "node", None) for b in ("b", "a")]
    index = {("s", "p", (1, 0, 1, 2), "abc", "node"): {(1, 2, "a" * 64)}}
    result = g.associate([row], routes, index)
    assert result == g.associate([row], routes[::-1], index)
    wins, rejected = result
    assert wins[0]["behavior"] == "a" and len(rejected) == 1


def test_bound_hits():
    from experiments.full_application_rl.v13.local_generation import audit
    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(g, "target", None))
    import copy
    import sqlite3

    def stream(name):
        p = s.ROOT / name
        if not p.exists():
            pytest.skip("diagnostic unavailable")
        con = sqlite3.connect(
            (p / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
        )
        try:
            yield from audit.chain(con, audit.read(p / "manifest.json")["run"])
        finally:
            con.close()

    bases = {
        k["params"]["source"]: v["payload"]
        for k, v in stream("baseline-pilot-01")
        if k["op"] == "native"
    }
    hits = 0
    catalog = {}
    for k, v in stream("discovery-screen-01"):
        data = v["payload"]
        if k["op"] == "rank":
            catalog.update({x["cid"]: x for x in data.get("pool", [])})
        if k["op"] == "native":
            raw = data
        if k["op"] == "screen" and data["status"] == "native_hit":
            c = catalog[k["params"]["candidate"]]
            clean = bases[c["source"]]
            hits += int(g.target(clean, raw, c) is not None)
            bad = copy.deepcopy(raw)
            req = bad["request"]
            req["files"][req["suite"][0]] = "f" * 64
            req["variant"] = s.sha(s.encode(req["files"]))
            bad["request_id"] = s.key("native", req)
            bad["data"]["before"] = bad["data"]["after"] = req["variant"]
            assert g.target(clean, bad, c) is None
    assert hits == 10


def test_mask_infrastructure():
    from experiments.full_application_rl.v13.local_generation import generators as g

    rows = [
        dict(
            mask=i, witness="x", preserved=True, passed=i == 3, attempt="a" + str(i), status="infra"
        )
        for i in range(4)
    ]
    assert not g.paired_masks(
        2, rows, [dict(row, attempt="b" + str(i)) for i, row in enumerate(rows)]
    )


def test_lead_binding():
    from experiments.full_application_rl.v13.local_generation import generators as g

    from .test_runtime import load_source

    x = load_source()
    lead = g.history_leads(x)["leads"][0]
    assert lead["origin"] == x.record["plan"]["origin"]
    assert lead["committer"] > 0 and lead["author"] > 0


def test_windowed_restore(monkeypatch):
    from experiments.full_application_rl.v13 import history
    from experiments.full_application_rl.v13.local_generation import generators as g

    from .test_runtime import load_source

    src = load_source()
    leads = g.history_leads(src)["leads"]
    calls = []
    orig = history._objects

    def observed(repo, ids, kind):
        calls.append(len(ids))
        return orig(repo, ids, kind)

    monkeypatch.setattr(history, "_objects", observed)
    first = g.restore(src, leads)
    assert len(first) == 14 and len(calls) == 1

    def limited(repo, ids, kind):
        if len(ids) > 10:
            raise ValueError("object budget")
        return orig(repo, ids, kind)

    monkeypatch.setattr(history, "_objects", limited)
    assert g.restore(src, leads) == first


def test_source_only_guard():
    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.local_generation import sources as s

    from .test_runtime import load_source

    x = load_source(7)
    package = {p: b for p, b in x.files.items() if s.production(p, x.record["plan"]["roots"])}
    assert g.guard_transfer(package) is None
    p = "src/validators/cron.py"
    edits = [e for e in g.sites(p, x.files[p]) if e["line"] in {64, 66, 68, 72, 74}]
    assert len(edits) == 5
    for e in edits:
        starter = dict(package)
        starter[p] = g.transform(package[p], e)
        assert g.guard_transfer(starter) == package


def test_preservation_related():
    import sqlite3

    import pytest

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.local_generation import sources as s

    from .test_runtime import load_source

    x = load_source(7)
    root = s.ROOT / "screen-04a"
    if not root.exists():
        pytest.skip("archived screen absent")
    con = sqlite3.connect(
        (root / "evidence.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        for req, b in a.chain(con, a.read(root / "manifest.json")["run"]):
            if req["params"].get("source") != x.id:
                continue
            if req["op"] == "native" and req["params"]["marker"]:
                base = b["payload"]
            if req["op"] == "native" and req["params"]["trace"]:
                trace = b["payload"]["data"]["trace"]
            if req["op"] == "generate":
                c = next(
                    row for row in b["payload"]["candidates"] if row["cid"].startswith("a52b5bd0")
                )
                bind = g.bind(x, c, trace, base)
                node = bind["preserve"]
                assert node and node.startswith("tests/test_cron.py::")
                assert any(t == node and p == c["edits"][0]["path"] for t, p, _ in trace["lines"])
                return
    finally:
        con.close()
    pytest.fail("fixture unavailable")


def test_no_issue_for_mutation():
    import pytest

    from experiments.full_application_rl.v13.local_generation import generators as g

    row = dict(source="s", origin="B", starter="x", edits=[{"path": "k", "line": 1}], cid="id")
    with pytest.raises(ValueError):
        g.associate(
            [row], [("behavior", "s", "B", "a", "node", "foreign")], {("k", 1): {("a", "node")}}
        )


def test_per_family_order():
    from experiments.full_application_rl.v13.local_generation import generators as g

    rows = [
        dict(
            family=f,
            origin="B",
            starter=str(i),
            edits=[i],
            cid=f + str(i),
            behavior="z",
            witness="n",
        )
        for f in "xy"
        for i in range(60)
    ]
    retained, lost = g.ranked(rows)
    assert len(retained) == 120 and lost == []
    rows.append(dict(rows[1], behavior="a", cid="winner"))
    retained, lost = g.ranked(rows)
    assert (retained, lost) == g.ranked(rows[::-1])
    assert lost == [["x1", "duplicate", "winner", "behavior"]]


def test_warning_policy():
    import warnings

    from experiments.full_application_rl.v13.local_generation import generators as g

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert g.history_delta("z.py", b"x='\\['", b"x='ok'")
        assert g.sites("x.py", b"x='\\['\ndef f(): return True")
        with pytest.raises(SyntaxError):
            g.sites("x.py", b"x=(")
        with pytest.raises(SyntaxWarning):
            warnings.warn("policy reset", SyntaxWarning, stacklevel=2)


def test_recovered_guards():
    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.local_generation import sources as s

    from .test_runtime import load_source

    src = load_source(7)
    package = {p: b for p, b in src.files.items() if s.production(p, src.record["plan"]["roots"])}
    for file, line in (("cron", 12), ("cron", 22), ("between", 66)):
        path = "src/validators/" + file + ".py"
        (e,) = [
            e for e in g.sites(path, package[path]) if e["op"] == "toggle" and e["line"] == line
        ]
        assert g.guard_transfer(dict(package, **{path: g.transform(package[path], e)})) == package
    assert g.guard_transfer(package) is None
    assert (
        g.guard_transfer({"pkg.py": b"def f(x):\n if x is None: return True\n return x < 1"})
        is None
    )


def test_stateful_phase_drift():
    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.stateful import Machine

    model = Machine(
        "a" * 64,
        "b" * 64,
        "read back",
        ("read", "write"),
        lambda: 0,
        lambda *_: True,
        lambda s, a: (1, None) if a == "write" else (s, s),
    )
    values = iter((0, 0, 2, 2))

    def drift(seq):
        if seq == ("write", "read"):
            return (None, next(values))
        return tuple(None if x == "write" else 0 for x in seq)

    assert g.sequence(model, drift) is None
    from dataclasses import replace

    bad = replace(model, transition=lambda s, a: (2**63, None) if a == "write" else (s, s))
    assert g.sequence(bad, lambda seq: tuple(None if x == "write" else 0 for x in seq)) is None
    good = g.sequence(model, lambda seq: tuple(None if x == "write" else 0 for x in seq))
    assert (
        good.evaluations == len(good.trace)
        and sum(row[0] == ("write", "read") for row in good.trace) >= 4
    )


def test_no_line_binding():
    from experiments.full_application_rl.v13.local_generation import generators as g

    change = next(e for e in g.sites("p", b"def f(x):return x<3 and x>0") if e["op"] == "invert:>")
    p = dict(source="s", origin="B", starter="t", healthy=["test"], edits=[change], cid="base")
    route = [("behavior", "s", "B", "arg", "test", None)]
    assert not g.associate([p], route, {("p", 1): {("arg", "test")}})[0]


def test_reject_unobserved_masks():
    from experiments.full_application_rl.v13.local_generation import generators as g

    def trial(rep, value):
        return [
            dict(
                mask=i, witness=["int", value], preserved=True, passed=i == 3, attempt=rep + str(i)
            )
            for i in range(4)
        ]

    assert not g.paired_masks(2, trial("a", 1), trial("b", True))
    assert not g.paired_masks(2, trial("a", 1), trial("b", 1))


def test_tuple_reduction():
    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.stateful import Machine

    model = Machine(
        "a" * 64,
        "b" * 64,
        "counter",
        ("step",),
        lambda: 0,
        lambda *_: True,
        lambda s, a: (s + 1, (s + 1,)),
    )
    found = g.sequence(model, lambda seq: tuple((1,) for _ in seq))
    assert found is not None and found.reduced == ("step", "step") and found.expected[-1] == (2,)
    assert g.sequence(model, lambda seq: tuple([1] for _ in seq)) is None


def test_streamed_routes():
    from experiments.full_application_rl.v13.local_generation import generators as g

    rows = [
        dict(
            source="s",
            origin="B",
            starter=str(i),
            healthy=["node"],
            edits=[{"path": "p", "line": 1, "span": [1, 0, 1, 2]}],
            cid=str(i),
        )
        for i in range(2)
    ]
    index = {("s", "p", (1, 0, 1, 2), "abc", "node"): {(1, 2, "a" * 64)}}
    routes = [("b", "s", "B", "abc", "node", None)]
    expected = g.associate(rows, routes, index)
    assert len(expected[0]) == 2 and g.associate(reversed(rows), iter(routes), index) == expected


def test_nested_assertion():
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation import generators as g

    x = SimpleNamespace(
        record={"plan": {"suite": ["t.py"]}},
        files={"t.py": b"def test_x():\n def skip():\n  assert 1\n assert 2"},
    )
    assert not g.valid_assertion(x, "t.py::test_x", ["assertion", "t.py", 3])
    assert g.valid_assertion(x, "t.py::test_x", ["assertion", "t.py", 4])


def test_route_integrity():
    from experiments.full_application_rl.v13.local_generation import generators as g

    site = {"path": "p", "line": 1, "span": [1, 0, 1, 2]}
    p = dict(source="s", origin="B", starter="t", edits=[site], cid="c", healthy=["node"])
    routes = [("b", "s", "B", "arg", "node", None)]
    trace = {("s", "p", tuple(site["span"]), "arg", "node"): {(1, 2, "a" * 64)}}
    assert g.associate([p], routes, trace)[0]
    for bad in (
        dict(p, healthy=[]),
        dict(p, healthy=["different"]),
        dict(p, edits=[]),
        dict(p, edits=[site, site]),
        {k: v for k, v in p.items() if k != "healthy"},
    ):
        kept, rejected = g.associate([bad], routes, trace)
        assert not kept and rejected == [["c", "unbound", None]]


def test_qualified_assertion():
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation import generators as g
    from experiments.full_application_rl.v13.local_generation import runtime

    from .test_runtime import frozen_sample

    baseline = frozen_sample()
    node = next(k for k, v in runtime.validate(baseline).items() if v == "passed")
    name = node.split("[", 1)[0].split("::")[-1]
    path = node.partition("::")[0]
    src = SimpleNamespace(record={"plan": {"suite": [path]}}, files={})
    src.files[path] = f"def {name}():\n def helper():\n  assert False\n".encode()
    row = dict(witness=node, edits=[{"path": "pkg.py", "line": 1}], cid="t")
    binding = g.bind(src, row, {"lines": [[node, "pkg.py", 1]]}, baseline)
    assert binding["assertions"] == []
    src.files[path] = (
        b"class A:\n def test_x(self):\n  assert 1\nclass B:\n def test_x(self):\n  assert 2\n"
    )
    for cls, line in (("A", 3), ("B", 6)):
        actual = path + "::" + cls + "::test_x[1::2]"
        assert g.valid_assertion(src, actual, ["assertion", path, line])
        assert not g.valid_assertion(src, actual, ["assertion", path, 9 - line])
    assert not g.valid_assertion(src, path + "::test_x", ["assertion", path, 3])
