import json
import os
import subprocess
import sys

import pytest

from tools import lg3_h8_guest as guest


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "tools.lg3_h8", *map(str, args)],
        text=True,
        capture_output=True,
        check=False,
    )


def test_preflight_and_exposure(tmp_path):
    root = tmp_path / "edition"
    cfg = tmp_path / "config.json"
    cfg.write_text(
        json.dumps(
            {
                "origins": ["hukkin/tomli"],
                "limit_bytes": 104857600,
                "confirmation": ["hukkin/tomli"],
            }
        )
    )
    result = cli("preflight", "--run", root, "--config", cfg)
    assert result.returncode and "exposure" in result.stderr
    assert not (root / "study.sqlite3").exists()
    cfg.write_text(json.dumps({"origins": ["hukkin/tomli"], "limit_bytes": 104857600}))
    result = cli("preflight", "--run", root, "--config", cfg)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["projects"] == 1
    assert cli("generate", "--run", root, "--phase", "confirmation").returncode
    assert cli(
        "inspect", "--run", root, "--phase", "smoke", "--public", "--position", "1"
    ).returncode


@pytest.mark.skipif(os.getenv("H8_GUEST_TESTS") != "1", reason="offline V12 Docker required")
def test_guest_workflow():
    files = {
        "src/engine.py": b"def run(n):\n    return n+1\n",
        "tests/test_api.py": b"from engine import run\n\ndef test_run():\n    assert run(3)==4\n",
    }
    r = guest.execute(files, ["src/engine.py"], trace=True)
    assert r["passed"] == ["tests/test_api.py::test_run"]
    assert r["traces"][r["passed"][0]]["call"]["lines"]["src/engine.py:1:run"] == [2]
    assert (
        guest.execute(dict(files, **{"src/engine.py": b"raise RuntimeError()"}), ["src/engine.py"])[
            "code"
        ]
        != 0
    )


def test_builder_cannot_run_without_budget(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools.lg3_h8 import build

    with Store(tmp_path) as db, pytest.raises(RuntimeError, match="builder"):
        build(db, {"config": {}}, 1)


def test_corrupt_control_file_cannot_pass_replay(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools.lg3_h8 import replay

    with Store(tmp_path) as db:
        ref = db.put(b'{"nonce":"x"}')
        db.reserve("guest", "abc", {})
        db.record("guest", "abc", dict(nonce="y", blob=ref))
        with pytest.raises(ValueError, match="nonce"):
            replay(db)


def test_not_enough_tasks_cannot_advance_to_pilot(tmp_path):
    root = tmp_path / "trial"
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"origins": ["hukkin/tomli"], "limit_bytes": 104857600}))
    assert cli("preflight", "--run", root, "--config", cfg).returncode == 0
    result = cli("freeze", "--run", root, "--phase", "pilot")
    assert result.returncode != 0
    assert "unverified" in result.stderr


def test_bad_wheel_is_rejected(tmp_path):
    (tmp_path / ("0" * 64 + ".whl")).write_bytes(b"wrong")
    with pytest.raises(ValueError, match="changed wheel"):
        guest.wheel_files(tmp_path, "0" * 64)


def test_freezegun_needs_dateutil_unless_supplied_by_project(monkeypatch):
    monkeypatch.setattr(guest, "wheel_files", lambda directory, sha: {sha: b"pin"})
    base = {"test_time.py": b"from freezegun import freeze_time"}
    dependencies = guest.support(base)
    pin = guest.WHEELS["python-dateutil/2.9.0.post0"]
    assert pin in dependencies
    assert pin not in guest.support(base | {"src/dateutil/__init__.py": b""})


