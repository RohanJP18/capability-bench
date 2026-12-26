"""Measure deterministic H task variety at increasing candidate counts, without Docker."""

import argparse
import json
import keyword
import sys
import tokenize
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from difflib import SequenceMatcher
from io import BytesIO
from pathlib import Path
from statistics import median

from experiments.full_application_rl.v13.local_generation import generators, sources
from experiments.full_application_rl.v13.local_generation_v3 import Hold, digest, key
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import (
    _lead_metrics,
    build_history_task,
)

MAX_CANDIDATES_PER_SOURCE = 5000
SCALES = (10, 50, 100, 250, 500, 1000, 10000, 12000)


def _normalized_lines(raw_lines):
    """Tokenize the whole module so changed lines inside multiline expressions work."""
    lines = [[] for _ in raw_lines]
    for token in tokenize.tokenize(iter(raw_lines).__next__):
        if token.type in (
            tokenize.ENCODING,
            tokenize.ENDMARKER,
            tokenize.COMMENT,
            tokenize.NL,
            tokenize.NEWLINE,
            tokenize.INDENT,
            tokenize.DEDENT,
        ):
            continue
        # Exact token types distinguish operators but discard identifier and literal values.
        value = token.exact_type
        if token.type == tokenize.NAME and keyword.iskeyword(token.string):
            value = "bool" if token.string in ("True", "False") else token.string
        lines[token.start[0] - 1].append(value)
    return lines


def _changed_hunks(old, new):
    """Trim common edges before alignment to avoid quadratic work on repeated padding."""
    start, left, right = 0, len(old), len(new)
    while start < left and start < right and old[start] == new[start]:
        start += 1
    while left > start and right > start and old[left - 1] == new[right - 1]:
        left -= 1
        right -= 1
    matcher = SequenceMatcher(None, old[start:left], new[start:right], autojunk=False)
    for op, i, j, k, end in matcher.get_opcodes():
        if op != "equal":
            yield slice(start + i, start + j), slice(start + k, start + end)


def _production_edit_fingerprints(task):
    """Hash directional changed hunks, ignoring paths, line numbers and unchanged context."""
    exact, normalized = [], []
    for path in task["source"]["production_paths"]:
        old = BytesIO(task["starter_files"][path]).readlines()
        new = BytesIO(task["reference_files"][path]).readlines()
        try:
            old_tokens, new_tokens = _normalized_lines(old), _normalized_lines(new)
        except (SyntaxError, UnicodeError, tokenize.TokenError) as exc:
            raise Hold("historical production code cannot be tokenized") from exc
        raw_hunks, token_hunks = [], []
        # Align before normalization so even identifier-only edits retain their shape.
        for removed, added in _changed_hunks(old, new):
            raw_hunks.append([digest(b"".join(old[removed])), digest(b"".join(new[added]))])
            token_hunks.append([old_tokens[removed], new_tokens[added]])
        exact.append(key("production-hunks", raw_hunks))
        normalized.append(key("normalized-production-hunks", token_hunks))
    # Sorting makes a multi-file edit independent of path order, retaining multiplicity.
    return (
        key("production-edit", sorted(exact)),
        key("normalized-production-edit", sorted(normalized)),
    )


def _task_row(task):
    source = task["source"]
    exact, normalized = _production_edit_fingerprints(task)
    return {
        "origin": source["origin"],
        "task_id": task["task_id"],
        "prompt": task["prompt"],
        "fix_commit": source["fix_commit"],
        "starter_root": source["starter_root"],
        "test_path_set": tuple(source["test_paths"]),
        "production_path_set": tuple(source["production_paths"]),
        "test_paths": source["test_paths"],
        "production_paths": source["production_paths"],
        "production_file_count": source["production_file_count"],
        "changed_test_file_count": source["changed_test_file_count"],
        "test_cases": source["changed_test_case_count"],
        "test_assertions": source["changed_test_assertion_count"],
        "production_bytes": source["production_edit_bytes"],
        "test_bytes": source["test_edit_bytes"],
        "tier": source["complexity_tier"],
        "seconds": source["limits"]["seconds"],
        "prompt_chars": len(task["prompt"]),
        "production_edit_fingerprint": exact,
        "normalized_production_edit_fingerprint": normalized,
    }


