"""S4 uses synthetic Git objects and a fake V12 boundary. Never import a fixture."""

import json
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing, contextmanager

import pytest

from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import Reject, digest
from experiments.full_application_rl.v13.local_generation_v3 import h7_sources as h7
from tools import lg3_h7_sources as cli


def test_supplemental_pins_are_disjoint_and_locked():
    old = sources.H_SOURCE_POOL + sources.H_FAILED_SOURCE_REGISTRATIONS
    original = json.dumps(old)
    rows = h7.registry()
    assert {r["category"] for r in rows} >= {"stateful_async", "data", "optimization"}
    assert len({r["origin"] for r in rows}) == len(rows) >= 3
    assert all(len(r["license_sha256"]) == 64 for r in rows)
    for change in [
        {"origin": old[0]["origin"].upper()},
        {"origin": old[-1]["origin"]},
        {"revision": old[1]["revision"]},
        {"origin": rows[1]["origin"].upper()},
        {"revision": rows[2]["revision"]},
        {"revision": "HEAD"},
        {"license_sha256": "x" * 64},
        {"license_spdx": "unknown"},
        {"origin": "x/../other"},
        {"roots": ["../escape"]},
    ]:
        with pytest.raises(ValueError):
            h7.validate([dict(rows[0], **change), *rows[1:]])
    assert json.dumps(sources.H_SOURCE_POOL + sources.H_FAILED_SOURCE_REGISTRATIONS) == original


def test_only_changed_test_definitions_are_requested():
    old = b"class TestAPI:\n def test_old(self): pass\n def test_update(self): pass\n"
    new = old.replace(b"test_update(self): pass", b"test_update(self): assert 1")
    new += b"async def test_more(): pass\n"
    assert h7.changed_nodes("tests/smoke.py", old, new) == [
        "tests/smoke.py::TestAPI::test_update",
        "tests/smoke.py::test_more",
    ]
    assert h7.changed_nodes("tests/smoke.py", old, b"\n" + old) == []


NODE = "tests/test_db.py::test_query"


def result(fail=False):
    nodes = [NODE + "[disk]", NODE + "[memory]"]
    return dict(
        exit_code=int(fail),
        collected=nodes,
        passed=nodes[int(fail) :],
        failed=nodes[: int(fail)],
        call_failures=nodes[: int(fail)],
        output="",
    )


def test_complete_reference_and_matching_call_failure_required():
    assert h7.classify([NODE], result(), result(True)) == "native_witness"
    assert h7.classify([NODE], result(), result()) == "starter_passed"
    assert h7.classify([NODE], result(True), result(True)) == "reference_failed"
    for bad in [
        dict(result(True), exit_code=2),
        dict(result(True), call_failures=[]),
        dict(result(True), passed=[]),
        dict(result(True), collected=[NODE]),
        dict(result(True), output="ModuleNotFoundError: no such package"),
        dict(result(True), output="async def function and no async plugin installed"),
        dict(result(True), failed=[NODE + "[disk]"] * 2),
    ]:
        assert h7.classify([NODE], result(), bad) != "native_witness"
    for bad in [
        dict(result(), collected=[]),
        dict(result(), passed=[]),
        dict(result(), collected=result()["collected"] * 2),
    ]:
        assert h7.classify([NODE], bad, result(True)) != "native_witness"
    assert h7.classify([NODE, "tests/test_db.py::test_missing"], result(), result(True)) != (
        "native_witness"
    )


