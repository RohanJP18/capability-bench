"""Bounded rehearsal through the V13 proposal planner and SQLite writer."""

import gc
import hashlib
import tracemalloc
from time import perf_counter

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, encode, key
from experiments.full_application_rl.v13.local_generation_v3.assembly import (
    admit_reuse_capacity,
    reuse_population,
    reuse_predictions,
    reuse_workload,
)
from experiments.full_application_rl.v13.local_generation_v3.evidence import Ledger
from experiments.full_application_rl.v13.local_generation_v3.operator import store_order

MIB = 1 << 20
KIB = 1 << 10
GIB = 1 << 30
QUERY_ROWS = 4
RECEIPT_BYTES = 70 * KIB
COLD_OPERATION_LIMITS = [[64 * KIB, 64 * KIB, 64 * KIB] for _ in range(2)]
PHYSICAL_RECEIPT_LIMITS = [RECEIPT_BYTES, RECEIPT_BYTES]
LEDGER_QUOTA = 128 * MIB
FROZEN_LANE_QUOTAS_MIB = (
    64,
    16,
    128,
    64,
    1024,
    256,
    2048,
    512,
    512,
    128,
    128,
    64,
    768,
    768,
    32,
)
FROZEN_EXTERNAL_QUOTA = 1024 * MIB
MAXIMUM_QUERY_ROWS = 32_760


def _id(kind, value):
    return key(kind, value)


def _query(ordinal):
    task_id = _id("task", f"rehearsal-query-{ordinal:03d}")
    return {
        "task_id": task_id,
        "role": "train",
        "family": "controlled/ledger",
        "lineage": _id("lineage", f"query-{ordinal}"),
        "ticket": f"query-{ordinal}",
        "starter": {"pkg.py": f"def calculate(value):\n    return value + {ordinal}\n"},
        "source_id": _id("source", f"query-{ordinal}"),
        "selector_digest": _id("selector", f"query-{ordinal}"),
        "environment_digest": _id("environment", f"query-{ordinal}"),
    }


def _phase(phase):
    queries = [_query(index) for index in range(QUERY_ROWS)]
    views = [_id("view", "rehearsal-a"), _id("view", "rehearsal-b")]
    rows = []
    joined_rows = []
    for index, query in enumerate(queries):
        rows.append(
            {
                "task": query["task_id"],
                "family": query["family"],
                "role": "train",
                "prior": False,
                "disposition": "eligible",
                "ticket": query["ticket"],
                "starter": query["starter"],
                "repair": {"pkg.py": f"def calculate(value):\n    return value + {index + 1}\n"},
            }
        )
        joined_rows.append(
            [
                query["task_id"],
                query["source_id"],
                _id("lineage", f"query-{index}"),
                _id("component", f"query-{index}"),
                [],
                "train",
                True,
            ]
        )
    joined = {"mapping": joined_rows}
    population = reuse_population(rows, joined, phase, views)
    queries_by_id = {query["task_id"]: query for query in queries}
    proposals = []
    for mode in ("primary", "comparison"):
        for view in views:
            mode_population = population["modes"][mode]
            mode_queries = [queries_by_id[task] for task in mode_population["query_ids"]]
            proposals.extend(
                reuse_predictions(phase, mode, view, mode_queries, mode_population["donors"])[
                    "proposals"
                ]
            )
    return population, proposals


