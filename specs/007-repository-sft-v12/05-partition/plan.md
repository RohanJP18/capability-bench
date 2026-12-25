# Implementation Plan — V12.5 Measure diversity and quarantine overlaps

## Summary

Group by repository before any policy runs. Check canonical syntax overlap across splits, count unique mechanisms and report edited files, functions and origin by split.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
Qualified task records, canonical syntax fingerprints and a frozen repository assignment
    -> partition.py
    -> Measure public repair policies
```

## Constitution Check

Reject duplicate handles and cross-split contamination. Never rank difficulty from a structural measure alone. Keep evaluation repairs out of training files. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/partition.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

Use hash indexes with expected constant-time lookups and space proportional to the number of fingerprints. Exact matching misses semantic clones.