def test_locked_runtime_and_precheck_precede_builder(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools.lg3_h8 import build, producer

    with Store(tmp_path) as db:
        db.perform("draft", "x", {}, lambda: {"id": "x", "method": "documentation", "spans": []})
        with pytest.raises(RuntimeError, match="three"):
            build(
                db,
                {
                    "config": {"builder_attempts": 1},
                    "producer": producer(),
                    "image": guest.sandbox.image_id(),
                },
                1,
            )
        assert not list(db.entries("builder"))


@pytest.mark.skipif(os.getenv("H8_GUEST_TESTS") != "1", reason="offline V12 Docker required")
def test_guest_preserves_failure_class_and_reports_collection_errors():
    files = {
        "app.py": b"def read(): return [42]\n",
        "tests/test_app.py": b"from app import read\ndef test_read():\n    assert read() == [41]\n",
    }
    result = guest.execute(files, ["app.py"])
    failure = result["errors"]["tests/test_app.py::test_read"][1]
    assert "assert " in failure or "AssertionError" in failure
    assert result["locations"]["tests/test_app.py::test_read"] == 3
    broken = guest.execute(
        dict(files, **{"tests/conftest.py": b"import unavailable_module"}), ["app.py"]
    )
    assert broken["code"] != 0
    assert any("unavailable_module" in detail for detail in broken["collection"])


@pytest.mark.skipif(
    os.getenv("H8_GUEST_TESTS") != "1", reason="real development mirror and V12 Docker required"
)
def test_offline_generation_and_replay_from_real_project(tmp_path):
    run = tmp_path / "offline"
    cfg = tmp_path / "config.json"
    cfg.write_text(
        json.dumps(dict(origins=["ubernostrum/webcolors"], limit_bytes=128 << 20, per_project=1))
    )
    first = cli("preflight", "--config", cfg, "--run", run)
    assert first.returncode == 0, first.stderr
    command = ("generate", "--run", run, "--limit-seeds", "100")
    generated = cli(*command)
    assert generated.returncode == 0, generated.stderr
    report = json.loads(generated.stdout)
    assert report["eligible"] == 1 and report["drafts"] == 1
    assert 0 < report["seeds"] <= 100 and report["verified"] == 0
    assert cli(*command).stdout == generated.stdout
    inspection = json.loads(cli("inspect", "--run", run, "--public").stdout)
    assert set(inspection) == {"id", "origin", "status", "prompt", "files"}
    assert not any("tests/" in path for path in inspection["files"])
    assert any("raise NotImplementedError()" in code for code in inspection["files"].values())
    assert json.loads(cli("replay", "--run", run).stdout)["physical_runs"] >= 5
    assert cli("freeze", "--run", run, "--phase", "pilot").returncode != 0


def test_report_counts_qualified_and_blocked_separately(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools.lg3_h8 import summary

    with Store(tmp_path) as db:
        db.perform("verification", "a", {}, lambda: dict(verified=True, reason=None))
        db.perform(
            "verification", "b", {}, lambda: dict(verified=False, reason="missing joint behavior")
        )
        db.reserve("verification", "c", {})
        counts = summary(db)
        assert counts["verified"] == 1 and counts["qualified"] == 0
        assert counts["rejections"] == {"missing joint behavior": 1}
        assert counts["pending"] == 1 and counts["interrupted"] == 0


def test_qualification_does_not_trust_unlinked_task_records(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools.lg3_h8 import gate

    with Store(tmp_path) as db:
        db.perform("qualified", "a", {}, lambda: dict(task={}))
        with pytest.raises(ValueError, match="unlinked"):
            gate(db, "pilot")


def test_builder_queue_keeps_declined_slots_and_never_exceeds_budget(tmp_path, monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools import lg3_h8 as h

    plan = {
        "config": {"builder_attempts": 1},
        "producer": h.producer(),
        "image": guest.sandbox.image_id(),
    }
    seen = []

    def screen(row):
        if row["id"] == "1":
            raise ValueError("unattributed")

    monkeypatch.setattr(h, "construction_contract", screen)
    monkeypatch.setattr(
        h, "build", lambda db, plan, pos: seen.append(pos) or dict(state="returned")
    )
    monkeypatch.setattr(h, "verify", lambda db, plan, pos: dict(verified=False, reason="invalid"))
    with Store(tmp_path) as db:
        for i in range(1, 4):
            db.perform("draft", str(i), {}, lambda i=i: dict(id=str(i)))
        result = h.construct(db, plan)
        assert seen == [2]
        assert result["declined"] == {"unattributed": 1}
        assert result["attempted"] == 1 and result["unfunded"] == 1
        assert result["verified"] == 0


def test_resume_accounts_for_interruption_once_and_does_not_repeat_a_guest(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store

    with Store(tmp_path) as db:
        db.perform("plan", "smoke", {}, lambda: {"config": {"limit_bytes": 128 << 20}})
        db.reserve("guest", "timed-out", {})
    first = cli("resume", "--run", tmp_path)
    assert first.returncode == 0, first.stderr
    assert json.loads(first.stdout)["interrupted"] == 1
    assert json.loads(first.stdout)["recovered"] == 1
    again = json.loads(cli("resume", "--run", tmp_path).stdout)
    assert again["recovered"] == 0
    assert again["interrupted"] == 1
    assert json.loads(cli("replay", "--run", tmp_path).stdout)["physical_runs"] == 0


@pytest.mark.skipif(os.getenv("H8_GUEST_TESTS") != "1", reason="offline V12 Docker required")
def test_unittest_failure_is_bound_to_the_assertion_not_the_framework():
    files = {
        "src/ops.py": b"def read(): return 2\n",
        "tests/test_ops.py": (
            b"import unittest\nfrom ops import read\nclass TestReading(unittest.TestCase):\n"
            b"    def test_call(self):\n        self.assertEqual(read(),3)\n"
        ),
    }
    row = guest.execute(files, ["src/ops.py"])
    test = "tests/test_ops.py::TestReading::test_call"
    assert row["failed"] == [test]
    assert row["locations"][test] == 5


def test_alternative_cannot_change_pinned_environment(monkeypatch):
    from tools.lg3_h8 import guest

    seen = []

    def support(files):
        seen.append(files)
        return {}

    monkeypatch.setattr(guest, "support", support)
    monkeypatch.setattr(guest.sandbox, "run", lambda *a, **k: "H8RESULT{}")
    projected = {"p.py": b"import pretend"}
    submitted = {"p.py": b"import loguru", "tests/a.py": b"import whatever"}
    guest.execute(submitted, projected)
    assert seen == [projected | {"tests/a.py": submitted["tests/a.py"]}]


def test_preflight_binds_dependency_changes(monkeypatch):
    from tools import lg3_h8 as h

    before = h.producer()
    monkeypatch.setitem(guest.WHEELS, "fake/1.0", "f" * 64)
    assert h.producer() != before


def test_public_report_counts_without_private_payloads(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
    from tools import lg3_h8 as h

    with Store(tmp_path) as db:
        db.perform(
            "source",
            "example",
            {},
            lambda: {
                "origin": "example",
                "tests": 5,
                "groups": 2,
                "seed_ids": ["s"],
                "losses": {"type mismatch": 1},
            },
        )
        db.perform(
            "source", "blocked", {}, lambda: {"origin": "blocked", "failure": "secret test case"}
        )
        db.perform("draft", "a", {}, lambda: {"id": "a", "ticket": {"prompt": "secret test case"}})
        report = h.report(db)
        assert report["sources"] == 2 and report["seeds"] == 1 and report["verified"] == 0
        assert report["pilot_missing_pairs"] == {"B": 8, "D": 2}
        assert "secret test case" not in json.dumps(report)
        assert report["physical_runs"] == 0 and report["verified_families"] == 0
        assert report["verified_task_ids"] == []


def test_full_development_path_without_budget_is_explicit(tmp_path):
    cfg = tmp_path / "input.json"
    cfg.write_text(json.dumps(dict(origins=["hukkin/tomli"], limit_bytes=128 << 20)))
    r = cli("pipeline", "--run", tmp_path / "run", "--config", cfg)
    assert r.returncode != 0 and "builder allowance" in r.stderr


def test_nested_composition_search_is_an_explicit_versioned_mode():
    from tools import lg3_h8 as h

    cfg = dict(origins=["ubernostrum/webcolors"], limit_bytes=128 << 20, nested=True)
    assert h.preflight(cfg)["config"]["nested"] is True
    with pytest.raises(ValueError):
        h.preflight(dict(cfg, nested="allow"))


def test_declared_non_runtime_directories_are_exact_and_pinned():
    base = {"tests/types/test_model.py": b"", "tests/test_process.py": b""}
    original = base | {
        "pyproject.toml": b'[tool.pytest.ini_options]\nnorecursedirs=".git env tests/types"'
    }
    assert guest.declared_exclusions(original) == ["tests/types"]
    assert guest.declared_exclusions(base) == []
    for path in [
        "tests",
        "../tests",
        "tests/*",
        "tests/types/../../tests",
        "tests/test_process.py",
        "--ignore=tests",
    ]:
        data = base | {
            "pyproject.toml": f'[tool.pytest.ini_options]\nnorecursedirs=["{path}"]'.encode()
        }
        assert guest.declared_exclusions(data) == []


@pytest.mark.skipif(os.getenv("H8_GUEST_TESTS") != "1", reason="offline V12 Docker required")
def test_collect_upstream_pytest_suite_and_keep_type_checking_fixtures():
    files = {
        "src/engine.py": b"def run(n): return n+1",
        "tests/typing/test_schema.py": b"raise RuntimeError('type checking only')",
        "tests/test_api.py": b"from engine import run\ndef test_api(): assert run(1)==2",
        "pyproject.toml": b'[tool.pytest.ini_options]\nnorecursedirs="env tests/typing"',
    }
    result = guest.execute(files, ["src/engine.py"])
    assert result["code"] == 0 and result["passed"] == ["tests/test_api.py::test_api"]
    assert result["suite_exclusions"] == ["tests/typing"]
    assert "tests/typing/test_schema.py" in files
    bad = guest.execute(
        {p: b for p, b in files.items() if p != "pyproject.toml"}, ["src/engine.py"]
    )
    assert bad["code"] != 0


@pytest.mark.skipif(os.getenv("H8_GUEST_TESTS") != "1", reason="offline V12 Docker required")
def test_generator_omission_preserves_deferred_failure_and_inversion():
    from tools.lg3_h8 import h8_controls, h8_extract

    public = {"src/engine.py": b"def series(n):\n    yield from range(n)\n"}
    private = {
        "tests/test_api.py": b"""from engine import series
import inspect

def test_deferred():
    assert inspect.isgeneratorfunction(series)
    assert iter(series(3))

def test_items():
    assert list(series(3)) == [0, 1, 2]
"""
    }
    reference = guest.execute(public | private, public)
    assert reference["code"] == 0
    spans = h8_extract.index_tree(public)["src/engine.py:1:series"]
    assert len(spans) == 1
    cut = h8_extract._candidate(public, spans)
    assert h8_extract.restore(cut) == public
    changed = guest.execute(cut["starter"] | private, public)
    assert changed["passed"] == ["tests/test_api.py::test_deferred"]
    assert h8_extract.check_cut(reference, changed, reference) == ["tests/test_api.py::test_items"]
    proposals = dict(h8_controls.mutations(public, spans))
    assert proposals["omit:0:1"] == cut["starter"]
    constant = guest.execute(proposals["constant:0:1"] | private, public)
    assert constant["passed"] == changed["passed"]
    assert "assert" in constant["errors"]["tests/test_api.py::test_items"][1].lower()


@pytest.mark.skipif(os.getenv("H8_GUEST_TESTS") != "1", reason="offline V12 Docker required")
def test_repeated_deprecations_use_bounded_memory_and_explicit_filters_win():
    public = {
        "src/engine.py": b"""import warnings
def tick():
    warnings.warn("old", DeprecationWarning)
"""
    }
    tests = {
        "tests/test_tick.py": b"""import warnings
import pytest
from engine import tick

def test_loop():
    with warnings.catch_warnings(record=True) as observed:
        for _ in range(2000):
            tick()
        assert len(observed) == 1

@pytest.mark.filterwarnings("error::DeprecationWarning")
def test_strict():
    with pytest.raises(DeprecationWarning):
        tick()

def test_explicit():
    with pytest.warns(DeprecationWarning) as observed:
        for _ in range(3):
            tick()
    assert len(observed) == 3
"""
    }
    result = guest.execute(public | tests, public)
    assert result["code"] == 0, result["errors"]
    assert len(result["passed"]) == 3


def test_interruption_never_erases_reason(tmp_path, monkeypatch):
    from tools import lg3_h8 as h

    def interrupted(*args, **kwargs):
        raise h.sandbox.InfrastructureError("")

    plan = h.preflight(dict(origins=["ubernostrum/webcolors"], limit_bytes=536870912))
    monkeypatch.setattr(h, "process", interrupted)
    with h.Store(tmp_path) as db:
        result = h.generate(db, plan, 100)
        assert result["failed"] == {"ubernostrum/webcolors": "InfrastructureError"}


def test_invalid_upstream_table_holds_one_project():
    with pytest.raises(ValueError):
        guest.declared_exclusions({"pyproject.toml": b"tool=4"})


def test_preflight_pins_screen_and_index_edition():
    from tools import lg3_h8 as h

    config = dict(origins=["ubernostrum/webcolors"], limit_bytes=128 << 20, screened=True)
    assert h.preflight(config)["index_edition"] == 2
    with pytest.raises(ValueError):
        h.preflight(dict(config, screened=1))


@pytest.mark.skipif(
    os.getenv("H8_GUEST_TESTS") != "1", reason="real development mirror and V12 Docker required"
)
def test_screen_before_draft_quota_on_real_iterator_group(tmp_path):
    from tools import lg3_h8 as h

    cfg = tmp_path / "cfg.json"
    cfg.write_text(
        json.dumps(
            dict(
                origins=["more-itertools/more-itertools"],
                limit_bytes=128 << 20,
                per_project=1,
                screened=True,
            )
        )
    )
    run = tmp_path / "study"
    first = cli("preflight", "--run", run, "--config", cfg)
    assert first.returncode == 0, first.stderr
    result = cli("generate", "--run", run)
    assert result.returncode == 0, result.stderr
    with h.Store(run) as db:
        source = next(db.entries("source"))["result"]
        assert source["losses"] and len(source["drafts"]) == 1
        assert sum(1 for _ in db.entries("draft")) == 1
        draft = next(db.entries("draft"))["result"]
        assert len(h.construction_contract(draft)["requirements"]) >= 3
        assert not list(db.entries("builder"))
        assert source["attempts"][0]["reason"]
        assert source["attempts"][-1]["draft"] == draft["id"]
        assert all(x["seed"] in source["seed_ids"] for x in source["attempts"])
        assert h.replay(db)["drafts"] == 1


def test_stage_probe_cannot_mutate_parent_or_enter_evaluation(tmp_path):
    from tools import lg3_h8 as h

    with h.Store(tmp_path) as db:
        db.perform("plan", "smoke", {}, lambda: dict(config={"limit_bytes": 128 << 20}))
    for args, error in [
        (("--run", tmp_path, "--parent", tmp_path), "separate"),
        (("--run", tmp_path / "new", "--parent", tmp_path, "--phase", "pilot"), "development only"),
    ]:
        result = cli("stage-check", *args)
        assert result.returncode != 0 and error in result.stderr


def test_old_or_overlapping_draft_cannot_enter_pilot_twice():
    from tools import lg3_h8 as h

    def fact(name, lo, hi):
        return dict(
            id=name,
            exposed=False,
            history=[],
            family="project",
            contract=name,
            behavior=name,
            spans=[["api.py", lo, hi]],
            predicates=[name],
            implementation="def run(value): return value + 1",
        )

    first = fact("first", 1, 8)
    second = fact("second", 8, 10)
    safe = fact("third", 15, 20)
    tasks = [dict(id=r["id"], score=i) for i, r in enumerate([first, second, safe])]
    result, selected = h.filter_lineages([first, second, safe], [], tasks)
    assert result["current_lineages"] == 2
    assert {x["id"] for x in selected} == {"second", "third"}
    prior = fact("previous", 0, 2)
    evidence, selected = h.filter_lineages([second, first, safe], [prior], tasks)
    assert evidence["exposed_drafts"] == 2
    assert [x["id"] for x in selected] == ["third"]
    same, repeated = h.filter_lineages([second, first, safe], [first, first], tasks)
    assert same["exposed_drafts"] == 2 and repeated == selected
    with pytest.raises(ValueError):
        h.filter_lineages([first], [dict(first, contract="changed")], tasks[:1])
    with pytest.raises(ValueError):
        h.filter_lineages([first], [], tasks)


def test_overlap_refuses_missing_prior_without_creating_it(tmp_path):
    from tools import lg3_h8 as h

    current = tmp_path / "run"
    with h.Store(current) as db:
        db.perform("plan", "smoke", {}, lambda: dict(config={"limit_bytes": 128 << 20}))
    prior = tmp_path / "absent"
    result = cli("overlap", "--run", current, "--prior", prior)
    assert result.returncode != 0 and "missing prior" in result.stderr
    assert not prior.exists()


def test_prior_filter_is_applied_before_pilot_summary(tmp_path, monkeypatch):
    from tools import lg3_h8 as h

    def exclude(db, paths, *, tasks):
        assert paths == [tmp_path / "earlier"]
        assert tasks[0]["score"] == 7
        return {"exposed_drafts": 1}, []

    monkeypatch.setattr(h, "qualified", lambda db: [{"score": 7}])
    monkeypatch.setattr(h, "overlap", exclude)
    with h.Store(tmp_path) as db:
        report = h.report(db, prior_paths=[tmp_path / "earlier"])
        assert report["qualified"] == 1
        assert report["ranked_after_overlap"] == 0
        assert report["high_after_overlap"] == 0
        assert report["pilot_missing_pairs"] == {"B": 8, "D": 2}
