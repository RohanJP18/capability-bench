"""Measure deterministic H task variety at increasing candidate counts, without Docker."""

import argparse
import json
import sys
from collections import Counter
from statistics import median

from experiments.full_application_rl.v13.local_generation import generators, sources
from experiments.full_application_rl.v13.local_generation_v3 import Hold
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _lead_metrics,
    build_history_task,
)

MAX_CANDIDATES_PER_SOURCE = 5000
SCALES = (10, 50, 100, 250, 500, 1000, 10000, 12000)


def _candidate_rows():
    by_source = []
    history_skips = {}
    for spec in sources.H_SOURCE_POOL:
        source = sources._read(spec)
        history = generators.history_leads(source, max_production_files=8)
        history_skips[spec["origin"]] = history["skipped"]
        leads = history["leads"]
        restored = generators.restore(source, leads)
        restored_by_fix = {row["fix"]: row for row in restored}
        candidates = [
            (source, lead, restored_by_fix[lead["fix"]])
            for lead in leads
            if lead["tests"] and _lead_metrics(lead, restored) is not None
        ][:MAX_CANDIDATES_PER_SOURCE]
        materialized = []
        for _source, lead, restore_record in candidates:
            try:
                task = build_history_task(_source, lead, restore_record)
            except Hold as exc:
                materialized.append(
                    {"origin": spec["origin"], "rejection": str(exc), "fix_commit": lead["fix"]}
                )
                continue
            materialized.append(
                {
                    "origin": task["source"]["origin"],
                    "task_id": task["task_id"],
                    "fix_commit": task["source"]["fix_commit"],
                    "starter_root": task["source"]["starter_root"],
                    "test_path_set": tuple(task["source"]["test_paths"]),
                    "production_path_set": tuple(task["source"]["production_paths"]),
                    "test_paths": task["source"]["test_paths"],
                    "production_paths": task["source"]["production_paths"],
                    "production_file_count": task["source"]["production_file_count"],
                    "changed_test_file_count": len(task["source"]["test_paths"]),
                    "test_cases": task["source"]["changed_test_case_count"],
                    "test_assertions": task["source"]["changed_test_assertion_count"],
                    "production_bytes": task["source"]["production_edit_bytes"],
                    "test_bytes": task["source"]["test_edit_bytes"],
                    "tier": task["source"]["complexity_tier"],
                    "seconds": task["source"]["limits"]["seconds"],
                    "prompt_chars": len(task["prompt"]),
                }
            )
        print(
            f"scanned {spec['origin']}: {len(candidates)} candidates, "
            f"{sum('rejection' not in row for row in materialized)} reconstructed",
            file=sys.stderr,
            flush=True,
        )
        by_source.append((spec["origin"], materialized))

    ordered = []
    depth = max(len(candidates) for _origin, candidates in by_source)
    for index in range(depth):
        for _origin, candidates in by_source:
            if index < len(candidates):
                ordered.append(candidates[index])
    return ordered, history_skips


def _summarize(size, results):
    rows = [row for row in results[:size] if "rejection" not in row]
    rejections = Counter(row["rejection"] for row in results[:size] if "rejection" in row)
    source_counts = Counter(row["origin"] for row in rows)
    test_path_sets = [row["test_path_set"] for row in rows]
    production_path_sets = [row["production_path_set"] for row in rows]
    test_overlaps = _shared_pair_count(test_path_sets)
    production_overlaps = _shared_pair_count(production_path_sets)
    large_change_rows = [
        row
        for row in rows
        if row["production_file_count"] >= 3
        and row["changed_test_file_count"] >= 2
        and row["test_cases"] >= 10
        and row["production_bytes"] >= 8192
    ]
    return {
        "requested_candidate_count": size,
        "candidate_attempt_count": min(size, len(results)),
        "built_task_count": len(rows),
        "reconstructed_task_count": len(rows),
        "candidate_rejection_count": sum(rejections.values()),
        "rejected_without_refill": dict(sorted(rejections.items())),
        "source_project_count": len(source_counts),
        "tasks_per_source": dict(sorted(source_counts.items())),
        "distinct_fix_commits": len({row["fix_commit"] for row in rows}),
        "distinct_starter_trees": len({row["starter_root"] for row in rows}),
        "distinct_test_path_sets": len(set(test_path_sets)),
        "distinct_production_path_sets": len(set(production_path_sets)),
        "unique_test_paths": len({path for row in rows for path in row["test_paths"]}),
        "unique_production_paths": len({path for row in rows for path in row["production_paths"]}),
        "task_pairs_sharing_test_paths": test_overlaps,
        "task_pairs_sharing_production_paths": production_overlaps,
        "complexity_tiers": dict(sorted(Counter(row["tier"] for row in rows).items())),
        "test_case_counts": {
            "min": min((row["test_cases"] for row in rows), default=0),
            "median": median(row["test_cases"] for row in rows) if rows else 0,
            "max": max((row["test_cases"] for row in rows), default=0),
        },
        "production_file_counts": {
            "min": min((row["production_file_count"] for row in rows), default=0),
            "median": median(row["production_file_count"] for row in rows) if rows else 0,
            "max": max((row["production_file_count"] for row in rows), default=0),
        },
        "multi_file_large_change_candidates": len(large_change_rows),
        "large_change_candidates_by_source": dict(
            sorted(Counter(row["origin"] for row in large_change_rows).items())
        ),
        "prompt_character_counts": {
            "min": min((row["prompt_chars"] for row in rows), default=0),
            "median": median(row["prompt_chars"] for row in rows) if rows else 0,
            "max": max((row["prompt_chars"] for row in rows), default=0),
        },
        "time_budgets_seconds": dict(sorted(Counter(row["seconds"] for row in rows).items())),
        "candidate_gate": (
            "source and history reconstruction only; no project-test admission or agent run"
        ),
    }


def _shared_pair_count(path_sets):
    """Count task pairs sharing a path without materializing every pair."""
    masks_by_path = {}
    for index, paths in enumerate(path_sets):
        task_bit = 1 << index
        for path in paths:
            masks_by_path[path] = masks_by_path.get(path, 0) | task_bit

    shared_pairs = 0
    for index, paths in enumerate(path_sets):
        shared_tasks = 0
        for path in paths:
            shared_tasks |= masks_by_path[path]
        later_tasks = shared_tasks >> (index + 1)
        shared_pairs += later_tasks.bit_count()
    return shared_pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scales", nargs="+", type=int, default=SCALES)
    args = parser.parse_args()
    if any(size <= 0 for size in args.scales) or max(args.scales) > 12000:
        parser.error("scales must be between 1 and 12,000")
    results, history_skips = _candidate_rows()
    result = {
        "candidate_pool_count_after_per_source_cap": len(results),
        "reconstructed_task_count": sum("rejection" not in row for row in results),
        "candidate_rejection_count": sum("rejection" in row for row in results),
        "candidate_counts_by_source": dict(
            sorted(Counter(row["origin"] for row in results).items())
        ),
        "catalog_source_registration_rejections": sources.H_FAILED_SOURCE_REGISTRATIONS,
        "history_scan_skips_by_source": history_skips,
        "per_source_candidate_cap": MAX_CANDIDATES_PER_SOURCE,
        "source_project_count": len(sources.H_SOURCE_POOL),
        "scales": [_summarize(size, results) for size in args.scales],
    }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
