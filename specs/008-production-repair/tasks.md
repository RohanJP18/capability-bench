# PR13 · Test-first work orders

Read [plan.md](plan.md) and [contracts.md](contracts.md) together. These are future build and verification commands, never evidence that the software already exists. The order is P1–P6 in the plan. Split tasks with multiple phases at their indicated proof boundary. All files below are proposed adds under `experiments/full_application_rl/v13/` for production, `tests/full_application_rl/v13/` for tests, and `results/full-application-rl/v13/<study>/` for local proof. No V12 edits. Every command is run at the repository root. A preflight for a phase also lists the approved updates to progress, handoff, file map and applicable ADR. No test downloads dependencies, runs private assessment code, calls a paid model or updates weights on the user's machine by default.

## Repeatable execution contract

For each T number create the named test module first. For each named test in that module repeat this cycle before starting the next behavior.

- [ ] RED. Write the specified positive and adversarial assertions over a small temporary fixture. Run the command below for the single test (`-k` with its exact name). Observe the intended assertion failure on an unimplemented behavior after a minimal importable stub. A collection error, unexpected crash or skipped test is insufficient.
- [ ] GREEN. Implement only the corresponding named functions and invariants from contracts.md in the listed module. Run that test again. Require zero failures, skips and unexpected warnings. Refactor and rerun the module. Store the red and green exit code, diagnostic, node ID, fixture digest and code digest in the phase evidence.
- [ ] PROOF. Run the component command, then rerun the whole local suite. Validate the proof against raw parents and required fields. Inspect untracked files, changes and resource measurements. Record failures and missing prerequisites. A later explicitly approved commit may group only this reviewed slice.

**PowerShell harness specification.** The first task adds `__init__.py`, `__main__.py`, `records.py` and the test package initializer. Provide the following CLI as part of that first slice. Each component registers only after its tests exist. No automatic discovery of external plugins. `check` uses temporary fixtures, no secrets or networking. `verify` only reads previously captured live or study receipts and writes a verification report. It cannot start runs. `execute` requires the exact separate signed study, explicitly granted mode, bounded resources and all parent locks before effects. It never reads credentials for check or verify. Missing evidence returns 2, a contradiction returns 1, validated scope returns 0. Neither mocks nor provisional runs can satisfy the live gate.

```powershell
$python = ".\.venv\Scripts\python.exe"
$package = "experiments.full_application_rl.v13"
$tests = "tests/full_application_rl/v13"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
# Example RED or GREEN cycle
& $python -m pytest "$tests/test_ledger.py" -k test_unknown_after_send -x -q
# Example complete local cycle
& $python -m pytest $tests -q -W error
& .\.venv\Scripts\ruff.exe check experiments/full_application_rl/v13 $tests
& $python -m $package check T01 --study fixture
# Future approved runs only. $study is the full signed manifest digest.
& $python -m $package execute T04 --study $study
& $python -m $package verify T04 --study $study
```

**Command and path expansion for every row.** Use `& $python -m pytest "$tests/test_<stem>.py" -q -W error` then `& $python -m $package check Tnn --study fixture` for the exact stem and number below. After the approved run use `& $python -m $package verify Tnn --study $study`. Each writes `results/full-application-rl/v13/<study>/proof/Tnn.json` through an atomic pointer to an immutable report, retaining prior reports. The fixture directory never overlaps an actual digest. This table is also the module map. Every work order includes its listed test, production module, registration in `__main__.py` and that proof path.

