import pytest


def test_static_ancestry():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "static_site", None))
    x = dict(path="a.py", span=[4, 4, 4, 8], op="bound", after="32")
    assert d.static_site("repo", "tree", x) == d.static_site("repo", "tree", dict(x, after="34"))
    assert d.static_site("repo", "tree", x) != d.static_site(
        "repo", "tree", dict(x, span=[5, 4, 5, 8])
    )


def test_mechanisms():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "concentration", None))
    assert d.concentration(list(range(20)) * 3) == (3600, 180, True)
    assert not d.concentration(list(range(19)) * 4)[2]


def test_global_concentration():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "concentration", None))
    assert d.concentration(list(range(20)) * 6 + list(range(20, 30)) * 3) == (22500, 810, True)
    assert d.concentration(list(range(20)) * 6 + list(range(10)) * 3) == (22500, 1170, False)


def test_quota():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "assign", None))
    names = list("abcdefghij")
    assert d.assign([], names, ["i", "j"]).status == "HOLD"


def test_affected_projection():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "affected", None))
    raw = b"def common(): return 3\ndef work(x):\n    return x <= 3\n"
    snippet = d.affected(raw, raw.index(b"<"), raw.index(b"<") + 2)
    assert "work" in snippet and "common" not in snippet


def test_prior_placement():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "cluster", None))
    from experiments.full_application_rl.v13.partition import Content

    rows = [
        Content("prior", "pkg", "train", parents=("p",)),
        Content("free", "pkg", "train"),
        Content("copy", "pkg", "train", parents=("p", "q")),
        Content("last", "pkg", "train", parents=("q",)),
    ]
    assert set(d.cluster(rows, {"prior"}).quarantined) == {"prior", "copy", "last"}
    with pytest.raises(ValueError):
        d.cluster(rows, {"unknown"})


def test_graph_budget():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "charge", None))
    from experiments.full_application_rl.v13.partition import Content, cluster

    rows = [Content(str(i), "fam", "train", sources=(f"def x(): return {i}",)) for i in range(3)]
    assert d.cluster(rows, set()) == cluster(rows)
    for field, cap in d.LIMIT.items():
        d.charge(field, cap)
        with pytest.raises(ValueError):
            d.charge(field, cap + 1)
    code = "def outer():\n" + "".join(f" def x{i}():return {i}\n" for i in range(1024))
    with pytest.raises(ValueError):
        d.cluster([Content("x", "fam", "train", sources=(code,))], set())


def reference_fixture():
    from experiments.full_application_rl.v13 import attacks as a

    q = a.Query("q", "pkg", "L", "one two three four five six", {"f": "def f(x): return x<3"})
    left = a.Reference(
        "a", "train", "pkg", "A", "unrelated example words away from here", (("f", "x<3", "x>3"),)
    )
    right = a.Reference("b", "train", "pkg", "B", q.ticket, (("f", "x<3", "x<=3"),))
    return q, left, right


def test_frequency_tie():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "predict", None))
    q, left, r = reference_fixture()
    for refs in ([left, r], [r, left]):
        result = d.predict(q, refs, ["a", "b"], "primary")
        assert result["first"] == left.edits and result["last"] == r.edits


def test_reference_ticket():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "predict", None))
    q, left, r = reference_fixture()
    assert d.predict(q, [left, r], ["a", "b"], "primary")["nearest"] == r.edits
    assert (
        d.predict(
            q,
            [left._replace(ticket=r.ticket), r._replace(ticket=left.ticket)],
            ["a", "b"],
            "primary",
        )["nearest"]
        == left.edits
    )


def test_comparison_mode():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "predict", None))
    q, left, r = reference_fixture()
    refs = [left, r._replace(lineage=q.lineage)]
    assert d.predict(q, refs, ["a", "b"], "primary")["last"] == left.edits
    assert d.predict(q, refs, ["a", "b"], "comparison")["last"] == r.edits


def test_transfer_projection():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "predict", None))
    q, left, r = reference_fixture()
    for refs in ([left], [left, r._replace(role="sealed")], [left, r._replace(ticket="")]):
        with pytest.raises(ValueError):
            d.predict(q, refs, ["a", "b"], "primary")


def test_shortcut_queries():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "rate", None))
    inputs = [str(i) for i in range(20)]
    assert d.rate(inputs, dict.fromkeys(inputs, "failed") | {"0": "solved"})["gate"]
    assert not d.rate(inputs, dict.fromkeys(inputs, "failed") | {"0": "solved", "1": "solved"})[
        "gate"
    ]
    with pytest.raises(ValueError):
        d.rate(inputs, {})


