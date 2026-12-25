# Implementation Plan — V12.4 Qualify executable labels

## Summary

Keep expected values on the host. Run behavior probes in an isolated process. Check both fail-to-pass and pass-to-pass sets. Re-run controls and exercise alternative implementations. Test each partial repair of a compound task.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
A candidate, independent expected outputs, clean implementation, alternative repair, negative controls and native regressions
    -> verification.py
    -> Measure diversity and quarantine overlaps
```

## Constitution Check

Reject flaky results, vacuous regressions, failing positive controls or a surviving required negative. A worker crash never supplies a useful negative label. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/verification.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

Probe time grows with distinct submitted source states times test volume. Reuse identical control evidence by key within a run. Never reuse an agent attempt as a fresh observation.