| ID | Phase and story | Stem for module and test | Required proof payload in addition to Receipt |
| --- | --- | --- | --- |
| T01 | P1 US5 | ledger | ledger sums, fences, physical IDs, intents, crash disposition and authorization attempts |
| T02 | P2 US1 | sources | rights matrix, parent links, exclusions, image key and duplicate-build inventory diffs |
| T03 | P3 US1 | generators | mode census, AST anchors, traced edges, reviewed codebook, unique starter index and mask IDs |
| T04 | P1/P2 US2 | sessions | capability probe, reset pairs, workspace and process evidence, resource and revocation events |
| T05 | P1/P3 US1 | grading | locked oracle pair, control vectors, hidden panel hashes, timing, false accepts and false rejects |
| T06 | P3/P5 US4 | partition | family and content graphs, planted controls, lookup and localization outputs, sealed split counts |
| T07 | P4 US4 | calibration | attempt matrix, missingness, intervals, budgets, sensitivity, eligibility and successor decisions |
| T08 | P5 US2 | experts | full attempt ledger, observation hashes, workspace deltas, recoveries and replay comparisons |
| T09 | P5 US3 | selection | components, lookup hits, candidate scores, solver nodes, quota counts and mask audit |
| T10 | P5/P6 US3 | learning | math test vectors, optional real weight deltas, gradients, update receipts, transfer contrasts |
| T11 | P5/P6 US3 | release | manifests, cards, row hashes, projection, scan, signature, revocation and foreign key results |
| T12 | P1/P2/P5 US5 | operations | host inventory, admission bounds, queue and latency samples, restore, chaos and cost reconciliation |
| T13 | P1/P5/P6 all | pipeline | ordered dependency graph, gate vector, version, role and raw count reconciliation, blockers |

The envelope carries proof schema, scope, subject, code revision, input digest, parent vector, start/end UTC, status, reasons, test ID to assertion and observed value map, and the listed payload as typed canonical records or validated Blob references. A checker regenerates each statistic from its raw receipts. One missing required artifact blocks the stage. A forged success flag cannot pass.

## T01 · Control before effects

- [ ] `test_unknown_after_send` simulates a 100-unit cap, 40 settled, 50 reserved. Deny 11. Kill the process after intent and before receipt. Restart with no resends and 50 still encumbered. Signed late evidence settles exactly once. A missed receipt keeps full liability.
- [ ] `test_fence_and_grant` races two claims, expires one across a boot, redelivers a receipt and mutates model, request, tariff, quota and role. One valid claim succeeds. Unauthorized effects and stale commits equal zero. A duplicate returns the original ID. Missing grant denies all effects.
- [ ] `test_proof_cannot_dispatch` rejects duplicate JSON keys, a mismatched digest, a float and a fixture pretending to be a live run. Check and verify must have no outbound effect. Implement freeze, claim, settle and exact transitions before any broker.

## T02 · Admit new repositories

- [ ] `test_source_family` collapses two forks with a shared commit. Admit a clean archived linked issue. Reject mutable history, a post-fix issue, leaked solution, unapproved license, symlink, path collision and oversized archive.
- [ ] `test_two_clean_builds` requires equal independent inventories. Change one wheel byte under the same name, suppress a native test or modify a resolution. Invalidate the cache. On the final live run require ten qualifying families, two newly onboarded without authored anchors.

## T03 · Count mechanisms and coupling

- [ ] `test_three_origin_independence` disables two generators in turn and requires the third to emit a working proposal from Source alone. Repeated seed gives the same ordered IDs. Equivalent parameters and renamed copies earn no new mechanism. Test exhaustion and missing attestations.
- [ ] `test_coupling_interventions` asserts the four cents outcomes from I and all eight masks for a three-node chain. Disjoint failures, a compensating partial success, an unexecuted edge and a lost preservation witness reject coupling. Require a trace and full census. Test 499 versus 500 candidates, 29 versus 30 mechanisms and the final C06 quotas.

## T04 · Prove live isolation

- [ ] `test_public_transition` checks in-episode persistence, malformed-action cost, duplicate ID, conflict, stale epoch and owner, restoration, truncation, clean restart and missing submission. A failed pytest invocation leaves valid edits. Unknown new solutions can be submitted.
- [ ] `test_live_boundary` uses supervised inert probes for immutable tests, scratch persistence, links, quota, extra process, guest network denial, key absence, cross-owner sentinel and overlay teardown. Recorded restricted BuildKit replay must fail the live admission check. Require the 300 paired trials, full negative matrix and real guest telemetry. A stuck process cordons the host.

## T05 · Test the verifier itself

- [ ] `test_chunked_compatibility` replicates the frozen expression difference and, once approved, invokes the actual locked package on omitted, 0 and −1. Under the explicit preserve-errors fixture the clamp fails, a different loop passes. An unspecified negative domain cannot silently become a requirement. Preserve all V12 bytes.
- [ ] `test_independent_panels` demands agreement by two independent oracles, rejects a shared author, an invalid held-back survivor, equivalent wrong patch, poisoned overfit, missing partial, disagreeing repeat and valid alternate rejected by syntax. Require both challenge and qualification failures on the starter, repeat controls and full inventory.
- [ ] `test_terminal_matrix` covers a correct submission (1,1), correct workspace without submission (0,1), wrong syntax (0,0), transport loss (null,null), inconsistent runner (null,null) and ambiguous timeout (null,null). Extra frames, bool as int, stale nonce and unexpectedly skipped tests cannot earn a positive reward.

