# Tasks — V12.4 Qualify executable labels

## Dependencies & Execution Order

V12.3 evidence precedes the following work. Read the evidence checklist before promotion.

## Phase 1 — Setup

- [x] T401 Write a failing test in `tests/full_application_rl/v12/`. A no-op that passes every check indicates an invalid candidate. A patch that fixes one output and breaks an existing output still scores zero.

## Phase 2 — User Story 1

- [x] T402 [US1] `experiments/full_application_rl/v12/verification.py` — Keep expected values on the host.
- [x] T403 [US1] `experiments/full_application_rl/v12/verification.py` — Run behavior probes in an isolated process.
- [x] T404 [US1] `experiments/full_application_rl/v12/verification.py` — Check both fail-to-pass and pass-to-pass sets.
- [x] T405 [US1] `experiments/full_application_rl/v12/verification.py` — Re-run controls and exercise alternative implementations.
- [x] T406 [US1] `experiments/full_application_rl/v12/verification.py` — Test each partial repair of a compound task.

## Phase 3 — Validation

- [x] T409 Inspect the evidence from a clean execution and record deviations in the review. Each qualified candidate has supporting evidence for the reference, alternate, no-op and negative controls. A submitted solution must also pass the native regression sample.

See [V12 review and evidence](../review.md).
