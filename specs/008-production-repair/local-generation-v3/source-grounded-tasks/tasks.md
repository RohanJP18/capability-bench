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
- [x] Require at least three changed production files, two changed test files, ten changed test functions and 8 KiB of actual changed production lines for the 1,200-second budget. Use 600 seconds otherwise.
- [ ] Calibrate the new advanced tier against real agents. The ten earlier timing observations used inflated counters and cannot answer this question.
- [x] Require distinct source projects, source tree roots, test evidence, and starter trees across the ten family slots. Report all remaining overlap directly.
- [x] Keep the fixed ten-family cohort separate from the larger pinned H candidate pool. Verify every active project's revision, complete ancestry, license path and source-reader compatibility. Retain rejected registrations with reasons.
- [x] Probe deterministic H construction at 10, 50, 100, 250, 500, 1,000, 10,000 and 12,000 candidate attempts. The verified 12,000 request reports the actual 10,849-attempt ceiling and 10,384 reconstructed tasks. Report rejected candidates without refill, source coverage, task uniqueness, path overlap, complexity mix, time budgets, and per-source history skips. Docker admission and agent runs remain separate.

## 4. End-to-end validation

- [x] Verify reference passes on the upstream change tests and registered suite paths present in each snapshot. All ten preview references passed.
- [x] Verify matching test collection and at least one failed test body in a changed file that passed on the reference for all ten preview starters. Neither h11 advanced candidate collected the same tests.
- [ ] Admit six core and four advanced projects under V4. All 8,772 commits in the ten pinned histories produce only three structurally advanced records in two projects. Packaging alone passed both test gates. The fixed cohort is short by three advanced projects.
- [x] Add a manually triggered GitHub Actions workflow that fetches and verifies pinned sources, builds the isolated runner, generates H tasks, writes a readable job summary, and uploads starter workspaces.
- [x] Run local coding agents on the previous ten-task cohort with fixed budgets and retain diagnostic timings, task outcomes and final workspace records.
- [x] Run local coding agents on the stronger-threshold cohort after GitHub admits its clean fixes and defective starters. All ten exited successfully with no timeouts; retain the test and environment caveats in the plan.
- [x] Regrade each eligible submission for the V4 preview on public project tests and independent behavior cases kept outside the workspaces. All ten tasks have a passing submission. The first advanced attempt exited 101 with no usable submission. Retain that outcome alongside the fresh retry. Formal signed evaluation remains separate.
- [x] Replay the preview from source, retain all rejections and report actual edit variety and source concentration. A fixed-roster scan found 735 distinct exact edits and 730 normalized patterns among 737 reconstructed records. The five largest projects supply 86.4% of the records.
- [x] Run the full V13 tests. The final suite passed 1,552 tests and skipped 47. Record resource-related failures from the initial run and the unchanged gates in the handoff.