def _scan_source(spec):
    source = sources._read(spec)
    history = generators.history_leads(source, max_production_files=8)
    leads = history["leads"]
    restored = {row["fix"]: row for row in generators.restore(source, leads)}
    rows = []
    for lead in leads:
        if len(rows) >= MAX_CANDIDATES_PER_SOURCE:
            break
        record = restored.get(lead["fix"])
        if not lead["tests"] or _lead_metrics(lead, record) is None:
            continue
        try:
            rows.append(_task_row(build_history_task(source, lead, record)))
        except Hold as exc:
            rows.append(
                {"origin": spec["origin"], "rejection": str(exc), "fix_commit": lead["fix"]}
            )
    return spec["origin"], rows, history["skipped"]


def _candidate_rows(specs, workers=1):
    by_source = []
    history_skips = {}
    executor = ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()
    with executor as pool:
        # Both maps yield in catalog order, independent of scan completion times.
        scan = pool.map if pool else map
        for origin, rows, skips in scan(_scan_source, specs):
            print(
                f"scanned {origin}: {len(rows)} candidates, "
                f"{sum('rejection' not in row for row in rows)} reconstructed",
                file=sys.stderr,
                flush=True,
            )
            by_source.append(rows)
            history_skips[origin] = skips

    ordered = []
    depth = max(map(len, by_source), default=0)
    for index in range(depth):
        for candidates in by_source:
            if index < len(candidates):
                ordered.append(candidates[index])
    return ordered, history_skips


def _concentration(counts):
    """Shares and inverse Simpson effective group count over measured tasks only."""
    total = counts.total()
    squares = sum(n * n for n in counts.values())
    largest = [n for _, n in counts.most_common(5)]
    return {
        "measured_task_count": total,
        "largest_group_count": largest[0] if largest else 0,
        "top_1_share": largest[0] / total if total else 0,
        "top_5_share": sum(largest) / total if total else 0,
        "effective_count": total * total / squares if squares else 0,
        "matching_task_pairs": (squares - total) // 2,
    }


