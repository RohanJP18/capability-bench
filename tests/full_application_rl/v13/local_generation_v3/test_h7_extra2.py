"""Screen and replay the disjoint pathfinding history."""

import os

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    h7_extra,
    h7_extra2,
    h7_trials,
)
from tools import lg3_h7_extra2 as cli


def test_disjoint_positions_with_a_complete_native_witness():
    spec = h7_extra2.WRAPPED
    assert spec.origin == h7_extra.PATH
    assert len(spec.commits) == len(spec.steps) == len(spec.checks) == 3
    assert not set(spec.commits).intersection(c for d in h7_extra.DESIGNS for c in d.commits)
    with pytest.raises(Hold):
        h7_extra2.witnesses(spec, {k: "starter_passed" for k in spec.commits})
    h7_extra2.witnesses(spec, {k: "native_witness" for k in spec.commits})


def test_native_names_and_relative_scenarios_do_not_collide():
    target = "test/test_path.py::test_path_diagonal"
    original = {
        "test/test_path.py": b"first",
        "test/path_test_scenarios.json": b"old",
        "pathfinding/core/grid.py": b"private",
    }
    modified = {"test/test_path.py": b"second", "test/path_test_scenarios.json": b"new"}
    a, one = h7_extra2.native(2, original, [target])
    b, two = h7_extra2.native(3, modified, [target])
    assert not (a.keys() & b.keys()) and one != two
    for tree, nodes, version in [(a, one, original), (b, two, modified)]:
        assert len(tree) == 2
        assert nodes[0].endswith("test_path.py::test_path_diagonal")
        path = nodes[0].split("::")[0]
        assert tree[path] == version["test/test_path.py"]
        assert (
            tree[path.rsplit("/", 1)[0] + "/path_test_scenarios.json"]
            == version["test/path_test_scenarios.json"]
        )
    with pytest.raises(Reject):
        h7_extra2.native(1, original, ["outside.py::test_missing"])


def test_no_unverified_case(tmp_path):
    with pytest.raises(Hold):
        cli.cases(tmp_path)


@pytest.mark.skipif(os.getenv("H7_EXTRA2_REPLAY") != "1", reason="requires local V12 receipts")
def test_replay_binds_new_case():
    (case,) = cli.cases()
    assert isinstance(case, h7_trials.Case) and len(case.stages) == 3
    assert case.native_binding.domain == "h7-extra-run"
    for arm in ("B", "C"):
        assert h7_trials.manifest(case, arm, 1, "smoke")["task"] == case.task_id


def test_no_third_family_seat_or_reused_fix():
    spec = h7_extra2.WRAPPED
    used = dict(origin=spec.origin, state="verified")
    excluded = dict(origin=spec.origin, state="excluded")
    h7_extra2.check_family(spec, [used, excluded])
    with pytest.raises(Hold):
        h7_extra2.check_family(spec, [used, used])
    with pytest.raises(Reject):
        h7_extra2.check_family(h7_extra.FRONTIER, [used])


@pytest.mark.skipif(os.getenv("H7_EXTRA2_REPLAY") != "1", reason="requires local V12 receipts")
def test_real_controls_bind_each_stage_and_distinguish_the_repeated_test(monkeypatch):
    plan = cli.build()
    (case,) = cli.cases()
    with cli.first._open(cli.ROOT / "final" / "controls.sqlite") as db:
        proofs = cli.first._read_proofs(db, plan)
    assert (
        len([n for n in case.native_binding.inventories[-1] if n.endswith("::test_path_diagonal")])
        == 2
    )
    for proof in proofs:
        for i, roles in enumerate(proof, 1):
            for role, obs in roles.items():
                files = plan["stages"][i - 1]["controls"][role]
                monkeypatch.setattr(cli.first, "execute", lambda *args, row=obs: row)
                grade = case.grade(i, files, "C")
                case.native_binding.verify(i, files, grade)
                if i == 3:
                    assert case.grade(i, files, "B") == grade
