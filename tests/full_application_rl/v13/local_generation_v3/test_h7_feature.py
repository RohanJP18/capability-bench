"""S2A tests. Read pinned objects as data. Run their Python only through V12."""

from copy import deepcopy

import pytest

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    valid_id,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_feature as feature
from tools import lg3_h7_feature as driver

ORIGIN = "hukkin/tomli"
COMMITS = (
    "0921abf5cea9f937565e37793d5061a128c22ac5",
    "2a2aa62f1bc71b89b74d41dd2ab67b5dd24bc129",
    "12314bde5b89a8bdc32de7403a2a4cf786187bbc",
    "9eb2125ef49071e673d42e383b5221a268665193",
)
NATIVE = ("tests/test_data.py", "tests/test_error.py", "tests/test_misc.py")
WITNESS = "tests/test_data.py::TestData::test_valid"


@pytest.mark.parametrize("commits", [(), COMMITS[:1], COMMITS[:1] * 2, ("HEAD", COMMITS[1])])
def test_reject_invalid_selection_before_reading_objects(commits, monkeypatch):
    monkeypatch.setattr(sources, "_read", lambda spec: pytest.fail("opened the mirror"))
    with pytest.raises(Reject):
        feature.materialize(ORIGIN, commits, native=NATIVE)


@pytest.fixture(scope="module")
def mirror():
    if not sources.repo(ORIGIN).is_dir():
        pytest.skip("local Tomli mirror unavailable")
    return sources.repo(ORIGIN)


@pytest.mark.parametrize("commits", [COMMITS[::-1], COMMITS[::2], (COMMITS[0], "f" * 40)])
def test_no_reverse_jump_or_unpinned_commit(mirror, commits):
    with pytest.raises(Reject):
        feature.materialize(ORIGIN, commits, native=NATIVE)


def test_different_chain_restores_matching_git_objects(mirror):
    chain = feature.materialize(ORIGIN, COMMITS[1:], native=NATIVE)
    assert chain["starter_commit"] == "38297f82cd0ef067f1afd2ffb8dfa73b65c398da"
    assert [s["commit"] for s in chain["stages"]] == list(COMMITS[1:])
    for rev, projection in [
        (chain["starter_commit"], chain["starter_files"]),
        *((s["commit"], s["reference_files"]) for s in chain["stages"]),
    ]:
        assert set(projection) == {
            "src/tomli/" + name for name in ("__init__.py", "_parser.py", "_re.py", "_types.py")
        }
        for path, data in projection.items():
            assert data == sources._git(mirror, "show", rev + ":" + path)
    for stage in chain["stages"]:
        assert stage["native_files"]["tests/test_data.py"] == sources._git(
            mirror, "show", stage["commit"] + ":tests/test_data.py"
        )
        assert stage["native_files"].keys().isdisjoint(chain["starter_files"])
        assert stage["native_files"].keys() >= set(NATIVE)
        assert any(path.endswith(".toml") for path in stage["native_files"])


@pytest.fixture(scope="module")
def plan(mirror):
    if not (sandbox.ROOT / "image.txt").exists():
        pytest.skip("local V12 image not provisioned")
    return feature.prepare()


def test_projection_is_cumulative_and_has_no_paths_or_answers(plan):
    public = plan["public"]
    assert set(public) == {"task_id", "origin", "starter_files", "starter_modes", "stages"}
    assert public["origin"] == ORIGIN and valid_id(public["task_id"])
    assert public["starter_modes"].keys() == public["starter_files"].keys()
    assert [s["stage"] for s in public["stages"]] == [1, 2, 3, 4]
    previous = ""
    for i, stage in enumerate(public["stages"], 1):
        assert stage.keys() == {"stage", "request"}
        prompt = stage["request"]
        assert prompt.startswith(previous) and len(prompt) > len(previous)
        assert prompt.isascii() and ".py" not in prompt and "src/" not in prompt
        assert all(oid[:7] not in prompt for oid in COMMITS)
        assert ("seconds" in prompt) == (i == 4)
        previous = prompt
    assert plan["manifest"]["starter_commit"] == "871f2c1cf33bc451376c225eeff77611cf2dd5a9"
    assert [len(s["bridge"]) for s in plan["manifest"]["stages"]] == [0, 5, 0, 0]


