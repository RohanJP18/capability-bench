"""LG2 intake contracts. Only the frozen public rows reach Git."""

from copy import deepcopy
from dataclasses import replace
from importlib import import_module
from importlib.util import find_spec

import pytest

from experiments.full_application_rl.v13.local_generation import runtime
from experiments.full_application_rl.v13.local_generation import sources as old

MODULE = "experiments.full_application_rl.v13.local_generation_v2.intake"
WEB = "30ad799bf1946204210e36b57cecbc5e054a35e30e915d28883917fae95d27de"


def intake():
    assert find_spec(MODULE), "missing LG2 intake"
    return import_module(MODULE)


def test_intake():
    api = intake()
    frozen = old.decode((old.ROOT / "intake/scale-v09/input.json").read_bytes())["sources"]
    assert api.rows() == frozen and api.rows("flow") == [frozen[-1]]
    with pytest.raises(ValueError):
        api.rows("scale-v09")
    sources = [api.load(row) for row in frozen]
    assert [s.id for s in sources] == [p["approval"] for p in frozen]
    assert all(isinstance(s, old.Source) for s in sources)
    assert api.ancestry(sources) == {p["origin"]: p["origin"] for p in frozen}
    source = sources[-1]
    assert source.id == WEB
    assert source.record["plan"] == old.OPEN[-1]
    assert source.record["role"] == "UNASSIGNED" and source.record["excluded"]
    assert set(api.modes(source)) == {r[0] for r in source.record["manifest"]}
    assert {k: old.sha(v) for k, v in source.files.items()} == source.record["included"]
    for change in (
        dict(revision="e" * 40),
        dict(approval="0" * 64),
        dict(suite=["tests/test_conversion.py"]),
        dict(suite=["tests/test_conversion.py::test_hex_to_rgb"]),
        dict(origin="../../other"),
        dict(roots=["src/Webcolors"]),
        dict(role="train"),
    ):
        with pytest.raises(ValueError):
            api.load(dict(frozen[-1], **change))
    # No aliases into a mutable caller manifest.
    frozen[-1]["suite"].clear()
    assert source.id == WEB and api.rows("flow")[0]["suite"] == old.OPEN[-1]["suite"]


def test_projection():
    api = intake()
    source = api.load(api.rows("flow")[0])
    files = source.files.copy()
    prod = "src/webcolors/_conversion.py"
    files[prod] += b"# identical H, B and D projection\r\n"
    expected = [[k, "100644", old.sha(files[k])] for k in sorted(files)]
    visible = [r for r in expected if r[0].startswith("src/webcolors/")]
    public = old.sha(old.encode(["lg2", "public", ["ubernostrum/webcolors", visible]]))
    private = old.sha(old.encode(["lg2", "tree", expected]))
    for tree in (files, dict(reversed(files.items())), files.copy()):
        assert api.starter(source, tree) == public
        assert api.workspace(source, tree) == private
    other = dict(files)
    other["tests/test_conversion.py"] += b"# another private panel"
    assert api.starter(source, other) == public and api.workspace(source, other) != private
    other[prod] = other[prod].replace(b"\r\n", b"\n")
    assert api.starter(source, other) != public
    for invalid in (
        {k: v for k, v in files.items() if k != prod},
        {**files, "Tests/Test_conversion.py": b""},
        {**files, prod: "text"},
    ):
        with pytest.raises(ValueError):
            api.workspace(source, invalid)
    api.check_modes(files, dict.fromkeys(files, 0o644))
    for bad in (0o755, True, 644, "0644", 0o100644):
        with pytest.raises(ValueError):
            api.check_modes(files, {**dict.fromkeys(files, 0o644), prod: bad})
    with pytest.raises(ValueError):
        api.check_modes(files, {})
    changed = tuple((p, "100755" if p == prod else m) for p, m in api.modes(source).items())
    with pytest.raises(ValueError):
        api.workspace(replace(source, git_modes=changed), files)
    with pytest.raises(ValueError):
        api.starter(replace(source, support=("tests/test_conversion.py",)), files)
    source.files[prod] += b"tamper"
    with pytest.raises(ValueError):
        api.starter(source, files)