def _selected_cohort_phase(phase, selected=None):
    tasks = [_query(index) for index in range(150)]
    rows = []
    mapping = []
    for index, task in enumerate(tasks):
        role = "train" if index < 90 else "dev"
        task["role"] = role
        rows.append(
            {
                "task": task["task_id"],
                "family": task["family"],
                "role": role,
                "prior": False,
                "disposition": "eligible",
                "ticket": task["ticket"],
                "starter": task["starter"],
                "repair": {"pkg.py": f"def calculate(value):\n    return value + {index + 1}\n"},
            }
        )
        mapping.append(
            [
                task["task_id"],
                task["source_id"],
                task["lineage"],
                _id("component", f"selected-{index}"),
                [],
                role,
                True,
            ]
        )
    views = [_id("view", "rehearsal-a"), _id("view", "rehearsal-b")]
    joined = {"mapping": mapping}
    population = reuse_population(rows, joined, phase, views, selected)
    by_id = {task["task_id"]: task for task in tasks}
    proposals = []
    for mode in ("primary", "comparison"):
        mode_population = population["modes"][mode]
        queries = [by_id[task_id] for task_id in mode_population["query_ids"]]
        for view in views:
            proposals.extend(
                reuse_predictions(phase, mode, view, queries, mode_population["donors"])[
                    "proposals"
                ]
            )
    return population, proposals, [task["task_id"] for task in tasks]


def _maximum_phase(phase, query_count):
    queries = [
        _query(index + (0 if phase == "7a" else query_count)) for index in range(query_count)
    ]
    donors_by_query = {query["task_id"]: [] for query in queries}
    views = [_id("view", "rehearsal-a"), _id("view", "rehearsal-b")]
    proposals = []
    for mode in ("primary", "comparison"):
        for view in views:
            proposals.extend(
                reuse_predictions(
                    phase,
                    mode,
                    view,
                    queries,
                    donors_by_query,
                )["proposals"]
            )
    population = {
        "phase": phase,
        "views": views,
        "populations": {
            "primary": [query["task_id"] for query in queries],
            "comparison": [query["task_id"] for query in queries],
        },
        "modes": {
            mode: {
                "query_ids": [query["task_id"] for query in queries],
                "donors": donors_by_query,
            }
            for mode in ("primary", "comparison")
        },
    }
    return {"population": population, "proposals": proposals}


def _frozen_stores():
    volume_a, volume_b = _id("volume", "frozen-a"), _id("volume", "frozen-b")
    stores = [
        [phase, lane, quota_mib * MIB, volume_a if index % 2 == 0 else volume_b]
        for index, ((phase, lane), quota_mib) in enumerate(
            zip(store_order(), FROZEN_LANE_QUOTAS_MIB, strict=True)
        )
    ]
    allocated = {volume_a: 0, volume_b: FROZEN_EXTERNAL_QUOTA}
    for _, _, quota, volume in stores:
        allocated[volume] += quota
    free = [[volume, allocated[volume] + GIB] for volume in sorted(allocated)]
    return stores, free, volume_b


def _binding(phase):
    return {
        "study": _id("study", "capacity-rehearsal"),
        "producer": _id("producer", "capacity-rehearsal"),
        "catalogue": _id("catalogue", "capacity-rehearsal"),
        "grants": _id("grants", "capacity-rehearsal"),
        "roles": _id("roles", "capacity-rehearsal"),
        "parent": "0" * 64,
        "phase": phase,
        "lane": "controlled",
        "actor": _id("actor", "capacity-rehearsal"),
        "permit": _id("permit", "capacity-rehearsal"),
    }


def _request(phase, ordinal):
    return {
        "kind": "controlled-grade-receipt",
        "subject": _id("grade", f"{phase}-{ordinal}"),
        "nonce": hashlib.sha256(f"nonce:{phase}:{ordinal}".encode()).hexdigest()[:32],
        "parents": [],
        "salt": _id("salt", f"{phase}-{ordinal}"),
    }


def _file_bytes(path):
    return path.stat().st_size if path.exists() else 0


