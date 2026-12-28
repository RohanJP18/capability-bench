"""The range history is a separate, replay-only source of functional H7 cases."""

import ast
import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    h7_feature,
    h7_ranges,
    h7_series,
    h7_trials,
    key,
)
from tools import lg3_h7_ranges as driver
from tools import lg3_h7_series as series


@pytest.fixture(scope="module")
def inputs():
    if not series.DISCOVERY.is_file():
        pytest.skip("needs archived H5 profiles and H7 discovery")
    return series.inputs()


@pytest.fixture(scope="module")
def plan(inputs):
    return h7_ranges.prepare(*inputs)


def test_new_three_commit_projection_and_blind_requests(plan):
    manifest, public = plan["manifest"], plan["public"]
    assert manifest["indices"] == [3330, 3090, 2837]
    assert manifest["starter"] == "9377ef40591513b0de635a9607491f32daf6d13f"
    assert manifest["origin"] == public["origin"] == "pypa/packaging"
    assert [s["commit"][:8] for s in manifest["history"]] == ["c411a96f", "58c6cd70", "ba0188d4"]
    assert set(public) == {"starter_files", "starter_modes", "task_id", "stages", "origin"}
    initial = public["starter_files"]
    h7_trials.tree(initial)
    assert all(name.startswith("src/packaging/") for name in initial)
    assert b"def to_specifier_set(" not in initial["src/packaging/ranges.py"]
    assert b"def is_subset(" not in initial["src/packaging/specifiers.py"]
    first, second, last = public["stages"]
    assert "filter" in first and "to_specifier_set" not in first
    assert "to_specifier_set" in second and "128" in second
    assert all(name in last for name in ("is_subset", "is_superset", "is_disjoint"))
    prior = initial
    for text, row, stage in zip(public["stages"], manifest["history"], plan["stages"], strict=True):
        assert text.isascii() and all(s not in text for s in (".py", row["commit"][:7], "tests/"))
        controls = stage["controls"]
        assert controls["starter"] == initial and controls.get("previous", initial) == prior
        after = controls["reference"]
        assert sorted(p for p in prior if prior[p] != after[p]) == row["production_paths"]
        assert all(initial[p] == after[p] for p in row["excluded_paths"])
        assert len({h7_trials.tree(c) for c in controls.values()}) == len(controls)
        prior = after
    assert {"omit_1", "omit_2"} <= plan["stages"][-1]["controls"].keys()


def test_drift_before_materialization(inputs):
    rows, census = inputs
    with pytest.raises(Reject):
        h7_ranges.prepare(rows, census | {"source_digest": "bad"})
    rows = list(rows)
    rows[3089] = rows[3089] | {"fix": "0" * 40}
    with pytest.raises(Reject):
        h7_ranges.prepare(rows, census)


def test_native_behavior_and_independent_interactions_accumulate(plan):
    earlier = {}
    for i, stage in enumerate(plan["stages"], 1):
        suite = stage["suite"]
        assert suite.keys().isdisjoint(plan["public"]["starter_files"])
        assert earlier.items() <= suite.items()
        name = f"test_series_{i}.py"
        tree = ast.parse(suite[name])
        assert {
            n.name
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
        } == {"test_feature", "test_edge", "test_joint"}
        earlier[name] = suite[name]
        nodes = " ".join(stage["args"])
        assert "TestUnionOverflowRegression" in nodes
        assert ("TestToSpecifierSet" in nodes) == (i >= 2)
        assert ("::test_is_subset" in nodes) == (i == 3)
        assert "test_range_bounds_repr" not in nodes
        assert "_cached_default_environment" not in suite["tests/conftest.py"].decode()
        for files in stage["controls"].values():
            for p in ("src/packaging/ranges.py", "src/packaging/specifiers.py"):
                ast.parse(files[p])


def test_missing_evidence_does_not_launch_or_admit(monkeypatch):
    monkeypatch.setattr(driver, "DATABASE", driver.DATABASE.with_name("absent.sqlite"))
    monkeypatch.setattr(h7_feature, "execute", lambda *_: pytest.fail("unexpected run"))
    with pytest.raises(Hold):
        driver.cases()
    assert not driver.DATABASE.exists()


