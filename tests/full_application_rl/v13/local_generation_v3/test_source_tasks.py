import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import Hold, key
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _edit_bytes,
    _has_failure_witness,
    _may_be_advanced,
    _meets_advanced_complexity,
    _select_advanced_origins,
    _test_changes,
    build_source_task_cohort,
    source_task_diversity_report,
    write_source_tree,
)
from tools.lg3_h_scale_probe import (
    _production_edit_fingerprints,
    _public_index_row,
    _shared_pair_count,
    _summarize,
)
from tools.lg3_real_source_tasks import _read_workspace, _submission_state, run


def test_source_tree_writer_materializes_exact_bytes_and_modes(tmp_path):
    destination = tmp_path / "workspace"
    files = {"src/example.py": b"value = 1\n", "tests/test_example.py": b"def test_value(): pass\n"}
    modes = {"src/example.py": "100755", "tests/test_example.py": "100644"}

    assert write_source_tree(files, modes, destination) == destination
    assert (destination / "src/example.py").read_bytes() == files["src/example.py"]
    assert (destination / "src/example.py").stat().st_mode & 0o777 == 0o755
    assert (destination / "tests/test_example.py").stat().st_mode & 0o777 == 0o644
    with pytest.raises(ValueError, match="fresh"):
        write_source_tree(files, modes, destination)


def test_agent_submission_discards_known_generated_build_outputs(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "src").mkdir()
    (workspace / "src/app.py").write_bytes(b"fixed = True\n")
    (workspace / "tests").mkdir()
    (workspace / "tests/test_app.py").write_bytes(b"def test_app(): pass\n")
    (workspace / "uv.lock").write_text("generated lock\n")
    (workspace / "src/app.egg-info").mkdir()
    (workspace / "src/app.egg-info/PKG-INFO").write_text("generated metadata\n")
    (workspace / "README.md").write_text("unrelated agent output\n")
    task = {
        "starter_files": {
            "src/app.py": b"fixed = False\n",
            "tests/test_app.py": b"def test_app(): pass\n",
        },
        "source": {"production_paths": ["src/app.py"]},
    }

    files, rejection = _read_workspace(task, workspace)

    assert rejection == "agent_added_or_removed_files"
    assert files is None
    assert not (workspace / "uv.lock").exists()
    assert not (workspace / "src/app.egg-info").exists()
    assert (workspace / "README.md").exists()
    (workspace / "README.md").unlink()
    files, rejection = _read_workspace(task, workspace)
    assert rejection is None
    assert files == {
        "src/app.py": b"fixed = True\n",
        "tests/test_app.py": b"def test_app(): pass\n",
    }


def test_diversity_report_counts_source_and_behavioral_dimensions():
    tasks = []
    for index, origin in enumerate(("org/alpha", "org/beta")):
        source = {
            "origin": origin,
            "starter_root": key("starter", origin),
            "pinned_revision": f"{index + 1:040x}",
            "fix_commit": f"{index + 11:040x}",
            "test_paths": [f"tests/test_{index}.py"],
            "production_paths": [f"src/pkg_{index}/module.py"],
            "production_edit_bytes": 90 + index,
            "test_edit_bytes": 40 + index,
            "changed_test_case_count": 2 + index,
            "changed_test_assertion_count": 4 + index,
            "complexity_rule": "multi_file_and_multi_case_v2",
            "complexity_tier": "core" if index == 0 else "advanced",
            "limits": {"seconds": 600 if index == 0 else 1200},
        }
        tasks.append({"task_id": key("task", origin), "source": source})

    report = source_task_diversity_report(tasks)

    assert report["source_project_count"] == 2
    assert report["pinned_revision_count"] == 2
    assert report["fix_commit_count"] == 2
    assert report["distinct_starter_roots"] == 2
    assert report["distinct_test_path_sets"] == 2
    assert report["distinct_production_path_sets"] == 2
    assert report["tier_counts"] == {"core": 1, "advanced": 1}
    assert report["pairwise_overlaps"] == [
        {
            "left": "org/alpha",
            "right": "org/beta",
            "shared_test_paths": [],
            "shared_production_paths": [],
        }
    ]


