# Implementation Plan — V12.3 Construct three kinds of repair task

## Summary

Use the parent revision and linked fix for historical examples. Change expressions at scoped sites for procedural tasks. Combine only demonstrated single faults with complementary failing checks in the same repository for execution-guided examples.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
Locked source tree, function contracts, reproducible fault sites and a public reproducer
    -> generation.py
    -> Qualify executable labels
```

## Constitution Check

Reject a missing anchor, syntax error, repeated change, cross-repository composition or non-reproducible seed. Never put reference edits into the public prompt. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/generation.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

For F viable faults, exhaustive pairing is quadratic. Bound the selected pairs, deduplicate by content and store compact edits.
