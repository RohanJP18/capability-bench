"""H9 synthetic controls. Only fixed, local test fixture code runs in these tests."""

import ast
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, encode, h9_controls

PATH = "src/bucket.py"
BEFORE = {
    PATH: b"""# caf\xc3\xa9
class Bucket:
    def __init__(self):
        self.total = 0

    def add(self, n):
        self.total -= n

    def read(self):
        return self.total + 1
"""
}
AFTER = {PATH: BEFORE[PATH].replace(b"-=", b"+=").replace(b"+ 1", b"* 2")}
BLIND = {PATH: AFTER[PATH].replace(b"* 2", b"+ self.total")}
A, B, AB, KEEP = (f"test_api.py::test_{s}" for s in ("add", "read", "both", "keep"))
SKIP = "test_other.py::test_skip"


def observation(name, operations, source):
    return dict(obligation=name, operations=operations, clause=name, source=source, line=42)


OBS = {
    A: observation("accumulate", ["add"], "b = Bucket()\nb.add(4)\nassert b.total == 4"),
    B: observation("scale", ["read"], "b = Bucket()\nb.total = 3\nassert b.read() == 6"),
    AB: observation("sequence", ["add", "read"], "b = Bucket()\nb.add(4)\nassert b.read() == 8"),
}


def rounds(name, failed):
    return [
        dict(
            receipt=f"{name}-{i}",
            tests=sorted([A, B, AB, KEEP, SKIP]),
            passed=sorted({A, B, AB, KEEP} - set(failed)),
            skipped=[SKIP],
            errors=[],
            failed=sorted(failed),
            failures={
                n: dict(type="AssertionError", line=42, detail=f"assert {actual!r} == expected")
                for n, actual in failed.items()
            },
        )
        for i in (1, 2)
    ]


def fixture():
    plan = h9_controls.propose(BEFORE, AFTER)
    trees = {"starter": BEFORE, "reference": AFTER, "blind": BLIND}
    trees.update({r["id"]: BEFORE | r["overlay"] for r in plan["controls"]})
    grades = {}
    for name, tree in trees.items():
        # These bytes are all from the Bucket fixture above. Never load a project here.
        ns = {}
        exec(tree[PATH], ns)
        bucket = ns["Bucket"]()
        actual = {KEEP: bucket.total}
        bucket.add(4)
        actual[A], actual[AB] = bucket.total, bucket.read()
        bucket.total = 3
        actual[B] = bucket.read()
        expected = {KEEP: 0, A: 4, AB: 8, B: 6}
        grades[name] = rounds(name, {k: v for k, v in actual.items() if v != expected[k]})
    return plan, grades


def test_two_real_partial_fixes_and_same_state_witness_in_two_rounds():
    plan, grades = fixture()
    proof = h9_controls.verify(plan, grades, OBS, blind=BLIND)
    assert proof["primary"] == "Incremental protocols"
    assert proof["secondary"] == []
    assert proof["witness"]["combined"] == AB
    assert {proof["witness"]["a"], proof["witness"]["b"]} == {A, B}
    assert len(proof["receipts"]) == len(grades)
    assert len(plan["groups"]) == 2
    assert len(plan["pairs"]) == 1
    assert plan["pairs"][0]["neither"] == "starter"
    assert all(r["overlay"][PATH].startswith(b"# caf\xc3\xa9") for r in plan["controls"])
    assert h9_controls.verify(plan, dict(reversed(grades.items())), OBS, blind=BLIND) == proof
    encode(proof)
    del grades["blind"]
    assert h9_controls.verify(plan, grades, OBS, cheap=True)["witness"] == proof["witness"]
    with pytest.raises(Reject, match="blind"):
        h9_controls.verify(plan, grades, OBS)


@pytest.mark.parametrize(
    "source",
    [
        "assert add(1) and read(1)",
        "assert add(1) == 1\nassert read(1) == 2",
        "assert (add(1), read(1)) == (1, 2)",
        "a = Bucket()\na.add(4)\nb = Bucket()\nassert b.read() == 8",
        "b = Bucket()\nb.add(4)\nb = Bucket()\nassert b.read() == 8",
        "assert read(4) == 8",
    ],
)
def test_unrelated_conjunctions_or_unwitnessed_operations_fail_despite_matching_cells(source):
    plan, grades = fixture()
    obs = OBS | {AB: OBS[AB] | {"source": source}}
    with pytest.raises(Reject):
        h9_controls.verify(plan, grades, obs, blind=BLIND)