def test_projection_path_aliases():
    api = intake()
    oid = "e" * 40
    for paths in (("pkg", "pkg/m.py"), ("root/a", "Root/b"), ("../mod.py",), (".git/x",)):
        raw = b"".join(f"100644 blob {oid} 1\t{name}\0".encode() for name in paths)
        with pytest.raises(ValueError):
            api.tree_entries(raw)
    source = api.load(api.rows()[6])
    overlay = source.files.copy()
    overlay["h11/tests/test_util.py"] += b"# public exposure guard"
    assert api.starter(source, source.files) == api.starter(source, overlay)


def oid(i):
    return f"{i:040x}"


def graph(origin, first, parents):
    return old.Source(
        dict(
            plan=dict(origin=origin, revision=first),
            oid=first,
            parents=parents[first],
            graph=old.key("ancestry", parents),
        ),
        {},
        parents,
    )


def test_ancestry():
    api = intake()
    deep = {oid(i): [oid(i + 1)] for i in range(1, 5001)}
    deep[oid(5001)] = []
    a = graph("x/first", oid(1), deep)
    b = graph("x/second", oid(5002), {oid(5002): []})
    c = graph(
        "x/bridge",
        oid(5003),
        {oid(5003): [oid(5001), oid(5002)], oid(5001): [], oid(5002): []},
    )
    names = ["x/first", "x/second", "x/bridge"]
    first = min(names, key=lambda n: old.sha(("lg1/" + n).encode()))
    assert api.ancestry([a, b, c]) == api.ancestry([c, b, a]) == dict.fromkeys(names, first)
    assert api.revisions([a, b]) == {"x/first": sorted(deep), "x/second": [oid(5002)]}
    for invalid in (
        replace(a, ancestry={}),
        replace(a, ancestry={oid(1): []}),
        graph("x/a", oid(1), {oid(1): [oid(2)]}),
        graph("x/a", oid(1), {oid(1): [], oid(2): []}),
        graph("x/a", oid(1), {oid(1): [oid(2)], oid(2): [oid(1)]}),
        graph("x/a", oid(1), {oid(1): ["bad"], "bad": []}),
        graph("X/SECOND", oid(1), {oid(1): []}),
    ):
        with pytest.raises(ValueError):
            api.ancestry([invalid, b])
    with pytest.raises(ValueError):
        api.ancestry([a, graph("x/copy", oid(1), {oid(1): []})])


def _key(domain, payload):
    return old.sha(old.encode(["lg2", domain, payload]))


def _receipt(source, ordinal, study="d" * 64):
    """An in-memory F3 trial. No Docker, auth keys, or imported project code."""
    plan = source.record["plan"]
    files = source.record["included"]
    prod = sorted(p for p in files if old.production(p, plan["roots"]))
    nonce = f"{int(source.record['oid'], 16) * 4 + ordinal:032x}"[-32:]
    variant = old.sha(old.encode(files))
    request = dict(
        source=source.id,
        study=study,
        producer="e" * 64,
        nonce=nonce,
        tree=_key("tree", [[p, "100644", files[p]] for p in sorted(files)]),
        variant=variant,
        mask=-1,
        repeat=ordinal % 2,
        files=files,
        domain="native",
        marker=ordinal % 2 == 0,
        suite=plan["suite"],
        selectors=plan["suite"],
        production=prod,
        donors=None,
        base=runtime.sandbox.BASE,
        wheels=runtime.WHEELS,
        edge=None,
        inputs=[],
        trace=False,
    )
    nodes = [p + "::test_case" for p in plan["suite"]]
    phases = [
        [n, phase, "passed", None, False] for n in nodes for phase in ("setup", "call", "teardown")
    ]
    data = dict(
        nonce=nonce,
        nodes=nodes,
        rows=phases,
        code=0,
        error=[],
        imports=prod,
        trace=None,
        before=variant,
        after=variant,
        uid=65534,
        shared=False,
        proxy=False,
        fresh=True,
        status=0,
        size=20,
        teardown=True,
        ns=8,
        cpu=2,
        peak=8192,
    )
    return dict(request=request, request_id=_key("native", request), data=data, wall=10)