def test_h_candidate_pool_is_pinned_and_keeps_the_ten_family_roster_separate():
    assert sources.H_SOURCE_POOL[: len(sources.OPEN)] == sources.OPEN
    assert len(sources.H_SOURCE_POOL) > len(sources.OPEN)
    assert len({item["origin"] for item in sources.H_SOURCE_POOL}) == len(sources.H_SOURCE_POOL)
    assert all(len(item["revision"]) == 40 for item in sources.H_SOURCE_POOL)
    assert all(item["license"] for item in sources.H_SOURCE_POOL)
    extra = sources.H_EXTRA_SOURCES[0]
    with pytest.raises(ValueError, match="outside development roster"):
        sources.prepare(extra)
    with pytest.raises(ValueError, match="outside development roster"):
        sources.intake(dict(extra, approval="f" * 64))
    with pytest.raises(ValueError, match="source roster"):
        build_source_task_cohort([*sources.OPEN[:9], extra])
    with pytest.raises(ValueError, match="source roster"):
        build_source_task_cohort(family_count=11)
    with pytest.raises(ValueError, match="invalid complexity mix"):
        build_source_task_cohort(advanced_count=1)


def test_preview_reports_shortfall_without_weakening_cohort_or_dispatch(monkeypatch, tmp_path):
    from experiments.full_application_rl.v13.local_generation import generators
    from experiments.full_application_rl.v13.local_generation_v3 import source_tasks

    monkeypatch.setattr(sources, "_read", lambda spec: spec)

    def history(spec, **kwargs):
        return {
            "leads": [{"fix": spec["origin"], "production": [{}], "tests": [{"path": "test.py"}]}]
        }

    monkeypatch.setattr(generators, "history_leads", history)
    monkeypatch.setattr(
        generators,
        "restore",
        lambda spec, leads: [{"fix": spec["origin"], "disposition": "static_only"}],
    )
    monkeypatch.setattr(
        source_tasks,
        "build_history_task",
        lambda spec, *args: {
            "task_id": spec["origin"],
            "source": {
                "origin": spec["origin"],
                "complexity_tier": "core",
                "test_paths": ["test.py"],
            },
        },
    )

    def check(task, *, tree, timeout_seconds):
        tests = ["test.py::test_x"]
        if tree == "reference":
            return {"state": "passed", "collected": tests, "passed": tests}
        return {"state": "failed", "exit_code": 1, "collected": tests, "call_failures": tests}

    monkeypatch.setattr(source_tasks, "run_source_project_tests", check)
    monkeypatch.setattr(source_tasks, "source_task_diversity_report", lambda tasks: {})
    preview = build_source_task_cohort(preview=True)
    assert len(preview["tasks"]) == 10
    assert not preview["tier_mix_met"]
    assert preview["target_advanced_count"] == 4
    with pytest.raises(
        source_tasks.SourceCohortHold, match="insufficient verified advanced"
    ) as exc:
        build_source_task_cohort()
    assert len(exc.value.attempts) == 10
    with pytest.raises(SystemExit, match="requires --skip-agents"):
        run(tmp_path / "blocked", preview=True)


def test_submission_cannot_drop_tests_or_turn_infrastructure_errors_into_agent_failures():
    passed = {"state": "passed", "collected": ["a", "b"], "passed": ["a"]}
    assert _submission_state(passed, passed) == "passed"
    assert _submission_state(passed, dict(passed, passed=[])) == "coverage_loss"
    assert _submission_state(passed, dict(passed, collected=["a"])) == "coverage_loss"
    assert _submission_state(passed, {"state": "infrastructure_hold"}) == "infrastructure_hold"