@pytest.mark.parametrize("row", ["neither", "a_only", "b_only", "both"])
@pytest.mark.parametrize("node", [A, B, AB, KEEP])
def test_every_interaction_cell_and_protected_neighbor_is_required(row, node):
    plan, grades = fixture()
    name = plan["pairs"][0][row]
    wrong = set(grades[name][0]["failed"]) ^ {node}
    grades[name] = rounds(name, dict.fromkeys(wrong, -3))
    with pytest.raises(Reject):
        h9_controls.verify(plan, grades, OBS, blind=BLIND)


@pytest.mark.parametrize(
    "fault",
    [
        "disagree",
        "error",
        "skipped",
        "missing",
        "duplicate",
        "exception",
        "wrong_line",
        "empty",
        "replay",
        "inventory",
        "missing_grade",
        "missing_control",
        "duplicate_clause",
    ],
)
def test_closed_receipt_and_obligation_inventory(fault):
    plan, grades = fixture()
    observations = deepcopy(OBS)
    first, second = grades["starter"]
    if fault == "disagree":
        second["failures"][A]["detail"] += "?"
    elif fault == "error":
        first["errors"].append("test_setup")
    elif fault == "skipped":
        for row in grades["reference"]:
            row["passed"].remove(A)
            row["skipped"].append(A)
    elif fault == "missing":
        first["passed"].remove(KEEP)
    elif fault == "duplicate":
        first["failed"].append(B)
    elif fault == "exception":
        for row in grades["starter"]:
            row["failures"][A]["type"] = "RuntimeError"
    elif fault == "wrong_line":
        for row in grades["starter"]:
            row["failures"][A]["line"] += 1
    elif fault == "empty":
        for row in grades["starter"]:
            row["failures"][A]["detail"] = ""
    elif fault == "replay":
        second["receipt"] = grades["blind"][0]["receipt"]
    elif fault == "inventory":
        for row in grades["reference"]:
            row["passed"].remove(KEEP)
            row["tests"].remove(KEEP)
    elif fault == "missing_grade":
        grades["reference"].pop()
    elif fault == "missing_control":
        del grades[plan["pairs"][0]["a_only"]]
    elif fault == "duplicate_clause":
        observations[B]["obligation"] = observations[A]["obligation"]
    with pytest.raises(Reject):
        h9_controls.verify(plan, grades, observations, blind=BLIND)


def test_accepted_incorrect_or_unreviewed_shortcut_rejected_correct_alternative_recorded():
    plan, grades = fixture()
    name = next(r["id"] for r in plan["controls"] if r["kind"] == "shortcut")
    grades[name] = rounds(name, {})
    for verdict in ({name: "incorrect"}, {}):
        with pytest.raises(Reject, match="shortcut"):
            h9_controls.verify(plan, grades, OBS, blind=BLIND, shortcut_reviews=verdict)
    result = h9_controls.verify(plan, grades, OBS, blind=BLIND, shortcut_reviews={name: "correct"})
    assert result["shortcuts"][name]["verdict"] == "correct"


def test_blind_build_must_pass_twice_and_replace_reference_logic():
    plan, grades = fixture()
    for duplicate in (
        AFTER,
        {PATH: AFTER[PATH] + b"\n# new\n"},
        {PATH: AFTER[PATH].replace(b", n", b", arg").replace(b"+= n", b"+= arg")},
        AFTER | {"other.py": b"foo = 2"},
        BEFORE,
    ):
        with pytest.raises(Reject, match="blind"):
            h9_controls.verify(plan, grades, OBS, blind=duplicate)
    grades["blind"] = rounds("blind", {AB: -1})
    with pytest.raises(Reject, match="blind"):
        h9_controls.verify(plan, grades, OBS, blind=BLIND)


def test_inseparable_helper_and_import_do_not_supply_independent_groups():
    before = {"m.py": b"def f(x): return x\n"}
    after = {
        "m.py": b"import math\ndef _helper(x): return math.ceil(x)\ndef f(x): return _helper(x)\n"
    }
    with pytest.raises(Reject, match="inseparable"):
        h9_controls.propose(before, after)