def test_bootstrap_native():
    api = intake()
    assert hasattr(api, "inventory")
    s = api.load(api.rows()[0])
    suite = s.record["plan"]["suite"]
    with pytest.raises(ValueError):
        api.inventory(s, suite, [_receipt(s, i, "open") for i in range(2)])
    pair = [_receipt(s, i) for i in range(2)]
    got = api.inventory(s, suite, pair)
    assert (
        got["nodes"] == ["tests/test_error.py::test_case"] and got["files"] == s.record["included"]
    )
    for problem in (
        dict(code=1, status=1),
        dict(before="f" * 64),
        dict(fresh=False),
        dict(error=["collection failure"]),
        dict(imports=[]),
        dict(nodes=got["nodes"] * 2),
        dict(teardown=False),
        dict(rows=got["rows"][:-1]),
        dict(rows=[*got["rows"], got["rows"][0]]),
        dict(
            rows=[got["rows"][0], [got["nodes"][0], "call", "skipped", None, False], got["rows"][2]]
        ),
    ):
        copy = deepcopy(pair)
        copy[1]["data"].update(problem)
        with pytest.raises(ValueError):
            api.inventory(s, suite, copy)
    for problem in (dict(repeat=True), dict(marker=True), dict(trace=True), dict(mask=0)):
        copy = deepcopy(pair)
        copy[1]["request"].update(problem)
        copy[1]["request_id"] = _key("native", copy[1]["request"])
        with pytest.raises(ValueError):
            api.inventory(s, suite, copy)
    with pytest.raises(ValueError):
        api.inventory(s, ["tests/test_error.py::test"], pair)
    for trial in pair:
        trial["data"]["nodes"] = suite
        for row in trial["data"]["rows"]:
            row[0] = suite[0]
    with pytest.raises(ValueError):
        api.inventory(s, suite, pair)


def _family(api, index):
    """The acquisition adapter alone is replaced for synthetic unexposed packages."""
    row = dict(
        origin=f"fixture/package{index}",
        revision=oid(30_000 + index),
        license="LICENSE",
        roots=["pkg"],
        suite=["tests/t.py"],
    )
    files = {"pkg/m.py": f"x = {index}\n".encode(), "tests/t.py": b"# test"}
    included = {p: old.sha(v) for p, v in files.items()}
    dag = {row["revision"]: []}
    manifest = [[p, oid(i), included[p], len(v)] for i, (p, v) in enumerate(files.items(), 1)]
    record = dict(
        plan=row,
        oid=row["revision"],
        parents=[],
        graph=old.key("ancestry", dag),
        included=included,
        manifest=manifest,
        role="UNASSIGNED",
    )
    identity = old.key("source", record)
    source = api._Snapshot(record, files, dag, identity, tuple((p, "100644") for p in files), ())
    trees = [[p, "100644", included[p]] for p in files]
    prior = None if index < 3 else "train" if index < 8 else "dev"
    registration = dict(
        study="d" * 64,
        producer="e" * 64,
        row=dict(row, approval=identity),
        selectors=row["suite"],
        prior=dict(
            role=prior,
            exposure="unexposed" if prior is None else "exposed",
            evidence=old.sha(str(index).encode()),
        ),
        catalogue="f" * 64,
        allowed="a" * 64,
        support=[],
        environment=_key("environment", [runtime.sandbox.BASE, runtime.WHEELS]),
        modes=_key("modes", dict(source.git_modes)),
        public=_key("public", [row["origin"], trees[:1]]),
        workspace=_key("tree", trees),
    )
    return source, dict(
        registration=registration,
        bootstrap=[_receipt(source, i) for i in (0, 1)],
        baseline=[_receipt(source, i) for i in (2, 3)],
    )


def _verify(role, purpose, raw):
    # This adapter only represents the isolated, in-memory positive case.
    assert old.decode(raw)
    return f"fixture-{role}"


