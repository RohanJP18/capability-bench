import itertools
from collections import Counter

from experiments.full_application_rl.v13.local_generation_v3 import h9_select as sel
from experiments.full_application_rl.v13.local_generation_v3.h9_controls import CATEGORIES


def tasks():
    return [
        dict(
            id=str(i),
            family=f"repo-{i // 2}",
            repository=f"repo-{i // 2}",
            lineage=str(i),
            primary=CATEGORIES[i % 4],
            exposed=False,
        )
        for i in range(10)
    ]


def test_quota_and_no_replacement():
    items = tasks()
    assert sel.select(items)["selected"] == [str(i) for i in range(10)]
    for key, val in (("exposed", True), ("lineage", "1"), ("family", "repo-4"), ("primary", "n/a")):
        assert not sel.select([dict(items[0], **{key: val}), *items[1:]])["selected"]
    assert not sel.select([dict(x, primary=CATEGORIES[0]) for x in items])["selected"]


def test_recover_from_greedy_dead_end():
    items = tasks()
    first = dict(items[0], id="trap", primary=CATEGORIES[1])
    decision = sel.select([first, *items])
    assert decision["selected"] == [str(i) for i in range(10)]
    assert sel.select(items, max_states=1)["reason"] == "search cap"


def test_matches_exhaustive_subsets():
    for count in range(9, 13):
        items = (
            tasks() + [dict(tasks()[i], id=f"extra{i}", primary=CATEGORIES[5]) for i in range(2)]
        )[:count]

        def ok(rows):
            types = Counter(r["primary"] for r in rows)
            return (
                max(Counter(r["family"] for r in rows).values()) <= 2
                and len(types) >= 4
                and max(types.values()) <= 3
                and len(set(r["lineage"] for r in rows)) == 10
            )

        expected = next(
            ([r["id"] for r in batch] for batch in itertools.combinations(items, 10) if ok(batch)),
            [],
        )
        assert sel.select(items)["selected"] == expected


def test_transitive_exposure():
    def lead(name, ops, child):
        return dict(
            id=name,
            implementation="def operation(x): return x",
            origin="o",
            family="o",
            child=child,
            operations={k: dict(shape=name + k) for k in ops},
            tests={"case": dict(shape=name)},
        )

    graph = sel.lineages(
        [
            lead("a", ["m.py::f"], "exposed"),
            lead("b", ["m.py::f", "n.py::g"], "2"),
            lead("c", ["n.py::g"], "3"),
        ],
        dict(history=["exposed"], origins=[], symbols=[]),
    )
    assert len(set(graph["by_id"].values())) == 1
    assert graph["exposed"] == ["a"]


def test_renamed_operation_propagates_exposure_to_fork():
    def row(origin, path, identifier, code):
        return dict(
            id=identifier,
            implementation=code,
            origin=origin,
            family="root",
            child=identifier,
            operations={path: dict(shape="same-body")},
            tests={"test": dict(shape=identifier)},
        )

    graph = sel.lineages(
        [
            row("root", "a.py::A::f", "a", "def f(x): return x + 1"),
            row("fork", "b.py::B::g", "b", "def g(y): return y + 1"),
        ],
        dict(history=[], origins=[], symbols=[["root", "a.py", "A.f"]]),
    )
    assert graph["by_id"]["b"] == graph["by_id"]["a"]
    assert graph["by_id"]["b"] in graph["exposed"]
