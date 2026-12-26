"""H V5 study integration and recovery coverage. No model dispatch in tests."""

import sqlite3

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    digest,
    encode,
    h5_validation,
    key,
)
from experiments.full_application_rl.v13.local_generation_v3.h5_evaluation import compile_proof
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import write_source_task
from tools import lg3_h_profile, lg3_h_v5


def _inputs():
    starter = {
        "lib/run.py": b"old",
        "lib/keep.py": b"public",
        "tests/a.py": b"def test_defect(): assert run(1)\ndef test_ok(): assert run(0)",
    }
    task = dict(
        task_id=key("task", 1),
        prompt="use the private patch",
        starter_files=starter,
        starter_modes=dict.fromkeys(starter, "100644"),
        source=dict(
            origin="org/name",
            production_paths=["lib/run.py"],
            roots=["lib"],
            test_paths=["tests/a.py"],
            acceptance_test_paths=["tests/a.py"],
            starter_root=key("tree", 0),
            reference_root=key("tree", 1),
        ),
    )
    spec = dict(
        task_id=task["task_id"],
        test_paths=task["source"]["test_paths"],
        mechanism=dict(rule="format", operation="emit", failure="wrong"),
    )
    authors = {k: key("author", k) for k in ("reference", "alternative", "oracle")}
    checks = h5_validation.suite(task, b"def test_hidden(): assert run(82)")
    native = "tests/a.py::test_defect"
    blind = "test_h5_blind.py::test_hidden"
    cases = sorted(["tests/a.py::test_ok", native, blind, "tests/a.py::test_platform"])
    rows = {}
    for i, (name, failed) in enumerate(
        [
            ("mask0", sorted([native, blind])),
            ("mask1", []),
            ("alternative", []),
            ("shortcut", [blind]),
        ]
    ):
        rows[name] = dict(
            task_id=task["task_id"],
            run_id=key("run", i),
            tree_root=key("tree", i),
            tests_root=key("tests", 1),
            collected=cases,
            passed=sorted(set(cases) - set(failed) - {"tests/a.py::test_platform"}),
            failed=failed,
            call_failures=failed,
            elapsed_ns=2,
            exit_code=int(bool(failed)),
            state="failed" if failed else "passed",
        )
    design = dict(units=[["lib/run.py"]], stages=[], effect_witness=None)
    return task, spec, design, rows, dict(authors, blind=True), checks


def test_observations_require_preserved_inventory_and_independent_program():
    args = _inputs()
    report = compile_proof(*args)
    assert report["decision"]["tier"] == "core"
    assert report["skipped"] == ["tests/a.py::test_platform"]
    args[-1][h5_validation.BLIND] = b"def test_hidden(): assert run(1)"
    with pytest.raises(Hold, match="reused test body"):
        compile_proof(*args)
    args = _inputs()
    args[3]["alternative"]["passed"].pop()
    with pytest.raises(Hold, match="coverage drift"):
        compile_proof(*args)


def test_blind_must_kill_shortcut_and_starter():
    for role in ("mask0", "shortcut"):
        args = _inputs()
        row = args[3][role]
        case = "test_h5_blind.py::test_hidden"
        row["failed"].remove(case)
        row["passed"] = sorted(row["passed"] + [case])
        with pytest.raises(Hold, match="blind|shortcut"):
            compile_proof(*args)


def test_public_submission_excludes_hidden_files(tmp_path):
    task = _inputs()[0]
    view = h5_validation.public_task(task, "Restore missing values.", "core")
    workspace = tmp_path / "solver"
    write_source_task(view, workspace)
    assert not (workspace / "tests").exists()
    (workspace / "lib/run.py").write_bytes(b"new")
    result = lg3_h_v5._submission(task, view, workspace)
    assert (
        result["lib/run.py"] == b"new"
        and result["tests/a.py"] == task["starter_files"]["tests/a.py"]
    )
    (workspace / "lib/keep.py").write_bytes(b"oops")
    with pytest.raises(Reject):
        lg3_h_v5._submission(task, view, workspace)


def test_no_silent_reuse_of_attempt_slots():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY,slot BLOB)")
    slot = {"slot_id": "f" * 64}
    lg3_h_v5._start(db, slot)
    with pytest.raises(sqlite3.IntegrityError):
        lg3_h_v5._start(db, slot)
    db.close()


def test_profile_resume_checks_source_and_order():
    db = sqlite3.connect(":memory:")
    row = dict(origin="org/lib", candidate_index=1, rejection="unparsed")
    grouped = {"org/lib": [row]}
    check = lg3_h_profile._checkpoint
    assert check(db, "v1", grouped) == {}
    body = encode([row])
    db.execute("INSERT INTO profiles VALUES (?,?,?)", ("org/lib", body, digest(body)))
    assert check(db, "v1", grouped) == grouped
    with pytest.raises(Reject, match="policy"):
        check(db, "v2", grouped)
    with pytest.raises(Reject, match="cohort"):
        check(db, "v1", {"org/lib": [dict(row, candidate_index=2)]})
    db.execute("UPDATE profiles SET checksum='untrusted'")
    with pytest.raises(Reject, match="damaged"):
        check(db, "v1", grouped)
    db.close()