def test_bootstrap(monkeypatch):
    api = intake()
    assert hasattr(api, "bootstrap")
    source, record = _family(api, 1)
    reg, pair = record["registration"], record["bootstrap"]
    with pytest.raises(LookupError):
        api.registry(reg, None)
    with pytest.raises(ValueError):
        api.registry(reg, lambda *args: False)
    with pytest.raises(ValueError):
        api.registry(reg, lambda *args: "one-actor")
    copy = dict(reg, row=api.rows()[0])
    with pytest.raises(ValueError):
        api.registry(copy, _verify)
    acquire = api._snapshot
    monkeypatch.setattr(
        api,
        "_snapshot",
        lambda row, root, *a: source if root == api.ROOT else acquire(row, root, *a),
    )
    assert api.registry(reg, _verify).id == source.id
    calls = []

    def verify(role, purpose, raw):
        calls.append((role, purpose, raw))
        return _verify(role, purpose, raw)

    commitment = api.bootstrap(reg, pair, verify)
    assert old.HEX.fullmatch(commitment) and b"test_case" not in commitment.encode()
    assert [(r, p) for r, p, _ in calls] == [
        ("coordinator", "registration"),
        ("curator", "bootstrap"),
        ("reviewer", "bootstrap"),
        ("intake", "inventory"),
        ("curator", "inventory"),
    ]
    assert all(b"test_case" not in raw for r, _, raw in calls if r != "intake" and r != "curator")

    def missing(role, purpose, raw):
        if purpose == "inventory" and role == "curator":
            raise LookupError("missing grant")
        return _verify(role, purpose, raw)

    with pytest.raises(LookupError):
        api.bootstrap(reg, pair, missing)
    with pytest.raises(LookupError):
        api.eligibility(dict(record, baseline=None), _verify)
    for field in ("environment", "modes", "public", "workspace"):
        with pytest.raises(ValueError):
            api.registry({**reg, field: "0" * 64}, _verify)
    for selectors in (["tests/t.py::bad"], ["tests/t.py", "tests/t.py"], ["other.py"]):
        with pytest.raises(ValueError):
            api.bootstrap(dict(reg, selectors=selectors), pair, _verify)


def test_bootstrap_roles(monkeypatch):
    api = intake()
    assert hasattr(api, "placement")
    fixtures = [_family(api, n) for n in range(10)]
    sources = {s.id: s for s, _ in fixtures}
    records = [r for _, r in fixtures]
    acquire = api._snapshot

    def fixture(row, root, *args):
        return sources[row["approval"]] if root == api.ROOT else acquire(row, root, *args)

    monkeypatch.setattr(api, "_snapshot", fixture)
    roles = api.placement(records, _verify)
    assert roles["baseline"] == _key("baseline", records)
    slots = roles["slots"]
    assert [r[2] for r in slots] == list(range(1, 11))
    assert [r[3] for r in slots] == ["train"] * 5 + ["dev"] * 3 + ["sealed"] * 2
    assert [r[4] for r in slots[-2:]] == [1, 2]
    assert {r[0] for r in slots[:5]} == {s.id for s, _ in fixtures[3:8]}
    assert sorted(r[1] for r in slots) == list(range(1, 11))
    assert roles["pair"] == [r[0] for r in slots[-2:]]
    api.verify_roles(records, roles, _verify)
    with pytest.raises(ValueError):
        api.verify_roles(records, dict(roles, pair=roles["pair"][::-1]), _verify)
    with pytest.raises(LookupError):
        api.placement(records[:-1], _verify)
    for fault in ("nonce", "role", "inventory", "producer", "duplicate"):
        bad = deepcopy(records)
        case = bad[0]
        if fault == "nonce":
            case["baseline"][0] = case["bootstrap"][0]
        elif fault == "role":
            case["registration"]["prior"]["role"] = "dev"
        elif fault == "inventory":
            for job in case["baseline"]:
                job["data"]["nodes"][0] += "[drift]"
                for row in job["data"]["rows"]:
                    row[0] += "[drift]"
        elif fault == "producer":
            case["registration"]["producer"] = "9" * 64
        else:
            bad.append(case)
        with pytest.raises(ValueError):
            api.placement(bad, _verify)
    extra, failed = _family(api, 10)
    sources[extra.id] = extra
    failed["baseline"] = None
    for trial in failed["bootstrap"]:
        data = trial["data"]
        data.update(code=1, status=1)
        data["rows"][1][2:4] = ["failed", ["assertion", "tests/t.py", 5, "assert False"]]
    assert api.placement([*records, failed], _verify)["slots"] == slots
    with pytest.raises(LookupError):
        api.eligibility(failed, _verify)