## T06 · Break shortcuts before inference

- [ ] `test_v12_shortcuts` reconstructs A1's 10/10 and 60/60 from the original public fixture and A3's four exact retrieval counts. The old prompts fail blind admission. Also test a public contract that contains no target name and a unique unrelated patch which cannot apply.
- [ ] `test_split_bridge` checks a training-to-test transitive clone, prior V12 content, cross-path rename, changed literal and held-back neighbor. Assert full quarantine on a true cross-family bridge and no disclosure from the sealed service. Detect the 100 planted positives at the declared false-alert ceiling.
- [ ] `test_exact_cells` reconstructs 90/30/30, 45/45/60 and 15 development dependencies. Removing the last eligible test member holds the campaign, with no role reassignment. Recheck on actual C08 traces.

## T07 · Calibrate and feed back

- [ ] `test_paired_draws` asserts 450 unique development draws, equal IDs and budgets within pairs. For c=2 of 5 assert pass@1=0.4, @3=0.9 and @5=1.0. Remove a response and require withheld estimates and bounded sensitivity. A replayed request cannot fill the hole.
- [ ] `test_signal_and_adaptation` detects the A2 60/60 ceiling without promoting the old study. For 0/8 and 8/8 reject both. Accept 3/8 then 5/8 for RL, exclude 1/8 replication. Require the teacher floor for SFT. Test each regeneration branch, gap ties and refusal of holdout and training profiles. Check 108 budget draws and separate timeouts.
- [ ] `test_observable_workflow` scores localization and confirmed test-protocol compliance separately. A constant fail/pass predictor receives zero diagnosis points and zero workflow points without authenticated tool calls. A real pre-edit failure and confirmed passing rerun receive compliance credit only. Late locate yields no localization credit. Distinguish syntactic validity, public test success and private terminal grade.

## T08 · Recover in a persistent workspace

- [ ] `test_revision_is_observation` demonstrates the legacy A5 raise on a restricted synthetic fixture and requires a new public failure to remain an ordinary observation. Repair a second file, rerun the same assertion, pass independent grade and replay twice. Assert one natural recovery.
- [ ] `test_false_recovery` excludes identical rerun, changed test, fabricated tool output, restored earlier answer, stale read, missing submit, script and unexplained replay drift. A crash-resumed sample cannot count toward the natural quota. Verify one policy cannot see the other expert's session.

## T09 · Verify selected data at token level

- [ ] `test_selection_optimality` compares the bounded search to exhaustive enumeration on a small fixture with ties, duplicate clusters and scarce recoveries. A greedy highest-quality row would block the last required recovery. Check exact caps, second lookup, no solution and node exhaustion. Verify all 50 chosen IDs and every excluded reason.
- [ ] `test_target_positions` decodes every token in a multi-turn recovery. Assert zero targets on tool output, forced text, padding, failed or reverted changes and hidden content. Assert exact action alignment, one shift and a surviving edit. Include multibyte text, overwritten changes, truncated context and an action touching two spans.

## T10 · Verify learning before training

- [ ] `test_policy_gradient` compares an exhaustive tiny MDP to finite differences. Verify [1,0,0,0] advantages, uniform groups, stochastic EOS, no likelihood on forced tokens, temperature, stale hash, altered log probability, zero-gradient rejection, KL stop and identical resumed update. Deliberately perturb a gradient sign and require detection.
- [ ] `test_supervision_controls` checks episode-normalized loss and edit-only ablation on tiny tensors. Check unmasked-label counts and base immutability. Require a frozen toy positive and negative control. A lower teacher-forced loss with unchanged task pass rate never produces a transfer claim.
- [ ] `test_sealed_contrast` checks 630 and 4,200 draw plans, fixed endpoints, two-family claim refusal, missing pair, regression guard and seeded cluster interval on known vectors. Confirm no holdout optimization. Real model training and sealed scoring remain separate gated runs.