@pytest.fixture(scope="module")
def fixture_repo(tmp_path_factory):
    """Build a bare linear history, without a checkout, branch or index."""
    repo = tmp_path_factory.mktemp("h7") / "fixture.git"
    env = dict(
        os.environ,
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="Fixture",
        GIT_COMMITTER_NAME="Fixture",
        GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_EMAIL="test@example.invalid",
    )

    def git(*args, data=b""):
        return (
            subprocess.check_output(["git", "--git-dir", str(repo), *args], input=data, env=env)
            .decode()
            .strip()
        )

    def blob(data):
        return "100644 blob " + git("hash-object", "-w", "--stdin", data=data)

    def tree(**files):
        entries = "".join(f"{v}\t{k}\n" for k, v in files.items())
        return git("mktree", data=entries.encode())

    git("init", "--bare", "--template=")
    origin = "sample/store"
    git("remote", "add", "origin", f"https://github.com/{origin}.git")
    license_text = b"Copyright (c) Fixture\n\nPermission is synthetic"
    commits = []
    for i in range(8):
        source = tree(**{"db.py": blob(f"x = {i}\n".encode())})
        tests = tree(**{"test_db.py": blob(f"def test_query(): assert x == {i}\n".encode())})
        root = tree(
            LICENSE=blob(license_text), src="040000 tree " + source, tests="040000 tree " + tests
        )
        parent = ["-p", commits[-1]] if commits else []
        commits.append(git("commit-tree", root, *parent, "-m", "Update"))
    return repo, commits, origin, license_text


@pytest.fixture
def project(fixture_repo, tmp_path, monkeypatch):
    original, commits, origin, license_text = fixture_repo
    repo = shutil.copytree(original, tmp_path / "fixture.git")
    monkeypatch.setattr(cli, "_space", lambda _: None)
    spec = dict(
        h7.registry()[0],
        origin=origin,
        revision=commits[-1],
        roots=["src"],
        license_sha256=digest(license_text),
    )
    monkeypatch.setattr(h7, "registry", lambda: [spec])
    monkeypatch.setattr(h7, "MIT_TERMS", digest(b"Permission is synthetic"))
    monkeypatch.setattr(cli.sandbox, "image_id", lambda: "sha256:" + "3" * 64)

    @contextmanager
    def fetch(row, output):
        assert row == spec
        yield repo

    monkeypatch.setattr(cli, "fetch", fetch)
    return tmp_path / "out", spec, commits, repo


@pytest.mark.parametrize("drift", ["license", "terms", "origin", "graft"])
def test_bad_registration_retained_without_dispatch(project, drift, monkeypatch):
    output, spec, _, repo = project
    if drift == "license":
        spec["license_sha256"] = "1" * 64
    elif drift == "terms":
        monkeypatch.setattr(h7, "MIT_TERMS", "0" * 64)
    elif drift == "origin":
        spec["origin"] = "wrong/owner"
    else:
        (repo / "info").mkdir(exist_ok=True)
        (repo / "info/grafts").write_bytes(b"")
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **kw: pytest.fail("unexpected run"))
    cli.prepare(output)
    report = cli.run(output)
    assert report["projects"][0]["state"] == "registration_failed"
    assert report["projects"][0]["reason"]
    assert report["attempted"] == report["native_witnesses"] == 0


def test_frozen_queue_reconstruction_no_refill_and_offline_replay(project, monkeypatch):
    output, spec, commits, _ = project
    calls = []

    def run(files, script, args, timeout):
        calls.append(files)
        assert NODE in args
        if len(calls) == 1:
            raise cli.sandbox.InfrastructureError("worker unavailable")
        expected = files["tests/test_db.py"].split()[-1]
        failed = files["src/db.py"].split()[-1] != expected
        return "H5OUTPUT" + json.dumps(result(failed))

    monkeypatch.setattr(cli.sandbox, "run", run)
    cli.prepare(output)
    assert not calls
    with pytest.raises((Reject, FileExistsError)):
        cli.prepare(output)
    with pytest.raises(Reject):
        cli.replay(output)
    monkeypatch.setattr(cli, "fetch", lambda *a: pytest.fail("unexpected network"))
    report = cli.run(output)
    record = report["projects"][0]
    assert record["origin"] == spec["origin"]
    assert record["candidates"] == 7 and record["selected"] == 5
    assert report["attempted"] == 5 and report["native_witnesses"] == 4
    assert report["admitted"] == 0
    assert [r["fix"] for r in record["cases"]] == list(reversed(commits[-5:]))
    assert record["cases"][0]["state"] == "reference_unavailable"
    assert calls[1]["src/db.py"] == b"x = 6\n" and calls[2]["src/db.py"] == b"x = 5\n"
    assert calls[1]["tests/test_db.py"] == calls[2]["tests/test_db.py"]
    assert len(calls) == 9
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **kw: pytest.fail("duplicate"))
    assert cli.replay(output) == report == json.loads((output / "report.json").read_bytes())
    with pytest.raises(Reject):
        cli.run(output)
    with pytest.raises(Reject):
        cli.replay(output, "0" * 64)
    spec["revision"] = commits[0]
    with pytest.raises(Reject):
        cli.replay(output)