def _write_receipts(directory, phase, count):
    directory.mkdir()
    writer = Ledger.create(directory, _binding(phase), LEDGER_QUOTA)
    database = directory / "evidence.sqlite3"
    wal = directory / "evidence.sqlite3-wal"
    shm = directory / "evidence.sqlite3-shm"
    max_database = max_wal = max_shm = max_scratch = 0

    checkpoint = writer._checkpoint

    def sample_storage():
        nonlocal max_database, max_wal, max_shm, max_scratch
        max_database = max(max_database, _file_bytes(database))
        max_wal = max(max_wal, _file_bytes(wal))
        max_shm = max(max_shm, _file_bytes(shm))
        max_scratch = max(
            max_scratch,
            sum(
                item.stat().st_size
                for item in directory.iterdir()
                if item not in (database, wal, shm) and item.is_file()
            ),
        )

    def observed_checkpoint():
        sample_storage()
        checkpoint()

    writer._checkpoint = observed_checkpoint
    started = perf_counter()
    tracemalloc.start()
    try:
        for ordinal in range(count):
            writer.intent(_request(phase, ordinal), 128 * 1024)
            payload = hashlib.shake_256(f"{phase}:{ordinal}".encode()).digest(RECEIPT_BYTES)
            writer.stream([payload])
            writer.message("observed", ordinal + 1, _id("output", f"{phase}-{ordinal}"))
            writer.finish(b"controlled rehearsal signature")
            sample_storage()
        root = writer.seal()
    finally:
        writer.close()
        _, peak_memory = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return {
        "receipts": count,
        "serialized_receipt_bytes": count * RECEIPT_BYTES,
        "database_bytes_peak": max_database,
        "wal_bytes_peak": max_wal,
        "shm_bytes_peak": max_shm,
        "scratch_bytes_peak": max_scratch,
        "database_bytes_sealed": _file_bytes(database),
        "elapsed_seconds": perf_counter() - started,
        "peak_memory_bytes": peak_memory,
        "root": root,
    }


