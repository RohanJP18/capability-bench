"""Private H7 h11 development feature. Never dispatch an agent from these tests."""

import ast
import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    h7_feature,
    h7_protocol,
    h7_trials,
    key,
)
from tools import lg3_h7_protocol as cli
from tools import lg3_h7_series as series


@pytest.fixture(scope="module")
def inputs():
    if not series.DISCOVERY.is_file():
        pytest.skip("requires the archived H7 discovery inputs")
    return series.inputs()


@pytest.fixture(scope="module")
def plan(inputs):
    return h7_protocol.prepare(*inputs)


def test_historical_boundaries_and_public_contract(plan, inputs):
    rows, _ = inputs
    public, manifest = plan["public"], plan["manifest"]
    indices = [2190, 2150, 2110, 2070, 2030]
    assert manifest["indices"] == indices
    assert manifest["origin"] == public["origin"] == "python-hyper/h11"
    assert public["task_id"] == key("h7-feature", manifest)
    assert set(public) == {"task_id", "origin", "stages", "starter_files", "starter_modes"}
    assert manifest["starter"] == rows[2189]["parent"]
    assert [len(r["bridge"]) for r in manifest["history"]] == [0, 2, 0, 5, 3]
    for index, actual in zip(indices, manifest["history"], strict=True):
        source = rows[index - 1]
        assert actual["parent"] == source["parent"] and actual["commit"] == source["fix"]
        assert actual["production_paths"] == source["production_paths"]
        assert actual["native_changes"] == source["test_paths"]
    assert [s["commit"] for s in manifest["stages"]] == [
        rows[i - 1]["fix"] for i in (2190, 2110, 2030)
    ]
    assert len(manifest["links"]) == 4 and all(edge["basis"] for edge in manifest["links"])
    assert len(public["starter_files"]) == 10
    h7_trials.tree(public["starter_files"])
    assert all("test" not in p and p.startswith("h11/") for p in public["starter_files"])
    a, b, c = public["stages"]
    assert "validate" in a and "LocalProtocolError" not in a
    assert "LocalProtocolError" in b and "RemoteProtocolError" in b
    assert "next_event" not in a + b and "PAUSED" not in a + b
    for name in ("next_event", "PAUSED", "NEED_DATA", "max_incomplete_event_size", "trailing_data"):
        assert name in c
    for text in public["stages"]:
        assert text.isascii() and ".py" not in text
        assert not any(row["commit"][:7] in text for row in manifest["history"])


def test_reject_changed_stream_and_missing_link(inputs):
    rows, scan = inputs
    edits = list(rows)
    edits[2189] = edits[2189] | {"parent": "0" * 40}
    with pytest.raises(Reject):
        h7_protocol.prepare(edits, scan)
    with pytest.raises(Reject):
        h7_protocol.prepare(rows, scan | {"links": []})


def test_adapter_preserves_upstream_assertions_and_reference_bytes(plan):
    commits = [r["commit"] for r in plan["manifest"]["history"]]
    native = plan["manifest"]["stages"][0]["native"]
    chain = h7_feature.materialize("python-hyper/h11", commits, native=native)
    assert chain["starter_files"] == plan["public"]["starter_files"]

    def bodies(data):
        return [ast.dump(n) for n in ast.parse(data).body if not isinstance(n, ast.ImportFrom)]

    retained = {}
    for i, (stage, endpoint) in enumerate(zip(plan["stages"], [0, 2, 4], strict=True), 1):
        original = chain["stages"][endpoint]
        assert stage["controls"]["reference"] == original["reference_files"]
        for path in native:
            assert bodies(stage["suite"][path]) == bodies(original["native_files"][path])
        assert not stage["suite"].keys() & plan["public"]["starter_files"].keys()
        assert retained.items() <= stage["suite"].items()
        path = f"test_series_{i}.py"
        retained[path] = stage["suite"][path]
        assert set(
            n.name
            for n in ast.parse(retained[path]).body
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
        ) == {"test_feature", "test_edge", "test_joint"}
        controls = stage["controls"]
        assert len({h7_trials.tree(files) for files in controls.values()}) == len(controls)
        assert controls["starter"] == chain["starter_files"]
        if i > 1:
            assert controls["previous"] == plan["stages"][i - 2]["controls"]["reference"]
    assert {"omit_1", "omit_2", "shortcut"} <= controls.keys()


