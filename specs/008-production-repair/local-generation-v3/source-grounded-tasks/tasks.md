# Source-grounded task implementation checklist

## 1. Source census and candidate selection

- [x] Read all eleven approved source records and verify each source ID, license digest, pinned revision, tree, and test roster.
- [x] Run the real history lead and restore process for every source. Save visited commits, eligible leads, rejection reasons, and restorable repair counts.
- [x] Define deterministic source/task selection that gives each approved family slot at most one task and does not refill a failed slot.
- [x] Record a before/after source example for a real project and verify exact reapplication of its historical repair.

## 2. Source-backed workspace construction

- [x] Add a pure source-task builder that consumes a verified project source and a statically restored historical repair.
- [x] Reconstruct task workspaces from the fix commit tree with only production blobs reverted to the exact parent version. Keep real project tests from the fix commit.
- [x] Verify paths, modes, Git blob hashes, exact changed production files, exact test edits, and byte-for-byte repair reconstruction.
- [x] Reject altered source IDs, parent/fix relationships, test files, modes, unregistered paths, and oversized trees.
- [x] Add deterministic replay and package-root tests. Do not use task prompt templates or parameter expansion for source-derived task behavior.

## 3. Task statement and complexity

- [x] Build the request from the actual upstream change record and source tests. Keep source identity and private expected patch out of the agent-visible prompt unless the source project itself exposes them.
- [x] Use real project setup files and real test paths in each public workspace. Freeze each project's exact command and dependencies before any agent run.
- [x] Require advanced tasks to span at least three production files, two changed test files, ten changed test cases, and 8 KiB of production edits. Bind the evidence and 600/1,200-second budget. Calibrate against real agent outcomes and report the observed time gap without claiming minute-long solves.
- [x] Require distinct source projects, source tree roots, test evidence, and starter trees across the ten family slots. Report all remaining overlap directly.
- [x] Keep the fixed ten-family cohort separate from the larger pinned H candidate pool. Verify every active project's revision, complete ancestry, license path and source-reader compatibility. Retain rejected registrations with reasons.
- [x] Probe deterministic H construction at 10, 50, 100, 250, 500, 1,000, 10,000 and 12,000 candidate attempts. The verified 12,000 request reports the actual 10,849-attempt ceiling and 10,384 reconstructed tasks. Report rejected candidates without refill, source coverage, task uniqueness, path overlap, complexity mix, time budgets, and per-source history skips. Docker admission and agent runs remain separate.

## 4. End-to-end validation

- [ ] Run changed upstream tests and the registered project suite on the clean fix tree and require them to pass.
- [ ] Run the same full acceptance set on the generated starter and require at least one relevant failure. Classify build/import/dependency errors separately as infrastructure holds.
- [x] Add a manually triggered GitHub Actions workflow that fetches and verifies pinned sources, builds the isolated runner, generates H tasks, writes a readable job summary, and uploads starter workspaces.
- [x] Run local coding agents on the previous ten-task cohort with fixed budgets and retain diagnostic timings, task outcomes and final workspace records.
- [x] Run local coding agents on the stronger-threshold cohort after GitHub admits its clean fixes and defective starters. All ten exited successfully with no timeouts; retain the test and environment caveats in the plan.
- [ ] Grade each submitted tree with the project tests and separate hidden behavior checks. Reject test edits and unrelated project-tree changes.
- [x] Produce and replay the diversity report from source, task, test, repair, and complexity records. The ten-run diagnostic cohort spans ten projects and four advanced tasks; this small sample does not establish long-run outcome diversity.
- [ ] Run the full V13 tests. Earlier LG3 verification had 86 passing tests and 12 storage-capacity holds when the host had about 116 MiB free. This broad production suite is separate from the H scale and workflow checks. Update the handoff with exact counts, timings, failures, and unresolved production gates.
