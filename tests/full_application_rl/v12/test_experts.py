import pytest

from experiments.full_application_rl.v12 import experts as ex
from experiments.full_application_rl.v12.generation import CONTRACTS


def test_expert_assignment_is_public_and_disjoint():
    rows = ex.corpus()
    tasks = ex.select(rows)
    assert tasks == ex.select(dict(reversed(list(rows.items()))))
    assert len({k for group in tasks for k in group}) >= 60
    for group in tasks:
        keys = []
        for k in group:
            row = rows[k]
            assert row["split"] == "train"
            keys.extend(row["functions"])
            p = ex.packet(row)
            assert set(p) == {"task", "repository", "requirements", "source"}
            assert len(p["source"]) == len(row["functions"])
            for r in p["requirements"]:
                assert set(r) == {
                    "module",
                    "path",
                    "function",
                    "requirement",
                    "example",
                    "expected",
                }
        assert len(set(keys)) == len(keys)


def test_forbid_out_of_scope_code():
    row = next(x for x in ex.corpus().values() if x["origin"] == "procedural")
    key = row["functions"][0]
    c = CONTRACTS[key]
    edits = [[c.function, row["edits"][key], c.good]]
    assert ex.apply(row, edits)[c.path]
    for bad in (
        [],
        [["unknown", "x", "y"]],
        [[c.function, "", ""]],
        [[c.function, row["edits"][key], "__import__('os')"]],
        edits + edits,
    ):
        with pytest.raises(ValueError):
            ex.apply(row, bad)


def test_dependency_packets_and_scope():
    from experiments.full_application_rl.v12 import coupled

    s = coupled.generate()[0]
    p = ex.edge_packet(s)
    assert "states" not in str(p) and len(p["fixtures"]) == 1
    with pytest.raises(ValueError):
        ex.apply(s, [["arbitrary", "a", "b"]])
    files = ex.apply(
        s,
        [
            ["partitions", "range(1, n+1)", "range(1, n)"],
            ["powerset", "range(1,len(s)+1)", "range(len(s) + 1)"],
        ],
    )
    assert set(files) == set(s["files"])


def test_preserve_existing_set_deduplication_api():
    from experiments.full_application_rl.v12 import coupled

    s = coupled.generate()[3]
    assert ex.apply(
        s,
        [
            [
                "unique_everseen",
                "seen.add(element)\n                yield element",
                "seen.add(k)\n                yield element",
            ]
        ],
    )
    with pytest.raises(ValueError):
        ex.apply(s, [["unique_everseen", "seen = set()", "seen = set().__class__()"]])