def _summarize(size, results):
    rows = [row for row in results[:size] if "rejection" not in row]
    rejections = Counter(row["rejection"] for row in results[:size] if "rejection" in row)
    source_counts = Counter(row["origin"] for row in rows)
    test_path_sets = [row["test_path_set"] for row in rows]
    production_path_sets = [row["production_path_set"] for row in rows]
    test_counts = Counter(test_path_sets)
    production_counts = Counter(production_path_sets)
    test_overlaps = _shared_pair_count(test_path_sets)
    production_overlaps = _shared_pair_count(production_path_sets)
    large_change_rows = [row for row in rows if row["tier"] == "advanced"]
    # Older summary inputs lack content fingerprints. Never infer them from paths.
    exact = Counter(
        row["production_edit_fingerprint"] for row in rows if "production_edit_fingerprint" in row
    )
    normalized = Counter(
        row["normalized_production_edit_fingerprint"]
        for row in rows
        if "normalized_production_edit_fingerprint" in row
    )
    return {
        "requested_candidate_count": size,
        "candidate_attempt_count": min(size, len(results)),
        "built_task_count": len(rows),
        "reconstructed_task_count": len(rows),
        "candidate_rejection_count": sum(rejections.values()),
        "rejected_without_refill": dict(sorted(rejections.items())),
        "source_project_count": len(source_counts),
        "tasks_per_source": dict(sorted(source_counts.items())),
        "source_concentration": _concentration(source_counts),
        "distinct_fix_commits": len({row["fix_commit"] for row in rows}),
        "distinct_starter_trees": len({row["starter_root"] for row in rows}),
        "distinct_test_path_sets": len(test_counts),
        "distinct_production_path_sets": len(production_counts),
        "test_path_set_concentration": _concentration(test_counts),
        "production_path_set_concentration": _concentration(production_counts),
        "distinct_exact_production_edits": len(exact),
        "distinct_normalized_production_edits": len(normalized),
        "exact_production_edit_concentration": _concentration(exact),
        "normalized_production_edit_concentration": _concentration(normalized),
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
        "advanced_project_count": len({row["origin"] for row in large_change_rows}),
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


def _public_index_row(index, row):
    """Allowlist the public fields. Rejections retain their one-based attempt position."""
    public = {"candidate_index": index, "origin": row["origin"]}
    if "rejection" in row:
        return {**public, "rejection": row["rejection"]}
    return {
        **public,
        "task_id": row["task_id"],
        "prompt": row["prompt"],
        "starter_root": row["starter_root"],
        "test_paths": row["test_paths"],
        "production_paths": row["production_paths"],
        "production_file_count": row["production_file_count"],
        "changed_test_file_count": row["changed_test_file_count"],
        "changed_test_case_count": row["test_cases"],
        "changed_test_assertion_count": row["test_assertions"],
        "production_edit_bytes": row["production_bytes"],
        "test_edit_bytes": row["test_bytes"],
        "tier": row["tier"],
        "seconds": row["seconds"],
    }


def _write_index(path, results):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        for index, row in enumerate(results, start=1):
            output.write(json.dumps(_public_index_row(index, row), sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scales", nargs="+", type=int, default=SCALES)
    parser.add_argument(
        "--fixed-roster",
        action="store_true",
        help="Measure the upper bound on advanced seats using only the ten approved projects.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        choices=range(1, 5),
        default=1,
        help="Parallel source scans (default: 1)",
    )
    parser.add_argument(
        "--index", type=Path, help="Create a new public JSONL file of all attempts in stream order"
    )
    args = parser.parse_args()
    if any(size <= 0 for size in args.scales) or max(args.scales) > 12000:
        parser.error("scales must be between 1 and 12,000")
    if args.index is not None:
        if args.index.exists() or args.index.is_symlink():
            parser.error(f"index already exists: {args.index}")
        if not args.index.parent.is_dir():
            parser.error(f"index directory does not exist: {args.index.parent}")
    specs = sources.OPEN[:10] if args.fixed_roster else sources.H_SOURCE_POOL
    results, history_skips = _candidate_rows(specs, args.workers)
    full_pool = _summarize(len(results), results)
    result = {
        "roster": "fixed" if args.fixed_roster else "research",
        "candidate_pool_count_after_per_source_cap": len(results),
        "reconstructed_task_count": full_pool["reconstructed_task_count"],
        "candidate_rejection_count": full_pool["candidate_rejection_count"],
        "distinct_starter_trees": full_pool["distinct_starter_trees"],
        "full_pool": full_pool,
        "candidate_counts_by_source": dict(
            sorted(Counter(row["origin"] for row in results).items())
        ),
        "catalog_source_registration_rejections": []
        if args.fixed_roster
        else sources.H_FAILED_SOURCE_REGISTRATIONS,
        "history_scan_skips_by_source": history_skips,
        "per_source_candidate_cap": MAX_CANDIDATES_PER_SOURCE,
        "source_project_count": len(specs),
        "scales": [
            full_pool if size == len(results) else _summarize(size, results) for size in args.scales
        ],
    }
    if args.fixed_roster:
        result["advanced_seat_screen"] = {
            "required": 4,
            "upper_bound_before_tests": full_pool["advanced_project_count"],
            "minimum_shortage_before_tests": max(0, 4 - full_pool["advanced_project_count"]),
        }
    if args.index is not None:
        _write_index(args.index, results)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
