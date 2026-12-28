import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h10_proof as proof


def observed():
    return {
        k: dict(operations=ops, obligation=k, clause=k, line=2, source="assert a(b([1])) == 2")
        for k, ops in [("a", ["a"]), ("b", ["b"]), ("joint", ["a", "b"])]
    }


def test_both_new_apis_present_in_every_partial():
    src = {"m.py": b"def a(value):\n    return value[1:]\n\ndef b(x):\n    return x[:-1]\n"}
    trees = proof.interventions({"m.py": b""}, src, observed())
    assert set(trees) == {"a_only", "b_only", "neither", "shortcut"}
    assert len({x["m.py"] for x in trees.values()}) == 4
    for tree in trees.values():
        assert b"def a(" in tree["m.py"] and b"def b(" in tree["m.py"]
    assert b"return value[1:]" in trees["a_only"]["m.py"]
    assert b"return x[:-1]" in trees["b_only"]["m.py"]


def test_changed_definition_restored_instead_of_replacing_with_stub():
    old = {"m.py": b"def a(x): return x - 2\ndef b(x): return x + 3\n"}
    new = {"m.py": b"def a(x): return x - 1\ndef b(x): return x + 4\n"}
    trees = proof.interventions(old, new, observed())
    assert b"x - 2" in trees["b_only"]["m.py"]
    assert b"x + 3" in trees["a_only"]["m.py"]
    with pytest.raises(Reject):
        proof.interventions(old, old, observed())


@pytest.mark.parametrize(
    "key,change",
    [
        ("neither", []),
        ("a_only", ["b"]),
        ("a_only", ["a", "b", "joint"]),
        ("b_only", ["a"]),
        ("shortcut", []),
        ("a_only", ["b", "joint", "unrelated"]),
    ],
)
def test_joint_requires_every_cell_and_protected_checks(key, change):
    rows = dict(
        a_only=["b", "joint"],
        b_only=["a", "joint"],
        neither=["a", "b", "joint"],
        shortcut=["joint"],
    )
    assert proof.witness(observed(), rows)["combined"] == "joint"
    rows[key] = change
    with pytest.raises(Reject):
        proof.witness(observed(), rows)


def test_query_does_not_execute_public_strings_in_host():
    rows = [dict(body="import m\nobserved = list(m.a('abc'))", id="id")]
    raw = proof.probes(rows)
    assert b"repr(observed)" in next(iter(raw.values()))
    with pytest.raises(Reject):
        proof.probes([dict(body="import m\nobserved = m.a('abc')\nextra()", id="id")])


def test_overload_declarations_survive_each_rollback():
    old = {"lib.py": b"def a(x): return x\ndef b(y): return y\n"}
    new = {
        "lib.py": b"""from typing import overload
@overload
def a(x:int)->int: ...
@overload
def a(x:float)->float: ...
def a(x): return x+1
def b(y): return y+2
"""
    }
    variants = proof.interventions(old, new, observed())
    assert all(raw["lib.py"].count(b"@overload") == 2 for raw in variants.values())
    assert b"x+1" not in variants["b_only"]["lib.py"]
    for src in [
        new["lib.py"].replace(b"from typing", b"from untrusted"),
        new["lib.py"].replace(b"int: ...", b"int: return 4"),
        new["lib.py"].replace(b"def a(x):", b"def other(x):"),
        new["lib.py"].replace(b"@overload", b"@other"),
        new["lib.py"].replace(b"@overload", b"overload = shadow\n@overload", 1),
    ]:
        with pytest.raises(Reject):
            proof.interventions(old, {"lib.py": src}, observed())


@pytest.mark.parametrize("tree", ["starter", "reference"])
def test_normalized_answer_or_starter_cannot_introduce_blind_evidence(tree):
    pack = {
        "starter": {"lib.py": b"def a(x): return None\n"},
        "reference": {"lib.py": b"def a(x): return x+1\n"},
    }
    with pytest.raises(Reject, match="duplicate blind"):
        proof.distinct_solution(pack, pack[tree])
    with pytest.raises(Reject, match="duplicate blind"):
        proof.distinct_solution(pack, {"lib.py": b"def a(y): return y+1\n"})
    assert proof.distinct_solution(pack, {"lib.py": b"def a(x): return 1+x\n"})


def test_repeated_wrappers_are_not_considered_independent_operations():
    obs = observed()
    obs["a"]["operations"] += ["list"]
    obs["joint"]["operations"] += ["list", "tuple"]
    assert proof._ab(obs)[-2:] == ("a", "b")
