# Tasks — V12.1 Freeze upstream software

## Dependencies & Execution Order

The approved V12 scope precedes the following work. Read the evidence checklist before promotion.

## Phase 1 — Setup

- [x] T101 Write a failing test in `tests/full_application_rl/v12/`. Reordering files leaves the tree key unchanged. Editing a byte changes it. A path escaping the prefix fails before the archive can touch disk as a tree.

## Phase 2 — User Story 1

- [x] T102 [US1] `experiments/full_application_rl/v12/sources.py` — Download the pinned source archives once.
- [x] T103 [US1] `experiments/full_application_rl/v12/sources.py` — Read only regular Python and license files in memory.
- [x] T104 [US1] `experiments/full_application_rl/v12/sources.py` — Record archive and canonical tree digests.
- [x] T105 [US1] `experiments/full_application_rl/v12/sources.py` — Install no project on the host.
- [x] T106 [US1] `experiments/full_application_rl/v12/sources.py` — Collect native test IDs and run the selected suite twice offline.

## Phase 3 — Validation

- [x] T109 Inspect the evidence from a clean execution and record deviations in the review. Five distinct repositories have passing repeatable suite samples. Both historical records have exact parent and fix pins. Retain license evidence for review.

See [V12 review and evidence](../review.md).