def test_controlled_maximum_shape_plans_and_writes_sqlite_receipts(tmp_path):
    maximum_query_counts = [MAXIMUM_QUERY_ROWS // 2, MAXIMUM_QUERY_ROWS // 2]
    maximum_phases = [
        _maximum_phase(phase, query_count)
        for phase, query_count in zip(("7a", "7b"), maximum_query_counts, strict=True)
    ]
    assert sum(maximum_query_counts) == MAXIMUM_QUERY_ROWS
    maximum_proposal_counts = [len(item["proposals"]) for item in maximum_phases]
    assert maximum_proposal_counts == [query_count * 32 for query_count in maximum_query_counts]

    frozen_stores, frozen_free, external_volume = _frozen_stores()
    maximum_dispatches = []

    def admit_maximum_then_dispatch(phase_inputs):
        admission = admit_reuse_capacity(
            phase_inputs,
            frozen_stores,
            frozen_free,
            FROZEN_EXTERNAL_QUOTA,
            external_volume,
            physical_receipt_limit_bytes=PHYSICAL_RECEIPT_LIMITS,
            cold_payload_operation_limits=COLD_OPERATION_LIMITS,
        )
        maximum_dispatches.append(admission["state"])

    with pytest.raises(Hold, match="reuse phase cap exceeded"):
        admit_maximum_then_dispatch(maximum_phases)
    assert maximum_dispatches == []
    del maximum_phases
    gc.collect()

    # The fixed 150-ID roster is carried from this controlled 7a cohort into 7b.
    selected_7a, proposals_7a, selected_ids = _selected_cohort_phase("7a")
    selected_7b, proposals_7b, selected_ids_7b = _selected_cohort_phase("7b", selected_ids)
    assert selected_ids_7b == selected_ids
    assert len(selected_7b["modes"]["primary"]["query_ids"]) == 150
    assert len(selected_7b["modes"]["comparison"]["query_ids"]) == 90
    selected_dispatches = []
    with pytest.raises(Hold, match="reuse receipt and cold payload workload exceeds"):
        selected_admission = admit_reuse_capacity(
            [
                {"population": selected_7a, "proposals": proposals_7a},
                {"population": selected_7b, "proposals": proposals_7b},
            ],
            frozen_stores,
            frozen_free,
            FROZEN_EXTERNAL_QUOTA,
            external_volume,
            physical_receipt_limit_bytes=PHYSICAL_RECEIPT_LIMITS,
            cold_payload_operation_limits=COLD_OPERATION_LIMITS,
        )
        selected_dispatches.append(selected_admission["state"])
    assert selected_dispatches == []
    selected_workloads = [
        reuse_workload(selected_7a, proposals_7a),
        reuse_workload(selected_7b, proposals_7b),
    ]
    print(
        "V13 selected 7b workload holds before dispatch: "
        f"proposal_counts={[row['logical_proposals'] for row in selected_workloads]}, "
        f"physical_receipts={[row['physical_receipts'] for row in selected_workloads]}, "
        "selection IDs are shared from the controlled 7a roster"
    )

    phases = []
    for phase in ("7a", "7b"):
        population, proposals = _phase(phase)
        workload = reuse_workload(population, proposals)
        phases.append({"population": population, "proposals": proposals})
        assert workload["logical_proposals"] == len(proposals)
        assert workload["physical_receipts"] == 2 * workload["unique_grade_keys"]

    proposal_rows = sum(len(item["proposals"]) for item in phases)
    proposal_bytes = sum(len(encode(proposal)) for item in phases for proposal in item["proposals"])
    physical_receipts = sum(
        reuse_workload(item["population"], item["proposals"])["physical_receipts"]
        for item in phases
    )

    dispatches = []

    def reserve_then_dispatch(free):
        admission = admit_reuse_capacity(
            phases,
            frozen_stores,
            free,
            FROZEN_EXTERNAL_QUOTA,
            external_volume,
            physical_receipt_limit_bytes=PHYSICAL_RECEIPT_LIMITS,
            cold_payload_operation_limits=COLD_OPERATION_LIMITS,
        )
        dispatches.append(admission["state"])

    underfunded = [
        [volume, free_bytes - 1 if volume == external_volume else free_bytes]
        for volume, free_bytes in frozen_free
    ]
    with pytest.raises(Hold, match="per-volume"):
        reserve_then_dispatch(underfunded)
    assert dispatches == []

    reserve_then_dispatch(frozen_free)
    assert dispatches == ["admitted"]

    receipt_counts = [
        reuse_workload(item["population"], item["proposals"])["physical_receipts"]
        for item in phases
    ]
    measurements = [
        _write_receipts(tmp_path / f"ledger-{phase}", phase, count)
        for phase, count in zip(("7a", "7b"), receipt_counts, strict=True)
    ]
    assert sum(row["receipts"] for row in measurements) == physical_receipts
    assert all(row["database_bytes_sealed"] > 0 for row in measurements)
    assert all(row["database_bytes_peak"] > 0 for row in measurements)
    assert all(row["shm_bytes_peak"] > 0 for row in measurements)
    assert all(row["scratch_bytes_peak"] == 0 for row in measurements)

    print(
        "V13 controlled planner/SQLite rehearsal: "
        f"queries_per_phase={QUERY_ROWS}, proposal_rows={proposal_rows}, "
        f"proposal_bytes={proposal_bytes}, physical_receipts={physical_receipts}; "
        f"maximum_queries={MAXIMUM_QUERY_ROWS}, "
        f"maximum_proposals={sum(maximum_proposal_counts)} (admission held before dispatch)"
    )
    for phase, row in zip(("7a", "7b"), measurements, strict=True):
        print(
            f"phase={phase} receipts={row['receipts']} "
            f"receipt_bytes={row['serialized_receipt_bytes']} "
            f"db_peak={row['database_bytes_peak']} WAL_peak={row['wal_bytes_peak']} "
            f"SHM_peak={row['shm_bytes_peak']} scratch_peak={row['scratch_bytes_peak']} "
            f"elapsed={row['elapsed_seconds']:.2f}s peak_memory={row['peak_memory_bytes']}"
        )
