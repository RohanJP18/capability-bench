# Tasks — V12.6 Measure public repair policies

## Dependencies & Execution Order

V12.5 evidence precedes the following work. Read the evidence checklist before promotion.

## Phase 1 — Setup

- [x] T601 Write a failing test in `tests/full_application_rl/v12/`. If a worker times out, register an incomplete pair. A clean failed check on a submitted repair counts as a policy failure.

## Phase 2 — User Story 1

- [x] T602 [US1] `experiments/full_application_rl/v12/evaluation.py` — Pair the no-change baseline with a public-test repair search.
- [x] T603 [US1] `experiments/full_application_rl/v12/evaluation.py` — Choose edits from visible source only.
- [x] T604 [US1] `experiments/full_application_rl/v12/evaluation.py` — Record observations and commands.
- [x] T605 [US1] `experiments/full_application_rl/v12/evaluation.py` — Freeze task order before running.
- [x] T606 [US1] `experiments/full_application_rl/v12/evaluation.py` — Aggregate paired outcomes per mechanism and report unresolved failures for future sampling.

## Phase 3 — Validation

- [x] T609 Inspect the evidence from a clean execution and record deviations in the review. A matched report identifies eligibility, attempts, completions and verifier outcomes. Failed behaviors have a feedback record.

See [V12 review and evidence](../review.md).
