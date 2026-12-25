"""LG2 Task 3. Synthetic bytes and evidence exercise reducers, never repository code."""

import dis
import types
from copy import deepcopy
from importlib import import_module
from importlib.util import find_spec

import pytest

from experiments.full_application_rl.v13.local_generation import sources as s
from experiments.full_application_rl.v13.local_generation_v2 import intake

MODULE = "experiments.full_application_rl.v13.local_generation_v2.interventions"


def api():
    assert find_spec(MODULE), "missing LG2 interventions"
    return import_module(MODULE)


def test_crossover():
    interaction = api().interaction
    parsed = [255, 4095, 1048575, 16777215]
    red = [0, 0, 15, 255]
    assert interaction(parsed, red)
    assert not interaction(parsed, [4, 5, 6, 7])
    assert not interaction([1, 11, 2, 12], [3, 9, 0, 14])
    assert not interaction([True, *parsed[1:]], red)
    assert not interaction(parsed, [0, 0, 15, 255.0])
    assert not interaction(parsed, red[:-1])
    assert not interaction(parsed, [0, 0, 15, 2**63])
    # Both adjacent pairs must interact at the other bit's healthy setting.
    product = [1, 2, 3, 6, 5, 10, 15, 30]
    assert interaction(product, product, 3)
    assert not interaction([1, 11, 2, 12] * 2, product, 3)
    assert not interaction(product, [4, 5, 6, 7] * 2, 3)
    assert not interaction(product, [1, 2, 3, 6, 2, 3, 4, 7], 3)
    assert not interaction(product, [1, 2, 3, 6, 5, 10, 15, 20], 3)


def snapshot(pack):
    files = {f"p/{name}.py": body for name, body in pack.items()}
    files["tests/test_t.py"] = b"def test_t(): assert True\n"
    plan = dict(roots=["p"], origin="owner/project", suite=["tests/test_t.py"])
    record = dict(
        plan=plan,
        oid="a" * 40,
        parents=["b" * 40],
        manifest=[[p] for p in files],
        included={p: s.sha(raw) for p, raw in files.items()},
    )
    return intake._Snapshot(
        record,
        files,
        {record["oid"]: record["parents"]},
        s.key("source", record),
        tuple((p, "100644") for p in files),
        (),
    )


def test_ranking_history():
    m = api()
    x = snapshot({"a": b"x=1234", "b": b"y=111", "c": b"z=12"})
    parent = x.files | {"p/a.py": b"x=1354", "p/b.py": b"y=11", "p/c.py": b"z=132"}
    edits = m.hunks(x.files, parent)
    assert edits == [
        ["p/a.py", 3, 5, "3233", "3335"],
        ["p/b.py", 4, 5, "31", ""],
        ["p/c.py", 3, 3, "", "33"],
    ]
    assert m.variant(x, "H", edits, 0, parent=parent) == parent
    assert m.variant(x, "H", edits, 7, parent=parent) == x.files
    with pytest.raises(ValueError):
        m.variant(x, "H", edits, 0, parent=x.files)
    for invalid in (
        [["p/a.py", 3, 4, "32", "33"], ["p/a.py", 4, 5, "33", "35"]],
        [["p/a.py", 3, 5, "3233", ""], ["p/a.py", 5, 5, "", "3335"]],
        [["p/a.py", 3, 3, "", "33"], ["p/a.py", 3, 3, "", "35"], ["p/a.py", 3, 5, "3233", ""]],
    ):
        with pytest.raises(ValueError):
            m.variant(x, "H", invalid + edits[1:], 0, parent=parent)
    with pytest.raises(ValueError):
        m.hunks(x.files, x.files | {"new.py": b""})
    with pytest.raises(ValueError):
        m.hunks({"p/a.py": b"x=1"}, {"p/a.py": b"x=("})
    with pytest.raises(ValueError):
        m.hunks({"p/a.py": b"x=1"}, {"p/a.py": b"#" + b"x" * (256 << 10)})
    big = b"#" + b"x" * (256 << 10)
    assert m.hunks({"p/a.py": big + b"1"}, {"p/a.py": big}) == [
        ["p/a.py", len(big), len(big) + 1, "31", ""]
    ]


def test_proposal_edits():
    x = snapshot({"a": b"x=1", "b": b"y=2"})
    m = api()
    a, b = ["p/a.py", 2, 3, "31", "30"], ["p/b.py", 2, 3, "32", "33"]
    assert m.variant(x, "B", [a], 0)["p/a.py"] == b"x=0"
    assert m.variant(x, "D", [a, b], 1) == x.files | {"p/b.py": b"y=3"}
    assert m.variant(x, "D", [a, b], 2) == x.files | {"p/a.py": b"x=0"}
    for origin, edits in [
        ("B", []),
        ("B", [a, b]),
        ("B", [[*a[:-1], ""]]),
        ("B", [[*a[:3], "32", "30"]]),
        ("B", [[*a[:-1], "31"]]),
        ("B", [[*a[:-1], "28"]]),
        ("B", [["tests/test_t.py", 0, 1, "64", "7a"]]),
        ("B", [[a[0], True, 3, "3d31", "3d32"]]),
        ("D", [a]),
        ("D", [b, a]),
        ("D", [a, a]),
        ("H", [a]),
    ]:
        with pytest.raises(ValueError):
            m.variant(x, origin, edits, 0)


