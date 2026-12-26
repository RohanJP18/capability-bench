"""Keep the two SQL operations independent during control execution."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from tools import lg3_h_sqlalchemy as sql


def task():
    return dict(
        task_id=sql.TASK,
        source=dict(production_paths=[sql.EVAL, sql.OP]),
        starter_files={sql.OP: b"old op", sql.EVAL: b"old eval"},
        reference_files={
            sql.OP: b"is_comparison=True,\n            python_impl=python_impl,",
            sql.EVAL: b"new eval",
        },
    )


def test_mask_order_matches_behavior_not_filename_order():
    t = task()
    design = sql.design(t)
    start, op, ev, full = sql.h5_validation.mask_files(t, design)
    assert start == t["starter_files"] and full == t["reference_files"]
    assert op == {sql.OP: full[sql.OP], sql.EVAL: start[sql.EVAL]}
    assert ev == {sql.OP: start[sql.OP], sql.EVAL: full[sql.EVAL]}
    assert design["shortcut"] not in (start, op, ev, full)
    assert [s["path"] for s in design["stages"]] == [sql.OP, sql.EVAL]


def test_foreign_task_or_missing_shortcut_rejected():
    t = task()
    with pytest.raises(Reject):
        sql.design(dict(t, task_id="000"))
    t["reference_files"][sql.OP] = b"different operator"
    with pytest.raises(Reject, match="different boolean adapter"):
        sql.design(t)


def test_class_panel_retains_bodies_and_rebuilds_the_mapping():
    import ast

    raw = (
        b"Base = factory()\nclass Span(Base): pass\ndef test_public():\n    assert Span.value == 2"
    )
    wrapped = ast.parse(sql.class_panel(raw)).body[-1]
    assert wrapped.name == "TestContract"
    setup, case = wrapped.body
    assert setup.name == "setup_method"
    assert ast.dump(case.body[0]) == ast.dump(ast.parse(raw).body[-1].body[0])
    with pytest.raises(Reject):
        sql.class_panel(b"def test_x(param): pass")
    with pytest.raises(Reject):
        sql.class_panel(b"def test_x(): pass\ndef test_x(): pass")


def test_filtered_calls_and_replaced_native_inventory_fail():
    from experiments.full_application_rl.v13.local_generation_v3 import key

    checks = {"cases.py": sql.class_panel("\n".join(f"def test_{i}(): pass" for i in range(17)))}
    ids = sorted([f"cases.py::TestContract::test_{i}" for i in range(17)] + ["native"])
    spec = {"native_inventory": key("sql-native", ["native"])}
    row = dict(collected=ids, passed=ids, failed=[], call_failures=[])
    sql.inventory(spec, checks, {"mask0": row})
    with pytest.raises(Reject, match="incomplete"):
        sql.inventory(spec, checks, {"mask0": dict(row, passed=ids[1:], collected=ids[1:])})
    with pytest.raises(Reject, match="incomplete"):
        sql.inventory(spec, checks, {"mask0": dict(row, passed=ids[:-1], collected=ids[:-1])})


def test_failed_reference_cannot_reach_the_solver(monkeypatch):
    from tools import lg3_h_sqlalchemy_diagnostic as diagnostic

    monkeypatch.setattr(sql, "prepare", lambda private: ({}, (task(), None, {}, {}), None))
    monkeypatch.setattr(sql, "verify", lambda *args: {"result": {"state": "reference_failed"}})
    with pytest.raises(Reject, match="missing advanced proof"):
        diagnostic.prepare(None, None)


def test_no_solver_dispatch_during_report_replay(monkeypatch, tmp_path):
    import json

    from tools import lg3_h_sqlalchemy_diagnostic as diagnostic

    evidence = tmp_path / "evidence"
    plan = {"edition": "one", "plan_id": "plan"}
    (evidence / "first").mkdir(parents=True)
    (evidence / "first" / "mask3.json").write_text("{}")
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    monkeypatch.setattr(diagnostic, "prepare", lambda *args: (plan, task(), {}, {}))
    monkeypatch.setattr(
        diagnostic.grading, "processes", lambda *args: [(i, 1, "infrastructure") for i in range(5)]
    )
    monkeypatch.setattr(
        diagnostic.diagnostic, "launch", lambda *args: pytest.fail("replayed agent")
    )
    report = diagnostic.run(tmp_path, evidence, tmp_path, "finish")
    assert report["outcomes"] == {"infrastructure": 5} and report["grades"] == 0
    assert diagnostic.run(tmp_path, evidence, tmp_path, "replay") == report
    (tmp_path / "report.json").write_text("{}")
    with pytest.raises(Reject, match="different grade report"):
        diagnostic.run(tmp_path, evidence, tmp_path, "replay")
