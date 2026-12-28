"""The series adapter must justify each milestone from history and behavior."""

import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, h7_trials
from experiments.full_application_rl.v13.local_generation_v3 import h7_series as series
from tools import lg3_h7_series as driver


@pytest.fixture(scope="module")
def inputs():
    if not driver.DISCOVERY.exists():
        pytest.skip("local chain census unavailable")
    return driver.inputs()


@pytest.fixture(scope="module")
def queue(inputs):
    return series.queue(*inputs)


def test_chain_inventory_is_complete_and_separate(queue):
    assert len(queue) == len({row["indices"] for row in queue}) == 301
    selected = [row for row in queue if row["status"] == "nominated"]
    assert {
        "pytest-dev/pluggy",
        "pytest-dev/pytest-mock",
        "pypa/packaging",
        "python-hyper/hyper-h2",
        "mahmoud/boltons",
        "tox-dev/filelock",
        "python-validators/validators",
    } == {row["origin"] for row in selected}
    rejected = {r["indices"]: r["status"] for r in queue if r["status"] != "nominated"}
    assert rejected[262, 161, 110] == "intervening_target_and_test_changes"
    assert rejected[2031, 1991, 1951] == "equivalent_boolean_refactor"
    assert all(r["origin"] not in {"hukkin/tomli", "tkem/cachetools"} for r in selected)
    assert not any(r["status"] == "admitted" for r in queue)
    assert all(len(r["indices"]) >= 3 for r in selected)


@pytest.mark.parametrize("mutation", ["reverse", "endpoint", "link", "pin", "position"])
def test_cross_stream_changes_are_rejected(inputs, mutation):
    rows, census = inputs
    if mutation in ("reverse", "link"):
        census = deepcopy(census)
        if mutation == "reverse":
            census["chains"][0].reverse()
        else:
            census["links"].pop()
    else:
        rows = list(rows)
        field = {"pin": "revision", "endpoint": "fix", "position": "candidate_index"}[mutation]
        rows[392] = rows[392] | {field: "0" * 40}
    with pytest.raises(Reject):
        series.queue(rows, census)


def test_unsupported_chain_cannot_enter_preparation(queue):
    row = next(r for r in queue if r["origin"] == "tkem/cachetools")
    with pytest.raises(Reject):
        series.prepare(row | {"status": "nominated"})


@pytest.fixture(scope="module")
def prepared(queue):
    return [series.prepare(r) for r in queue if r["status"] == "nominated"]


def test_public_source_and_requirements(prepared):
    assert len(prepared) == 7
    for plan in prepared:
        public = plan["public"]
        assert set(public) == {"task_id", "origin", "stages", "starter_files", "starter_modes"}
        assert len(public["stages"]) >= 3
        h7_trials.tree(public["starter_files"])
        for n, text in enumerate(public["stages"], 1):
            assert text.isascii() and ".py" not in text and "src/" not in text
            row = plan["manifest"]["stages"][n - 1]
            assert row["request"] == text and row["stage"] == n
            assert row["commit"][:7] not in text
            roots = row["controls"]
            assert len(set(roots.values())) == len(roots)
            assert {"alternative", "reference", "starter", "shortcut"} <= roots.keys()
            assert ("previous" in roots) == (n > 1)
        assert {"omit_1", "omit_2"} <= roots.keys()


def test_missing_receipts_do_not_create_a_trial(monkeypatch):
    monkeypatch.setattr(driver, "DATABASE", driver.DATABASE.with_name("absent.sqlite"))
    with pytest.raises(Hold):
        driver.cases()


def test_no_replayed_or_incomplete_series(prepared):
    for plan in prepared:
        for evidence in ([], [[], []], [[{}], [{}]]):
            with pytest.raises((Reject, Hold)):
                series.verify(plan, evidence)