## T11 · Verify a release from raw parents

- [ ] `test_release_round_trip` reconstructs grouped rows, masks and provenance in both formats from a read-only snapshot. One mismatched count in a card, wrong type, missing parent, omitted turn, secret canary or private field holds release.
- [ ] `test_revocation_and_atomicity` interrupts before and after the registry commit. Only a fully verified pointer is readable. Revoke a source right and require denial on every descendant, including an already staged version.

## T12 · Test resource and crash limits

- [ ] `test_resource_admission` asserts W=4 in the example, W=0 below reserves, backpressure at 2W, writer lag hold, full rolling tokens, quota drift, host loss and 30 units per accepted row. Reconcile every attempted, missing and admitted job.
- [ ] `test_crash_cutpoints` interrupts before and after lease, reservation, SEND_INTENT, receipt flush, workspace checkpoint, grade commit, checkpoint rename and release pointer swap. Test disk full, corrupt blob, busy database, lost dependency, stale backup and late receipt. Ten repetitions per point. Require no unexplained resends or orphan accepted data.
- [ ] `test_capacity_evidence` verifies alternating 1/2-worker live workloads with the same verdicts, warm-up exclusion, speedup, latency and admission targets. Synthetic timing, pooled denominators and missing hardware telemetry cannot pass.

## T13 · Cold integration and release decision

- [ ] `test_one_complete_lineage` starts from empty temporary storage and the I fixture. Trace locks, four masks, localization, partial repair, correction, grading, C09 target IDs, staging and exact reconstruction. A small fixture verifies mechanics only. A real promotion requires the complete T01–12 scope, all parent IDs and actual denominators.
- [ ] `test_fail_closed_lineage` changes one source byte after approval, drops a negative witness, duplicates a receipt, removes an inference result and injects a sealed-only canary ID into a training context. Each independent fault must stop the affected descendant. A valid unrelated branch remains auditable. A legitimate public probe ID survives projection.
- [ ] `test_promotion_levels` runs the full gate vector for a failed task, absent mixed groups, unknown spend, successful research export, descriptive pilot and withheld or accepted replication. Show explicitly that SFT data qualification does not imply RL readiness or transfer. Rebuild the same release from a verified ledger snapshot and compare all semantic hashes.

## Required adversarial cases by phase

These are mandatory independent tests under the same modules, RED/GREEN commands, report paths and T IDs above. They also specify the cold-review regressions.

