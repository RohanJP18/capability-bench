# Tasks — V12.7 Curate observable supervised examples

## Dependencies & Execution Order

V12.6 evidence precedes the following work. Read the evidence checklist before promotion.

## Phase 1 — Setup

- [x] T701 Write a failing test in `tests/full_application_rl/v12/`. A tool reply is conditioning context with loss weight zero. A successful edit is an assistant target with weight one.

## Phase 2 — User Story 1

- [x] T702 [US1] `experiments/full_application_rl/v12/curation.py` — Filter by terminal success, protocol, complete observable steps, unique content and per-mechanism quotas.
- [x] T703 [US1] `experiments/full_application_rl/v12/curation.py` — Preserve role boundaries.
- [x] T704 [US1] `experiments/full_application_rl/v12/curation.py` — Derive message-level assistant loss masks.
- [x] T705 [US1] `experiments/full_application_rl/v12/curation.py` — Store canonical records in SQLite and emit JSONL and Parquet with digests.

## Phase 3 — Validation

- [x] T709 Inspect the evidence from a clean execution and record deviations in the review. Round trips preserve every selected row and its mask. Record all exclusion counts and report independent expert yield separately. No training is performed.

The original 48 scripted demonstrations remain separate. The [expert study](../review.md) retained 52 independently authored Codex examples after repeat verification, split exclusion and clustering. User messages receive weight zero and the final edit receives weight one.