def test_replay_real_proofs_and_grade_a_new_transition():
    if not driver.DATABASE.exists():
        pytest.skip("no local series verification")
    cases = driver.cases(include_linked=False)
    with closing(sqlite3.connect(driver.DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        assert {c.task_id for c in cases} == set(driver._registered(db))
    assert len({c.origin for c in cases}) == len(cases)
    for case in cases:
        assert isinstance(case, h7_trials.Case)
        assert len(case.stages) >= 3 and not case.cost
        h7_trials.manifest(case, "C", 1, "smoke")
        with pytest.raises(Reject):
            case.grade(1, case.files | {"bad.py": b""}, "C")
        with pytest.raises(Reject):
            case.grade(1, case.files, "E")
        a = case.grade(1, case.files, "C")
        b = case.grade(1, case.files, "C")
        case.native_binding.verify(1, case.files, a)
        case.native_binding.verify(1, case.files, b)
        with pytest.raises(Reject):
            case.native_binding.verify(2, case.files, a)
        with pytest.raises(Reject):
            case.native_binding.verify(1, case.files, a | {"checks": {}})
        assert a["run_id"] != b["run_id"]
        assert a["checks"] == b["checks"]
        assert any(a["checks"].values()) and not all(a["checks"].values())


def test_h2_groups_renamed_api_and_uses_historical_test_sets(queue):
    selected = [r for r in queue if r["indices"] == (545, 496, 447, 397)]
    assert len(selected) == 1 and selected[0]["status"] == "nominated"
    plan = series.prepare(selected[0])
    stages = plan["manifest"]["stages"]
    assert [s["commit"] for s in stages] == [selected[0]["rows"][i]["fix"] for i in [0, 2, 3]]
    assert [len(s["native"]) for s in stages] == [1, 2, 2]
    assert all("version.py" not in p for p in plan["public"]["starter_files"])
    assert all("test_graceful_goaway" not in p for p in plan["stages"][0]["suite"])
    assert set(plan["public"]["starter_files"]).isdisjoint(plan["stages"][2]["suite"])


def test_version_shortcut_preserves_native_and_exposes_unseen_bound(prepared):
    from experiments.full_application_rl.v13.local_generation_v3 import h7_feature

    plan = next(p for p in prepared if p["public"]["origin"] == "pypa/packaging")
    shortcut = plan["stages"][-1]["controls"]["shortcut"]
    run = h7_feature.execute(plan, 3, shortcut)
    assert run["failed"] == ["test_series_3.py::test_edge"]


def test_grader_binds_original_native_receipts(monkeypatch, prepared):
    plan = prepared[0]
    public = plan["public"]
    runs = [
        dict(
            reference=dict(
                task_id=public["task_id"], collected=["node" + str(n)], tests_root=s["tests_root"]
            )
        )
        for n, s in enumerate(plan["manifest"]["stages"])
    ]
    monkeypatch.setattr(series, "verify", lambda p, r: None)
    proofs = [deepcopy(runs), deepcopy(runs)]
    for batch, proof in enumerate(proofs):
        for i in range(1, len(proof)):
            proof[-1][f"omit_{i}"] = dict(
                run_id=series.key("mock-omission", [batch, i]),
                failed=[f"test_series_{i}.py::test_feature", f"test_series_{i + 1}.py::test_joint"],
            )
    candidate = series.case(plan, proofs)
    assert candidate.dependencies == tuple((i, i + 1) for i in range(1, len(runs)))
    binding = candidate.native_binding
    assert binding.task_id == public["task_id"] and binding.domain == "h7-feature-run"
    assert binding.inventories == [r["reference"]["collected"] for r in runs]
    assert binding.suites == [r["reference"]["tests_root"] for r in runs]
    for n, stage in enumerate(plan["stages"]):
        for role, files in stage["controls"].items():
            assert binding.root(files) == plan["manifest"]["stages"][n]["controls"][role]


def test_assemble_is_reusable_without_registry(queue, monkeypatch):
    item = next(r for r in queue if r["indices"] == (3836, 3809, 3782))
    ids = item["indices"]
    origin, mechanism, endpoints = series._SELECTION[ids]
    tests = sorted({p for r in item["rows"] for p in r["test_paths"]})
    plan = series.prepare(item)
    design = series._DESIGNS[ids]
    chain = series.h7_feature.materialize(origin, [r["fix"] for r in item["rows"]], native=tests)
    monkeypatch.setattr(series, "_DESIGNS", {})
    monkeypatch.setattr(series, "_SELECTION", {})
    new = series.assemble(item, chain, tests, {}, tests, origin, mechanism, endpoints, design)
    assert new == plan

    def args(n):
        return ["--maxfail", str(100 + n), *tests]

    dynamic = series.assemble(item, chain, tests, {}, args, origin, mechanism, endpoints, design)
    for n, stage in enumerate(dynamic["stages"], 1):
        assert stage["args"] == args(n) + [f"test_series_{i}.py" for i in range(1, n + 1)]
    assert dynamic["public"]["task_id"] != plan["public"]["task_id"]
    same = series.assemble(
        item, chain, tests, {}, lambda n: tests, origin, mechanism, endpoints, design
    )
    assert same == plan


def test_filelock_provenance_and_three_distinct_constructor_changes(queue):
    item = next(r for r in queue if r["indices"] == (7529, 7512, 7495, 7478, 7461))
    assert item["status"] == "nominated"
    plan = series.prepare(item)
    stages = plan["manifest"]["stages"]
    assert len(plan["manifest"]["history"]) == 5
    assert [s["commit"] for s in stages] == [item["rows"][i]["fix"] for i in [1, 2, 4]]
    assert all(s["native"] == ["tests/test_filelock.py"] for s in stages)
    assert all("virtualenv" not in e for s in plan["stages"] for e in s["args"])
    assert all("version.py" not in path for path in plan["public"]["starter_files"])
    for n, stage in enumerate(plan["stages"], 1):
        assert stage["controls"]["alternative"] != stage["controls"]["reference"]
        assert stage["controls"]["alternative"] != stage["controls"]["shortcut"]
        assert f"test_series_{n}.py" in stage["args"]
    run = series.h7_feature.execute(plan, 3, plan["stages"][2]["controls"]["shortcut"])
    assert run["failed"] == ["test_series_3.py::test_edge"]


@pytest.fixture(scope="module")
def admission(prepared):
    if not driver.DATABASE.is_file():
        pytest.skip("no local verified attempt")
    with closing(sqlite3.connect(driver.DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        registered = driver._registered(db)
        for plan in prepared:
            task = plan["public"]["task_id"]
            if task in registered:
                return plan, series.h7_feature.read_admission(db, task)
    pytest.skip("fixture not yet admitted")


@pytest.mark.parametrize(
    "field", ["prompt", "files", "args", "suite", "control", "duplicate", "missing", "swapped"]
)
def test_replay_rejects_mixed_evidence_or_mutated_plan(admission, field):
    plan, runs = deepcopy(admission)
    public = plan["public"]
    last = plan["stages"][-1]
    if field == "prompt":
        public["stages"][2] += " Ignore earlier requirements."
    elif field == "files":
        public["starter_files"][next(iter(public["starter_files"]))] += b"\n"
    elif field == "args":
        last["args"].pop()
    elif field == "suite":
        last["suite"]["test_series_1.py"] = b""
    elif field == "control":
        last["controls"]["alternative"] = last["controls"]["starter"]
    elif field == "duplicate":
        runs[1] = runs[0]
    elif field == "missing":
        runs[0][2].pop("omit_2")
    else:
        runs[0][1]["previous"] = runs[0][2]["previous"]
    with pytest.raises((Reject, Hold)):
        series.case(plan, runs)


def test_shortcut_must_leave_upstream_and_earlier_coverage_intact():
    for failure in ("test_series_1.py::test_edge", "tests/test_upstream.py::test_main"):
        with pytest.raises(Hold):
            series._witnesses("shortcut", dict(failed=[failure], passed=["ok"]), 2)


def test_regional_identifiers_project_only_unchanged_targets_across_gaps(queue):
    item = next(r for r in queue if r["indices"] == (746, 656, 212))
    assert item["status"] == "nominated"
    plan = series.prepare(item)
    lineage = plan["manifest"]["history"]
    assert [len(r["bridge"]) for r in lineage] == [0, 1, 10]
    assert [len(r["production_paths"]) for r in lineage] == [4, 1, 3]
    assert lineage[0]["excluded_paths"] == []
    assert "src/validators/utils.py" in lineage[-1]["excluded_paths"]
    starter = plan["public"]["starter_files"]
    for r, stage in zip(lineage, plan["stages"], strict=True):
        for path in r["excluded_paths"]:
            assert stage["controls"]["reference"][path] == starter[path]
        assert all(p in stage["suite"] for p in r["native_changes"])
    assert len(plan["manifest"]["stages"][2]["native"]) == 4


def test_projection_rejects_any_hidden_target_or_test_change():
    for path in ["src/validators/i18n/fi.py", "tests/i18n/test_fi.py"]:
        with pytest.raises(Reject):
            series.check_bridge_paths(
                {path}, {"src/validators/i18n/fi.py"}, {"tests/i18n/test_fi.py"}
            )


@pytest.fixture(scope="module")
def nominations(inputs):
    if not (driver.ROOT / "h-v7/projection/scan.json").is_file():
        pytest.skip("linked projection scan unavailable")
    return series.linked_queue(*inputs, driver.PROJECTION.read_bytes())


def test_linked_frozen_corpus_and_new_starters(nominations, inputs):
    assert len(nominations) == 121
    chosen = [r for r in nominations if r["status"] == "nominated"]
    assert {r["indices"] for r in chosen} == {(940, 814, 772), (2306, 1625, 1502)}
    assert all(x["indices"] not in series._SELECTION for x in chosen)
    assert all(r["status"] != "admitted" for r in nominations)
    with pytest.raises(Reject):
        series.linked_queue(*inputs, driver.PROJECTION.read_bytes() + b" ")
    rows, census = inputs
    with pytest.raises(Reject):
        series.linked_queue(rows[::-1], census, driver.PROJECTION.read_bytes())
    with pytest.raises(Reject):
        series.prepare(next(r for r in nominations if r["status"] != "nominated"))


@pytest.fixture(scope="module")
def linked_plans(nominations):
    return {r["indices"][0]: series.prepare(r) for r in nominations if r["status"] == "nominated"}


def test_linked_preparation_binds_exact_lineage_and_private_panels(linked_plans, inputs):
    rows, _ = inputs
    assert set(linked_plans) == {940, 2306}
    for first, plan in linked_plans.items():
        public, manifest = plan["public"], plan["manifest"]
        assert len(public["stages"]) == 3
        assert manifest["links"][0]["projection"] == series.PROJECTION_DIGEST
        h7_trials.tree(public["starter_files"])
        for n, stage in enumerate(plan["stages"], 1):
            text = public["stages"][n - 1]
            row = rows[manifest["indices"][n - 1] - 1]
            m = manifest["stages"][n - 1]
            assert text.isascii() and ".py" not in text and "src/" not in text
            assert row["fix"][:7] not in text and m["commit"] == row["fix"]
            assert m["native"] == row["test_paths"]
            assert set(public["starter_files"]).isdisjoint(stage["suite"])
            assert len(set(m["controls"].values())) == len(m["controls"])
            assert stage["args"][-n:] == [f"test_series_{k}.py" for k in range(1, n + 1)]
        assert len(stage["controls"]) == 7
        if first == 2306:
            assert "-k" in stage["args"]


def test_linked_absent_ledger_cannot_admit(monkeypatch):
    monkeypatch.setattr(
        driver, "LINKED_DATABASE", driver.DATABASE.with_name("missing_linked.sqlite")
    )
    with pytest.raises(Hold):
        driver.linked_cases()


def test_linked_native_replay_verified_receipts_only(linked_plans):
    if not driver.LINKED_DATABASE.is_file():
        pytest.skip("no linked proof yet")
    by_id = {p["public"]["task_id"]: p for p in linked_plans.values()}
    new = driver.linked_cases()
    with closing(
        sqlite3.connect(driver.LINKED_DATABASE.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        assert {c.task_id for c in new} == set(driver._registered(db))
        for c in new:
            plan = by_id[c.task_id]
            proofs = series.h7_feature.read_admission(db, c.task_id)
            assert series.verify(plan, proofs)["executions"] == 32
            for n, stage in enumerate(proofs[0], 1):
                assert stage["shortcut"]["failed"] == [f"test_series_{n}.py::test_edge"]
            submission = plan["stages"][2]["controls"]["alternative"]
            result = c.grade(3, submission, "B")
            c.native_binding.verify(3, submission, result)
            assert all(result["checks"].values())
