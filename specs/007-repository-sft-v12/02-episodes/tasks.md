# Tasks — V12.2 Isolate the agent and grader

## Dependencies & Execution Order

V12.1 evidence precedes the following work. Read the evidence checklist before promotion.

## Phase 1 — Setup

- [x] T201 Write a failing test in `tests/full_application_rl/v12/`. Attempt to alter a test in the episode. The next grade still uses the original. Reject an out-of-scope submission.

## Phase 2 — User Story 1

- [ ] T202 [US1] `experiments/full_application_rl/v12/sandbox.py` — Run an unprivileged container with no network, read-only root and bounded temporary filesystems.
- [x] T203 [US1] `experiments/full_application_rl/v12/sandbox.py` — Stream a public tree without Git history.
- [x] T204 [US1] `experiments/full_application_rl/v12/sandbox.py` — Keep the working directory across actions.
- [x] T205 [US1] `experiments/full_application_rl/v12/sandbox.py` — Reconstruct the submission on a fresh copy before evaluation.

## Phase 3 — Validation

- [x] T209 Inspect the evidence from a clean execution and record deviations in the review. A write survives a later action, then disappears on reset. Private fixtures and host secrets stay outside the worker. The grader receives only scoped source.

The [engineering review](../review.md) covers the verified BuildKit boundary. Reset, symlink rejection, scoped submission, a forged test, fresh grading and replay of the three-file task passed. The separately configured read-only interactive Docker container timed out at start. Its availability is still open.