@pytest.mark.parametrize("table", ["blobs", "plan", "jobs", "export"])
def test_damaged_evidence_is_rejected(project, monkeypatch, table):
    output, *_ = project
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **kw: "H5OUTPUT" + json.dumps(result()))
    cli.prepare(output)
    cli.run(output)
    if table == "export":
        (output / "report.json").write_bytes(b"{}")
    else:
        with closing(sqlite3.connect(output / "jobs.sqlite")) as db, db:
            db.execute(f"UPDATE {table} SET body=x'00'")
    with pytest.raises(Reject):
        cli.replay(output)


def test_inaccessible_registration_and_missing_dependency_are_retained(project, monkeypatch):
    output, spec, _, repo = project
    unavailable = dict(spec, origin="example/unavailable", revision="1" * 40)
    monkeypatch.setattr(h7, "registry", lambda: [unavailable, spec])

    @contextmanager
    def fetch(row, folder):
        if row == unavailable:
            raise OSError("network unavailable")
        yield repo

    monkeypatch.setattr(cli, "fetch", fetch)
    error = dict(result(), output="ModuleNotFoundError: No module named 'pkg'", exit_code=2)
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **k: "H5OUTPUT" + json.dumps(error))
    cli.prepare(output)
    report = cli.run(output)
    assert len(report["projects"]) == 2
    assert report["projects"][0]["state"] == "registration_failed"
    assert report["projects"][0]["reason"]
    assert report["attempted"] == 5 and report["native_witnesses"] == 0
    assert all(c["state"].startswith("reference_") for c in report["projects"][1]["cases"])
    assert cli.replay(output) == report


def test_shared_history_is_not_an_independent_source(project, monkeypatch):
    output, spec, commits, repo = project
    sibling = dict(spec, origin="example/alias", revision=commits[-2])
    monkeypatch.setattr(h7, "registry", lambda: [spec, sibling])

    @contextmanager
    def fetch(row, folder):
        subprocess.run(
            [
                "git",
                "--git-dir",
                str(repo),
                "remote",
                "set-url",
                "origin",
                f"https://github.com/{row['origin']}.git",
            ],
            check=True,
        )
        yield repo

    monkeypatch.setattr(cli, "fetch", fetch)
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **k: "H5OUTPUT" + json.dumps(result()))
    cli.prepare(output)
    report = cli.run(output)
    assert len(report["projects"]) == 2 and report["attempted"] == 5
    second = report["projects"][1]
    assert second["state"] == "registration_failed"
    assert "ancestry" in second["reason"].lower()
    assert cli.replay(output) == report


def test_shared_history_rejected_even_if_origin_and_head_differ():
    shared = "a" * 40
    h7.check_ancestry([shared, "b" * 40], {"c" * 40})
    with pytest.raises(Reject, match="overlapping"):
        h7.check_ancestry([shared, "b" * 40], {shared})
    with pytest.raises(Reject, match="overlapping"):
        h7.check_ancestry([sources.H_SOURCE_POOL[0]["revision"]], set())


def test_disconnected_commit_cannot_enter_proof(project):
    _, spec, _, repo = project
    blobs = {}
    record = h7.mine(repo, spec, blobs)
    record["commits"].pop(1)
    with pytest.raises(Reject, match="unbound"):
        list(h7.restore(spec, record, blobs))