def test_pinned_history_nonhead():
    """Reconstruct two actual historical trees without moving or trusting a mutable ref."""
    from experiments.full_application_rl.v13.local_generation_v2 import interventions as m

    api = intake()
    row = api.rows("flow")[0]
    fix = dict(
        row,
        revision="340eb9bc6d871fb48ba788135f6f98ef732e3fe2",
        approval="af7bb09edf13837143f9f50e4078c0dcd91e626321ae3ad201ecffb5112a614b",
    )
    parent = dict(
        row,
        revision="0b13b78124e9e54d9d8e121561f6025458557b6e",
        approval="53c3e78b510e78185686bed263be18df5f66978474ba46cec306aa5e3ef9772b",
    )
    tip = api.load(row)
    child, prior = (api._snapshot(r, old.ROOT) for r in [fix, parent])
    assert child.record["parents"] == [parent["revision"]]
    assert child.ancestry.keys() == {*prior.ancestry, fix["revision"]}
    assert set(child.ancestry) < set(tip.ancestry)
    from functools import partial
    from types import SimpleNamespace

    def resolve(fix_id, parent_id):
        assert (fix_id, parent_id) == (fix["approval"], parent["approval"])
        return [api._snapshot(r, old.ROOT) for r in (fix, parent)]

    reader = SimpleNamespace(history=resolve)
    with pytest.raises(LookupError):
        m._verified_parent(child, prior, None)
    overlay = m._verified_parent(child, prior, reader)
    path = "tests/test_normalization.py"
    assert prior.files[path] != child.files[path] == overlay[path]
    edits = m.hunks(child.files, overlay)
    assert len(edits) == 1 and edits[0][0] == "src/webcolors/_normalization.py"
    assert m.variant(child, "H", edits, 0, parent=overlay) == overlay
    assert m.variant(child, "H", edits, 1, parent=overlay) == child.files
    with pytest.raises(ValueError):
        m._project_parent(child, tip)
    with pytest.raises(ValueError):
        api._snapshot(dict(fix, approval=parent["approval"]), old.ROOT)
    with pytest.raises(ValueError):
        api._snapshot(dict(fix, revision="f" * 40), old.ROOT)
    with pytest.raises(ValueError):
        api.load(fix)
    assert api.load(row).id == tip.id

    # Test-only bytes validate identity checks, never issue provenance or eligibility.
    body = b"fixture-only"
    archive = b"frozen fixture"
    example = dict(
        origin=row["origin"],
        number=32,
        created=1,
        revision=2,
        uri="https://github.com/ubernostrum/webcolors/issues/32",
        body=old.sha(body),
        archive=old.sha(archive),
        review=old.sha(b"test review"),
    )
    bind = partial(api.history_binding, read=reader)
    rid = bind(child, prior, example, archive, body)
    assert old.HEX.fullmatch(rid)
    for ticket, original, text in [
        (example, archive + b"x", body),
        (example, archive, body + b"x"),
        (dict(example, number=31), archive, body),
        (dict(example, revision=4000000000), archive, body),
        (dict(example, origin="different/org"), archive, body),
    ]:
        with pytest.raises(ValueError):
            bind(child, prior, ticket, original, text)
    with pytest.raises(ValueError):
        bind(child, tip, example, archive, body)
    child.files[path] = prior.files[path]
    with pytest.raises(ValueError):
        bind(child, prior, example, archive, body)