def test_grade_lost_coverage_never_earns_success(monkeypatch):
    task, _, _, runs, _, checks = _inputs()
    ref = runs["mask1"]
    for field, value in (("collected", []), ("passed", []), ("tests_root", "drift")):
        observed = dict(ref, **{field: value})
        monkeypatch.setattr(h5_validation, "execute", lambda *args, row=observed: row)
        assert lg3_h_v5._grade(task, {}, checks, ref, None)[0] == "inconclusive"


def test_catalog_requires_real_provenance():
    rows = h5_validation.catalog()
    indices = [r["candidate_index"] for r in rows]
    assert indices == sorted(set(indices))
    assert len({r["starter_root"] for r in rows}) == 10
    assert len({r["alternative_root"] for r in rows}) == 10
    assert all(
        "Upstream repair request" not in r["request"] and r["fix"] not in r["request"] for r in rows
    )


def test_preview_uses_historical_notices_and_hashes_only_public_view(tmp_path, monkeypatch):
    import json

    task = _inputs()[0]
    task["starter_files"]["LICENSE.rst"] = b"historical terms"
    task["starter_modes"]["LICENSE.rst"] = "100644"
    view = h5_validation.public_task(task, "Restore missing values.", "core")
    tid = task["task_id"]
    root = lg3_h_v5._tree_root(view["starter_files"], view["starter_modes"])
    record = dict(tier="core", public_id=key("h5-public", [tid, root, view["prompt"]]))
    path = tmp_path / "public.json"
    path.write_text(json.dumps({tid: record}))
    spec = dict(task_id=tid, fix="a" * 40, request="Restore missing values.")
    monkeypatch.setattr(h5_validation, "catalog", lambda: [spec])
    monkeypatch.setattr(lg3_h_v5.study, "hydrate", lambda s: task)
    lg3_h_v5.export_public(tmp_path / "preview", path)
    preview = tmp_path / "preview" / tid
    assert (preview / "LICENSE.rst").read_bytes() == b"historical terms"
    assert (preview / "TASK.md").read_text().strip() == view["prompt"]
    assert not (preview / "source/tests").exists()
    spec["request"] = "Another request"
    with pytest.raises(Reject, match="public package drift"):
        lg3_h_v5.export_public(tmp_path / "changed", path)


def test_published_preview_recovers_ten_pinned_public_views(tmp_path):
    from experiments.full_application_rl.v13.local_generation import sources

    if any(not sources.repo(r["origin"]).exists() for r in h5_validation.catalog()):
        pytest.skip("requires local H preview histories")
    lg3_h_v5.export_public(tmp_path)
    tickets = list(tmp_path.glob("*/TASK.md"))
    assert len(tickets) == 10
    assert sum("1200 seconds" in f.read_text() for f in tickets) == 4
    for ticket in tickets:
        text = ticket.read_text()
        assert "Upstream repair request" not in text and "test_h5" not in text
        assert list(ticket.parent.glob("LICENSE*"))
        assert not list(ticket.parent.rglob("test_*.py"))


def test_review_text_gets_new_public_identity_without_grade(tmp_path):
    from experiments.full_application_rl.v13.local_generation import sources

    if any(not sources.repo(r["origin"]).exists() for r in h5_validation.catalog()):
        pytest.skip("requires local H preview histories")
    lg3_h_v5.export_public(tmp_path / "frozen")
    lg3_h_v5.export_public(tmp_path / "review", review=True)
    report = lg3_h_v5._json(tmp_path / "review" / "review.json")
    assert report["state"] == "ungraded"
    assert len(report["candidates"]) == 3
    for tid, item in report["candidates"].items():
        assert set(item) == {"origin", "public_id"}
        base = tmp_path / "frozen" / tid
        changed = tmp_path / "review" / tid
        text = (changed / "TASK.md").read_text()
        assert lg3_h_v5._CLARIFICATIONS[item["origin"]] in text
        assert text != (base / "TASK.md").read_text()
        for path in (base / "source").rglob("*.py"):
            assert path.read_bytes() == (changed / path.relative_to(base)).read_bytes()


def test_profile_coordinator_preserves_serial_and_parallel_order(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    datasets = {
        "a": [
            dict(origin="a", candidate_index=1, rejection="held"),
            dict(origin="a", candidate_index=3, rejection="held"),
        ],
        "b": [dict(origin="b", candidate_index=2, rejection="no witness")],
    }
    monkeypatch.setattr(lg3_h_profile, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(lg3_h_profile.sources, "H_SOURCE_POOL", [{"origin": o} for o in datasets])
    monkeypatch.setattr(lg3_h_profile.discovery, "load_index", lambda path: datasets)
    monkeypatch.setattr(lg3_h_profile, "_worker", lambda spec, rows, fetch: rows)
    first = lg3_h_profile.generate(None, tmp_path / "first", 1)
    second = lg3_h_profile.generate(None, tmp_path / "second", 2)
    resumed = lg3_h_profile.generate(None, tmp_path / "second", 1)
    assert resumed["resumed_projects"] == 2
    assert first["prefixes"] == second["prefixes"] == resumed["prefixes"]
    assert first["stream"] == second["stream"] == resumed["stream"]
    assert first["prefixes"]["3"]["attempts"] == 3
