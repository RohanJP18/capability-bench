# H9 | Implementation backlog

[Acceptance criteria](spec.md) · [Implementation](plan.md) · [Scoring](contracts/protocol.md) · [Runbook](quickstart.md)

Checked boxes denote completed work on that item. The [run evidence](results.md) determines each sprint exit separately. Real-input milestones remain open where only the synthetic path passed. Use a failing end-to-end case first, then targeted failing tests, the smallest passing change and a clean rerun. Keep the original failure and the passing command in `specs/013-h-feature-pilot/results.md`. Use the Python modules and corresponding tests under the following roots.

- `P` = `experiments/full_application_rl/v13/local_generation_v3/`
- `T` = `tests/full_application_rl/v13/local_generation_v3/`
- `F` = `specs/013-h-feature-pilot/`

The sprint exits run from 1 through 5. Build the offline parts of sprint 5 before launching the live part of sprint 4. The execution order is T001 to T022, T025 to T027, T023 to T024, then T028 to T029. Tasks marked [P] can proceed concurrently after the preceding unmarked prerequisite within the sprint. Keep ownership of shared CLI, manifests, policy and integration in one worktree. Never run an early solver pilot on candidates pending selection.

## Sprint 1 | Can we find enough real changes?

US1 · FR-901, FR-902 · SC-901, SC-902

- [x] T001 [US1] Reproduce the current assertion-only rejection through the H8 entry point on an isolated development example. Capture the command, public symptom and loss counts in `F/results.md`. Add the failing H9 CLI discovery case to `T/test_h9_cli.py`. Leave H8 intact.
- [x] T002 [P] [US1] Write negative cases in `T/test_h9_history.py` for an unavailable pin, reserved family, fork alias, root commit, first-parent merge, test rename, generated file and parameter-only change.
- [x] T003 [P] [US1] In `T/test_h9_cli.py` require identical digests in independent empty directories, reversed source order and interrupted recovery. Reject changed policy, stale inputs and unbounded expenditure.
- [x] T004 [US1] Implement `P/h9_history.py` source admission and stable enumeration with both streams, operation grouping and ranked evidence. Preserve raw losses, including no-feature projects.
- [x] T005 [US1] Implement `tools/lg3_h9.py` preflight, discovery and read-only inspection with the private ledger adapter. Test policy and storage admission before any expensive work.
- [x] T006 [US1] Run the [screen](research.md), reconcile counts, then run the new scanner twice. Record the funnel by project and family, deduplicated capacity and representative rejection causes in `F/results.md`.

**Exit** At least ten distinct leads can fit the family quotas across five independent projects. If short, identify the first restrictive filter. Additional development pins require a new recorded input edition. No construction expenditure on an infeasible roster.

## Sprint 2 | Can we generate the complete task?

US2 · FR-903, FR-904 · SC-901, SC-903

- [ ] T007 [US2] Start `T/test_h9_cli.py` with one real development change lacking an executable function example. Require an end-to-end ticket, parent, protected tests and working reference. Mark that example exposed.
- [x] T008 [P] [US2] Add `T/test_h9_guest.py` cases for missing dependencies, changed test inventory, skipped targets, failed collection, unintended import failure, unstable output and a valid missing API during a test.
- [x] T009 [P] [US2] Add `T/test_h9_tasks.py` cases for changed requirements, shared helpers, redundant assertions, ambiguous dynamic checks, private literals, future files, leaked history, unsafe paths and a missing public clause.
- [x] T010 [US2] Implement offline baseline inventories, exact source overlays, assertion receipts and fresh workspaces in `tools/lg3_h9_guest.py`. Test guest isolation and resource failure handling.
- [x] T011 [US2] Implement `P/h9_tasks.py` restoration, public evidence extraction, assertion mapping, disclosure checks and solver projection. Require the same suite on every solution. No upstream repository execution on the host.
- [ ] T012 [US2] Wire construction into `tools/lg3_h9.py`. Rebuild one case twice, inspect public and private projections separately and repeat on the fixed discovery pool. Record both native baselines, starter failures and reference passes per task.

**Exit** Ten eligible, unexposed starters meet family capacity and the non-docstring requirement. If construction fails, separate environment loss from missing public evidence or unsupported assertions. Never hand-fix an individual task.

## Sprint 3 | Are partial solutions insufficient and tasks diverse?

US1, US2 · FR-905, FR-906 · SC-901, SC-902, SC-903