def project():
    return {
        "a": b"def f(x): return x if x < 3 else 1\n",
        "b": b"def g(v): return v <= 3\n",
        "c": b"from .a import f\nfrom .b import g\ndef endpoint(x): return g(f(x))\n",
        "d": b"def make(x): return x * 2\n",
        "e": b"from p.d import make as produce\ndef public(x): return int(produce(x)[1:], 16)\n",
    }


def order(paths):
    return [[p[0], p[1][2], [step[0][2] for step in p[2]]] for p in paths]


def test_profiles():
    x = snapshot(project())
    graph = api().paths(x)
    assert len(graph["terminals"]) == 1
    assert graph["starts"] == 5 and not graph["overflow"]
    paths = graph["paths"]
    strict, *extended = paths
    assert order(paths) == [
        [0, "endpoint", ["f", "g"]],
        [1, "endpoint", ["f", "endpoint"]],
        [1, "endpoint", ["g", "endpoint"]],
        [1, "public", ["make", "public"]],
    ]
    assert strict[1][:3] == [x.id, "p/c.py", "endpoint"]
    assert strict[2][0][1:] == ["p/c.py", 60, 64, 0]
    assert strict[2][1][1:] == ["p/c.py", 58, 65, -1]
    assert extended[-1][2][-1][2:4] == extended[-1][1][3:5]
    assert paths == sorted(paths, key=s.encode)
    assert api().paths(x) == graph
    q = x.files["p/c.py"]
    assert q[60:64] == b"f(x)" and q[58:65] == b"g(f(x))"


def test_profiles_triple_and_binding():
    pack = project()
    pack["c"] = (
        "# é\r\nfrom .a import f\nfrom .b import g\nfrom .h import h\n"
        "def endpoint(x):\n    value=f(x)\n    return h(g(value))\n"
    ).encode()
    pack["h"] = b"def h(x): return True == x\n"
    pack["j"] = b"import p.e as e\ndef top(x): return e.public(x) > 0\n"
    nodes = api().paths(snapshot(pack))["paths"]
    assert [0, "endpoint", ["f", "g", "h"]] in order(nodes)
    assert [1, "top", ["make", "public", "top"]] in order(nodes)
    for path in nodes:
        for fn, caller, start, end, _ in path[2]:
            raw = pack[caller[2]]
            assert fn[1].startswith("p/") and raw[start:end].endswith((b")", b"0", b"16)"))
    # Preserve direct producer position through an unambiguous local assignment.
    triple = next(p for p in nodes if p[0] == 0 and len(p[2]) == 3)
    _, _, start, stop, slot = triple[2][0]
    assert pack["c"][start:stop] == b"f(x)" and slot == 0
    pack["c"] = pack["c"].replace(b"value=f(x)", b"value=f(x)\n    value=1")
    assert [0, "endpoint", ["f", "g", "h"]] not in order(api().paths(snapshot(pack))["paths"])


@pytest.mark.parametrize(
    "caller",
    [
        b"from .a import f\nfrom .b import g as f\ndef endpoint(x): return f(x)",
        b"from .a import f\ndef endpoint(x,f): return f(x)",
        b"from .a import f\ndef endpoint(x): return f()",
        b"from .a import f\ndef endpoint(x):\n    f=x\n    return f(x)",
        b"from .a import f\nf=None\ndef endpoint(x): return f(x)",
        b"from .a import *\ndef endpoint(x): return f(x)",
        b"from other.a import f\ndef endpoint(x): return f(x)",
        b"from .a import f\ndef endpoint(x):\n    def inner(): return f(x)\n    return inner()",
    ],
)
def test_profiles_ambiguous(caller):
    x = snapshot({"a": project()["a"], "b": project()["b"], "c": caller})
    assert api().paths(x)["paths"] == []


def test_profiles_prefix_overflow():
    pack = {
        "a": b"def f(x): return x\n",
        "b": b"from .a import f\ndef g(x):\n" + b"    x=f(x)\n" * 320 + b"    return x\n",
        "c": b"from .b import g\ndef h(x):\n" + b"    x=g(x)\n" * 320 + b"    return x\n",
    }
    inventory = api().paths(snapshot(pack))
    assert inventory["overflow"] and inventory["prefixes"] == 100001
    assert inventory["paths"] == []


