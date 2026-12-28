from experiments.full_application_rl.v13.local_generation_v3.h8_discovery import nominate
from experiments.full_application_rl.v13.local_generation_v3.h8_extract import cuts, restore

from .test_h8_trace import example


def test_cut_inversion():
    index, files = example()
    seed = next(x for x in nominate(index, {}) if len(x["targets"]) == 2)
    c = next(cuts(seed, files, index))
    assert b"return n+1" in c["starter"]["pkg.py"]
    assert b"common(n)*2" not in c["starter"]["pkg.py"]
    assert restore(c) == files


def test_doc_route_requires_tested_documented_api():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract as x

    tree = {
        "demo.py": b'def price(a):\n    """Double a positive price.\n\n'
        b'    >>> price(3)\n    6\n    """\n    return a * 2\n'
    }
    span = x.index_tree(tree)["demo.py:1:price"][0]
    ticket = x.documented(tree, [span])
    assert "price(3)" in ticket["prompt"] and "return a * 2" not in ticket["prompt"]
    assert ticket["examples"][0]["module"] == "demo"


def test_missing_or_fixture_execution_cannot_form_feature():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract as x

    index, tree = example()
    assert list(x.documented_groups(index, tree)) == []


def test_priority_keeps_shared_helpers_and_extracts_related_decisions():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract as x
    from experiments.full_application_rl.v13.local_generation_v3.h8_trace import collect

    source = b'''def simple(v):
    """Return a positive number.

    >>> simple(4)
    4
    """
    return abs(v)

def flow(v):
    """Adjust inputs for larger positive values.

    >>> flow(4)
    8
    """
    if v > 3:
        return 2 * simple(v)
    if v < -2:
        return 0
    return 1
'''
    files = {"mod.py": source}
    a, b = x.index_tree(files)
    record = {"call": {"lines": {a: [7], b: [15, 16]}, "edges": [[b, a]]}}
    idx = collect({"tests::case": record}, ["tests::case"], files)
    targets, cut, _ = next(x.documented_groups(idx, files))
    assert targets == ["tests::case"]
    assert [s["name"] for s in cut["spans"]] == ["flow"]
    assert b"return abs(v)" in cut["starter"]["mod.py"]


def test_api_chain_through_adapter():
    from experiments.full_application_rl.v13.local_generation_v3.h8_extract import interaction_graph

    observed = {
        "test": {("a", "_adapter"), ("_adapter", "b"), ("b", "c")},
        "other": {("_adapter", "d")},
    }
    graph = interaction_graph({"a", "b", "c", "d"}, observed)
    assert graph["a"] == {"b"}
    assert graph["b"] == {"a", "c"}
    assert not graph["d"]


def test_python3_public_examples_preserve_values():
    from experiments.full_application_rl.v13.local_generation_v3.h8_extract import render_examples

    doc = "Accept names.\n\n>>> lookup('a')\n[User(u'abc'), u'su\\\\p']\n"
    assert render_examples(doc) == "Accept names.\n\n>>> lookup('a')\n[User('abc'), 'su\\\\p']\n"
    assert render_examples(">>> lookup('u')\n\"u'abc'\"\n") == ">>> lookup('u')\n\"u'abc'\"\n"


def test_keep_module_startup_and_default_arguments():
    from experiments.full_application_rl.v13.local_generation_v3.h8_extract import index_tree

    source = (
        b"def decode(x): return x\nDEFAULT=decode('')\n"
        b"def convert(x): return decode(x)\n"
        b"def parse(x): return x\n"
        b"def public(arg=parse(1)): return arg\n"
    )
    paths = index_tree({"pkg.py": source})
    assert set(paths) == {"pkg.py:3:convert", "pkg.py:5:public"}


def test_startup_paths_are_transitive():
    from experiments.full_application_rl.v13.local_generation_v3.h8_extract import index_tree

    source = b"def parse_host(x): return x\ndef parse(x): return parse_host(x)\nDEFAULT=parse('')\n"
    assert not index_tree({"mod.py": source})


def test_joint_nomination_requires_witnessed_component_calls():
    from experiments.full_application_rl.v13.local_generation_v3.h8_extract import joint_groups

    names = {"combined", "a", "b", "c", "other"}
    observations = {
        "t": {("combined", "a"), ("combined", "b")},
        "t2": {("combined", "c")},
        "t3": {("combined", "other")},
    }
    result = list(joint_groups(names, observations))
    assert result == [("a", "b", "combined")]


def test_depth_search_demands_two_observed_compositions_in_one_test():
    from experiments.full_application_rl.v13.local_generation_v3.h8_extract import nested_groups

    root = {("headline", "prepare"), ("headline", "combine")}
    child = {("combine", "transform"), ("combine", "format")}
    ops = {"headline", "prepare", "combine", "transform", "format"}
    assert list(nested_groups(ops, {"one": root, "two": child})) == []
    assert list(nested_groups(ops, {"one": root | child, "two": root | child})) == [
        tuple(sorted(ops))
    ]
    assert (
        list(nested_groups(ops, {"one": root | {("combine", "headline"), ("combine", "format")}}))
        == []
    )


def test_only_direct_synchronous_generators_get_lazy_starters():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract as x

    files = {
        "pkg.py": b"""def outer():
    def nested():
        yield 2
    return nested()
def generate(n):
    if n:
        yield n
    yield from ()
async def remote():
    yield 1
"""
    }
    index = x.index_tree(files)
    assert "pkg.py:9:remote" not in index
    assert len(index["pkg.py:5:generate"]) == 1
    cut = x._candidate(files, index["pkg.py:1:outer"] + index["pkg.py:5:generate"])
    assert x.restore(cut) == files
    assert cut["starter"]["pkg.py"].split(b"def generate")[0].count(b"yield") == 0
    assert cut["starter"]["pkg.py"].split(b"async def")[0].count(b"yield") == 1


def test_prior_extraction_edition_ignores_nested_and_direct_yields():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract as x

    tree = {
        "z.py": b"def outer():\n    def inner(): yield 1\n    return inner()\n"
        b"def values(): yield 2\n"
    }
    assert not x.index_tree(tree, edition=1)
    assert set(x.index_tree(tree, edition=2)) == {"z.py:1:outer", "z.py:4:values"}


def test_screens_smaller_compositions_only_with_same_test_evidence():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract as x

    calls = {"a": {("main", "one"), ("main", "two"), ("main", "three")}, "b": {("main", "four")}}
    names = {"main", "one", "two", "three", "four"}
    groups = list(x.joint_groups(names, calls, subsets=True))
    assert groups[0] == ("main", "one", "three", "two")
    assert len(groups) == 4 and ("main", "one", "two") in groups
    assert not any("four" in g for g in groups)
    options = {str(i) for i in range(11)}
    large = {"one": {("root", s) for s in options}}
    assert len(list(x.joint_groups({"root"} | options, large, subsets=True))) == 8
