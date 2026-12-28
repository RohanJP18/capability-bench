# Tasks | H8 automatic feature discovery

[Spec and gates](spec.md) · [File map and interfaces](plan.md#project-structure-and-interfaces) · [Runbook](quickstart.md)

**Status** In development. [Evidence and remaining gates](results.md) distinguish tested behavior from unmet experimental outcomes. Every sprint requires a recorded failing example, a passing implementation and a regression check. Start each bug fix with the closest real command reproduction. Record the exact input, failure and subsequent passing evidence. Keep rejected fixtures.

Paths below use `P` for `experiments/full_application_rl/v13/local_generation_v3/` and `T` for `tests/full_application_rl/v13/local_generation_v3/`. Production here means generator logic under test. Existing H7 and LG3 behavior stays unchanged.

## Sprint 1 · One complete path (US1, FR-801 to FR-803)

- [ ] T001 Fail `T/test_h8_cli.py` on an end-to-end command with healthy real snapshots, one missing dependency, an unsafe file and a repeated fork. Check zero case-specific arguments. Reproduce the prior setup and continuity failures in isolation.
- [x] T002 Fail `T/test_h8_sources.py` on leaked family, divergent ancestry, changed collection and unavailable lock. Fail `T/test_h8_store.py` on an interrupted receipt and a duplicate reservation.
- [x] T003 Implement `P/h8_sources.py` and `P/h8_store.py` with complete registrations, split checks, guest identity and immutable operations.
- [x] T004 Implement `tools/lg3_h8.py` and `tools/lg3_h8_guest.py` preflight, safe baseline invocation and an atomic smoke path. Use real offline execution for project behavior.
- [x] T005 Add the smallest failing trace, cut, prompt, control and projection examples in `T/test_h8_trace.py`, `T/test_h8_extract.py`, `T/test_h8_contract.py` and `T/test_h8_controls.py`. Implement the narrow happy path in their paired modules before generalizing.
- [x] T006 Demonstrate three fully verified tasks across three families and the blocked fourth input. Reproduce from a second clean working directory. Record evidence in `specs/012-h-feature-discovery/results.md`.

## Sprint 2 · Discover automatically (US1, FR-804 to FR-806)

- [ ] T007 Fail `T/test_h8_trace.py` on setup leakage, parameter aliases, background work, alternate source encodings, dynamic calls and tracing caps.
- [ ] T008 Fail `T/test_h8_discovery.py` on fixture-only overlap, duplicate seeds, worker order and a shared helper dominating the index. Fail `T/test_h8_extract.py` on invalid restoration, shared branch damage and import breakage.
- [x] T009 Implement phase-aware collection in `tools/lg3_h8_guest.py` and `P/h8_trace.py`. Check the baseline without tracing before trusting evidence.
- [x] T010 Implement `P/h8_discovery.py` grouping and cap reporting. Add reversible multi-body and guarded branch extraction to `P/h8_extract.py`.
- [ ] T011 Process 100 development seeds and reproduce at least ten verified features from five families. Report all losses and bound checks.

## Sprint 3 · Fair tasks (US2, FR-807 to FR-809)

- [x] T012 Fail `T/test_h8_contract.py` on ambiguous behavior, a private-helper requirement, an unsupported predicate, a bad example and a leaked future clause.
- [ ] T013 Fail `T/test_h8_controls.py` on a copied solution, surviving shortcut, equivalent mutation, changed test inventory and reused control receipt. Probe real boundary canaries in `T/test_h8_cli.py`.
- [x] T014 Extend `P/h8_contract.py` with typed clauses, public rendering, example checks and evidence links. Extend `P/h8_controls.py` with independent solutions, targeted counterexamples and two physical verification rounds.
- [ ] T015 Audit ten automatically produced tasks across five families. Any manual repair fails automatic admission. Preserve the provenance and outcome of every rejected witness.

## Sprint 4 · Discriminate difficulty (US3, FR-810 to FR-812)

- [x] T016 Fail `T/test_h8_milestones.py` on a redundant assertion, artificial dependency, cycle, unbuildable intermediate state and regression. Fail `T/test_h8_select.py` when duplication inflates a score.
- [x] T017 Fail `T/test_h8_cost.py` on fast wrong, correct slow, noisy input, unequal outputs, mismatched clocks, stale baselines and a workload that misses the intended path.
- [ ] T018 Implement `P/h8_milestones.py`, `P/h8_cost.py` and the scoring portion of `P/h8_select.py`. Verify whole, staged, timed and joint examples with the required controls.
- [ ] T019 Fail pilot tests in `T/test_h8_trials.py` on eligibility, overlapping pairs, rank ties and misclassified interruption. Implement a minimal admitted pilot adapter in `P/h8_trials.py` and the pilot commands in `tools/lg3_h8.py`.
- [ ] T020 Freeze ten matched pairs and run the 60 fresh development attempts. Record the pilot decision, error analysis and every failed edition. Resolve weak signals using new development lineages before scaling.

## Sprint 5 · Batch production (US4, FR-813 to FR-815)

- [x] T021 Fail `T/test_h8_select.py` on same behavior across forks, changed identifiers, alternate presentations, quota deficits, assignment cap exhaustion and missing mechanism evidence.
- [ ] T022 Fail `T/test_h8_store.py` and `T/test_h8_cli.py` on process death before and after dispatch, full disk, an unavailable dependency, reordered workers and unauthorized access to confirmation.
- [ ] T023 Implement deduplication, balancing and deterministic selection in `P/h8_select.py`. Add bounded work queues, checkpointing and admission to `P/h8_store.py` and `tools/lg3_h8.py`.
- [ ] T024 Freeze the generator. Rehearse confirmation only on disposable development inputs. Generate the 80 calibration tasks under the locked policy. Measure the cumulative prefixes reached, resource use and restart behavior. Check SC-801 to SC-804 for all applicable calibration evidence.

## Sprint 6 · Real qualification (US4, FR-816 to FR-819)

- [x] T025 Fail `T/test_h8_trials.py` on changed policy, stale receipts, leaked solver state, clock expiry, false speedup, regression, grade disagreement and missing assignment. Test each metric at the threshold and one unit on either side.
- [ ] T026 Fail `T/test_h8_cli.py` on an all-easy cohort, a mix of trivial and impossible tasks averaging 30%, a failed calibration followed by confirmation, dropped exclusions, duplicate task counts and a replay that invokes a solver.
- [ ] T027 Complete `P/h8_trials.py` and `tools/lg3_h8.py` for frozen draw scheduling, isolated grading, failure attribution, reports and independent replay.
- [ ] T028 Preflight and execute 400 fresh calibration attempts. Verify raw evidence, coverage, rates, uncertainty, time and failure causes. Enforce the conditional confirmation rule.
- [ ] T029 Generate 20 tasks from untouched families with the same locked generator. Verify the combined unique seed and output counts. Freeze and execute 100 confirmation attempts only after admission. Independently recompute all SC-801 through SC-807 predicates.
- [ ] T030 Rebuild, run integration and V13 regression checks, inspect the actual diff and all new files. Record exact commands, resources, observed outputs, remaining gaps and reproducibility limitations in `results.md`. Update the runbook and living docs listed in the plan. Only mark the iteration complete if all seven gates pass.

## Additional regressions completed during discovery

- [x] T031 Reproduce upstream fixture collection, inventory drift, warning accumulation and an empty infrastructure failure. Validate narrow declarative collection settings and explicit warning filters in the real guest.
- [x] T032 Reproduce lost generator operations and verify lazy omission, ordinary nested helpers, inverse bytes, a constant iterator and unchanged legacy neighbor replay.
- [x] T033 Screen before consuming draft capacity. Bind each smaller composition to a single real invocation, account for failed attempts and cap work per admitted seed.
- [x] T034 Rebuild cumulative references across a three-node dependency chain. Check prior test retention, previous ledger isolation, paired receipts and replay. Keep staged qualification separate.
- [x] T035 Demonstrate ordered fallback with both provider omissions, a targeted dispatch failure, a passing fallback and an unchanged inventory. Retain the old unranked parent decision.
- [x] T036 Apply exposure closure to earlier development drafts before pairing. Check transitive overlap, stale evidence, repeated inputs and feedback-free reports.

## Dependencies and parallel work

The vertical slice comes first. Trace attribution and extraction tests may proceed separately once the trace contract is fixed. Public requirements and independent controls can then proceed in parallel with shared fixtures. Milestone and timing modules have disjoint paths. Keep a single owner for CLI integration, SQLite writes and split locking. Serialize timing and resource-heavy verification. Never overlap calibration tuning with confirmation.
