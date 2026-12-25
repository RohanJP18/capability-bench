import shutil
import sqlite3

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, key
from experiments.full_application_rl.v13.local_generation_v3.assembly import (
    reuse_population,
    reuse_predictions,
    reuse_workload,
)
from experiments.full_application_rl.v13.local_generation_v3.evidence import (
    Ledger,
    budget,
    recompute_reuse_aggregate,
    replay,
)

MIB = 1024 * 1024


def _id(value):
    return key("fixture", value)


def _binding():
    return {
        "study": _id("study"),
        "producer": _id("producer"),
        "catalogue": _id("catalogue"),
        "grants": _id("grants"),
        "roles": _id("roles"),
        "parent": "0" * 64,
        "phase": "intake",
        "lane": "train",
        "actor": _id("actor"),
        "permit": _id("permit"),
    }


def _request():
    return {
        "kind": "baseline",
        "subject": _id("subject"),
        "nonce": "a" * 32,
        "parents": [],
        "salt": _id("salt"),
    }


def _reuse_phase_input(phase):
    task = _id(f"reuse-task-{phase}")
    rows = [
        {
            "task": task,
            "family": "example/package",
            "role": "train",
            "prior": False,
            "disposition": "eligible",
            "ticket": "normalize labels",
            "starter": {"pkg.py": "def normalize(value):\n    return value\n"},
            "repair": {"pkg.py": "def normalize(value):\n    return value.strip().lower()\n"},
        }
    ]
    joined = {
        "mapping": [
            [
                task,
                _id(f"projection-{phase}"),
                _id(f"lineage-{phase}"),
                _id(f"component-{phase}"),
                [],
                "train",
                True,
            ]
        ]
    }
    views = [_id("reuse-view-incident"), _id("reuse-view-full")]
    query = {
        "task_id": task,
        "role": "train",
        "family": rows[0]["family"],
        "lineage": joined["mapping"][0][2],
        "ticket": rows[0]["ticket"],
        "starter": rows[0]["starter"],
        "source_id": _id(f"source-{phase}"),
        "selector_digest": _id(f"selector-{phase}"),
        "environment_digest": _id(f"environment-{phase}"),
    }
    proposals = []
    for mode in ("primary", "comparison"):
        for view in views:
            proposals.extend(reuse_predictions(phase, mode, view, [query], {task: []})["proposals"])
    return {
        "phase": phase,
        "rows": rows,
        "joined": joined,
        "selected": None,
        "views": views,
        "proposals": proposals,
    }


def test_bounds():
    shares = [8 * MIB] * 15
    assert budget(shares, 0) == 120 * MIB
    with pytest.raises(Reject):
        budget(shares[:-1], 0)
    with pytest.raises(Reject):
        budget([True] + shares[1:], 0)
    with pytest.raises(Hold):
        budget([1024 * MIB] * 15, 0)


def test_cold_reuse_aggregate_rebuilds_exact_7a_7b_source_rows_and_proposals():
    phases = [_reuse_phase_input("7a"), _reuse_phase_input("7b")]

    rebuilt = recompute_reuse_aggregate(phases)

    assert rebuilt["counts"] == {
        "queries": 4,
        "donor_pairs": 0,
        "logical_proposals": 64,
        "unique_grade_keys": 48,
        "physical_receipts": 96,
    }
    for phase, item in zip(("7a", "7b"), phases, strict=True):
        population = reuse_population(
            item["rows"], item["joined"], phase, item["views"], item["selected"]
        )
        workload = reuse_workload(population, item["proposals"])
        assert rebuilt["checks"][phase] == {
            "query_population_root": key(
                "reuse-query-populations",
                [
                    phase,
                    population["populations"]["primary"],
                    population["populations"]["comparison"],
                    key(
                        "reuse-phase-source-evidence",
                        [item["rows"], item["joined"], item["selected"], item["views"]],
                    ),
                ],
            ),
            "workload_root": workload["roster_root"],
            "proposal_root": workload["proposal_root"],
            "grade_key_root": workload["grade_key_root"],
        }
    assert recompute_reuse_aggregate(phases, rebuilt) == rebuilt


@pytest.mark.parametrize("tamper", ["changed_source_row", "missing_source_row", "changed_proposal"])
def test_cold_reuse_aggregate_rejects_changed_or_missing_raw_phase_evidence(tamper):
    phases = [_reuse_phase_input("7a"), _reuse_phase_input("7b")]
    declared = recompute_reuse_aggregate(phases)
    changed = [
        dict(item, rows=[dict(row) for row in item["rows"]], proposals=list(item["proposals"]))
        for item in phases
    ]

    if tamper == "changed_source_row":
        changed[0]["rows"][0]["ticket"] = "different source task"
    elif tamper == "missing_source_row":
        changed[1]["rows"].clear()
    else:
        changed[0]["proposals"].pop()

    with pytest.raises((Hold, Reject)):
        recompute_reuse_aggregate(changed, declared)


