# Feature Specification — V12.2 Isolate the agent and grader

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Isolate the agent and grader (P1)

As an operator I can let a policy read, edit and run code across steps, then score the submitted files from a clean workspace.

**Independent test**  
Attempt to alter a test in the episode. The next grade still uses the original. Reject an out-of-scope submission.

**Acceptance scenario**  
Given pinned dependency image, public snapshot, allowed submission paths, action budget, when this phase completes, the reviewer must be able to establish the following.

A write survives a later action, then disappears on reset. Private fixtures and host secrets stay outside the worker. The grader receives only scoped source.

### Edge cases

Reject symlinks, non-source submissions and exhausted budgets. Separate timeout and infrastructure errors from semantic mismatches. Dispose of the owned container even on failure.

## Requirements

- **FR-201** Run an unprivileged container with no network, read-only root and bounded temporary filesystems.
- **FR-202** Stream a public tree without Git history.
- **FR-203** Keep the working directory across actions.
- **FR-204** Reconstruct the submission on a fresh copy before evaluation.

## Success Criteria

A write survives a later action, then disappears on reset. Private fixtures and host secrets stay outside the worker. The grader receives only scoped source.

## Assumptions

V12.1 evidence is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