def test_replay_real_receipts_and_reject_substitution(plan, monkeypatch):
    if not driver.DATABASE.exists():
        pytest.skip("build local range controls first")
    monkeypatch.setattr(h7_feature, "execute", lambda *_: pytest.fail("unexpected run"))
    (case,) = driver.cases()
    assert isinstance(case, h7_trials.Case)
    assert case.task_id == plan["public"]["task_id"] == case.grader_id
    assert case.native_binding is not None and case.native_binding.task_id == case.task_id
    assert len(case.native_binding.inventories) == 3
    a, b, c = map(set, case.native_binding.inventories)
    assert a < b < c
    assert h7_trials.manifest(case, "B", 1, "test")["steps"] == case.stages
    ticket = h7_trials.ticket(h7_trials.manifest(case, "C", 1, "test"), 1)
    assert "to_specifier_set" not in ticket
    with closing(sqlite3.connect(":memory:")) as db, driver.open_proof() as original:
        original.backup(db)
        proofs = h7_feature.read_admission(db, case.task_id)
        assert h7_ranges.verify(plan, proofs)["executions"] == 32
        assert db.execute("SELECT count(DISTINCT run_id) FROM runs").fetchone() == (32,)
        for batch in proofs:
            for stage, runs in enumerate(batch, 1):
                for role, native in runs.items():
                    files = plan["stages"][stage - 1]["controls"][role]
                    passed = set(native["passed"])
                    grade = dict(
                        run_id=native["run_id"],
                        checks={n: n in passed for n in native["collected"]},
                        native=native,
                    )
                    case.native_binding.verify(stage, files, grade)
        changed = deepcopy(proofs)
        changed[1][-1]["reference"] = proofs[0][-1]["reference"]
        with pytest.raises(Reject):
            h7_series.verify(plan, changed)
        # Even a recomputed digest must not turn a reused physical start into a fresh run.
        changed = deepcopy(proofs)
        run = changed[1][-1]["reference"]
        run["started_ns"] = proofs[0][-1]["reference"]["started_ns"]
        run.pop("run_id")
        run["run_id"] = key("h7-feature-run", run)
        with pytest.raises(Reject, match="reused start"):
            h7_ranges.verify(plan, changed)
        db.execute("DELETE FROM runs WHERE stage=2 AND role='shortcut'")
        with pytest.raises(Reject, match="missing execution"):
            h7_feature.read_admission(db, case.task_id)


def test_native_selection_keeps_roundtrips_open_to_other_implementations():
    suite = {
        "tests/test_ranges.py": b"""
class TestToSpecifierSet:
    def test_roundtrip(self):
        assert r.to_specifier_set().to_range() == r
    def test_spelling(self):
        assert str(r.to_specifier_set()) == "==1.*"
    def test_representation(self):
        assert r._pre_region == ()
""",
        "tests/test_specifiers.py": b"",
    }
    assert list(dict(h7_ranges._nodes(suite))) == [
        "tests/test_ranges.py::TestToSpecifierSet::test_roundtrip"
    ]


def test_stage_requires_specific_native_witnesses_and_the_joint_failure():
    controls = {
        "starter": {"failed": ["tests/test_ranges.py::TestUnionOverflowRegression::test_union"]},
        "shortcut": {"failed": ["test_series_1.py::test_joint"]},
    }
    h7_ranges.check_witnesses(1, controls)
    with pytest.raises(Reject):
        h7_ranges.check_witnesses(1, controls | {"starter": {"failed": ["unrelated"]}})
    with pytest.raises(Reject):
        h7_ranges.check_witnesses(
            1, controls | {"shortcut": {"failed": ["test_series_1.py::test_edge"]}}
        )


def test_release_equivalence_does_not_hide_exact_boundary_requirements(inputs, plan):
    revised = h7_ranges.prepare(*inputs, clarified=True)
    prior = plan["public"]
    current = revised["public"]
    assert prior["task_id"] == "1208107aaccd9c1036563a46f4926246b5d94aa07d3fd44fb2f72296c38a2ecf"
    assert current["task_id"] != prior["task_id"]
    assert current["starter_files"] == prior["starter_files"]
    assert current["stages"][::2] == prior["stages"][::2]
    assert revised["stages"] == plan["stages"]
    second = current["stages"][1]
    assert "only release equivalence" not in second
    assert all(s in second for s in ("configured False", "exact", "unbounded", ".dev0", "override"))
    assert revised["manifest"]["stages"][1]["request"] == second
    assert key("h7-feature", revised["manifest"]) == current["task_id"]
    assert all(s not in second for s in ["test_", "tests/", ".py"])


def test_wrongly_worded_edition_can_only_be_replayed():
    from tools import lg3_h7_panel as cli

    with pytest.raises(Reject, match="replay"):
        cli.challenge([], lambda *a: pytest.fail("exposed"))


def test_invalid_pair_does_not_contribute_a_success_or_a_failure():
    from tools import lg3_h7_panel as cli

    rows = [
        dict(plan=dict(origin=o, arm=arm))
        for o in ("python-attrs/attrs", h7_ranges.ORIGIN)
        for arm in "BC"
    ]
    graded, withdrawn = cli.reviewed_pilot(rows, clarified=False)
    assert graded == rows[:2] and set(withdrawn) == {h7_ranges.ORIGIN}
    assert cli.reviewed_pilot(rows[2:], clarified=True) == (rows[2:], {})