def test_selected_index():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "rate", None))
    assert not d.rate(["a"], {"a": "solved"}, True)["gate"]
    q, left, r = reference_fixture()
    r = r._replace(ticket=left.ticket)
    assert d.predict(q, [left, r], ["a", "b"], "primary")["nearest"] == left.edits
    assert d.predict(q, [r], ["b"], "primary")["nearest"] == r.edits


def test_private_bridge():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "sweep", None))
    from experiments.full_application_rl.v13 import attacks as a
    from experiments.full_application_rl.v13.partition import Content

    rows = [
        Content("a", "pkg", "train", parents=("left",)),
        Content("e", "eval", "sealed", parents=("left", "right")),
        Content("b", "pkg", "train", parents=("right",)),
    ]
    rows.extend(Content(str(i), "pkg", "train") for i in range(17))
    graph = d.cluster(rows, set())
    assert set(graph.quarantined) == set("aeb")
    queries = [
        a.Query(
            r.task, r.family, graph.components[r.task], "public ticket for " + r.task, {"f": "a"}
        )
        for r in rows
    ]
    plans = d.sweep(queries, [], [], graph, "original", "primary")
    outcomes = {k: "failed" for k in plans}
    outcomes["1"] = "solved"
    assert d.rate(sorted(plans), outcomes) == dict(numerator=1, denominator=20, gate=True)
    del outcomes["e"]
    with pytest.raises(ValueError):
        d.rate(sorted(plans), outcomes)


def test_newcomer_order():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "protected", None))
    assert d.protected(["C", "A", "B"], {"A": 1, "B": 2, "C": 3}) == ["A", "B"]
    with pytest.raises(ValueError):
        d.protected(["C", "A", "B"], {"A": 1, "B": 2, "C": 2})


def test_legacy_overlap():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "sweep", None))
    from experiments.full_application_rl.v13 import partition as p

    q, left, r = reference_fixture()
    graph = p.Clusters({"q": "L", "a": "A", "b": "B"}, ("a",), ())
    with pytest.raises(ValueError):
        d.sweep([q], [left, r], ["a", "b"], graph, "original", "primary")
    assert d.sweep([q], [r], ["b"], graph, "original", "primary") != d.sweep(
        [q], [r], ["b"], graph, "selected", "primary"
    )


def test_comparison_index_guard():
    from experiments.full_application_rl.v13 import partition
    from experiments.full_application_rl.v13.local_generation import diversity as d

    q, _, _ = reference_fixture()
    with pytest.raises(ValueError):
        d.sweep([q], [], [], partition.Clusters({"q": "L"}, (), ()), "original", "comparison")


def test_literal_repairs():
    from experiments.full_application_rl.v13.local_generation import diversity as d
    from experiments.full_application_rl.v13.partition import Content

    rows = [
        Content(
            str(i), "fam", "train", repairs=((f"def p(x):return x<{i}", f"def p(x):return x<={i}"),)
        )
        for i in (3, 4)
    ]
    assert len(set(d.cluster(rows, set()).components.values())) == 1


def test_isolated_graph():
    from experiments.full_application_rl.v13.local_generation import diversity as d

    assert callable(getattr(d, "isolated_graph", None))
    from experiments.full_application_rl.v13.partition import Content

    rows = [
        Content("a", "first", "train", revisions=("root",)),
        Content("b", "second", "dev", revisions=("root", "new")),
        Content("c", "other", "train", revisions=("third",)),
    ]
    assert set(d.isolated_graph(rows, set()).quarantined) == {"a", "b"}


def test_graph_before_spawn(monkeypatch):
    import multiprocessing

    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    monkeypatch.setattr(
        multiprocessing, "get_context", lambda *_: pytest.fail("dispatched before admission")
    )
    row = p.Content("t", "repo", "dev", issue="a" * (64 << 10))
    with pytest.raises(ValueError, match="graph budget"):
        d.isolated_graph([row], ())
    tiny = p.Content("t", "repo", "dev", repairs=(("a=1", "a=2"),))
    limit = d.preflight([tiny])["total"]
    monkeypatch.setitem(d.LIMIT, "row", limit + 1)
    with pytest.raises(ValueError, match="graph budget"):
        d.isolated_graph([tiny], ())


