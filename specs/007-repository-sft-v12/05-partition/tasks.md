# Tasks — V12.5 Measure diversity and quarantine overlaps

## Dependencies & Execution Order

V12.4 evidence precedes the following work. Read the evidence checklist before promotion.

## Phase 1 — Setup

- [x] T501 Write a failing test in `tests/full_application_rl/v12/`. Two tasks with renamed IDs and the same edit stay in one split. An attempted duplicate in another partition is quarantined.

## Phase 2 — User Story 1

- [x] T502 [US1] `experiments/full_application_rl/v12/partition.py` — Group by repository before any policy runs.
- [x] T503 [US1] `experiments/full_application_rl/v12/partition.py` — Check canonical syntax overlap across splits, count unique mechanisms and report edited files, functions and origin by split.

## Phase 3 — Validation

- [x] T509 Inspect the evidence from a clean execution and record deviations in the review. There are no shared repository identifiers or exact normalized change fingerprints between training and evaluation. Report concentration by origin and repository.

See [V12 review and evidence](../review.md).