def test_inaccessible_origin_is_retained(project, monkeypatch):
    output, *_ = project

    def unavailable(*_):
        raise OSError("no network")

    monkeypatch.setattr(cli, "fetch", unavailable)
    cli.prepare(output)
    result = cli.run(output)
    assert result["projects"][0]["state"] == "registration_failed"
    assert result["attempted"] == result["registered"] == 0
    assert cli.replay(output) == result


@pytest.mark.parametrize("path", ["-k/tests/test_a.py", "@args/tests/test_b.py", "tests/[x].py"])
def test_test_paths_cannot_be_interpreted_as_pytest_options_or_parameters(path):
    with pytest.raises(Reject, match="test path"):
        h7._roles(h7.registry()[0], [path])


def test_old_pin_as_a_parent_at_the_shallow_boundary_is_still_a_duplicate():
    old = sources.H_FAILED_SOURCE_REGISTRATIONS[0]["revision"]
    raw = f"tree {'2' * 40}\nparent {old}\n\nfixture\n".encode()
    pin = h7._oid("commit", raw)
    with pytest.raises(Reject, match="ancestry"):
        h7._graph({"revision": pin}, [[pin, digest(raw)]], {digest(raw): raw})


def test_frozen_rollback_rechecks_parent_and_full_git_tree(project):
    _, spec, commits, repo = project
    blobs = {}
    evidence = h7.mine(repo, spec, blobs)
    pair = evidence["candidates"][0]
    pair["parent"] = commits[-3]
    with pytest.raises(Reject, match="parent"):
        list(h7.restore(spec, evidence, blobs))
    pair["parent"] = commits[-2]
    snapshots = evidence["snapshots"]
    snapshots[pair["parent"]][0][1] = "100755"
    with pytest.raises(Reject, match="tree"):
        list(h7.restore(spec, evidence, blobs))


def test_reference_control_keeps_dependency_loss_and_syntax_errors_separate():
    for label in ("SyntaxError", "IndentationError", "ModuleNotFoundError"):
        bad = dict(result(True), output=label + ": at import")
        assert h7.classify([NODE], result(), bad) == "starter_environment"
    missing = dict(result(), output="ModuleNotFoundError: dep", exit_code=2)
    assert h7.classify([NODE], missing, None) == "reference_environment"


def test_corrupt_blob_missing_at_replay_is_a_controlled_rejection(project, monkeypatch):
    output, *_ = project
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **kw: "H5OUTPUT" + json.dumps(result()))
    cli.prepare(output)
    cli.run(output)
    with closing(sqlite3.connect(output / "jobs.sqlite")) as db, db:
        db.execute("DELETE FROM blobs WHERE rowid=1")
    with pytest.raises(Reject, match="input"):
        cli.replay(output)


def test_variant_edits_are_not_mechanisms(project, monkeypatch):
    output, *_ = project
    monkeypatch.setattr(cli.sandbox, "run", lambda *a, **kw: "H5OUTPUT" + json.dumps(result()))
    cli.prepare(output)
    report = cli.run(output)
    assert report["exact_edits"] == report["distinct_starters"] == 5
    assert report["normalized_edits"] == 1
    assert report["verified_mechanisms"] == report["verified_features"] == 0
    assert report["by_capability"] == {project[1]["category"]: 0}
    assert report["projects"][0]["visited"] == 8
    assert report["projects"][0]["recipe"]["flags"] == cli.FLAGS


def test_space_check_is_specific_to_small_supplemental_queue(monkeypatch, tmp_path):
    from types import SimpleNamespace

    free = SimpleNamespace(free=256 << 20)
    monkeypatch.setattr(cli.shutil, "disk_usage", lambda _: free)
    cli._space(tmp_path)
    free.free -= 1
    with pytest.raises(Reject, match="low disk"):
        cli.prepare(tmp_path)
    assert not (tmp_path / "jobs.sqlite").exists()