def test_unverified_or_interrupted_build_cannot_supply_a_case(tmp_path, monkeypatch, plan):
    ledger = tmp_path / "protocol" / "proof.sqlite"
    monkeypatch.setattr(cli, "DATABASE", ledger)
    with pytest.raises(Hold):
        cli.cases()
    assert not ledger.exists()
    monkeypatch.setattr(cli, "prepare", lambda: plan)

    def unavailable(*args):
        raise Hold("offline guest unavailable")

    monkeypatch.setattr(h7_feature, "execute", unavailable)
    with pytest.raises(Hold):
        cli.build()
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute("SELECT count(*) FROM admissions").fetchone() == (0,)
        assert db.execute("SELECT reason FROM holds").fetchone()[0].endswith("guest unavailable")
    with pytest.raises(Hold):
        cli.cases()


@pytest.fixture(scope="module")
def proofs(plan):
    if not cli.DATABASE.is_file():
        pytest.skip("requires local protocol proof")
    with closing(sqlite3.connect(cli.DATABASE.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return h7_feature.read_admission(db, plan["public"]["task_id"])


def test_both_passes_isolate_real_behavior_and_reject_shortcuts(plan, proofs):
    report = h7_protocol.verify(plan, proofs)
    assert report["executions"] == 32
    assert len({v["started_ns"] for p in proofs for stage in p for v in stage.values()}) == 32
    for proof in proofs:
        for i, runs in enumerate(proof, 1):
            native = [n for n in runs["reference"]["collected"] if n.startswith("h11/tests/")]
            assert len(native) >= 45
            assert runs["reference"]["failed"] == runs["alternative"]["failed"] == []
            assert runs["shortcut"]["failed"] == [f"test_series_{i}.py::test_edge"]
            assert (
                "h11/tests/test_receivebuffer.py::test_receivebuffer" in runs["starter"]["passed"]
            )
        for n in (1, 2):
            failed = proof[-1][f"omit_{n}"]["failed"]
            assert f"test_series_{n}.py::test_feature" in failed
            assert "test_series_3.py::test_feature" not in failed
            assert "test_series_3.py::test_joint" in failed
    with pytest.raises(Reject):
        h7_protocol.verify(plan, [proofs[0], proofs[0]])
    changed = deepcopy(proofs)
    run = changed[1][0]["reference"]
    run["started_ns"] = proofs[0][0]["reference"]["started_ns"]
    run["run_id"] = key("h7-feature-run", {k: v for k, v in run.items() if k != "run_id"})
    with pytest.raises(Reject):
        h7_protocol.verify(plan, changed)


def test_case_replays_without_dispatch_and_binds_both_arms(plan, proofs, monkeypatch):
    monkeypatch.setattr(h7_feature, "execute", lambda *args: pytest.fail("unexpected dispatch"))
    (case,) = cli.cases()
    assert isinstance(case, h7_trials.Case)
    assert case.native_binding.domain == "h7-feature-run"
    for arm in ("B", "C"):
        assert h7_trials.manifest(case, arm, 1, "smoke")["task"] == plan["public"]["task_id"]
    with pytest.raises(Reject):
        case.grade(1, case.files, "B")
    for i, runs in enumerate(proofs[0], 1):
        for role, raw in runs.items():
            files = plan["stages"][i - 1]["controls"][role]
            monkeypatch.setattr(h7_feature, "execute", lambda *args, r=raw: r)
            grade = case.grade(i, files, "C")
            case.native_binding.verify(i, files, grade)
            if i == 3:
                assert case.grade(i, files, "B") == grade
            with pytest.raises(Reject):
                case.native_binding.verify(i, files, grade | {"checks": {}})


def test_reject_consistently_missing_native_check(plan, proofs):
    incomplete = deepcopy(proofs)
    node = "h11/tests/test_connection.py::test_protocol_switch"
    for batch in incomplete:
        for run in batch[-1].values():
            for field in ("collected", "passed", "failed", "call_failures"):
                if node in run[field]:
                    run[field].remove(node)
            run["run_id"] = key("h7-feature-run", {k: v for k, v in run.items() if k != "run_id"})
    with pytest.raises(Reject, match="inventory"):
        h7_protocol.verify(plan, incomplete)


def test_damaged_ledger_or_second_build_never_dispatch(tmp_path, proofs, monkeypatch):
    copied = tmp_path / "proof.sqlite"
    with cli._open(cli.DATABASE) as source, closing(sqlite3.connect(copied)) as db:
        source.backup(db)
        monkeypatch.setattr(cli, "DATABASE", copied)
        monkeypatch.setattr(h7_feature, "execute", lambda *args: pytest.fail("unexpected dispatch"))
        with pytest.raises(Reject, match="already verified"):
            cli.build()
        with db:
            db.execute("DELETE FROM runs WHERE run_id=?", (proofs[1][-1]["alternative"]["run_id"],))
        with pytest.raises(Reject, match="missing execution"):
            cli.cases()