def test_bounded_seeded_inventory_stable_under_path_order_and_real_omissions():
    before = {f"p{i}.py": b"def f(x): return x\n" for i in range(8)}
    after = {
        path: f"def f(x):\n    if x < {i}: return x + {i}\n    return x * 2\n".encode()
        for i, path in enumerate(before)
    }
    plan = h9_controls.propose(before, after)
    assert plan == h9_controls.propose(
        dict(reversed(before.items())), dict(reversed(after.items()))
    )
    assert len(plan["groups"]) == len(plan["pairs"]) == 8
    assert len(plan["controls"]) == 8 + 8 + 12
    assert {"pairs", "shortcuts"} <= set(plan["caps"])
    outputs = []
    for row in plan["controls"]:
        overlay = row["overlay"]
        if row["kind"] == "omission":
            assert len(overlay) == 7 and overlay.items() <= after.items()
        if row["kind"] == "neither":
            assert len(overlay) == 6 and overlay.items() <= after.items()
        for source in overlay.values():
            ast.parse(source)
        outputs.append(tuple(sorted(overlay.items())))
    assert len(outputs) == len(set(outputs))
    with pytest.raises(Reject, match="group cap"):
        h9_controls.propose(before, after | {"extra.py": b"def extra(x): return x + 1\n"})


def test_shortcuts_are_syntax_changes_ranked_by_kind_and_use_only_supplied_examples():
    before = {"m.py": b"def f(x): return x\ndef g(obj): return 0\n"}
    after = {
        "m.py": b"def f(x):\n    if x > 2: return 7\n    return x * 2\n"
        b"def g(obj):\n    obj.value += 3\n    return obj.value\n"
    }
    plan = h9_controls.propose(before, after, examples={"f": [{"args": [1], "result": 2}]})
    shortcuts = [c for c in plan["controls"] if c["kind"] == "shortcut"]
    kinds = list(dict.fromkeys(r["strategy"] for r in shortcuts))
    assert kinds == ["constant", "lookup", "branch", "state_loss"]
    for row in shortcuts:
        ast.parse(row["overlay"]["m.py"])
        assert row["overlay"]["m.py"] != after["m.py"]
    assert all(
        r.get("strategy") != "lookup" for r in h9_controls.propose(before, after)["controls"]
    )


@pytest.mark.parametrize(
    ("source", "primary"),
    [
        ('assert read(add({"a":"b", "b":"c"}, "a")) == "c"', 0),
        ('assert read(add("obj[1].name")) == "item"', 1),
        ("b = Bucket()\nb.add(4)\nassert b.read() == 8", 2),
        ("assert read(add(2)) == legacy(2)", 3),
        ("nums = add([2, 1, 1])\nassert read(nums) == [1, 1, 2]", 4),
        ("with pytest.raises(ValueError):\n    read(add(2))", 5),
    ],
)
def test_category_requires_a_shared_input_or_state_and_machine_evidence(source, primary):
    ops = ["add", "read", "legacy"] if primary == 3 else ["add", "read"]
    evidence = h9_controls.classify(observation("combined", ops, source))
    assert evidence["primary"] == h9_controls.CATEGORIES[primary]
    assert evidence["trace"] and evidence["input"] and evidence["expected"]


def test_categories_have_fixed_precedence_and_labels_are_not_evidence():
    source = "b = Bucket()\nb.add([2, 1, 1])\nassert b.read() == [1, 1, 2]"
    proof = h9_controls.classify(observation("sequence", ["add", "read"], source))
    assert proof["primary"] == "Incremental protocols"
    assert proof["secondary"] == ["Numerical or ordering boundaries"]
    for unsupported in (
        "assert graph(parse(1)) == 1",
        'assert graph(parse({"a":"b","x":"y"}, "a")) == "y"',
        "assert graph(parse(2)) == legacy(3)",
        "assert graph(parse([1,2])) == [1,2]",
    ):
        obs = observation("Graph traversal and resolution", ["graph", "parse"], unsupported)
        with pytest.raises(Reject):
            h9_controls.classify(obs)