def test_census():
    """All and only the opened roster. Keep denominators, unbound IDs and abstentions."""
    m = api()
    for row in intake.rows():
        x = intake.load(row)
        report = m.census(x)
        summary = report["summary"]
        assert report["source"] == row["approval"]
        assert len(s.encode(report)) < 16 << 20
        assert not summary["overflow"] and summary["qualified"] == 0
        assert summary["H"] + summary["history_excluded"] == min(len(x.ancestry), 5000)
        assert summary["history_visited"] == summary["H"] + summary["history_excluded"]
        assert summary["B"] == len(report["B"])
        assert summary["D"] == summary["edges"] + summary["triples"]
        assert summary["D"] == summary["strict"] + summary["extended"]
        assert summary["D"] == len(report["D"])
        assert summary["terminals"] == summary["strict"] == 0
        assert summary["files"] > 0
        for item in (*report["H"], *report["B"], *report["D"]):
            assert s.HEX.fullmatch(item["id"]) and item["reason"]
            assert "cid" not in item
        print(row["origin"], summary, len(s.encode(report)), s.sha(s.encode(report)))
    # webcolors is the final pinned open source. It must be found from the graph.
    assert [1, "hex_to_rgb", ["normalize_hex", "hex_to_rgb"]] in order(
        [record["path"] for record in report["D"]]
    )
    assert s.encode(report) == s.encode(m.census(x))


