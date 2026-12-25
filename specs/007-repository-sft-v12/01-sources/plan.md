# Implementation Plan — V12.1 Freeze upstream software

## Summary

Download the pinned source archives once. Read only regular Python and license files in memory. Record archive and canonical tree digests. Install no project on the host. Collect native test IDs and run the selected suite twice offline.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
GitHub repository and revision, optional linked fix, native test target, digest-pinned pure Python wheels
    -> sources.py
    -> Isolate the agent and grader
```

## Constitution Check

Reject traversal, duplicate members, oversized projections, digest drift and a changing test set. A source requiring a generated version file must record the overlay. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/sources.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

Linear archive scan and memory proportional to selected bytes. Caching trades storage for offline replay. Test execution dominates hashing.
