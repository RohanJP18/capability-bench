"""Exercise the combined-arm construction without importing any upstream code."""

import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_joint as joint
from tools import lg3_h7_joint as cli


def test_replace_only_verified_class():
    left = b"first\nclass LFUCache(Cache):\n    pass\nclass LRUCache(Cache):\n    pass"
    right = (
        b"other\nclass LFUCache(Cache):\n    changed=True\nclass LRUCache(Cache):\n    changed=True"
    )
    raw = joint.isolate(left, right)
    assert raw == left.replace(b"    pass", b"    changed=True", 1)
    with pytest.raises(Reject):
        joint.isolate(left, b"")


def test_omissions_and_real_source():
    if not sources.repo("tkem/cachetools").is_dir() or not joint.TIMING.is_file():
        pytest.skip("requires reviewed LFU history and controls")
    data = joint.prepare()
    assert len(data["case"].stages) == 3
    assert "src/" not in str(data["case"].stages)
    assert data["case"].cost
    assert set(data["controls"]) >= {"alternative", "expert", "starter", "tie_only", "slow"}
    assert data["checks"][0].keys() < data["checks"][1].keys() < data["checks"][2].keys()


def test_recover_shallow_copy_dependency():
    if not sources.repo("tkem/cachetools").is_dir() or not joint.TIMING.is_file():
        pytest.skip("requires local history")
    data = joint.prepare()
    assert b"def __copy__(" in data["controls"]["expert"][joint.MOD]
    assert "deep_only" in data["controls"]
    assert len(data["lineage"]) == 3

    import ast

    for files in data["controls"].values():
        ast.parse(files[joint.MOD])


@pytest.fixture
def workload(monkeypatch):
    run = dict(
        run_id="a" * 64, collected=["a"], passed=["a"], failed=[], call_failures=[], exit_code=0
    )
    row = dict(
        run_id="b" * 64,
        receipt_id="c" * 64,
        native=dict(code=0, collected=["a"], passed=["a"], failed=[]),
        steady_performance="pass",
        performance="slow",
        mismatches=[],
        wrong_outputs=[],
    )
    data = dict(
        task={},
        original={},
        timing={"evidence": {"image": "img", "controls": {"reference": row}}},
        checks=[{}] * 3,
    )
    monkeypatch.setattr(joint.h5_validation, "execute", lambda *a: run)
    monkeypatch.setattr(joint.h5_workloads, "_backend", lambda **k: (None, "img"))
    monkeypatch.setattr(joint.h6_efficiency, "_run", lambda *a, **k: row)
    return data, row


def test_final_c_and_e_share_every_semantic_check(workload):
    data, row = workload
    assert "cpu" not in joint.measure(data, 2, {}, False)
    c, e = (joint.measure(data, 3, {}, timed) for timed in (False, True))
    assert c["checks"] == e["checks"] == {"a": True, "timed_outputs": True}
    assert c["cpu"] == e["cpu"] == row
    assert c["cost"] == "na" and e["cost"] == "slow"
    row["performance"] = "hold"
    assert joint.measure(data, 3, {}, False)["cost"] == "na"
    with pytest.raises(Hold):
        joint.measure(data, 3, {}, True)
    held = joint.measure(data, 3, {}, True, control=True)
    assert held["cost"] == "hold" and held["cpu"] == row
    row["mismatches"] = [{"case": 1}]
    for timed in (False, True):
        grade = joint.measure(data, 3, {}, timed)
        assert grade["checks"]["timed_outputs"] is False and grade["cost"] == "na"


def test_incomplete_workload_cannot_pass(workload):
    data, row = workload
    row["native"]["passed"] = []
    for timed in (False, True):
        with pytest.raises(Hold):
            joint.measure(data, 3, {}, timed)


def test_no_replacement_of_held_control(workload, tmp_path, monkeypatch):
    from types import SimpleNamespace

    data, row = workload
    row["performance"] = "hold"
    data.update(legacy=False, case=SimpleNamespace(grader_id="g"), controls={"slow": {}})
    monkeypatch.setattr(cli, "DB", tmp_path / "controls.sqlite")
    monkeypatch.setattr(joint, "replay", lambda *args: None)
    with pytest.raises(Hold, match="timing indeterminate"):
        cli.controls(data, write=True)
    monkeypatch.setattr(joint, "measure", lambda *a, **kw: pytest.fail("replaced held control"))
    with pytest.raises(Hold, match="timing indeterminate"):
        cli.controls(data, write=True)


def test_read_only_legacy_controls_and_status(capsys):
    if not sources.repo(joint.ORIGIN).is_dir() or not joint.TIMING.is_file():
        pytest.skip("requires local history")
    old = joint.prepare(legacy=True)
    current = joint.prepare()
    assert current["case"].grader_id != old["case"].grader_id
    assert current["case"].task_id != old["case"].task_id
    assert current["case"].files == old["case"].files
    with pytest.raises(Reject):
        old["case"].grade(3, old["case"].files, "E")
    with pytest.raises(Reject):
        cli.controls(old, write=True)
    if cli.LEGACY_DB.is_file():
        assert set(cli.controls(old)) == {1, 2, 3}
        status = capsys.readouterr()
        assert status.out == "" and "expert" in status.err
