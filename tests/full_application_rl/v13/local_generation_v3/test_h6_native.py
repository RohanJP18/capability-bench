"""Keep supplemental project discovery separate from the scored cohort."""

import io
import json
import sqlite3
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, digest, encode
from tools import lg3_h_native as native
from tools import lg3_h_runtime as runtime
from tools import lg3_h_wrapper as wrapper
from tools import lg3_h_wrapper_report as report


def task():
    return dict(
        task_id="a",
        source=dict(
            origin="encode/httpcore",
            production_paths=["a", "b"],
            acceptance_test_paths=["test_a.py"],
            test_paths=["test_a.py"],
        ),
        reference_files={"a": b"A", "b": b"B"},
        starter_files={"a": b"a", "b": b"b"},
        test_support_files={"test_a.py": b"original"},
    )


def test_plugins_are_explicit_and_only_registered_distributions_can_load():
    assert runtime.arguments(task()) == [
        "-p",
        "anyio.pytest_plugin",
        "-p",
        "pytest_trio.plugin",
        "test_a.py",
    ]
    assert set(runtime.PINS) == set(" ".join(runtime.MODULES.values()).split())
    assert all(len(pin["sha256"]) == 64 for pin in runtime.PINS.values())
    assert "pytest" in runtime.MODULES["tox-dev/filelock"].split()
    assert "pytest" not in runtime.MODULES["encode/httpcore"].split()


@pytest.mark.parametrize("filename", ["../outside.py", "/abs.py", "ok.py"])
def test_offline_wheel_integrity(tmp_path, monkeypatch, filename):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as wheel:
        wheel.writestr(filename, b"payload")
    data = raw.getvalue()
    sha = digest(data)
    monkeypatch.setattr(runtime, "PINS", {"package": dict(version="1.0.0", sha256=sha)})
    monkeypatch.setattr(runtime, "MODULES", {"test": "package"})
    path = tmp_path / (sha + ".whl")
    with pytest.raises(Reject, match="missing locked wheel"):
        runtime.prepare(tmp_path, False)
    path.write_bytes(data)
    runtime.prepare(tmp_path, False)
    if filename == "ok.py":
        assert runtime.bundle("test", tmp_path) == {"_property/ok.py": b"payload"}
    else:
        with pytest.raises(Reject, match="unsafe wheel"):
            runtime.bundle("test", tmp_path)
    path.write_bytes(b"changed")
    with pytest.raises(Reject, match="changed wheel"):
        runtime.bundle("test", tmp_path)


def test_version_uses_the_parent_and_never_the_repair(monkeypatch, tmp_path):
    row = dict(origin="tox-dev/filelock", parent="a" * 40, fix="b" * 40)
    monkeypatch.setattr(runtime.history, "_git", lambda *args: b"v2.1.0-9-gbbbbbbbbbbbb")
    with pytest.raises(Reject, match="unsupported parent tag"):
        runtime.version(row, tmp_path)


def test_runtime_cannot_replace_source_or_tests(tmp_path, monkeypatch):
    snapshot = task()
    row = dict(origin=snapshot["source"]["origin"], task_id=snapshot["task_id"])
    for name in ("a", "test_a.py"):
        monkeypatch.setattr(runtime, "bundle", lambda *args, name=name: {name: b"alternate"})
        with pytest.raises(Reject, match="collides"):
            runtime.prepare_task(row, snapshot, tmp_path)
    assert snapshot == task()


def observation(fail=(), name="id"):
    return dict(
        collected=["test_a.py::a", "test_a.py::b"],
        passed=sorted(set(["test_a.py::a", "test_a.py::b"]) - set(fail)),
        failed=list(fail),
        call_failures=list(fail),
        state="failed" if fail else "passed",
        exit_code=int(bool(fail)),
        output="",
        elapsed_ns=5,
        run_id=name,
    )


def test_skip_data_and_no_async_plugin_never_count_as_pass():
    assert (
        native.loss(dict(observation(), output="async def function and no async plugin"))
        == "missing_async_plugin"
    )
    assert native.loss(dict(observation(), passed=[])) == "empty_suite"
    assert native.loss(dict(observation(), exit_code=2)) == "collection_or_execution"
    assert (
        report.classify(
            observation(), [observation(), dict(observation(), passed=["test_a.py::a"])]
        )
        == "coverage_loss"
    )