def columns(path, n, width=4):
    return [
        [path, i // width, i // width + 1, "30", bytes([49 + i % width]).hex()] for i in range(n)
    ]


def chain(rank, endpoint, names):
    def ident(name):
        return ["1" * 64, name + ".py", name, 0, 120]

    return [
        rank,
        ident(endpoint),
        [[ident(n), endpoint + ".py", 3, 7, -1] for n in names],
    ]


def test_ranking_limits():
    m = api()
    sites = columns("p/a.py", 65, width=1)
    limited = m.limits("p", sites)
    assert len(limited["files"]["p/a.py"]) == 64
    assert limited["excess"][0][0:3] == ["site", "p/a.py", 1]
    assert m.limits("p", sites[::-1]) == limited
    assert m.limits("p", sites[:64])["excess"] == []
    edits = columns("p/a.py", 5, width=5)
    trimmed = m.limits("p", edits)
    assert trimmed["excess"][0][:3] == ["substitution", ["p/a.py", 0, 1], 1]
    first = trimmed["files"]["p/a.py"]
    assert len(first) == 4
    assert m.limits("p", edits[:4])["excess"] == []
    assert m.limits("p", edits[::-1]) == trimmed
    assert (
        first
        == sorted(edits, key=lambda e: (intake.key("substitution", [13, "p", e]), s.encode(e)))[:4]
    )


def test_ranking():
    m = api()
    paths = [chain(0, "p/b", ["p/l", "p/r"]), chain(1, "p/v", ["p/u", "p/v"])]
    first = chain(0, "p/a", ["p/m", "p/n"])
    paths.append(first)
    axes = [
        columns("p/" + p + ".py", n) for p, n in zip("mnulrv", [99, 101, 1, 1, 1, 1], strict=True)
    ]
    edits = sum(axes, [])
    log = m.expand("p", paths, edits)
    assert [row[-3:] for row in log["log"]] == [
        [[99, 101], 9999, 9999],
        [[1, 1], 1, 1],
        [[1, 1], 0, 1],
    ]
    assert len(log["visits"]) == 10000 and log["visits"][-1] == [1, 0, axes[3] + axes[4]]
    assert log["skipped"] == [0, 1]
    assert log["ranges"] == intake.key("ranges", log["log"])
    assert m.expand("p", paths[:-2] + [first], edits)["skipped"] == [0, 0]
    replay = m.expand("p", paths[::-1] + [first], edits[::-1])
    assert replay.pop("multiplicity") == [2, 1, 1]
    assert log.pop("multiplicity") == [1, 1, 1] and log == replay
    changed = chain(0, "p/a", ["p/m", "p/n"])
    changed[2][1][2] = 4
    assert m.expand("p", paths[:2] + [changed], edits)["ranges"] != log["ranges"]


def test_ranking_bound(monkeypatch):
    m = api()
    big = chain(1, "p/c", ["p/a", "p/b", "p/c"])
    edits = sum([columns("p/" + c + ".py", 256) for c in "abc"], [])
    seen = []
    original = m.materialize

    def count(axes, rank):
        assert 0 <= rank < 10000
        seen.append(rank)
        return original(axes, rank)

    monkeypatch.setattr(m, "materialize", count)
    result = m.expand("p", [big], edits)
    assert seen == list(range(10000))
    (row,) = result["log"]
    assert row[0] == big and row[-3:] == [[256, 256, 256], 10000, 16777216]
    assert result["skipped"] == [0, 16767216]
    assert result["ranges"] == intake.key("ranges", result["log"])
    a, b, c = [result["axes"][root] for root in row[2]]
    assert result["visits"][257] == [0, 257, [a[0], b[1], c[1]]]
    assert result["visits"][-1] == [0, 9999, [a[0], b[39], c[15]]]
    assert m.expand("p", [big], edits[:512])["log"][0][-3:] == [[256, 256, 0], 0, 0]


def route(x, origin, label="2"):
    return [
        label * 64,
        x.id,
        origin,
        intake.key("input", ["int", 3]),
        "3" * 64,
        "4" * 64 if origin == "H" else None,
    ]


def instructions(x, name):
    # Compile only. Find literal or comparison instructions by exact source position.
    blob = x.files[name]
    starts = [0]
    for line in blob.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    co = compile(blob, name, "exec", dont_inherit=True)
    for fn in co.co_consts:
        if not isinstance(fn, types.CodeType):
            continue
        for ins in dis.get_instructions(fn):
            pos = ins.positions
            if pos.col_offset is not None:
                yield (
                    fn,
                    ins,
                    starts[pos.lineno - 1] + pos.col_offset,
                    starts[pos.end_lineno - 1] + pos.end_col_offset,
                )


def instruction(x, p, a, b):
    (found,) = [
        (fn, ins)
        for fn, ins, left, right in instructions(x, p)
        if (
            ins.opname == "COMPARE_OP"
            and left <= a < b <= right
            and x.files[p][a:b] in (b"<", b"<=")
        )
        or (ins.opname in ("LOAD_CONST", "RETURN_CONST") and (a, b) == (left, right))
    ]
    return found


def activation(x, origin, selected, path=None):
    profile = origin if path is None else ("strict", "extended")[path[0]]
    reached = []
    for i, (name, needle) in enumerate(selected):
        raw = x.files[name]
        start = raw.index(needle)
        end = start + len(needle)
        _, op = instruction(x, name, start, end)
        ordinal = 1 if origin == "B" else (i + 2 if path[0] == 0 else len(selected) - i)
        reached.append([name, start, end, ordinal, op.offset])
    return dict(
        source=x.id,
        workspace=intake.workspace(x, x.files),
        node="3" * 64,
        preserve="5" * 64,
        arg=["int", 3],
        profile=profile,
        site=reached,
        path=path,
        native=["6" * 64, "7" * 64],
        traced=["8" * 64, "9" * 64] if origin != "H" else [],
        issue="4" * 64 if origin == "H" else None,
        parent=None,
    )


class Lane:
    """Test-only reader with a separately retained native observation per path."""

    def __init__(self, x, records, *, parent=None, jobs=None):
        self.x, self.records, self.jobs, self.parent = x, records, jobs, parent
        self.pairs = {}
        for r in records:
            if r["profile"] != "H":
                self.pairs[s.encode(r["path"])] = self.capture(x, r)

    def __call__(self, *args):
        if len(args) == 1:
            return self.records
        return self.jobs(*args)

    def history(self, source, parent):
        return self.x, self.parent

    def trace(self, route, native, traced, repeat, path):
        return deepcopy(self.pairs[s.encode(path)])

    @staticmethod
    def capture(x, r):
        from experiments.full_application_rl.v13.local_generation_v2.tracing import _instructions

        maps = {}
        frames = []
        events = []
        path = r["path"]
        if path:
            rank, endpoint, steps = path
            chain = [endpoint] + (
                [step[0] for step in steps] if not rank else [step[0] for step in steps[:-1][::-1]]
            )
        else:
            p, a, b, *_ = r["site"][0]
            fn, _ = instruction(x, p, a, b)
            chain = [[x.id, p, fn.co_qualname]]
        for num, identity in enumerate(chain, 1):
            p, name = identity[1:3]
            fn = next(fn for fn, *_ in instructions(x, p) if fn.co_qualname == name)
            maps[name] = [p, s.sha(x.files[p]), fn.co_firstlineno, _instructions(fn)]
            parent = lasti = None
            if num > 1:
                parent = num - 1 if rank else 1
                _, caller, start, end, _ = next(step for step in steps if step[0] == identity)
                op = next(
                    i
                    for _, i, a, b in instructions(x, caller)
                    if (a, b) == (start, end) and i.opname == "CALL"
                )
                lasti = op.offset
                code = next(fn for fn, i, a, b in instructions(x, caller) if i == op)
                for i in dis.get_instructions(code, show_caches=True):
                    if i.offset > lasti:
                        if i.opname != "CACHE":
                            break
                        lasti = i.offset
                events.append([parent, op.offset, None])
            frames.append([num, parent, name, lasti])
        # Synthetic straight-line witnesses take the true branch of the registered guard.
        # Interleave the child at the real CALL. Never run a function under test.
        marks = {tuple(e[:2]): i for i, e in enumerate(events, 2)}
        events = []

        def emit(num):
            for offset, op, _, _ in maps[frames[num - 1][2]][3]:
                if op == "RESUME":
                    continue
                events.append([num, offset, None])
                if (num, offset) in marks:
                    emit(marks[num, offset])
                if op.startswith("RETURN_"):
                    break

        emit(1)
        return maps, dict(node=r["node"], input=r["arg"], frames=frames, events=events)


@pytest.mark.parametrize(
    "change",
    [
        "nonexistent",
        "cache",
        "wrong_instruction",
        "wrong_site",
        "skipped",
        "ordinal",
        "sibling",
        "stale_map",
        "absent",
    ],
)
def test_proposal_activation(change):
    x = snapshot({"b": b"def g(v): return v <= 3 if v else v <= 4\n"})
    record = activation(x, "B", [("p/b.py", b"<=")])
    lane = Lane(x, [record])
    maps, case = lane.pairs[s.encode(None)]
    hit = record["site"][0]
    if change == "nonexistent":
        hit[4] = 2_000_000
    if change == "cache":
        hit[4] += 2
    if change == "wrong_instruction":
        hit[4] = 2
    if change == "wrong_site":
        hit[4] = next(
            i.offset
            for _, i, a, b in instructions(x, "p/b.py")
            if i.opname == "COMPARE_OP" and a > hit[2]
        )
    if change in {"nonexistent", "cache", "wrong_instruction", "wrong_site"}:
        case["events"][2][1] = hit[4]
    if change == "skipped":
        case["events"].clear()
    if change == "ordinal":
        hit[3] = 2
    if change == "sibling":
        case["frames"].append([2, None, "g", None])
        case["events"][0][0] = 2
    if change == "stale_map":
        maps["g"][1] = "f" * 64
    if change == "absent":
        lane.trace = None
    with pytest.raises((ValueError, LookupError)):
        api().nominations(x, [route(x, "B")], lane, ["e" * 64])


@pytest.mark.parametrize("fault", ["partial", "first_missing", "order", "detached", "repeat"])
def test_proposal_partial_trace(fault):
    x, row, act, cases = study(2)
    lane = Lane(x, [act], jobs=samples)
    original = lane.trace

    def altered(*args):
        maps, case = original(*args)
        events = case["events"]
        if fault == "partial" or fault == "repeat" and args[3] == 1:
            events.pop()
        elif fault == "first_missing":
            events.pop(0)
        elif fault == "order":
            events[0], events[1] = events[1], events[0]
        elif fault == "detached":
            events.sort(key=lambda op: op[0])
        return maps, case

    lane.trace = altered
    with pytest.raises(ValueError):
        api().intervene(x, row, act, cases, lane)


def test_proposal_generator_resume():
    """Use the pinned public source and the host's independent branch model as test data."""
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = intake.load(intake.rows("flow")[0])
    graph = api().paths(x)
    (path,) = [p for p in graph["paths"] if p[1][2] == t.END and p[2][0][0][2] == t.PROD]
    maps = t.maps(x.files, False)
    case = t._expected(maps, x.files, {"domain": "native-traced", "mask": 3}, "3" * 64, "#fff")
    act = activation(x, "B", []) | dict(arg=case["input"], profile="extended", path=path)
    act["site"] = [[*e[:3], i, off] for e, i, off in zip(t.edits(x), (1, 3), (32, 14), strict=True)]
    r = route(x, "D")
    r[3] = intake.key("input", act["arg"])
    lane = Lane(x, [])
    lane.records = [act]
    lane.pairs[s.encode(path)] = maps, case
    result = api().nominations(x, [r], lane, ["e" * 64])
    assert any(row["edits"] == t.edits(x) for row in result["selected"])


def test_proposal():
    m = api()
    x = snapshot(project())
    request = route(x, "B")
    activation_b = activation(x, "B", [("p/b.py", b"<=")])

    def bind(account):
        lane = Lane(x, [activation_b])
        lane.records = [account]
        return m.nominations(x, [request], lane, ["e" * 64])

    nominations = bind(activation_b)
    (row,) = nominations["selected"]
    assert row["edits"] == [["p/b.py", 19, 21, "3c3d", "3c"]]
    expected = intake.key(
        "candidate",
        [
            x.id,
            row["starter"],
            "B",
            row["edits"],
            request[0],
            request[3],
            request[4],
            None,
            ["e" * 64],
        ],
    )
    assert expected == row["cid"]
    other = bind(dict(activation_b, preserve="c" * 64))["selected"][0]
    assert other["cid"] == row["cid"] and other["proof"] != row["proof"]
    for change in (
        dict(site=[]),
        dict(node="f" * 64),
        dict(arg=["int", 4]),
        dict(preserve="3" * 64),
        dict(profile="strict"),
        dict(traced=[]),
        dict(native=["6" * 64] * 2),
        dict(issue="9" * 64),
        dict(site=[["p/b.py", 1, 2, 1, 0]]),
        dict(site=[["p/b.py", 19, 21, True, 0]]),
    ):
        with pytest.raises(ValueError):
            bind(activation_b | change)
    unresolved = m.nominations(x, [request], lambda r: [], ["e" * 64])
    assert not unresolved["selected"] and unresolved["unbound"]


def test_proposal_history():
    from dataclasses import replace

    m = api()
    x = snapshot(project())
    parent = snapshot(project() | {"b": b"def g(v): return v < 3\n"})
    rec = parent.record | dict(oid="b" * 40, parents=[])
    parent = replace(parent, record=rec, approval=s.key("source", rec))
    h = activation(x, "H", [])
    h["parent"] = parent.id

    def bind(p, h):
        return m.nominations(x, [route(x, "H")], Lane(x, [h], parent=parent), ["e" * 64], parent=p)

    (row,) = bind(parent, h)["selected"]
    assert row["edits"] == [["p/b.py", 20, 21, "3d", ""]]
    assert row["starter"] == intake.starter(parent, parent.files)
    with pytest.raises(ValueError):
        bind(x, dict(h, parent=x.id))
    with pytest.raises(ValueError):
        bind(parent, dict(h, issue="f" * 64))
    with pytest.raises(ValueError):
        m.nominations(x, [route(x, "H")], Lane(x, [h], parent=x), ["e" * 64], parent=parent)


def test_profiles_joint():
    m = api()
    x = snapshot(project())
    strict, *_, extended = m.paths(x)["paths"]
    controls = [
        activation(x, "D", [("p/a.py", b"<"), ("p/b.py", b"<=")], strict),
        activation(x, "D", [("p/d.py", b"2"), ("p/e.py", b"1")], extended),
    ]
    request = route(x, "D")

    def bind(a):
        return m.nominations(x, [request], Lane(x, a), ["e" * 64])

    reports = bind(controls)
    assert [r[0][0] for r in reports["stream"]["log"]] == [0, 1]
    assert {r["profile"] for r in reports["selected"]} == {"strict", "extended"}
    assert reports == bind(controls[::-1])
    repeated = bind(controls[::-1] + controls[:1])
    assert repeated["stream"]["multiplicity"] == [2, 1]
    assert repeated["stream"]["ranges"] == reports["stream"]["ranges"]
    assert repeated["selected"] == reports["selected"]
    lane = Lane(x, controls)
    strict[2][0][2] += 1
    with pytest.raises(ValueError):
        m.nominations(x, [request], lane, ["e" * 64])


def test_ranking_r15():
    m = api()
    x = snapshot({"tests": b"def f(x): return x <= 3\n"})
    a = activation(x, "B", [("p/tests.py", b"<=")])
    routes = [route(x, "B", "b"), route(x, "B", "a"), route(x, "B", "b")]
    report = m.nominations(x, routes, Lane(x, [a]), ["e" * 64])
    assert report["selected"][0]["route"][0] == "a" * 64
    assert report["dropped"][0][1] == "behavior"
    assert report["associations"][-1]["multiplicity"] == 2
    assert report == m.nominations(x, routes[::-1], Lane(x, [a]), ["e" * 64])
    # Site and substitution caps precede the top-100 freeze.
    x = snapshot({"a": b"def fn(v):\n" + b"    x = v < 2\n" * 55 + b"    return x\n"})
    a = activation(x, "B", [])
    a["site"] = [
        ["p/a.py", lo, hi, 1, i.offset]
        for _, i, lo, hi in instructions(x, "p/a.py")
        if i.opname == "LOAD_CONST" and i.argval == 2
    ]
    report = m.nominations(x, [route(x, "B")], Lane(x, [a]), ["e" * 64])
    assert len(report["selected"]) == 100 and len(report["excess"]) == 10


def test_tags_sequence():
    from dataclasses import replace

    from experiments.full_application_rl.v13.stateful import Machine

    machine = Machine(
        "a" * 64,
        "b" * 64,
        "reading observes the last value",
        ("put", "read"),
        lambda: 0,
        lambda state, op: op == "put" or state > 0,
        lambda state, op: (1, None) if op == "put" else (state, state),
    )

    def observe(ops):
        return tuple(None if op == "put" else 0 for op in ops)

    m = api()
    tag = m.sequence(machine, observe)
    assert tag.reduced == ("put", "read")
    assert tag.actual == (None, 0) and tag.expected == (None, 1)
    assert sum(row[1] == "WITNESS" for row in tag.trace) >= 2
    for changed in (
        replace(machine, legal=lambda state, op: op == "read"),
        replace(machine, legal=lambda state, op: True, reset=lambda: 1),
        replace(machine, oracle=machine.task),
    ):
        assert m.sequence(changed, observe) is None
    called = []

    def drift(ops):
        if ops == ("put", "read"):
            called.append(ops)
            return (None, 0) if len(called) == 1 else (None, False)
        return observe(ops)

    assert m.sequence(machine, drift) is None


def test_tags_feature():
    from dataclasses import replace

    from experiments.full_application_rl.v13.history import Change

    m = api()
    before = {"p/a.py": b"def f(x): return x < 3\n"}
    after = {"p/a.py": b"def f(x): return x <= 3\n"}
    tests = {"tests/test_f.py": b"from p.a import f\ndef test_f(): assert f(3)\n"}
    change = Change("f" * 40, "a" * 40, before, after, {}, tests)
    issue = ["a" * 64, change.parent, change.child]

    def observe(stage, repeat, files):
        good = files == after
        return [intake.key("sample", [stage, repeat]), ["bool", good], ["bool", True]]

    result = m.feature((change,), issue, observe)
    assert result["closure"] == ["p.a.f"] and len(result["evidence"]) == 8

    def drift(stage, repeat, files):
        data = observe(stage, repeat, files)
        if stage == "restored" and repeat == 1:
            data[1] = ["int", 1]
        return data

    for history, link, read in (
        (change, issue, drift),
        (change, issue[::-1], observe),
        (
            replace(change, after={"p/a.py": after["p/a.py"] + b"\ndef g(): return 4\n"}),
            issue,
            observe,
        ),
    ):
        with pytest.raises(ValueError):
            m.feature((history,), link, read)


def study(k):
    m = api()
    pack = {
        "a": b"def f(x): return x * 2\n",
        "b": b"from .a import f\ndef g(x): return int(f(x)[1:],16)\n",
        "c": b"from .b import g\ndef h(x): return g(x) * 2 >> 3\n",
    }
    if k == 2:
        del pack["c"]
    x = snapshot(pack)
    path = next(p for p in m.paths(x)["paths"] if len(p[2]) == k)
    arg = ["str", "fff"]
    request = route(x, "D")
    request[3] = intake.key("input", arg)
    sites = [("p/a.py", b"2"), ("p/b.py", b"1"), ("p/c.py", b"2")][:k]
    # Match the actual lower slice bound, not the radix.
    a = activation(x, "D", sites, path) | dict(arg=arg)
    rows = m.nominations(x, [request], Lane(x, [a]), ["e" * 64])
    row = next(r for r in rows["selected"] if [e[4] for e in r["edits"]] == ["31", "32", "31"][:k])
    want = 1048575 if k == 2 else 262143
    cases = [[arg, ["int", want]], [["str", "000"], ["int", 0]]]
    return x, row, a, cases


def receipt(request, content):
    return dict(request=request, attempt=intake.key("job", request), data=content)


def samples(q, files):
    from experiments.full_application_rl.v13.local_generation.oracle import frame

    k = len(q["edits"])
    domain, mask, edge = q["domain"], q["mask"], q["edge"]
    if domain == "native":
        return receipt(q, [None if mask == 2**k - 1 else q["endpoint"], True])
    observations = []
    for value in ("fff", "000"):
        raw = value * (2 if mask & 1 else 1)
        arg = raw
        if edge == 0:
            if domain == "crossover":
                arg = value * (1 if mask & 1 else 2)
            if domain == "irrelevant":
                arg = "a" + raw[1:]
            if domain == "relevant":
                arg = raw[:-1] + ("0" if value == "fff" else "f")
        z = int(arg[1 if mask & 2 else 2 :], 16)
        facts = [[frame(raw), frame(arg), frame(z)]]
        if k == 3:
            feed = z
            if edge == 1:
                if domain == "crossover":
                    feed = int(raw[2 if mask & 2 else 1 :], 16)
                if domain == "relevant":
                    feed += 8
                if domain == "irrelevant":
                    feed += 1 if not z else -1
            result = feed * (2 if mask & 4 else 1)
            facts.append([frame(z), frame(feed), frame(result)])
            z = result >> 3
        observations.append([frame(z), facts])
    return receipt(q, [q["site"], observations])


@pytest.mark.parametrize("k", [2, 3])
def test_interventions(k):
    m = api()
    study_data = study(k)
    x, _, act, _ = study_data
    lane = Lane(x, [act], jobs=samples)
    result = m.intervene(*study_data, lane)
    assert result["masks"] == 2**k
    assert len(result["jobs"]) == {2: 56, 3: 176}[k]
    assert result == m.intervene(*study_data, lane)
    lane.pairs[s.encode(act["path"])][1]["frames"][1][-1] += 2
    with pytest.raises(ValueError):
        m.intervene(*study_data, lane)
    assert len(set(result["jobs"])) == len(result["jobs"])


@pytest.mark.parametrize(
    "fault",
    [
        "passing partial",
        "control",
        "duplicate",
        "wrong tree",
        "ordinal",
        "site",
        "mismatch",
        "unrelated",
        "ignored",
        "crossover",
        "profile",
        "early",
        "operand",
    ],
)
def test_crossover_tamper(fault):
    m = api()

    def bad(q, files):
        r = deepcopy(samples(q, files))
        if fault == "duplicate":
            r["attempt"] = "a" * 64
        if q["mask"] != 2:
            return r
        if fault == "wrong tree":
            r["request"]["workspace"] = "a" * 64
        if fault == "profile":
            r["request"]["profile"] = "strict"
        if q["domain"] == "native":
            if fault == "passing partial":
                r["data"][0] = None
            if fault == "control":
                r["data"][1] = False
            if fault == "unrelated":
                r["data"][0] = "f" * 64
        else:
            sites, (witness, control) = r["data"]
            if fault == "ordinal":
                sites[0][3] += 1
            if fault == "site":
                sites[0][1] += 1
            if fault == "early":
                witness[1][0][2] = ["int", 3]
            if fault == "mismatch" and q["repeat"]:
                witness[0] = ["int", 123]
            if (
                fault == "ignored"
                and q["domain"] == "relevant"
                or fault == "crossover"
                and q["domain"] == "crossover"
            ):
                witness[0] = ["int", 255]
            if fault == "operand" and q["domain"] == "crossover":
                witness[1][0][1] = ["str", "fff"]
        return r

    x, row, act, cases = study(2)
    with pytest.raises(ValueError):
        m.intervene(x, row, act, cases, Lane(x, [act], jobs=bad))


def test_interventions_strict():
    from experiments.full_application_rl.v13.local_generation.oracle import frame

    m = api()
    x = snapshot(project() | {"a": b"def f(x): return x if x <= 3 else 4\n"})
    strict = m.paths(x)["paths"][0]
    a = activation(x, "D", [("p/a.py", b"<="), ("p/b.py", b"<=")], strict)
    rows = m.nominations(x, [route(x, "D")], Lane(x, [a]), ["e" * 64])
    (row,) = rows["selected"]
    cases = [[frame(3), frame(True)], [frame(2), frame(True)]]

    def read(q, files):
        mask = q["mask"]
        assert q["edge"] is None
        if q["domain"] == "native":
            return receipt(q, [None if mask == 3 else q["endpoint"], True])
        op = frame(3 if mask & 1 else 4)
        return receipt(
            q,
            [
                q["site"],
                [
                    [frame(mask == 3), [[op, op, frame(mask == 3)]]],
                    [frame(True), [[frame(2), frame(2), frame(True)]]],
                ],
            ],
        )

    assert len(m.intervene(x, row, a, cases, Lane(x, [a], jobs=read))["jobs"]) == 24

    def wrong(q, files):
        data = read(q, files)
        if q["domain"] != "native" and q["mask"] == 2:
            data["data"][1][0][1][0][:2] = [frame(3), frame(3)]
        return data

    with pytest.raises(ValueError):
        m.intervene(x, row, a, cases, Lane(x, [a], jobs=wrong))


def test_profiles_single_and_tampered_candidate():
    """Public route and proposal identity remain bound at the intervention boundary."""
    from dataclasses import replace

    from experiments.full_application_rl.v13.local_generation.oracle import frame

    m = api()
    x = snapshot({"b": b"def g(v): return v <= 3\n"})
    parent = snapshot({"b": b"def g(v): return v < 3\n"})
    rec = parent.record | dict(oid="b" * 40, parents=[])
    parent = replace(parent, record=rec, approval=s.key("source", rec))
    cases = [[frame(3), frame(True)], [frame(2), frame(True)]]

    def read(q, files):
        if q["domain"] == "native":
            return receipt(q, [None if q["mask"] else q["endpoint"], True])
        return receipt(q, [q["site"], [[frame(bool(q["mask"])), []], [frame(True), []]]])

    for kind, n, p in [("B", 12, None), ("H", 8, parent)]:
        act = activation(x, kind, [("p/b.py", b"<=")] if kind == "B" else [])
        if kind == "H":
            act["parent"] = parent.id

        verified = Lane(x, [act], parent=p, jobs=read)

        result = m.nominations(x, [route(x, kind)], verified, ["e" * 64], parent=p)
        (row,) = result["selected"]
        assert len(m.intervene(x, row, act, cases, verified, parent=p)["jobs"]) == n
        for bad in (dict(cid="b" * 64), dict(route=route(x, kind, "a")), dict(lineage=["f" * 64])):
            with pytest.raises(ValueError):
                m.intervene(x, row | bad, act, cases, verified, parent=p)


def test_profiles_no_rebinding():
    m = api()
    a = project()["a"]
    # Relative names cannot resolve to an unrelated import with a matching basename.
    x = snapshot({"a": a, "c": b"from . import a\ndef call(x): return a.f(x)\n"})
    assert order(m.paths(x)["paths"]) == [[1, "call", ["f", "call"]]]
    for c in (
        b"from . import a\na.f=None\ndef call(x): return a.f(x)\n",
        b"from .a import f\ndef call(x):\n    global f\n    f=x\n    return f(x)\n",
    ):
        assert not m.paths(snapshot({"a": a, "c": c}))["paths"]


def test_profiles_direct_copies():
    """A unique reaching assignment may forward the operand, no recoding or shadowed int."""
    m = api()

    def attempt(body):
        x = snapshot({"a": b"def f(x): return x * 2\n", "b": body})
        (path,) = m.paths(x)["paths"]
        activation_d = activation(x, "D", [("p/a.py", b"2"), ("p/b.py", b"1")], path)
        activation_d["arg"] = ["str", "fff"]
        request = route(x, "D")
        request[3] = intake.key("input", activation_d["arg"])
        lane = Lane(x, [activation_d], jobs=samples)
        report = m.nominations(x, [request], lane, ["e" * 64])
        row = next(r for r in report["selected"] if [e[4] for e in r["edits"]] == ["31", "32"])
        cases = [[["str", "fff"], ["int", 1048575]], [["str", "000"], ["int", 0]]]
        return m.intervene(x, row, activation_d, cases, lane)

    source = b"from .a import f\ndef g(x):\n    z=f(x)\n    value=z\n    return int(value[1:],16)\n"
    assert attempt(source)["masks"] == 4
    for changed in (
        source.replace(b"value=z", b"value=z.lower()"),
        source.replace(b"value=z", b"value=z\n    value=x"),
        source.replace(b"return int", b"int=converter\n    return int"),
        b"from mystery import int\n" + source,
    ):
        with pytest.raises(ValueError):
            attempt(changed)
