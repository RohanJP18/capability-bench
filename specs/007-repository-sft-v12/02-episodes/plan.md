# Implementation Plan — V12.2 Isolate the agent and grader

## Summary

Run an unprivileged container with no network, read-only root and bounded temporary filesystems. Stream a public tree without Git history. Keep the working directory across actions. Reconstruct the submission on a fresh copy before evaluation.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
Pinned dependency image, public snapshot, allowed submission paths, action budget
    -> sandbox.py
    -> Construct three kinds of repair task
```

## Constitution Check

Reject symlinks, non-source submissions and exhausted budgets. Separate timeout and infrastructure errors from semantic mismatches. Dispose of the owned container even on failure. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/sandbox.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

Each container needs a source transfer and a cold start. Limit simultaneous jobs to two under the local 2 GB VM. Use no persistent host binds.