def test_mismatched_regrades_or_collection_do_not_count_as_solver_failure():
    grade = observation(["test_a.py::a"])
    assert report.classify(observation(), [grade, observation()]) == "inconsistent"
    assert report.classify(observation(), [grade, dict(grade, call_failures=[])]) == "coverage_loss"
    assert report.classify(observation(), [grade, dict(grade, run_id="other")]) == "semantic"
    assert report.classify(observation(), [observation(), observation(name="other")]) == "success"
    assert report.classify(observation(), [grade, {"error": "timeout"}]) == "infrastructure"
    with pytest.raises(Reject, match="two grades"):
        report.classify(observation(), [grade])


def test_resume_and_changed_policy(monkeypatch, tmp_path):
    rows = [
        dict(origin="encode/httpcore", task_id=str(i), candidate_index=i, production_file_count=2)
        for i in range(3)
    ]
    monkeypatch.setattr(native, "_pool", lambda _: (rows, dict(stream="fixed")))
    monkeypatch.setattr(native, "select", lambda rows: rows)
    monkeypatch.setattr(native.runtime, "prepare", lambda *_: None)
    monkeypatch.setattr(native.sandbox, "image_id", lambda: "guest")
    monkeypatch.setattr(native, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(
        native,
        "screen",
        lambda row, _: dict(
            row, state="already_passed", runs={"3": observation(name=row["task_id"])}
        ),
    )
    first = native.run(None, None, tmp_path, 2, False)
    assert first["receipts"] == 3 and first["admitted"] == first["resumed"] == 0
    monkeypatch.setattr(native, "screen", lambda *_: pytest.fail("duplicate"))
    second = native.run(None, None, tmp_path, 1, False)
    assert first["decisions"] == second["decisions"] and second["resumed"] == 3
    monkeypatch.setattr(native.sandbox, "image_id", lambda: "changed")
    with pytest.raises(Reject, match="changed policy"):
        native.run(None, None, tmp_path, 1, False)
    monkeypatch.setattr(native.sandbox, "image_id", lambda: "guest")
    with closing(sqlite3.connect(tmp_path / "jobs.sqlite")) as db:
        db.execute("UPDATE probes SET checksum='bad' WHERE id='0'")
        db.commit()
    with pytest.raises(Reject, match="damaged"):
        native.run(None, None, tmp_path, 1, False)


def test_acceptance_requires_new_run_ids():
    row = dict(origin="o", task_id="x", candidate_index=0)
    raw = encode(dict(row, runs={"3": observation(), "1": observation()}))
    with pytest.raises(Reject, match="duplicate execution"):
        native.check(row, raw, digest(raw), set())


def test_wrapper_episode_does_not_accept_a_different_task(tmp_path):
    with closing(sqlite3.connect(tmp_path / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE jobs(draw INTEGER PRIMARY KEY,plan TEXT,body BLOB)")
        db.executemany(
            "INSERT INTO jobs VALUES(?,?,?)", [(i, "foreign", encode({})) for i in range(5)]
        )
        db.commit()
    with pytest.raises(Reject, match="wrong or unfinished"):
        report.processes(tmp_path, dict(plan_id="plan", draws=5))
    assert wrapper.INDEX == 4419


def test_control_requires_original_submission_tree(monkeypatch, tmp_path):
    monkeypatch.setattr(report.h5_validation, "_tree_root", lambda files, modes: files["root"])
    monkeypatch.setattr(native, "execute", lambda *args: dict(observation(), tree="original"))
    t = {"starter_modes": {}}
    plan = {"plan_id": "x", "environment": "id"}
    report.observe(t, {"root": "original"}, plan, tmp_path, "grade")
    with pytest.raises(Reject, match="unbound grade"):
        report.observe(t, {"root": "replacement"}, plan, tmp_path, "grade")
    record = json.loads((tmp_path / "grade.json").read_text())
    record["run"]["elapsed_ns"] = 77
    (tmp_path / "grade.json").write_text(json.dumps(record))
    with pytest.raises(Reject, match="unbound grade"):
        report.observe(t, {"root": "original"}, plan, tmp_path, "grade")


def test_control_drift_is_visible_even_when_the_failure_count_matches(monkeypatch):
    monkeypatch.setattr(native, "diagnose", lambda *_: "native_witness")
    ref = dict(observation(), tree="healthy", passed=[str(i) for i in range(282)])
    original = dict(observation([str(i) for i in range(24)]), tree="broken")
    repeat = dict(original, failed=[str(i) for i in range(1, 25)])
    initial = dict(reference=ref, starter=original)
    changed = report.controls({}, initial, ref, repeat)
    assert not changed["same_failure_set"] and changed["change_count"] == 2
    extra = dict(original, failed=original["failed"] + ["additional"])
    assert report.controls({}, initial, ref, extra)["starter_failures"] == [24, 25]
    with pytest.raises(Reject, match="changed wrapper evidence"):
        report.controls({}, initial, ref, dict(original, tree="different"))


def test_only_complete_defects_reach_partial_repairs(monkeypatch, tmp_path):
    snapshot = task()
    row = dict(task_id="a", candidate_index=1, origin="encode/httpcore")
    monkeypatch.setattr(native.h5_discovery, "hydrate", lambda _: snapshot)
    monkeypatch.setattr(native.runtime, "prepare_task", lambda *_: (snapshot, "env"))
    observations = []

    def execute(task, files, environment):
        observations.append(files)
        return observation([] if files == task["reference_files"] else ["test_a.py::a"])

    monkeypatch.setattr(native, "execute", execute)
    result = native.screen(row, tmp_path)
    assert result["state"] == "shared_only"
    assert observations == [
        snapshot["reference_files"],
        snapshot["starter_files"],
        {"a": b"A", "b": b"b"},
        {"a": b"a", "b": b"B"},
    ]
    monkeypatch.setattr(native, "execute", lambda *_: dict(observation(), exit_code=2))
    result = native.screen(row, tmp_path)
    assert result["state"] == "reference_collection_or_execution"
    assert set(result["runs"]) == {"3"}


def test_changed_test_data_alters_decisions_but_not_elapsed_time():
    row = dict(state="reference_failed", task_id="id", runs={"3": observation()})
    initial = native.decisions([row])
    row["runs"]["3"].update(elapsed_ns=9000, output="noisy", run_id="new")
    assert native.decisions([row]) == initial
    row["runs"]["3"]["passed"] = ["other"]
    assert native.decisions([row]) != initial


def test_paired_interfaces_require_one_complete_copy_per_path():
    from tools import lg3_h_layers as layers

    paths = ["p/_async/io.py", "p/_async/transport.py", "p/_sync/transport.py", "p/_sync/io.py"]
    assert layers.paired(paths) == ((paths[3], paths[0]), (paths[2], paths[1]))
    assert not layers.paired(paths[:-1] + ["p/_sync/else.py"])
    assert not layers.paired(paths[:-1] + [paths[0]])
    assert not layers.paired([p.replace("_sync", "_sync_extra") for p in paths])
    assert not layers.paired(["_async/" + p for p in paths])


def test_paired_variants_preserve_endpoints_and_change_both_interfaces():
    from tools import lg3_h_layers as layers

    paths = [
        f"p/_{mode}/{layer}.py"
        for mode in ("sync", "async")
        for layer in ("connection", "pool", "protocol")
    ]
    start = {p: b"broken" for p in paths}
    end = {p: b"fixed" for p in paths}
    t = dict(source=dict(production_paths=paths), starter_files=start, reference_files=end)
    units, trees = layers.variants({}, t)
    assert len(units) == 3 and len(trees) == 8
    assert trees[0] == start and trees[7] == end
    for mask, tree in enumerate(trees):
        assert sum(v == b"fixed" for v in tree.values()) == 2 * mask.bit_count()
        assert all(tree[a] == tree[b] for a, b in units)
    with pytest.raises(Reject, match="history changed"):
        layers.variants({}, dict(t, reference_files={**end, "unknown": b"new"}))


def test_contract_review_distinguishes_a_regression_from_the_original_issue():
    initial = dict(passed=["old", "sometimes"], failed=["broken"])
    repeat = dict(passed=["old"], failed=["broken", "sometimes"])
    review = report.failure_review(initial, repeat, [["old", "sometimes"], ["old", "sometimes"]])
    assert review["common_regressions"] == 1
    assert review["stable_starter_failures"] == 1
    assert review["cleared_all_stable_failures"] == 2 and review["needs_contract_review"]
    intact = report.failure_review(initial, repeat, [[], ["broken"]])
    assert intact["common_regressions"] == 0 and not intact["needs_contract_review"]
    partial = report.failure_review(initial, repeat, [None, ["old"]])
    assert partial["common_regressions"] is None and partial["reviewed_submissions"] == 1