def test_registered_sweep_rejects_forged_projection():
    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    q, left, right = reference_fixture()
    graph = p.Clusters({"q": "L", "a": "A", "b": "B"}, (), ())
    q = q._replace(repo="heldout")
    queries = [q] + [
        q._replace(task=r.task, lineage=r.lineage, ticket=r.ticket, repo=r.repo)
        for r in (left, right)
    ]
    args = (queries, [left, right], ["a", "b"], graph, "original", "primary")
    records = {
        "a": ("train", queries[1], left),
        "b": ("train", queries[2], right),
        "q": ("dev", q, None),
    }
    upstream = (records, d.index_digest(records))
    commitment = d.projection(*args, roster=upstream)
    assert d.registered_sweep(commitment, *args, roster=upstream) == d.sweep(*args)
    for group, mode in ((queries, "primary"), (queries[1:], "comparison")):
        assert d.projection(
            group, [left, right], ["a", "b"], graph, "original", mode, roster=upstream
        )
        with pytest.raises(ValueError):
            d.projection(
                group if mode == "primary" else group[:1],
                [left],
                ["a"],
                graph,
                "original",
                mode,
                roster=upstream,
            )
    with pytest.raises(ValueError):
        d.projection(*args, roster=(dict(records, b=("dev", queries[2], None)), upstream[1]))
    with pytest.raises(ValueError):
        d.registered_sweep(
            commitment, [q._replace(ticket="changed"), *queries[1:]], *args[1:], roster=upstream
        )
    with pytest.raises(ValueError):
        d.registered_sweep(commitment, [q], [], [], *args[3:])
    with pytest.raises(ValueError):
        d.projection([q], [], [], *args[3:])
    with pytest.raises(ValueError):
        d.registered_sweep(commitment, *args[:4], "selected", "primary")


def test_combined_clone():
    from experiments.full_application_rl.v13.local_generation import diversity as d
    from experiments.full_application_rl.v13.partition import Content

    def source(i, name, bound, actor):
        a = f"def a({name}): return {name}<{bound}"
        return Content(i, i, actor, repairs=((a, a.replace("<", "<=")),))

    for name in ("x", "y"):
        for bound in (3, 4):
            rows = [
                source("a", "x", 3, "train"),
                source("b", name, bound, "dev"),
                Content("c", "c", "dev", parents=("b",)),
            ]
            assert set(d.cluster(rows, set()).quarantined) == {"a", "b", "c"}


def test_compact_large_family():
    from experiments.full_application_rl.v13.local_generation import diversity as d
    from experiments.full_application_rl.v13.local_generation import sources as s
    from experiments.full_application_rl.v13.partition import Content

    from .test_runtime import load_source

    load_source()
    x = s.intake(s.prepare(next(p for p in s.OPEN if p["origin"] == "pallets/click")))
    ids = tuple(x.ancestry)
    assert len(ids) == 3439
    rows = [
        Content("a", "click", "train", revisions=ids),
        Content("b", "other", "dev", revisions=(ids[-1],)),
    ]
    assert set(d.isolated_graph(rows, ()).quarantined) == {"a", "b"}


def test_complete_compare_set():
    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    q, a, b = reference_fixture()
    graph = p.Clusters({"a": "A", "b": "B"}, (), ())
    query = q._replace(task="a", lineage="A")
    with pytest.raises(ValueError):
        d.projection([query], [a, b], ["a", "b"], graph, "original", "comparison")


def test_incomplete_primary():
    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    q, a, b = reference_fixture()
    g = p.Clusters({"q": "L", "a": "A", "b": "B"}, (), ())
    with pytest.raises(ValueError):
        d.projection([q], [a, b], ["a", "b"], g, "original", "primary")
    trash = p.Clusters(g.components, ("q",), ())
    with pytest.raises(ValueError):
        d.projection([q], [a, b], ["a", "b"], trash, "selected", "primary")
    with pytest.raises(ValueError):
        d.sweep([q], [a, b], ["a", "b"], trash, "selected", "primary")
    with pytest.raises(ValueError):
        d.projection([q], [a, b], ["a", "b"], g, "selected", "primary")