| T ID | Additional test and exact assertion |
| --- | --- |
| T01 | `test_reserve_send_cut` revokes and expires between hold and intent. A crash before intent releases the proven unsent hold once. An old sender and an ambiguous post-intent job both send zero additional bytes. |
| T02 | `test_many_sources_one_family` builds seven linked changes from one family twice. Require seven independently admissible Source records and a complete P2 run with T03 absent. A newer issue revision never replaces the first. |
| T03 | `test_units_and_order` consumes the seven-source fixture in P3 and emits seven historical proposals before later exclusions. It gives two hunks in one file, three files, four and twelve. Assert 2 and 8 masks for the first two and early rejection of the last two. Check alternate observed defaults, factor order, 64-site and four-choice bounds, competing ties and byte-identical public tickets on repeat. |
| T04 | `test_public_proof` accepts a registered host-observed negative followed by a genuine success. A shell command printing the expected pass without executing a probe, a stale nonce and a proof from another tree earn no credit. |
| T05 | `test_native_controller` uses an ordinary inventory claiming every pass while proxy comparison detects a skipped or wrong assertion. Block acceptance. A genuinely different repair passing both accepted inventories is valid. An unproxyable case cannot be dropped. |
| T06 | `test_global_assignment` requires Y for H and X for B in the shared-component counterexample. A distractor path alongside both true paths still disqualifies. Assert ranked hit, coverage and no unscreened blind members. |
| T07 | `test_arm_and_profile_keys` asserts 108 different seeded budget cells, 30 dev-only successor proposals with zero promotable tasks and no access to test solutions, then a 200-task all-sealed role map with no training or calibration cells. Refuse reused template ancestry. |
| T08 | `test_authentic_recovery` gives a retained comment, formatting, unrelated helper, unchanged failure, fabricated success and scratch-only pass no credit. The public −2.345 trace must earn one recovery with a failing single-reversion control. An abandoned substantive prefix increments the denominator only. |
| T09 | `test_action_provenance` preserves raw JSON key order, masks a forced delimiter and rejects a cross-boundary token. Run identical command text twice with different effects and require different edit masks. |
| T10 | `test_lora_first_step` checks census parity, initial zero update, nonzero B gradient and change, frozen base and a both-zero initialization failure. A changed sampler excludes the pilot. |
| T11 | `test_two_loss_views` reproduces edit-only and full causal losses solely from each training export and fixed logits. Compare to the restricted reference. A missing or swapped bit must fail validation. |
| T12 | `test_watchdog_phases` uses a stalled but heartbeating guest and a lost controller. Require hard timeout, fenced results and host cordon after failed reclamation. A capacity run holding one guest while waiting for its own second slot fails. Only current-phase fault evidence is accepted. Test the two distinct 242-workflow schedules and the signed pretraining checkpoint test. |
| T13 | `test_receipt_dag` starts with no qualification or registry pointer. Reject self-parents and future evidence. Admit one good proposal independently of a rejected neighbor, then bind control → qualification → role → selection → stage → decision → access. Check both main and replication scope and canary versus public IDs. |
| T05 | `test_public_only_failure` returns a wrong result only for a public reproducer while both disjoint private panels and native checks pass. Require (0,0) on both repeats, with and without submission, even if the agent never ran the probe. Missing public proof blocks the grade. A true positive still passes. |
| T09 | `test_ticket_copy_scores_zero` gives the canned fail/pass text no diagnostic or editorial credit. Only an authenticated pre-edit failure and passing final rerun add two compliance points. Grader-run probes cannot supply them. |
| T13 | `test_all_consumers_require_public` carries the public-only counterexample through control, calibration, RL, SFT, no-submit and sealed grading. Assert zero semantic and terminal reward and no positive label. Missing panel, forged proof or unverified repetition blocks promotion. |

### Deterministic gate regressions

Under the same proof envelope, commands and phases, include these five regression tests.

- [ ] T05 `test_import_attribution` distinguishes a new unconditional import of an independently confirmed absent module on two clean starts (0,0), a missing environment dependency on a control (null,null), and unexplained missing native IDs (null,null). A candidate message claiming an import failure cannot change the verdict.
- [ ] T07 `test_test_backed_teacher` fixes student 3/8 and teacher 2/3. With independent grades alone deny dispatch. With one policy final proof on a successful draw allow it. With full pre/post compliance on that draw allow it. With the only proof on a failed attempt deny. Use a distinct task ID and count integrity check for each synthetic row.
- [ ] T09 and T11 `test_baseline_probe_masks` reconstruct direct [1,1,1,1,1,1] versus [0,0,0,1,0,0], and revised [0,0,0,0,1,1,1] versus [0,0,0,0,1,0,0] in both data formats. Check action-index bits expanded to actual authored tokens and zero on every observation. T09 checks restricted tensors only, T11 checks export round-trip.
- [ ] T10 `test_claim_golden_stream` checks C10's first ten indices, the full 100,000-byte digest, exact signed numerators at ranks 249 and 9,749 and decisions. For [90,90,90,1,1,1,1,1,−9,−8] expect 0 and 535, no claim. Ten 9s pass, ten 8s fail. Reject a changed stream, unsorted repository mapping or pre-rounded contrasts.
- [ ] T13 `test_decision_boundaries` carries the T05 import cases into pass@k completeness, T07's four cases into C08 dispatch, T09's two masks into C11 and C10's golden controls into the claim card. The valid missing-import policy error counts as a completed zero. Only environmental uncertainty withholds a pair in that comparison. A zero lower endpoint withholds a positive claim.

- [ ] T05 and T13 `test_qualification_from_empty_store` start without any Qualified record. Use C02 and a signed ControlLock for the reference and independent alternative twice each. Only after all four successes admit remaining controls. Assert that a failed alternate cannot qualify, one missing startup proof blocks admission, environment dependency loss is infrastructure, and a required negative failing only on import cannot satisfy the behavioral witness. On success require the final Qualified record before a policy grade and allow the inventory exemption only for a proven pre-collection patch failure.
