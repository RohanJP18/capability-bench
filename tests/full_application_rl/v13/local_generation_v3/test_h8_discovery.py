from experiments.full_application_rl.v13.local_generation_v3.h8_discovery import nominate

from .test_h8_trace import example


def test_nominate_protects_shared():
    index, _ = example()
    seeds = list(nominate(index, {}))
    assert len(seeds) == 2
    assert all("pkg.py:1:common" not in s["exclusive"] for s in seeds)
    assert seeds == list(nominate(index, {}))


def test_aliases_with_identical_trace_do_not_inflate_counts():
    from experiments.full_application_rl.v13.local_generation_v3.h8_trace import collect

    record = {"call": {"lines": {"pkg.py:1:read": [2, 3]}, "edges": []}}
    events = {"t::test_alias": record, "t::test_original": record, "t::test_skip": {}}
    idx = collect(events, list(events), {"pkg.py": b"def read(v):\n    x=v+1\n    return x\n"})
    seeds = list(nominate(idx, {"family": "one"}))
    assert len(seeds) == 1
    assert seeds[0]["targets"] == ["t::test_alias", "t::test_original"]
    assert seeds[0]["exclusive"] == ["pkg.py:1:read"]
    assert (
        list(nominate(collect(events, list(reversed(events)), {"pkg.py": b""}), {"family": "one"}))
        == seeds
    )


def test_fixture_only_and_untraced_cases_never_enter_seed_counts():
    from experiments.full_application_rl.v13.local_generation_v3.h8_trace import collect

    idx = collect(
        {"a": {"setup": {"lines": {"a.py:1:init": [2]}, "edges": []}}}, ["a", "b"], {"a.py": b""}
    )
    assert not list(nominate(idx, {}))


def neighbor_fixture():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_extract, h8_trace

    files = {
        "m.py": b"def helper(n): return n+1\ndef change(n): return helper(n)\n"
        b"def keep(n): return helper(n)\n"
    }
    helper, change, keep = h8_extract.index_tree(files)
    events = {}
    for node, source in [("t::new", change), ("t::old[0]", keep), ("t::old[1]", keep)]:
        events[node] = {
            "call": {
                "lines": {helper: [1], source: [int(source.split(":")[1])]},
                "edges": [(source, helper)],
            }
        }
    idx = h8_trace.collect(events, list(events), files)
    idx["bodies"] = h8_extract.index_tree(files)
    return idx, {
        "spans": idx["bodies"][change],
        "failed": ["t::new"],
        "retained": ["t::old[0]", "t::old[1]"],
    }


def test_unchanged_neighbor_needs_a_shared_direct_call_and_two_physical_omissions():
    import pytest

    from experiments.full_application_rl.v13.local_generation_v3 import h8_discovery as discovery

    idx, draft = neighbor_fixture()
    nominations = discovery.neighbors(idx, draft)
    assert len(nominations) == 1
    dependency = next(iter(nominations))
    assert dependency == "m.py:1:helper"
    assert len(nominations[dependency]) == 1
    rows = [
        dict(
            nonce=n,
            outcomes={
                "t::new": "unimplemented",
                "t::old[0]": "unimplemented",
                "t::old[1]": "unimplemented",
            },
        )
        for n in ("a", "b")
    ]
    proved = discovery.witnessed(nominations[dependency], rows)
    assert len(proved) == 1
    with pytest.raises(ValueError):
        discovery.witnessed(nominations[dependency], rows[:1] * 2)
    rows[1]["outcomes"]["t::new"] = "passed"
    with pytest.raises(ValueError):
        discovery.witnessed(nominations[dependency], rows)
    for row in rows:
        row["outcomes"]["t::new"] = "passed"
    assert not discovery.witnessed(nominations[dependency], rows)


def test_same_test_or_fixture_without_production_edge_cannot_earn_neighbor_credit():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_discovery as discovery

    idx, draft = neighbor_fixture()
    idx["users"]["m.py:1:helper"].add("@fixture")
    assert not discovery.neighbors(idx, draft)
    idx, draft = neighbor_fixture()
    idx["observed"]["t::new"].clear()
    assert not discovery.neighbors(idx, draft)