def test_additional_obligation_needs_its_own_runnable_omission():
    plan, grades = fixture()
    extra = "test_api.py::test_reset"
    obs = OBS | {extra: observation("reset", ["reset"], "assert reset() == 0")}
    for name, rows in grades.items():
        for row in rows:
            row["tests"].append(extra)
            if name == "starter":
                row["failed"].append(extra)
                row["failures"][extra] = dict(
                    line=42, type="AssertionError", detail="assert 1 == 0"
                )
            else:
                row["passed"].append(extra)
    with pytest.raises(Reject, match="omission"):
        h9_controls.verify(plan, grades, obs, blind=BLIND)


def test_imports_follow_the_operations_that_need_them_and_the_pair_can_stop_early():
    before = {"m.py": b"import cmath\ndef f(x): return cmath.sqrt(x)\ndef g(x): return x\n"}
    after = {"m.py": b"import math\ndef f(x): return math.sqrt(x)\ndef g(x): return x * 2\n"}
    plan = h9_controls.propose(before, after)
    assert plan["pairs"][0]["neither"] == "starter"
    omissions = {r["overlay"]["m.py"] for r in plan["controls"] if r["kind"] == "omission"}
    assert omissions == {
        before["m.py"].replace(b"return x\n", b"return x * 2\n"),
        after["m.py"].replace(b"return x * 2", b"return x"),
    }
    plan, grades = fixture()
    grades = {
        k: grades[k] for k in ("starter", "reference", *(g["omission"] for g in plan["groups"]))
    }
    assert h9_controls.first_witness(plan, grades, OBS)["combined"] == AB
    with pytest.raises(Reject, match="shortcut"):
        h9_controls.verify(plan, grades, OBS, cheap=True)


def test_identical_omission_and_constant_share_a_single_control_and_keep_both_purposes():
    before = {"m.py": b"def f(n): return 0\ndef g(n): return 0\n"}
    after = {"m.py": b"def f(n): return n + 1\ndef g(n): return n * 2\n"}
    plan = h9_controls.propose(before, after)
    assert len(plan["controls"]) == 2
    assert {s["id"] for s in plan["shortcuts"]} == {r["id"] for r in plan["controls"]}
    assert {s["strategy"] for s in plan["shortcuts"]} == {"constant"}


@pytest.mark.parametrize("path", ["tests/test_api.py", "x/conftest.py", "/abs.py", "../p.py"])
def test_reject_overlays_outside_production(path):
    with pytest.raises(Reject, match="production"):
        h9_controls.propose(BEFORE, AFTER | {path: b"def bad(): return 1\n"})


def test_added_and_deleted_files_and_unrelated_held_edits():
    before = BEFORE | {"old.py": b"# obsolete\n"}
    after = AFTER | {"new.py": b"def feature(n): return n + 55\n"}
    plan = h9_controls.propose(before, after)
    group = next(g for g in plan["groups"] if g["symbols"] == ["new.py::feature"])
    rows = {r["id"]: r["overlay"] for r in plan["controls"]}
    assert rows[group["omission"]] == AFTER | {"old.py": None}
    pair = next(p for p in plan["pairs"] if group["id"] not in p["groups"])
    assert rows[pair["neither"]] == {"new.py": after["new.py"], "old.py": None}
    assert [p["nodes"] for p in plan["pairs"]] == sorted(p["nodes"] for p in plan["pairs"])


@pytest.mark.parametrize("name", ["starter", "reference", "blind", "a_only"])
def test_guest_tree_binding_is_checked_when_supplied(name):
    plan, grades = fixture()
    if name == "a_only":
        name = plan["pairs"][0][name]
    for row in grades[name]:
        row["tree"] = "0" * 64
    with pytest.raises(Reject, match="tree"):
        h9_controls.verify(plan, grades, OBS, blind=BLIND)


def test_explicit_numerical_boundary_and_unrelated_values():
    obs = observation(
        "boundary", ["add", "read"], "assert read(add([-1,0,1])) == [False, True, True]"
    )
    assert h9_controls.classify(obs)["primary"] == "Numerical or ordering boundaries"
    for data in ("[True, True, True]", "[True, False, True]"):
        with pytest.raises(Reject):
            h9_controls.classify(obs | {"source": f"assert read(add([-1,0,1])) == {data}"})