def test_unproven_or_changed_input_cannot_dispatch(plan, monkeypatch):
    monkeypatch.setattr(sandbox, "run", lambda *a, **k: pytest.fail("unexpected execution"))
    monkeypatch.setattr(feature, "prepare", lambda: plan)
    task = plan["public"]
    files = task["starter_files"]
    for stage in (True, 0, -1, 5):
        with pytest.raises(Reject):
            feature.grade(task, stage, files)
    for changes in ({"tests/test_data.py": b""}, {"../x.py": b""}, {next(iter(files)): "bad"}):
        with pytest.raises(Reject):
            feature.grade(task, 1, files | changes)
    with pytest.raises(Reject):
        feature.grade(task, 1, {})
    with pytest.raises(Reject):
        feature.grade(task | {"task_id": "a" * 64}, 1, files)
    monkeypatch.setattr(feature, "DATABASE", feature.DATABASE.with_name("absent.sqlite"))
    with pytest.raises(Hold):
        feature.tasks()
    with pytest.raises(Hold):
        feature.grade(task, 1, files)


@pytest.fixture(scope="module")
def proof(plan):
    return [driver.run_controls(plan) for _ in range(2)]


def test_fresh_native_controls_and_incremental_witnesses(plan, proof):
    summary = feature.verify_pair(plan, proof)
    assert summary["task_id"] == plan["public"]["task_id"]
    assert len(summary["stages"]) == 4
    seen = set()
    for i, runs in enumerate(proof[0], 1):
        assert set(runs) == {"starter", "reference", "alternative", "shortcut"} | (
            {"previous"} if i > 1 else set()
        ) | ({"omit_1", "omit_2", "omit_3"} if i == 4 else set())
        inventory = runs["reference"]["collected"]
        assert WITNESS in inventory and len(inventory) > 10
        assert len({r["tree_root"] for r in runs.values()}) == len(runs)
        for role, run in runs.items():
            assert valid_id(run["run_id"]) and run["run_id"] not in seen
            seen.add(run["run_id"])
            assert run["collected"] == sorted(run["passed"] + run["failed"]) == inventory
            assert run["call_failures"] == run["failed"]
            if role in ("reference", "alternative"):
                assert run["state"] == "passed" and not run["failed"]
            else:
                assert run["state"] == "failed" and run["passed"]
                assert (WITNESS in run["failed"]) == (role != "shortcut")
                assert any(node.startswith(f"test_h7_{i}.py::") for node in run["failed"])
                if role.startswith("omit_"):
                    omitted = role[-1]
                    assert f"test_h7_{omitted}.py::test_feature" in run["failed"]
                    assert "test_h7_4.py::test_feature" in run["passed"]
                elif role != "starter":
                    assert not any(
                        node.startswith(f"test_h7_{j}.py::")
                        for j in range(1, i)
                        for node in run["failed"]
                    )


@pytest.mark.parametrize("change", ["missing", "replay", "moved", "tamper", "skip", "collection"])
def test_proof_rejects_missing_moved_or_incomplete_receipts(plan, proof, change):
    bad = deepcopy(proof[0])
    last = bad[-1]
    run = last["reference"]
    if change == "missing":
        last.pop("shortcut")
    elif change == "replay":
        run["run_id"] = bad[0]["starter"]["run_id"]
    elif change == "moved":
        last["alternative"] = bad[0]["alternative"]
    elif change == "tamper":
        run["tree_root"] = "f" * 64
    elif change == "skip":
        run["passed"].pop()
    else:
        last["starter"]["call_failures"] = []
    with pytest.raises((Hold, Reject)):
        feature.verify(plan, bad)


def test_admitted_tasks_and_grade_use_fresh_docker(plan, proof, monkeypatch):
    monkeypatch.setattr(feature, "load_proof", lambda task_id: proof)
    monkeypatch.setattr(feature, "prepare", lambda: plan)
    (task,) = feature.tasks()
    assert task == plan["public"]
    final = plan["stages"][-1]["controls"]["reference"]
    passed = feature.grade(task, 4, final)
    failed = feature.grade(task, 4, task["starter_files"])
    assert passed["state"] == "passed" and failed["state"] == "failed"
    assert passed["run_id"] != proof[0][-1]["reference"]["run_id"]
    assert failed["run_id"] != proof[0][-1]["starter"]["run_id"]
    assert WITNESS in failed["failed"]
    assert passed["tests_root"] == failed["tests_root"] == proof[0][-1]["starter"]["tests_root"]


def test_pair_requires_consistent_disjoint_receipts(plan, proof):
    with pytest.raises((Reject, Hold)):
        feature.verify_pair(plan, [proof[0], proof[0]])
    with pytest.raises((Reject, Hold)):
        feature.verify_pair(plan, proof[:1])


