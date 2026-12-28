# Tasks | H7 multistage historical generation

[Spec](spec.md) · [Plan](plan.md) · [Evidence](results.md)

Test files live under `tests/full_application_rl/v13/local_generation_v3/`. Modules live under `experiments/full_application_rl/v13/local_generation_v3/`. Each story requires a failing test first, followed by the smallest useful implementation, a green run and refactoring under tests.

**Acceptance status** T020 verified a failed difficulty outcome. T031 accounts for all positions without refill. The [results](results.md) explain why replication and release remain open.

## Phase 1 | Setup

- [x] T001 Inspect H6, ADR-017, ADR-029, ADR-030, the research checklist and recorded data.
- [x] T002 Scaffold feature 011 with Spec Kit, document study controls and identify protected data paths.

## Phase 2 | US1 Source readiness

- [x] T003 [US1] `test_h7_discovery.py` Corrupt positions, pins, stream and duplicates. Demonstrate rejection and correct handling of absent mirrors.
- [x] T004 [US1] Implement h7_discovery.py and tools/lg3_h7.py discovery. Reconcile the indexed prefixes and ancestry evidence.
- [x] T005 [US1] Reproduce discovery independently on both archived databases.

## Phase 3 | US2 Whole features

- [x] T006 [US2] `test_h7_feature.py` Reject mixed ancestry, unrelated bundles and incorrect endpoints.
- [x] T007 [US2] Build h7_feature.py and tools/lg3_h7_feature.py. Reconstruct a real source interval and cumulative tests.
- [x] T008 [US2] Execute reference, alternative, starter, omission and shortcut controls twice.

## Phase 4 | US3 Persistent milestones

- [x] T009 [US3] `test_h7_trials.py` Fail on lost state, missing checks, hidden prompt disclosure and deadline reset.
- [x] T010 [US3] Implement h7_trials.py and tools/lg3_h7_trials.py. Carry solver output, record previous behavior and retain a shared clock.
- [x] T011 [US3] Run matched real B and C presentations and verify final grades.

## Phase 5 | US4 Optimization

- [x] T012 [US4] `test_h7_performance.py` Separate wrong answers, correct slow code, stable fast code and noise.
- [x] T013 [US4] Implement h7_performance.py and tools/lg3_h7_performance.py with a real historical benchmark and repeated controls.
- [x] T014 [US4] Verify baseline separation and two fresh solver grades on arm D.

## Phase 6 | US5 Diversity expansion

- [x] T015 [US5] `test_h7_sources.py` Reject invalid origins, unpinned revisions and duplicated ancestry. Retain failed starts.
- [x] T016 [US5] Implement h7_sources.py and tools/lg3_h7_sources.py. Pin three supplemental origins and execute historical witnesses.
- [x] T017 [US5] Replay registry and show source-level, executable and mechanism coverage.

## Phase 7 | US6 Agent comparison

- [x] T018 [US6] `test_h7_trials.py` Reject tampering, unpaired contrasts, reused draws, changed configuration and false completion.
- [x] T019 [US6] Run and replay genuine A through E with tools/lg3_h7_trials.py and preserve missing arms.
- [x] T020 [US6] Verify 20 advanced representatives, phase isolation, difficulty, length and mechanism counts. Document remaining gaps.

## Phase 8 | Cross-cutting verification

- [x] T021 Run V13 regression tests, Ruff lint and format, check all new files and inspect diffs.
- [x] T022 Update results.md, docs/development/progress.md, docs/development/handoff.md and docs/architecture/file_map.md.
- [ ] T023 Check SC-701 through SC-706, verify repository delivery and send the completion email only when all required conditions pass.

## Dependencies and execution order

S1 provides the stable candidate identity. S2A and S3 can validate individual examples while S1 runs. S4 uses a separate catalog. S2B depends on the S2A interface. S5 needs verified inputs from A through E. No gate may substitute one arm's evidence for another.

## Extensions required by the experiments

- [x] T024 [US1] Preserve failed registrations and missing-mirror recovery diagnostics in `tools/lg3_h7_recovery.py` and `test_h7_recovery.py`.
- [x] T025 [US2] Add 3-change file projections, immutable native subtests and positive and negative controls for INI, timezones and dependencies. Verify their exact inventories in two independent rounds.
- [x] T026 [US2] Materialize the bounded series, linked Pluggy and mock assertions with the same verified execution contract. Retain failed attempts.
- [x] T027 [US4] Repair final check parity in the LFU comparison and bind D/E costs to raw CPU cells and submitted source. Keep old diagnostics replay-only.
- [x] T028 [US5] Verify the supplemental three-stage features with independent alternatives and confirm the family cap before freezing.
- [x] T029 [US6] Reproduce untrusted diagnostics and reject missing receipts, edited submissions and invented rosters. Check the actual solver file boundary on the host.
- [x] T030 [US6] Freeze 20 tasks from 14 projects. Persist all 100 primary and 100 comparison keys and establish read-only progress reporting.
- [x] T031 [US6] Finish primary and matched attempts. Recalculate the predeclared estimates from independent records. All 200 positions have dispositions, including four interruptions.
- [ ] T040 [US6] Replicate on fresh families before any held-out statement. No eligible unseen families remain in the verified catalog.

## Follow-up within S1, S2 and S5

- [x] T032 [US6] Account for the stopped calibration wave. Retain each reservation, distinguish unobserved time from a timeout, refuse a live or completed turn, and verify unrelated draws can continue. No refill.
- [x] T033 [US1] Rebuild a separate list of linked changes whose edits cross module boundaries. Count repeated symbols, tests and interaction evidence on fixed first-parent history. Audit duplicates, source overlap and every exclusion. Never promote a structural signal to a measured score.
- [x] T034 [US2] Validate larger features as separate development leads, including attempts at version range reasoning, protocol state and class construction. Retain unavailable cases. Keep both their starters and grades out of the exposed panel.
- [x] T035 [US6] Reconcile the scheduled cohort with raw receipts, interrupted and withheld stages. Report the observed breadth of solver edits, time, paired differences and why any criterion remains unsatisfied. Preserve the original thresholds and report any replication shortfall.

- [x] T036 [US1] Reproduce missing guest dependencies by first revision, validate wheel digests, preserve raw unsuccessful runs and replay the 13 endpoint checks without changing the V12 limits.
- [x] T037 [US6] Withdraw both observations of the underspecified version-range ticket. Enforce replay-only access and separate the corrected contract, controls and solver records under fresh identities.
- [x] T038 [US3] Derive stage dependencies from repeated omission controls. Compile requested stage count and measured depth independently, report shortages and preserve the complete underlying feature.
- [x] T039 [US6] Add first-failure, recovery, regression and all-stage success diagnostics. Run the prospectively defined matched four-stage study and verify its replay under separate identities.