def test_scale_edit_shapes_detect_renamed_duplicates_and_preserve_operators():
    def fingerprints(var, literal, operator="+"):
        return _production_edit_fingerprints(
            {
                "source": {"production_paths": [var]},
                "starter_files": {var: f"{var} = 0\n".encode()},
                "reference_files": {var: f"{var} = {literal} {operator} 1\n".encode()},
            }
        )

    exact, normalized = fingerprints("value", 3)
    renamed, same_shape = fingerprints("output", 5)
    assert exact != renamed
    assert normalized == same_shape
    assert normalized != fingerprints("output", 5, "-")[1]
    assert _public_index_row(
        7, {"origin": "org/name", "rejection": "invalid", "fix_commit": "private"}
    ) == {"origin": "org/name", "candidate_index": 7, "rejection": "invalid"}


def test_h_catalog_rejects_aliases_and_malformed_registrations():
    spec = sources.H_EXTRA_SOURCES[0]
    rejection = sources.H_FAILED_SOURCE_REGISTRATIONS[0]
    catalog = {"schema_version": 1, "sources": [spec], "failed_registrations": [rejection]}
    for change in (
        {"origin": sources.OPEN[0]["origin"].upper()},
        {"origin": "../project"},
        {"revision": sources.OPEN[0]["revision"]},
        {"roots": ["../foo"]},
        {"license": ""},
    ):
        with pytest.raises(ValueError):
            sources._h_catalog(dict(catalog, sources=[dict(spec, **change)]))
    with pytest.raises(ValueError):
        sources._h_catalog(dict(catalog, failed_registrations=[dict(rejection, reason=" ")]))


def test_complexity_excludes_unchanged_bytes_and_unchanged_test_definitions():
    padding = b"# existing line\n" * 2000
    assert _edit_bytes(padding + b"x=1\n", padding + b"x=2\n") == 8
    assert _edit_bytes(b"a\nb\na\n", b"b\na\n") == 2
    assert _edit_bytes(b"", b"new\n") == 4
    before = b"".join(f"def test_{i}(): assert True\n".encode() for i in range(50))
    after = b"# heading\n" + before.replace(b"assert True", b"assert 1", 1)
    after += b"class TestOther:\n    async def test_1(self): assert 2\n"
    assert _test_changes(before, after, "test.py") == (51, 2, 2)
    assert _test_changes(before, b"\n" + before, "test.py") == (50, 0, 0)
    assert _test_changes(b"", after, "test.py") == (51, 51, 51)
    with pytest.raises(Hold, match="cannot be parsed"):
        _test_changes(b"def (", after, "test.py")


def test_starter_needs_a_relevant_test_call_that_passed_on_the_same_reference():
    task = {"source": {"test_paths": ["tests/changed.py"]}}
    nodes = ["tests/changed.py::test_x", "tests/other.py::test_y"]
    clean = {"state": "passed", "collected": nodes, "passed": nodes}
    starter = {"state": "failed", "exit_code": 1, "collected": nodes, "call_failures": nodes[:1]}
    assert _has_failure_witness(task, clean, starter)
    for change in (
        {"exit_code": 2},
        {"call_failures": []},
        {"call_failures": nodes[1:]},
        {"collected": nodes[:1]},
    ):
        assert not _has_failure_witness(task, clean, dict(starter, **change))
    assert not _has_failure_witness(task, dict(clean, passed=nodes[1:]), starter)