def test_unrelated_commit_refused_even_with_shared_module(mirror):
    # The later key depth repair is not part of the syntax extension.
    with pytest.raises(Reject):
        feature.materialize(
            ORIGIN, (*COMMITS, "e1fdb94bc998377f1c2545c7cd4f70ff2a3fb4e4"), native=NATIVE
        )


@pytest.mark.parametrize("files", [{"x.py": b""}, {"tests/test_error.py": b""}])
def test_public_boundary_cannot_be_inferred_from_edits(files, plan):
    with pytest.raises(Reject):
        feature.grade(plan["public"], 2, files)


def test_ledger_checks_original_manifest_and_observations():
    """Even a consistent admission summary cannot excuse a lost execution."""
    import sqlite3
    from contextlib import closing

    from experiments.full_application_rl.v13.local_generation_v3 import digest, encode, key

    task_id = key("h7-feature", {"sample": 1})
    proof = [[{"starter": {"run_id": "a"}}], [{"starter": {"run_id": "b"}}]]
    body = encode(proof)
    with closing(sqlite3.connect(":memory:")) as db:
        driver.create_tables(db)
        db.execute("INSERT INTO attempts VALUES(1,?,?,10)", (task_id, encode({"sample": 1})))
        db.execute("INSERT INTO admissions VALUES(?,1,?,?)", (task_id, body, digest(body)))
        for i, (row,) in enumerate(proof, 1):
            db.execute(
                "INSERT INTO runs VALUES(1,?,1,'starter',?,?)",
                (i, row["starter"]["run_id"], encode(row["starter"])),
            )
        db.commit()
        assert feature.read_admission(db, task_id) == proof
        for statement in (
            "DELETE FROM runs WHERE batch = 2",
            "UPDATE runs SET body = X'00' WHERE batch = 1",
            "UPDATE runs SET stage = 2 WHERE batch = 1",
            "UPDATE runs SET run_id = 'other' WHERE batch = 1",
            "UPDATE attempts SET manifest = X'7B7D'",
            "UPDATE admissions SET checksum = 'other'",
        ):
            db.execute(statement)
            with pytest.raises(Reject):
                feature.read_admission(db, task_id)
            db.rollback()


@pytest.mark.parametrize("raw", ["", "H5OUTPUT{}", "H5OUTPUT[]", "H5OUTPUTnot-json"])
def test_unavailable_execution_never_becomes_a_model_failure(plan, monkeypatch, raw):
    monkeypatch.setattr(sandbox, "run", lambda *a, **k: raw)
    with pytest.raises(Hold):
        feature.execute(plan, 1, plan["public"]["starter_files"])


def test_divergent_or_merged_endpoint_is_not_a_chain(mirror, monkeypatch):
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == ORIGIN)
    source = sources._read(spec)
    source.ancestry[COMMITS[2]].append(COMMITS[0])
    monkeypatch.setattr(sources, "_read", lambda spec: source)
    with pytest.raises(Reject, match="linear history"):
        feature.materialize(ORIGIN, COMMITS, native=NATIVE)


def test_unrelated_objective_is_rejected(mirror):
    with pytest.raises(Reject, match="unrelated objective"):
        feature.materialize(ORIGIN, COMMITS, native=NATIVE, objective="TOML 2.0")


def test_missing_image_holds_before_dispatch(plan, monkeypatch):
    def absent():
        raise FileNotFoundError("missing image")

    monkeypatch.setattr(sandbox, "image_id", absent)
    with pytest.raises(Hold, match="image"):
        feature.execute(plan, 1, plan["public"]["starter_files"])


def test_stage_three_allows_another_existing_module(plan):
    source = plan["public"]["starter_files"]
    stage = plan["stages"][2]["controls"]
    changed = {k for k, v in stage["alternative"].items() if source[k] != v}
    reference = {k for k, v in stage["reference"].items() if source[k] != v}
    assert reference < changed <= source.keys()


def test_repeated_production_state_is_not_a_new_milestone(mirror, monkeypatch):
    original = feature._snapshot
    starter = original(
        mirror,
        "871f2c1cf33bc451376c225eeff77611cf2dd5a9",
        next(s for s in sources.H_SOURCE_POOL if s["origin"] == ORIGIN),
        NATIVE,
    )

    def restored(repo, rev, spec, native):
        snapshot = original(repo, rev, spec, native)
        if rev == COMMITS[1]:
            snapshot["files"] = starter["files"]
        return snapshot

    monkeypatch.setattr(feature, "_snapshot", restored)
    with pytest.raises(Reject, match="repeated production"):
        feature.materialize(ORIGIN, COMMITS[:2], native=NATIVE)