@pytest.mark.parametrize("missing", ["rows", "joined", "selected", "views", "proposals"])
def test_cold_reuse_aggregate_requires_every_raw_phase_input(missing):
    phases = [_reuse_phase_input("7a"), _reuse_phase_input("7b")]
    declared = recompute_reuse_aggregate(phases)
    del phases[0][missing]

    with pytest.raises((Hold, Reject)):
        recompute_reuse_aggregate(phases, declared)


def test_full_transfer(tmp_path):
    directory = tmp_path / "ledger"
    directory.mkdir()
    cap = 8 * MIB
    writer = Ledger.create(directory, _binding(), cap)
    writer.intent(_request(), 1 * MIB)
    manifest = writer.stream([b"raw", b"-bytes"])
    message = writer.message("observed", 17, _id("output"))
    writer.finish(b"signed by the operator")
    root = writer.seal()

    with replay(directory, _binding(), cap, root) as records:
        record = next(records)
        assert record.request == _request()
        assert record.status == "observed"
        assert record.elapsed_ns == 17
        assert record.output == _id("output")
        assert record.message == message
        assert record.manifest == manifest
        assert b"".join(record.chunks()) == b"raw-bytes"
        with pytest.raises(Hold):
            record.chunks()
        assert list(records) == []


def test_reservation_fails_before_intent(tmp_path):
    directory = tmp_path / "ledger"
    directory.mkdir()
    writer = Ledger.create(directory, _binding(), 8 * MIB)
    with pytest.raises(Hold):
        writer.intent(_request(), 3 * MIB)
    assert writer.connection.execute("select count(*) from events").fetchone()[0] == 0
    writer.close()


def test_replay_rejects_tampered_event(tmp_path):
    directory = tmp_path / "ledger"
    directory.mkdir()
    writer = Ledger.create(directory, _binding(), 8 * MIB)
    writer.intent(_request(), 1 * MIB)
    writer.stream([b"bytes"])
    writer.message("observed", 1, _id("output"))
    writer.finish(b"signature")
    root = writer.seal()

    copy = tmp_path / "tampered"
    shutil.copytree(directory, copy)
    with sqlite3.connect(copy / "evidence.sqlite3") as db:
        db.execute("update events set body = ? where seq = 2", (b"changed",))
    with pytest.raises((Hold, Reject)):
        with replay(copy, _binding(), 8 * MIB, root) as records:
            list(records)


def test_identical_payloads_remain_ledger_local(tmp_path):
    roots = []
    for name in ("first", "second"):
        directory = tmp_path / name
        directory.mkdir()
        writer = Ledger.create(directory, _binding(), 8 * MIB)
        request = dict(_request(), nonce=("a" if name == "first" else "b") * 32, salt=_id(name))
        writer.intent(request, 1 * MIB)
        writer.stream([b"same-payload"])
        writer.message("observed", 1, _id("output"))
        writer.finish(b"signature")
        roots.append((directory, writer.seal()))
    for directory, root in roots:
        with replay(directory, _binding(), 8 * MIB, root) as records:
            item = next(records)
            assert b"".join(item.chunks()) == b"same-payload"
            assert list(records) == []


def test_150_large_records_and_one_over_event_sized_stream_replay(tmp_path):
    directory = tmp_path / "pressure"
    directory.mkdir()
    cap = 128 * MIB
    writer = Ledger.create(directory, _binding(), cap)
    payloads = []
    for index in range(150):
        payload = index.to_bytes(4, "big") + bytes([index % 251]) * (70 * 1024 - 4)
        payloads.append(payload)
        request = dict(
            _request(),
            nonce=f"{index + 1:032x}",
            salt=_id(f"pressure-{index}"),
            subject=_id(f"subject-{index}"),
        )
        writer.intent(request, len(payload))
        writer.stream([payload])
        writer.message("observed", index + 1, _id(f"output-{index}"))
        writer.finish(f"signature-{index}".encode())
    large = b"large-raw-record" + b"z" * (17 * MIB - len(b"large-raw-record"))
    large_request = dict(
        _request(), nonce=f"{151:032x}", salt=_id("large"), subject=_id("large-subject")
    )
    writer.intent(large_request, len(large))
    writer.stream(large[offset : offset + MIB] for offset in range(0, len(large), MIB))
    writer.message("observed", 151, _id("large-output"))
    writer.finish(b"large-signature")
    root = writer.seal()

    with replay(directory, _binding(), cap, root) as records:
        for index, payload in enumerate(payloads):
            row = next(records)
            assert row.request["subject"] == _id(f"subject-{index}")
            assert b"".join(row.chunks()) == payload
        last = next(records)
        assert last.request["subject"] == _id("large-subject")
        assert b"".join(last.chunks()) == large
        assert list(records) == []