def test_scale_summary_separates_candidate_attempts_from_reconstructed_tasks():
    rows = [
        {
            "origin": "org/alpha",
            "task_id": key("task", "alpha"),
            "fix_commit": "1" * 40,
            "starter_root": key("starter", "alpha"),
            "test_path_set": ("tests/test_alpha.py",),
            "production_path_set": ("src/alpha.py",),
            "test_paths": ["tests/test_alpha.py"],
            "production_paths": ["src/alpha.py"],
            "production_file_count": 1,
            "changed_test_file_count": 1,
            "test_cases": 1,
            "test_assertions": 1,
            "production_bytes": 64,
            "test_bytes": 32,
            "tier": "core",
            "seconds": 600,
            "prompt_chars": 320,
        },
        {
            "origin": "org/beta",
            "rejection": "changed upstream tests contain no recognized test cases",
        },
        {
            "origin": "org/gamma",
            "task_id": key("task", "gamma"),
            "fix_commit": "2" * 40,
            "starter_root": key("starter", "gamma"),
            "test_path_set": ("tests/test_gamma.py",),
            "production_path_set": ("src/gamma.py",),
            "test_paths": ["tests/test_gamma.py"],
            "production_paths": ["src/gamma.py"],
            "production_file_count": 3,
            "changed_test_file_count": 2,
            "test_cases": 10,
            "test_assertions": 14,
            "production_bytes": 8192,
            "test_bytes": 512,
            "tier": "advanced",
            "seconds": 1200,
            "prompt_chars": 900,
        },
    ]

    report = _summarize(2, rows)

    assert report["candidate_attempt_count"] == 2
    assert report["reconstructed_task_count"] == 1
    assert report["candidate_rejection_count"] == 1
    assert report["source_project_count"] == 1
    assert _summarize(3, rows)["source_concentration"]["effective_count"] == 2
    assert _summarize(4, [*rows, dict(rows[2], task_id="other")])["advanced_project_count"] == 1
    public = _public_index_row(
        1, dict(rows[0], prompt="repair", reference_files={"secret": "value"})
    )
    assert "reference_files" not in public and "fix_commit" not in public
    assert public["prompt"] == "repair" and public["candidate_index"] == 1


def test_scale_overlap_count_is_exact_without_materializing_task_pairs():
    path_sets = [
        ("tests/shared.py", "tests/alpha.py"),
        ("tests/shared.py",),
        ("tests/beta.py",),
        ("tests/shared.py", "tests/beta.py"),
    ]

    assert _shared_pair_count(path_sets) == 4


def test_advanced_complexity_requires_large_code_and_test_changes():
    assert _meets_advanced_complexity(3, 2, 10, 8192)
    assert not _meets_advanced_complexity(2, 2, 10, 8192)
    assert not _meets_advanced_complexity(3, 1, 10, 8192)
    assert not _meets_advanced_complexity(3, 2, 9, 8192)
    assert not _meets_advanced_complexity(3, 2, 10, 8191)
    assert _may_be_advanced({"production_paths": 3, "test_paths": 2})
    assert not _may_be_advanced({"production_paths": 2, "test_paths": 4})


def test_hold_report_escapes_non_utf8_surrogate_text(tmp_path):
    from tools.lg3_real_source_tasks import _dump

    path = tmp_path / "hold.json"
    _dump(path, {"captured": "invalid byte surrogate: \udcff"})
    assert path.read_text() == '{\n  "captured": "invalid byte surrogate: \\udcff"\n}\n'


def test_tier_selection_reserves_advanced_for_sources_without_core():
    def advanced(code, tests):
        return {
            "source": {
                "production_file_count": code,
                "changed_test_file_count": tests,
                "production_edit_bytes": code * 8192,
                "changed_test_case_count": tests * 5,
            }
        }

    admitted = [
        {"origin": "org/forced", "tiers": {"advanced": [advanced(2, 2)]}},
        {
            "origin": "org/preferred",
            "tiers": {"core": [None], "advanced": [advanced(4, 4)]},
        },
        {
            "origin": "org/other",
            "tiers": {"core": [None], "advanced": [advanced(2, 2)]},
        },
        {"origin": "org/core", "tiers": {"core": [None]}},
    ]

    selected = _select_advanced_origins(admitted, advanced_count=2)

    assert selected == {"org/forced", "org/preferred"}
    with pytest.raises(Hold, match="3 of 4 required projects, short by 1"):
        _select_advanced_origins(admitted, advanced_count=4)
    with pytest.raises(Hold, match="too many source families lack a verified core"):
        _select_advanced_origins(admitted[:1], advanced_count=0)