def test_assignment_projection():
    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    q, a, _ = reference_fixture()
    slots = list("ABCDEFGHIJ")
    ranks = {"I": 1, "J": 2, "F": 3}
    rows = []
    queries = []
    refs = []
    for family, origin, n in p.cells(slots):
        for i in range(n):
            k = f"{family}{origin}{i}"
            rows.append(
                p.Candidate(
                    k,
                    family,
                    origin,
                    k,
                    k,
                    origin == "B",
                    origin == "H",
                    family in ranks,
                    tuple(sorted(p._RULES)),
                )
            )
            queries.append(q._replace(task=k, lineage=k, repo=family))
            if family in slots[:5]:
                refs.append(a._replace(task=k, lineage=k, repo=family, ticket=q.ticket))
    graph = p.Clusters({q.task: q.lineage for q in queries}, (), ())

    lookup = {r.task: r for r in refs}
    records = {
        q.task: (
            "train" if q.repo in slots[:5] else "dev" if q.repo in slots[5:8] else "evaluation",
            q,
            lookup.get(q.task),
        )
        for q in queries
    }
    original = (records, d.index_digest(records))

    def project(qs, rs, rank=ranks):
        return d.projection(
            qs,
            rs,
            [r.task for r in rs],
            graph,
            "selected",
            "primary",
            roster=(rows, slots, rank, (), original),
        )

    assert project(queries, refs)
    with pytest.raises(ValueError):
        project(queries, [refs[0]._replace(edits=(("f", "x", "y"),)), *refs[1:]])
    with pytest.raises(ValueError):
        project(queries[:-1], refs)
    with pytest.raises(ValueError):
        project(queries, refs[:-1])
    with pytest.raises(ValueError):
        project(queries, refs, dict(ranks, I=-3))
    with pytest.raises(ValueError):
        project(queries, refs, dict(ranks, Z=10))
    from dataclasses import replace

    rows[:] = [replace(c, mechanism=f"m{i % 30}") for i, c in enumerate(rows)]
    with pytest.raises(ValueError):
        project(queries, refs)


def test_signed_repairs():
    from experiments.full_application_rl.v13.local_generation import diversity as d
    from experiments.full_application_rl.v13.partition import Content

    def pair(t, n):
        return tuple(f"def {t}(x): return x{op}{n}" for op in ("<", "<="))

    for value in ("-1", "+4", "-0.5"):
        other = "3.0" if "." in value else "3"
        left, right = pair("p", value), pair("q", other)
        assert d._literals(left) == d._literals(right)
        records = [
            Content(n, f, role, sources=(change[0],), repairs=(change,))
            for n, f, role, change in [("a", "one", "train", left), ("b", "two", "dev", right)]
        ]
        assert set(d.cluster(records, ()).quarantined) == {"a", "b"}
    assert d._literals(("a=-1", "a=1")) != d._literals(("a=3", "a=3"))
    assert d._literals(("a=-x", "a=x")) != d._literals(("a=3", "a=3"))


def test_upstream_training_index():
    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    q, a, b = reference_fixture()
    graph = p.Clusters({"q": "L", "a": "A", "b": "B"}, (), ())
    queries = [q] + [q._replace(task=r.task, lineage=r.lineage, ticket=r.ticket) for r in (a, b)]
    with pytest.raises(ValueError):
        d.projection(queries, [a], ["a"], graph, "original", "primary")


def test_literal_site():
    from experiments.full_application_rl.v13.local_generation import diversity as d
    from experiments.full_application_rl.v13.local_generation import generators as g

    changes = g.sites("x.py", b"ok=3<5")
    assert len({d.static_site("pkg", "tree", e) for e in changes}) == 1
    assert callable(getattr(d, "static_parents", None))
    pairs = [d.static_parents("pkg", "tree", e) for e in changes if e["op"] == "bound"]
    assert len({p[0] for p in pairs}) == 1 and len({p[1] for p in pairs}) == 2


def test_role_collision():
    from experiments.full_application_rl.v13 import partition as p
    from experiments.full_application_rl.v13.local_generation import diversity as d

    query, train, _ = reference_fixture()
    src = query._replace(task=train.task, lineage=train.lineage, ticket=train.ticket)
    for repo in (train.repo, train.repo.upper()):
        target = query._replace(repo=repo)
        graph = p.Clusters({"a": "A", "q": "L"}, (), ())
        records = {"a": ("train", src, train), "q": ("dev", target, None)}
        with pytest.raises(ValueError):
            d.projection(
                [src, target],
                [train],
                ["a"],
                graph,
                "original",
                "primary",
                roster=(records, d.index_digest(records)),
            )
