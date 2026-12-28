"""Dependency depth comes from intervention evidence, never from a task label."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    key,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_horizon as horizon
from experiments.full_application_rl.v13.local_generation_v3 import h7_trials as trial


def witnesses(edges):
    panels = []
    for batch in range(2):
        end = {}
        for i in range(1, 5):
            failed = [f"test_series_{i}.py::test_feature"]
            failed.extend(f"test_series_{j}.py::test_joint" for source, j in edges if source == i)
            end[f"omit_{i}"] = dict(run_id=key("grade", [batch, i]), failed=failed)
        panels.append([{}, {}, {}, {}, end])
    return panels


def test_five_stages_can_have_depth_two_or_five():
    shallow = [(i, 5) for i in range(1, 5)]
    deep = [(i, i + 1) for i in range(1, 5)]
    assert horizon.edges(witnesses(deep)) == tuple(deep)
    assert horizon.depth(5, horizon.edges(witnesses(shallow))) == 2
    assert horizon.depth(5, horizon.edges(witnesses(deep))) == 5
    assert horizon.depth(5, ()) == 1
    for invalid in [((1, 1),), ((4, 3),), ((1, 6),), ((2, 3), (2, 3))]:
        with pytest.raises(Reject):
            horizon.depth(5, invalid)


def test_disputed_or_missing_intervention_has_no_depth():
    for field in ("failed", "run_id", "missing"):
        panels = witnesses([(1, 3)])
        if field == "failed":
            panels[1][-1]["omit_1"]["failed"].pop()
        elif field == "run_id":
            panels[1][-1]["omit_1"] = panels[0][-1]["omit_1"]
        else:
            del panels[1][-1]["omit_2"]
        with pytest.raises(Reject):
            horizon.edges(panels)


def case(index, links, stages=3):
    return trial.Case(
        "origin" + str(index // 3),
        key("task", index),
        "a",
        {"source.py": str(index).encode()},
        [str(n) for n in range(stages)],
        lambda *a: pytest.fail("no grading"),
        grader_id=key("g", index),
        dependencies=links,
    )


def test_score_blind_compiler_respects_requested_shape_and_exposes_shortfall():
    deep = ((1, 2), (2, 3))
    cases = [case(i, deep) for i in (0, 1, 2, 3)] + [
        case(6, ((1, 3),)),
        case(7, None),
        case(8, deep, 4),
    ]

    def select(seq):
        return horizon.select(seq, stages=3, min_depth=3, count=5, seed=13)

    chosen, summary = select(cases)
    assert len(chosen) == 3 and summary["shortfall"] == 2
    assert summary["excluded"] == {"family_cap": 1, "unmeasured": 1, "depth": 1, "stages": 1}
    assert select(cases[::-1]) == (chosen, summary)
    with pytest.raises(Reject):
        select(cases + [cases[0]])
    with pytest.raises(Reject):
        horizon.select(cases, stages=3, min_depth=4, count=1, seed=0)


def test_final_repair_is_distinct_from_uninterrupted_success():
    def row(*results, arm="C", broken=0):
        return dict(
            plan=dict(arm=arm, steps=[1, 2, 3]),
            stages=[dict(stage=n, outcome=o) for n, o in enumerate(results, 1)],
            outcome=results[-1],
            regressions=broken,
        )

    metrics = horizon.diagnostics(
        [
            row("success", "semantic", "success", broken=1),
            row("success", "success", "success"),
            row("success", "success", "efficiency", arm="E"),
            row("success", "interrupted"),
            row("success", arm="B"),
            row("timeout"),
        ]
    )
    assert metrics["scheduled_observed"] == 5 and metrics["scored"] == 4
    assert metrics["all_stages_passed"] == 1 and metrics["final_passed"] == 2
    assert metrics["recovered"] == 1 and metrics["regressed"] == 1
    assert metrics["first_failure"] == {"1": 1, "2": 1, "3": 1}


def test_controlled_split_changes_depth_without_changing_final_task():
    links = ((1, 2), (1, 3), (2, 4), (3, 4), (4, 5))
    base = case(5, links, stages=5)
    loose = horizon.compile_case(base, stages=4, dependency_depth=3)
    deep = horizon.compile_case(base, stages=4, dependency_depth=4)
    assert loose.stages == ["0", "1", "2", "3\n\n4"]
    assert deep.stages == ["0", "1", "2\n\n3", "4"]
    assert len({loose.task_id, deep.task_id, base.task_id}) == 3
    for compiled, k in ((loose, 3), (deep, 4)):
        assert horizon.depth(4, compiled.dependencies) == k
        assert compiled.files == base.files and compiled.files is not base.files
        original = trial.manifest(base, "C", 1, "smoke")
        plan = trial.manifest(compiled, "C", 1, "smoke")
        assert original["seconds"] == plan["seconds"]
        assert trial.ticket(original, 5) == trial.ticket(plan, 4)
    assert horizon.compile_case(base, stages=5, dependency_depth=4) is base
    assert horizon.compile_case(base, stages=5, dependency_depth=5) is None
    assert horizon.compile_case(case(3, None), stages=3, dependency_depth=3) is None


def test_grouped_grades_use_corresponding_source_and_verifier():
    from types import SimpleNamespace

    base = case(5, ((1, 2), (1, 3), (2, 4), (3, 4), (4, 5)), stages=5)
    seen = []
    base.grade = lambda stage, files, arm: dict(original=stage, files=files)
    base.native_binding = SimpleNamespace(verify=lambda n, f, g: seen.append((n, f, g["original"])))
    compiled = horizon.compile_case(base, stages=4, dependency_depth=4)
    for i in range(1, 5):
        result = compiled.grade(i, base.files, "C")
        compiled.native_binding.verify(i, base.files, result)
    assert seen == [(n, base.files, n) for n in (1, 2, 4, 5)]
    with pytest.raises(Reject):
        compiled.grade(0, base.files, "C")
    with pytest.raises(Reject):
        compiled.grade(2, base.files, "B")
    with pytest.raises(Reject):
        horizon.compile_case(base, stages=3, dependency_depth=4)


def test_public_preview_omits_verifier_and_solver_material():
    from tools import lg3_h7_horizon as command

    data = command.generate(
        [case(1, ((1, 2), (2, 3)))], stages=3, min_depth=2, count=2, seed=1, preview=True
    )
    assert data["coverage"]["shortfall"] == 1
    assert set(data["tasks"][0]) == {
        "id",
        "origin",
        "starter",
        "stages",
        "depth",
        "seconds",
        "requests",
        "cost",
    }


def test_generator_explicit_grouping_reuses_one_lineage_only_once():
    from tools import lg3_h7_horizon as command

    base = case(7, ((1, 2), (1, 3), (2, 4), (3, 4), (4, 5)), stages=5)
    parameters = dict(stages=4, min_depth=3, count=3, seed=7)
    assert command.generate([base], **parameters)["tasks"] == []
    result = command.generate([base], **parameters, coalesce=True, preview=True)
    assert result["coverage"]["shortfall"] == 2 and len(result["tasks"]) == 1
    assert result["tasks"][0]["depth"] == 4 and len(result["tasks"][0]["requests"]) == 4
    assert result["tasks"][0]["starter"] == trial.tree(base.files)