- [x] T013 [P] [US2] Add tests in `T/test_h9_controls.py` for an unrelated conjunction, inseparable edits, an accepted incorrect shortcut, true joint behavior, reference copies, a legitimate simpler alternative and a failed blind build.
- [x] T014 [P] [US1] Add tests in `T/test_h9_select.py` for transitive exposure, a fork, renamed spans, parameter clones, unsupported categories, one dominant family, insufficient types, greedy dead ends and search exhaustion.
- [x] T015 [US2] Implement bounded control proposals, independent blind builds, two-round receipts and machine-evidenced categories in `P/h9_controls.py`. Require every cell of the interaction table and all protected outcomes.
- [x] T016 [US1] Implement lineage closure, quotas and deterministic selection in `P/h9_select.py`. Cross-check small cases against exhaustive sets. Reject a duplicate even when its removal costs the tenth seat.
- [ ] T017 [US2] Wire qualification into `tools/lg3_h9.py`. Reconcile controls, costs, review records, public-view digests and exposures. Repeat deterministic reconstruction with authenticated builder artifacts.
- [ ] T018 [US1] Seal the ten-task selection in `tools/lg3_h9.py` and prove a changed input invalidates replay. Record all rejected leads, primary challenge evidence and the project by challenge matrix in `F/results.md`.

**Exit** Ten eligible lineages in five or more independent projects, at most two per family, four or more demonstrated challenge types and at most three of each. If any check fails, record the loss and keep solver dispatch disabled.

## Sprint 4 | Does the agent actually struggle?

US3 · FR-907, FR-908 · SC-903, SC-904, SC-905

- [x] T019 [P] [US3] Add failing tests to `T/test_h9_trials.py` for 30 unique assignments, boundary timestamps, missing snapshots, interrupted launch, duplicate receipts, cross-task grade substitution, mixed outcomes and zero-solve audits.
- [x] T020 [P] [US3] In `T/test_h9_cli.py` run a synthetic full campaign with a fake runner. Exercise no-network isolation, denied private access, no replacement, rejected profile substitution, unknown dispatch state and exhausted storage.
- [x] T021 [US3] Implement scheduling, immutable submissions, double grading, control reproductions and S/F/U accounting in `P/h9_trials.py`. Bind the selected roster to the full assignment manifest before any dispatch.
- [x] T022 [US3] Wire freeze and evaluate in `tools/lg3_h9.py`. Run the synthetic campaign twice. Verify no active agent during grading, no prompt changes, no late writes and no previous-session access.
- [ ] T023 [US3] Before a live launch require all validation, replay and reporting code from T025 to T027 to pass offline. Verify runtime, authority, budget, time limits and disk reservation. Seal the assignments once. Run three rounds with no outcome-driven changes.
- [ ] T024 [US3] Reconcile 30 slots, two grades for every submission, control reruns and independent zero-solve reviews. Record times, failures, incomplete reasons and costs in `F/results.md` without exposing protected evidence.

**Exit** Every slot accounted for. Only 30 scorable attempts complete measurement. An operational fault stays visible. A quality miss is a valid experiment outcome.

## Sprint 5 | What does the evidence justify?

US4 · FR-909 · SC-901 to SC-906

Build and test the offline decision path before T023. The live decision depends on T024.

- [x] T025 [US4] In `T/test_h9_trials.py` check every [decision example](contracts/decision-examples.json), one-nanosecond boundaries, undefined median, denominator integrity, altered clocks, exposed tasks and missing audit evidence.
- [x] T026 [US4] In `P/h9_trials.py` implement decision and independent replay from underlying artifacts. Refuse summaries as input evidence. Recompute identities, quotas, control grades, assignments, times and all six criteria.
- [x] T027 [US4] Wire report and replay into `tools/lg3_h9.py`. Exercise corruption tests and a zero-dispatch replay in `T/test_h9_cli.py`. Run focused checks and full V13 regression before live evaluation.
- [ ] T028 [US4] Replay the sealed live edition in a fresh process. Publish the ten-row matrix, cost and yield by stage, primary failures, uncertainty and final decision in `F/results.md`. Include all unsuccessful editions.
- [x] T029 [US4] Recheck the [quality checklist](checklists/requirements.md), update `F/quickstart.md`, `docs/architecture/file_map.md`, `docs/development/progress.md` and `docs/development/handoff.md`. Preserve prior artifacts and all exclusions.

**Exit** An independent replay agrees with the ledger and the report. A PASS allows a new scale proposal. On MISS investigate the failed requirement or shortcut using exposed development data. On INCOMPLETE identify the exact missing evidence. On INVALID isolate the affected edition. Never pool editions to reach ten.
