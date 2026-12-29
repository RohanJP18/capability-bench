# Progress tracker

2026-12-13. M0 completed manually. Verified clean main at 6d465ccfe5cb05cd571b82eab098c74109fe0bdc before M1. Git 2.56.1.windows.2, CPython 3.12.16, SQLite 3.55.0, uv 0.13.15. Installed dependencies matched uv.lock.

| Milestone | Status | Evidence / next action |
|---|---|---|
| M0 | Complete | Owner setup verified, existing environment reused |
| M1 | Implemented, awaiting acceptance | Owner approved offline slice and safeguards. See handoff and file map for commands and paths. No live endpoint authorized. |
| M2 | Pending | Procedural generation |
| M3 | Pending | Quality gates |
| M4 | Pending | Scalable evaluation |
| M5 | Pending | Analysis + observability |
| M6 | Pending (stretch) | Mock scalability |
| M7 | Pending | Live discovery / confirmation |

## M1 evidence

Uncommitted working tree on the M0 baseline. Added 24 files and updated this tracker, handoff and file map. No installation or architecture change. Offline pytest passed 39 tests in 1.30 s, Ruff lint and formatting passed, all exit 0. Earlier runs hit Windows temporary directory permissions and a missing results parent. A fresh ignored test directory resolved both.

Experiment `m1-mock-v1` in `results/m1.sqlite3` produced one accepted allocation, two completed jobs, two request records and rewards 1 and 0. Replay skipped both IDs and preserved every table. Separate analysis returned 1/2 with zero exclusions. Mock engineering check only, $0. No empirical capability or scale claim. No live access, assessment use or commit. AC-01, AC-02 and allocation portion of AC-03 covered. AC-15 review awaits owner acceptance.

## Update per milestone
Date, status, approval, exact paths, Git commit/diff, tests/exit codes, metrics/artifacts, complexity and limitations, blockers, next action. Never mark planned work complete. Keep mock and real experiment results distinct. No secrets.

## Overnight M1 audit

overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. This supersedes the older uncommitted status above. Original source fingerprint confirmed. Baseline 38 passed, CLI replay blocked by Git access. Repaired suite 41 passed and Ruff clean. Use fresh databases. Original DB and sidecars unchanged. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M2

AC-03/04 passed. M2d 49 passed in 1.41 s, Ruff lint and format clean. Development manifest 8a9a9905 has 27 seeded instances across 15 structures. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M3

AC-05/06/07 offline gates passed. M3b 56 passed in 1.68 s, Ruff clean. quality.sqlite3 manifest 7167e0ed, quality.jsonl 27 accepted variants, 15 eligible. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M4

Offline AC-07–10 passed. M4c 74 passed in 2.84 s, lint and format exit 0. M4c.sqlite3 contains 30 mock results, replay skipped 30. No live transport enabled. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M5

Offline AC-11/12 passed. M5a 76 passed in 3.09 s, Ruff clean. M5a-report/report.md and summary.json, byte-identical summary on rerun. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M6

AC-13 passed. M6a 77 tests passed in 3.23 s, both Ruff checks and load matrix exit 0. 10k unique build and 20k mock rollouts across five ledgers. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M7

M7 offline preparation complete only. AC-14 live evidence unavailable. M7 suite 77 passed in 3.18 s, Ruff clean. M6 remains highest fully checked offline engineering milestone. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## M7-A | 2026-12-14

Owner-authorized offline remediation from main c816255. Baseline 77 passing, final 109 passing, Ruff clean. Nine-cell descriptive screen compiled and simulated with 36 mock jobs and 36 replay skips. State-only S2/S3 candidate has two matched lineages. No live HTTP or spending. Owner review pending. See local results/m7a-v1/M7A_POSTFLIGHT.md and M7A_READINESS.md.

## M7-B.1 | 2026-12-14

M7-B.1 corrective engineering complete for owner review. Offline tests on Windows Python 3.12.16 passed 75 focused and 137 total cases. Ruff lint and formatting passed. Exact request-body permits, nested smoke admission and same-process access rechecks are implemented. The isolated smoke-b1-check fixture reproduced the 294-byte public prompt and two planned jobs. No external access or paid evaluation. Provider terms and input framing remain unverified. See results/m7a-v1/M7B_POSTFLIGHT.md.

## M7-C | 2026-12-14

The owner completed live smoke-b1 (2/2) and screen-c1 (36/36). Both models scored 18/18 on the same nine screening tasks. Replay and separate public-input checks agreed with every score. Screening accounted for $0.093920. All nine configurations reached ceiling. These observations do not isolate the proposed mechanisms. The local results/m7a-v1/M7C_POSTFLIGHT.md includes the full audit and proposed M7-D controls.

## M7-D.1 | Offline H3 preparation

Offline design and simulation complete. From master 70401 the first four qualifying dependent parents were candidates 0, 2, 4 and 5. Each paired literal control reproduced all 73 state snapshots. All 32 simulated jobs reconciled. Empty mock responses are intentional format failures. No live H3 observations. The focused suite passed 66 tests and the full suite passed 143. Ruff passed. See results/m7a-v1/m7d1-v1/M7D1_POSTFLIGHT.md for local evidence.

## M7-D.2 | Planning pilot readiness

The 36 screening and 30 scored follow-up observations passed independent audit. D.1 remains incomplete (one unknown request and one unexecuted job). The real ledger is halted at 69 calls and $0.385000 including $0.053760 retained. Earlier offline-only notes describe prior checkpoints.

Six planning tasks were integrated byte-for-byte. Width-eight beam search succeeded on all six in both ID orders, a calibration result only. The 12-job pilot is frozen. Offline simulations passed on disposable copies. 103 focused and 171 full tests passed. See results/m7d2-readiness-v1/M7D2_POSTFLIGHT.md. No live resolution or pilot authorization.


## M7-D.3 | Offline production readiness
The original ADR-021 transaction was applied under separate approval. D.2 achieved 12/12 valid and 9/12 shortest. The real campaign remains at 81 calls and $0.434955 including D.1's $0.053760 uncertain hold. D.3 froze six exploratory lineages, verified 989 acceptable sequences and tested simulated success, mixed grades, uncertainty and safe restart. 82 focused and 184 complete tests passed. Ruff lint and format passed. No new empirical observations. See results/m7d3-readiness-v1/M7D3_POSTFLIGHT.md.


## M7-D.3 | ADR-023 offline recovery engineering
Production D.3 was already registered and interrupted on GPT-6.1 Sol Q2b after three scored successes. Actual shared ledger still has 85 calls and $0.5063225 exposure. The real halt remains uncertain. Offline only, 82 focused and 206 full tests passed, Ruff check and format passed. The eight untouched jobs ran once each on disposable copies with no duplication. Repeated uncertainty halted at five jobs remaining. No new empirical model evidence. See results/m7d3-recovery-v1/.

## M7-D.4-B | Offline integration, awaiting owner review

D.3 subsequently closed with one acknowledged exclusion. The predecessor ledger has 93 physical requests and $0.6606375 conservative exposure, including two uncertain liabilities. No D.4 registration or dispatch. Four original 72-step tasks imported byte-for-byte. C2 six-merge substitution yielded 47, 139, 87 and 1 exact matches. All 274 replayed independently. C2, C1 and literal diagnostics are unscheduled. No empirical D.4 conclusions.

Applicable regression 221 passed, two confirmation-related tests deliberately excluded. Focused 130 passed with the same two exclusions. Eight offline scenarios and a separate eight-job frozen mock passed. See results/m7d4b-v1 for evidence. No new spending.


## M7-D.5 offline preparation, owner decision pending

D.4 registered, zero paid D.4 calls. Historical 93 physical requests include two uncertainties with full reservations. Conservative exposure $0.6606375. Historical scored discovery remains 89/89. No new model observations. The D.5 instruction supersedes the prior discovery stopping rules for this proposed experiment only. Record interim counts without selecting cases on model responses.

Reconstructed 238 base programs and 79 mutations, 30 saved planning branches and 272 further deterministic branches. Added 12 issue-inspired cases. The frozen 631 prompts belong to 250 roots and produce up to 1262 jobs. No duplicate historical inference required. See results/m7d5-v1/M7D5_POSTFLIGHT.md and M7D5_READINESS.md. Applicable regression 228 passed and two confirmation constructors deliberately omitted. Mock-only full and worst-reservation runs exercised 1262 and 982 dispatches respectively. Conditional policy and paid execution await separate authorization. No campaign migration applied.


## M7-D.5-R | Offline acceptance matrix complete, owner gates pending

Discovery v1 stopped at P42000B on gpt-6.1-sol after 115.0166563 s. Three correct and one unscored D.5 observations. Preserved 97 campaign attempts and USD 0.744630 including all retained risk. ADR-026 prepares 1258 untouched ordered jobs in a new protocol. No production transaction or external request.

257 applicable tests passed, two confirmation constructors deselected. Clean and single-timeout simulations both finalized 1258 jobs. Maximum reservations stopped at 978 new jobs, 280 left untouched. The USD 50 ceiling protects 24 confirmation calls. Synthetic results establish execution behavior only. See results/m7d5-recovery-v1/M7D5_RECOVERY_POSTFLIGHT.md.

## S1 · Moved to its own repository on 2026-12-22

[Swarm Recovery](https://github.com/RohanJP18/swarm-recovery/tree/16324907d90bf9ac5f02f3a5f5ebe9d59eac33d2) preserves all 18 original tracked files, including the six recorded run outputs. The standalone checkout passed 35 tests, including three new replay checks. The fresh run reproduced all five portable exports. The V11 coding pipeline and its scientific results are unchanged.

## Coding RL release 1 | 2026-12-19

Independent generated repair study. No change to the M7 campaign. See [release report](../research/coding_rl.md) for the original controls, execution, costs and limits. The single-host audit accepted 10,000 assignments after 160,000 edit decisions and 60,000 oracle comparisons. All 17 injected verifier defects were detected. The local REINFORCE policy took 28,800 training draws across three seeds. At the validation-selected checkpoint, fresh test groups were mixed 348/360 times. The separate GPT-4.1 mini experiment passed 133/354 attempts over the 59 complete groups, with 8 mixed. One interrupted request was excluded with its $0.43 reservation retained. The later temperature comparison was exploratory. The 12-task Docker pilot passed 7/12 then 11/12 on fresh trials with revised example framing. All 24 programs replayed.

Portable release passed 137 tests with Docker enabled. The broader regression run passed 424 with two protected confirmation constructors excluded, before two additional portable replay checks. Ruff passed scoped lint and formatting on 39 files. Total list-price estimate $0.24581 plus the open reservation. The evaluated API model was not trained. No live sender remains active. No commit or push.

## 19 December 2026 · Coding RL V2

Rohan approved the V2 preflight. The V1 study, protected confirmation cohorts and paused M7 campaign are unchanged. [Execution record](../../specs/001-coding-rl-v2/process.md) and [rubric](../../specs/001-coding-rl-v2/rubric.md) describe the design and open gates.

The single-host CPU run performed 10,000 small-case audits in 25.069 seconds overall. There were 3,903 distinct public ticket and starter combinations, 132 algorithm and fault compositions and 2,832 unique eligible configurations. We kept 1,064 configurations for held-out work and picked two development versions. Both returned 1 for the reference, 0 for the starter and 1 for the alternative under Harbor 0.28.0 on local Docker. All 23 altered graders were detected. The separate challenge covered 21,760 gateway proof substitutions and 1,536 billing quotes with zero observed discrepancies. Paired CPU throughput increased 4.53× from one to eight processes.

The recorded local results support the two tasks as candidates. No V2 training or model inference occurred. Paid provider cost was $0. There are no Modal controls or empirical model results establishing that either task meets the OA success band. Exact semantic keys are split-disjoint but underlying components overlap. No external publication or Git delivery.

## 2026-12-19 · Local repair learning study

Rohan authorized V2.1 through V7 as a separate experiment. The [execution history](../../specs/002-capability-training/plan.md) and [protocol](../../specs/002-capability-training/protocol.md) describe the gates. The [operator manual](../../experiments/capability_training/README.md) describes the executable system.

- Full-application Harbor diagnostic on the two V2 finalists. Six controls verified. Two completed Qwen actions failed format. Eight Sol passes, two timed-out requests without known usage. Zero scored Sol failures. One-shot prompts and unequal budgets do not establish OA difficulty.
- 90 localized tasks, 15 repositories, 270 correct Docker controls, 13 faulty comparators exposed and 372/372 distinct held-out grades reproduced without caching. All 42 distinct passing programs passed the supplementary workload. Fresh local Qwen runs produced six token-matched SFT and six GRPO adapters. Both RL schedules reached 496/576 training successes.
- On the shared 37 complete tasks across eight held-out repositories, synthetic SFT scored 43.67% pass@1 against 19.92% for the public control. Paired gain +23.75 points, 95% repository bootstrap interval +16.83 to +30.42, two-sided sign-flip p = 0.0078125. Uniform and adaptive GRPO reached 43.92% and 43.67%. The full 40-task grid produced 931 passes, 1,665 scored failures and 4 truncations.
- Evidence lives under `results/capability-training/`. The positive result is limited to prelocalized line repair in authored synthetic programs. The transfer claim does not extend to commercial competitors, unfamiliar production repositories or interactive tools. High post-SFT reward left only 88 mixed groups in 288 GRPO groups. More varied data remain a research priority.

## 2026-12-19 · V8 full-application repair

- Delivered an interactive, finite-horizon text environment, six deterministic application families and a local evaluation against 13 existing Qwen3-1.7B configurations. The split contains 504 train, 168 development and 336 test variants. The generator produced 1,008 different behavioral signatures within six designs and 62 repair profiles. Policy trials use ten new issues in two held-out families and two historical development tickets.
- Admission verified 9,072 authored program controls per fixture seed. Cross-checks covered 25,368 request positions, 21,840 changed equivalent inputs and 11,088 additional task–input pairs on the second seed. Both isolated graders returned the expected verdict in 3,024 of 3,024 fresh controls. A timeout probe led to the separate revised final supervisor before the transfer lock. Harbor verified six original and eighteen newly exported controls. The diagnostic `scheduling-007` matches its public example after one repair but fails fourteen of twenty-two requests.
- The 96-variant sweep observed 8.46, 16.26 and 30.37 variants per second at one, two and four workers. These rates cover trusted batches. The revised isolated runner achieved 4.30 container grades per second. Measurements are specific to this host.
- Local inference ended at turn 12 for 130/130 pilot and 30/30 transfer attempts. No valid submission, wall deadline or unscored attempt. Pass@1 was 0 for each cohort. None of 26 repeated pilot groups had a positive draw. Half of workflow responses reproduced the public example answer. Treat this as an interface and submission failure. Difficulty conditional on submitting is unmeasured.
- The training export contains 120 scripted trajectories, 1,200 targets and 8,074 target tokens. No new fitting or billed requests occurred. The local study adds no evidence of competitive superiority or a training gain. See `results/full-application-rl/report.md` and the case-level exports.

## 2026-12-19 · V9 local training and matched evaluation

Rohan approved V9 and local training. The study used the existing workstation and a shared 24-hour elapsed budget, with no paid calls or package installations. V8 inputs were read-only. The frozen protocol is `specs/004-interactive-training/protocol.md`.

- Rechecked 96 demonstrations in Docker. Their 960 commands span 18 complete scripts and 26 edit profiles. Six separate sampling prompts share no full script, profile or task ID with the demonstrations. Individual commands overlap.
- Fitted and exactly reloaded three independent Qwen3-1.7B LoRA adapters. The 72 sampled training attempts produced one positive on `pipeline-112`. Only one of 18 groups was mixed. Five groups lost to the clock on seed 43, spanning 20 attempts. No seed met the two-group threshold and no RL step ran.
- Sealed 169 fresh evaluations in 49 batches. On eight matched workflow and cache issues, each adapter moved from the base's 2/8 valid first commands to 8/8, from 4/8 edited issues to 7/8 and from 1/8 changed submissions to 0/8. All four policies solved 0/8. One shared base ticket accounts for the −12.5-point primary difference.
- On development issues, masking at 24 actions reduced invalid actions among trained policies from 229/548 to 165/537. No development issue was solved. The three singleton timing issues took 19.0–58.9 seconds at 5, 10 and 20 minutes. Identical commands across each issue's clocks show no binding deadline in that panel.
- All 53 submission grades matched fresh execution of 33 distinct grading keys. Replay validated 1,072 records and 864 evaluation ticks. Training lock to evaluation seal took 6,507.9 seconds. Tables, errors, limitations and the proposed recovery study appear in `results/full-application-rl/v9/report.md`. This evidence supports continued diagnostic use. It does not establish a training gain in repair accuracy or production readiness.

## V10 · Recovery training on unfamiliar applications · 2026-12-19

Rohan approved the V10 scope and six local training runs with matched evaluation. We used the existing workstation, packages and cached model. No paid calls, external uploads or reinforcement updates. Study protocol and implementation guide are in `specs/005-recovery-training/`.

- Replayed 96 paired demonstrations from three training families. Correct commands and supervision masks matched within each pair. Each adapter saw 6,532 labeled tokens. The 88 ordered command sequences cover 24 canonical scripts and 35 distinct edit profiles.
- Admitted 12 parcel and 12 quota variants on two fixture seeds. All 432 independent Docker executions of control programs matched expectations. The reference and alternative passed, and every residual fault combination failed. Each of 48 panels exposed nine deliberately defective scoring rules.
- Fitted six Qwen3-1.7B LoRA adapters at seeds 17, 29 and 43. Every checkpoint passed a tensor reload check. The 576 optimizer steps took 3,148.3 seconds of fit time. Training lock through final evaluation took 7,824.7 seconds of the approved 24 hours.
- Each policy attempted 24 held-out tickets from each of two starting states. Fresh pass@1 was 0/72 clean and 0/72 recovery. After the controlled syntax error, public execution resumed in 7/72 versus 6/72 attempts. The difference was −1.39 percentage points with a 95% task bootstrap interval of −8.33 to +6.94. All 288 attempts scored. None timed out, 209 exhausted their action limit, 63 submitted programs exited with errors and 16 returned incorrect outputs.
- On fresh starts the no-change share of commands went from 11.50% to 5.00%, and changed submissions went from 15/72 to 10/72. A post hoc trace review found that 42/144 fresh attempts edited an original faulty line and none edited two. This localization check gives no reward and does not constrain alternative implementations.
- All 79 regrades agreed with original feedback. The local audit reconstructed 2,095 study records and 49 admission records. See `results/full-application-rl/v10/report.md` for the evidence, limitations and executable trace query. Neither a transfer gain nor a useful distribution of mixed rewards for GRPO has been established. No subsequent study has started.

## V11 · Engineering critique follow-up · 2026-12-20

- Reconstructed 529 prior policy attempts, 9,853 actions and 1,975 distinct grade identities. All 132 submitted decisions reconciled. No unsubmitted final state passed among 397. See [historical diagnostics](../../specs/006-critique-remediation/history.md).
- Added 24 single-fault development applications and 12 two-fault reserves. Both original seed panels missed a six-event parser defect on 14/36 programs. Version `repair.grade.2` correctly classified all 324 expanded controls and retained all 72 original positives, 70 of which were recognition choices.
- Measured 648 single-reply draws, a separate exploratory 192-draw open follow-up, 60 interactive episodes and six matched filename reruns. Clean-17 produced six correct follow-up repairs. Five involved the same task. Only one mechanism met both mixed-group windows, below the required two. No RL update ran on Qwen.
- Verified a synthetic gradient, isolated grammar masks, versioned public API, local Docker boundary probes, 20,250 synthetic queue jobs and 13 fault scenarios. Local readiness remains limited to research. [Full evidence index](../../specs/006-critique-remediation/findings.md).

## 2026-12-22 · V12 local discovery

The [engineering review](../../specs/007-repository-sft-v12/review.md) documents all seven phases. Five repositories yielded 599 candidate tasks, 553 qualified controls and 552 retained tasks after one duplicate. The public script solved 74 of 145 paired tasks, the no-change policy solved zero. Native tests rejected six submissions missed by the smaller probe panel.

The independent consistency audit replayed 145 submissions, checked 290 rewards and verified 48 scripted training rows across SQLite, JSONL and Parquet. There are no independent expert rows. Docker BuildKit worked for the offline run. Interactive Docker Desktop startup timed out. There was no paid evaluation, training, submission, publication or commit.

## 2026-12-22 · V12 expert study

Rohan approved the V12 local extension, parallel expert collection and a USD 30 limit for 10 development tasks × 3 attempts × 2 models. With Sol 6.2 specified, Astra 6.2 was used as comparator. All 60 paid attempts solved their task. The cache-aware estimate is USD 0.2823875. The experiment detected a ceiling and gave no evidence on recovery or generalization.

The [updated review](../../specs/007-repository-sft-v12/review.md) records 609 candidates, 359 retained tasks, 33 behavioral groups, nine witnessed dependency tasks and 52 selected Codex answers across 13 contexts. All 90 eligible answers passed two Docker grades each. Known split overlap was quarantined. Original scripted data and evidence were preserved. Live reviewed replay passed. A separate Docker shell timed out and was removed. No training, publishing or Git delivery.

## 2026-12-22 · V13 generation v1 · discovery, production withheld

The [generation amendment](../../specs/008-production-repair/generation-v1/spec.md) covers five implementation packages. The [review and measurement ledger](../../specs/008-production-repair/generation-v1/review.md) retains design findings, both failed and successful development checks, the itemized budget and independent votes. Ten origin locks are local. Two sealed families contributed inventory only. The other eight supplied 1,600 first-parent changes and 693 distinct parseable starter descriptions. The current `review-b` measurement executed 34 restricted mutations, found 18 changed-and-preserved outcomes in nine components, and reproduced one two-file intervention, one rollback experiment and one stateful bug. Zero qualified tasks. No policy trials, expert recovery rate, validated threshold for empirical difficulty or evidence of transfer.

The first blind review identified material issues in custody and grading. The successor binds actual attempts to SQLite, measures line visits, checks qualified control projections before grading, rejects stale submissions and shared-site conflicts, and rederives local findings. All 34 tested edits are now in the pre-execution census. Local medians over four alternating CPU pairs were 10.349 and 6.170 seconds. Twenty interrupted local journal writes preserved ten unknown outcomes and ten observed outcomes correctly. The 136 V13 tests and 177 combined V12 and V13 tests passed on this snapshot. No paid calls, training, commit, remote update or email.

## V13 review C · additional integrity work

The `review-c` run superseded the earlier development measurements with the frozen design thresholds unchanged. Three independent reviewers verified the local evidence and identified missing live observations and additional falsification cases. See the [per-review findings](../../specs/008-production-repair/generation-v1/review.md). All 188 V13 tests and 229 combined tests passed at that freeze. The 693 static proposals, 34 executed variants, 18 differences and nine tentative components remain discovery units.

C02 excludes seven links in three original source trees. Four unassigned public alternatives passed the preliminary mode, path, size and license screen. No archives were silently substituted and no outcome was used to change the role allocation. Seven original and four unassigned trees pass this narrow screening step, with no claim of reviewed production eligibility.

## V13 validation-1

The local CPU and Docker benchmark repeated the discovery counts with a single pre-execution edit census. Over four paired batches the scan plus journaling took median 10.57 s at width one and 6.11 s at width two. All 221 V13 tests and 262 combined tests passed. Verifier panels now reject all-skipped inventories. Calibration holds unverified success records out of feedback, including unchanged failing starters. Stateful comparisons preserve ordered fields. Estimated provider cost is outlined in the ledger. Authorized V13 spending remains zero.

Performance is measured only for local discovery. The signed production worker, compliant cohort, blind oracle decisions, empirical difficulty and recovery evidence are still unavailable. The acceptance decision is recorded separately in the [round log](../../specs/008-production-repair/generation-v1/review.md).

## V13 validation-2 and validation-3

Both freezes received three independent HOLD decisions each. [Review log and costs](../../specs/008-production-repair/generation-v1/review.md) include every gate, counterexample and retest. The second freeze passed 245 V13 and 286 combined tests. The third passed 275 V13 and 316 combined. Its four local pairs took median 10.231 s with one worker and 5.783 s with two, a 1.77× speedup in analysis and journaling. The 693 parseable edits produced 34 restricted executions and 18 changed-and-preserved examples, with no independent qualification. One previously reported successful Click matrix was challenged because a constant guard had stopped using a transferred value. Withhold that observation as evidence of interacting repairs.

The separate complete-ancestry diagnostic rechecked 29,464 reachable commits across the ten sources and four reserves without a shared commit ID or reported fork. Current H leads with one closing reference can fill at most 12 of the 31 nonsealed historical seats through the one-reconstruction-per-child route. Neither more parallelism nor paid sampling resolves that source constraint. No model campaign began.

## V13 validation-4 · local discovery, production on hold

The Click candidate now earns zero of two coupling matrix passes. Two incomplete repair states in each pair visited a line while skipping the operand. The new checks bind exact executed operations and value use. Prefix replay verifies completed work after a failure. Site, variant and trajectory checks reject mismatched repair counts, contradictory recoveries and untrusted metrics. 326 V13 and 367 combined tests passed.

On the identical structural workload median time fell from 10.023 s to 5.708 s at two workers. Both Docker passes agreed. 18/34 projected mutations changed a target behavior while preserving another, 0/54 feature leads achieved a complete isolated closure and 0/2 coupled paths passed. There are no signed policy trials or qualified tasks. See the [handoff](handoff.md) for replay commands and the [review log](../../specs/008-production-repair/generation-v1/review.md) for findings, scope and costs.

## V13 validation-5 · December 23

The frozen discovery workload passed 372 tests and 413 including V12. Serial and two-worker medians across four pairs were 11.219 s and 6.595 s, a 1.70× speedup for analysis and journaling. Results matched within each batch. All 693 physical edit locations now agree with registered byte offsets. The starter set and both projected hit lists matched validation-4. Typed worker payloads retain record order and distinguish tuples, lists, booleans and integers. Negative tests cover reused reviewer proofs, cross-site variant exposure, prior-linked clones, guest accounting, unsupported timeouts, restores and incomplete trajectories.

The [handoff diagram](handoff.md) shows actual attrition. Zero qualified tasks, empirical difficulty unavailable, provider spending $0. The [review record](../../specs/008-production-repair/generation-v1/review.md) controls release decisions.

## V13 validation-6 · conservative graph analysis

420 V13 tests and 461 tests including V12 passed with Python warnings treated as errors. Withholding unstable import edges removed 43 static edges. The number of observed behavioral differences with preservation stayed at 18 of 34. Serial and two-worker medians for analysis with journaling were 11.412 s and 6.684 s. No qualified task, independent difficulty, workflow throughput or expert-data claim. See [discovery replay](handoff.md) and [review history](../../specs/008-production-repair/generation-v1/review.md).

## V13 validation-7 · access and identity checks

The discovery snapshot passed 476 V13 and 517 combined tests. Four matched discovery pairs took median 11.872 s and 6.940 s at one and two workers. The 1.71× speedup applies to structural discovery only. Repeated Docker projections still report 18 of 34 differing and preserving. Role and source validation now applies before lookup and scheduling. Controls require exact collection IDs, canonical profile and receipt fields, and original blob identifiers. The production path is still disabled and no signed task was admitted. [Evidence and reviews](../../specs/008-production-repair/generation-v1/review.md) and [replay instructions](handoff.md).

## V13 validation-8 · package scope and exception validity

548 V13 and 589 combined checks passed. The registered ordering selected 693 parseable edits within eight package roots, retaining 676 of the previous set. Matched CPU medians 11.164 s and 6.506 s show 1.72× local discovery speedup. Both Docker batches repeated the 18 projected behavior hits. No approved tasks. Undeclared timeout controls now yield 150 missing cases and zero kill credit in the adversarial fixture. The live challenge rejection rate remains unknown. See [replay](handoff.md) and [review ledger](../../specs/008-production-repair/generation-v1/review.md).

## V13 validation-9 · linked history and failure accounting

634 V13 tests passed in 50.57 s. The combined V12 and V13 run passed 675 in 54.78 s. Both treated warnings as errors. Eight identical scans returned 693 structural starters, median 11.474 s with one worker and 6.639 s with two. These are local parsing and journaling rates. Two Docker discovery passes returned equal evidence. Of 34 edits exercised within reviewed functions, 18 changed the targeted behavior while preserving the comparison case. No qualified tasks.

A three-commit Git fixture tests linked restoration. No multi-commit interval matched the fixed search among 1,600 real changes. The scan can supply at most 12 of 31 required nonsealed historical seats. A changed intake protocol needs a new version before any search or role assignment. Missing failure records now invalidate the recovery rate. Neither one of the two Click pairs meets the full dependency requirement. [Reproduction](handoff.md) and [evidence, budget and review history](../../specs/008-production-repair/generation-v1/review.md).

## V13 validation-10 · public marker probe and intervention checks

The prior `if True` marker exposed 455 of 693 known edits. The generator now removes the first predicate of a compound conditional and refuses constant tails. The same source-only marker found zero of 639 parseable edits. One more failed Python parsing and remains in the raw denominator. The 639 span 393 functions and 75 files. Of 22 restricted Docker variants, 13 altered the targeted output and preserved a comparison case. Seven provisional clusters and four ungraded lookup proposals on 13 queries. Frequency across these selected projections cannot estimate policy success or real-world defect prevalence.

Four balanced CPU pairs measured a 1.64× ratio between one and two workers on this Windows host. Two Docker passes had identical observations. The three-commit and connected path regressions are fixtures. Neither real Click pair qualified. 722 V13 and 763 combined checks passed with warnings as errors. [Proof, costs and review history](../../specs/008-production-repair/generation-v1/review.md) and [replay](handoff.md). All live gates remain in force.

## V13 validation-11 · source-only inverse, execution receipts and dependency order

The known slice shortcut restored 113 of 639 previous starters exactly, seven among the 13 projected differential witnesses. Replacing manufactured offsets with direct shifts of literal bounds and preserving multiline grouping yielded 634/634 parseable starters in this discovery run. Both the slice and guard probes abstained on all 634. The new set spans 400 functions and 74 files. No complete leakage or mechanism claim.

Both Docker observations agreed on 11 differences with preservation among 20 exercised variants. Seven provisional groups. Four transfers proposed, with execution grades outstanding. Natural recoveries, policy accuracy and cost per qualified item remain unavailable. No admitted tasks. CPU medians 14.218 s and 8.519 s for one and two workers. V13 782 passed, combined V12 and V13 823 passed. [Replay instructions](handoff.md) and [review and cost ledger](../../specs/008-production-repair/generation-v1/review.md).

## V13 validation-12 · public paths and generic binding scopes

816 V13 tests passed, 857 with V12, warnings treated as errors. Public module hints now include constants-only files. Expression operands that resemble filenames are checked separately. Python generic parameter normalization preserved all existing planted controls. The 634 starter identities and both restricted Docker results matched validation-11. Local CPU medians were 14.067 s with one worker and 8.548 s with two. Eleven of 20 tested changes produced a difference and retained a control. No independent task admission, measured policy difficulty, paid execution, training, commit, push or completion email. See [handoff](handoff.md) and [evidence and reviews](../../specs/008-production-repair/generation-v1/review.md).

## V13 parent P1 · fixture controller — 2026-12-23

The approved controller scope added five modules, four test files and proof objects and extended records, the command router and the pipeline tests. See the [file map](../architecture/file_map.md#pr13-parent-p1--fixture-controller), [replay instructions](handoff.md#parent-p12--correction-and-offline-replay) and [budget scenarios](handoff.md#cost-planning-under-a-zero-dollar-grant). The signed workload remains empty.

| Revision | V13 | V12 plus V13 | Result |
| --- | ---: | ---: | --- |
| Initial integration | 851 passed in 69.64 s | 892 passed in 75.99 s | Five fixture commands passed. A new test caught unknown fields in the proof. Another caught a late signed receipt after intent without a recorded handoff. |
| P1.1 | 853 passed in 70.98 s | 894 passed in 80.92 s | 56 input hashes matched. Two independent reviewers scored production 0/10 each. The third review was stopped by automated safety review. Local issues recorded in the [review ledger](handoff.md#independent-implementation-review-p11--withheld). |
| P1.2 | 877 passed in 80.58 s | 918 passed in 93.03 s | Five component checks and five pinned offline verifications passed under distinct Python hash seeds. All 56 input files reconstructed, eight test-history objects verified, Ruff and scoped whitespace check passed. |

Warnings were errors, external pytest plugin autoload was off, and each suite used a unique temporary path. The combined suite used the pre-existing V12 training environment as a Python interpreter without training. Each run used a fresh directory for the ledger. P1.2 had one physical controller simulating the guest and provider. There were no cloud operations or costs. A 100-unit test grant with 40 spent and 50 held denied 11, preserved the hold after the interruption and settled exactly 20 more units on verified late disposition. These are test units only.

Development failures included an omitted UNSENT state for a denied reservation, an expected commit count that excluded the two denied retry sweeps and a one-slot scheduler fixture rejected under the minimum physical two-slot rule. Reproductions confirmed each cause. The tests now require the third state, separate preflight commits and at most one concurrent workflow on a simulated two-slot host. The actual Windows resource sample independently governs local admission. Further corrections covered frozen grant drift, rolling usage, clock reversal, parent artifacts, independent grade clocks, semantic replay and evidence integrity. Earlier evidence stays local and unchanged. No paid models, weights, actual provider sends, repository uploads, commit or completion email.

### P1.3 · third frozen controller candidate

[Evidence and checks](handoff.md#parent-p13--replay-with-distinct-physical-observations). V13 passed 904 tests in 83.12 s and the combined V12/V13 run passed 945 tests in 97.25 s. All five fixture check and verify cycles exited 0 under different Python hash seeds. The inert execute check returned 2. Ruff passed with the cache disabled. Reconstructed 56 of 56 input files from the unchanged validation-12 archive and 12 changed source or test paths. Checked all 13 test history objects and inspected the affected tracked and untracked files. The revised controller recorded distinct event identities for all 24 public actions and 30 grade invocations. The role of the controller baseline, failed probe, final correction and no-submit score stayed unchanged.

The [second independent review](handoff.md#independent-implementation-review-p12--withheld) produced three separate 0/10 decisions under the full generation rubric. Regressions now cover host loss with bad time, clock rollback during authorization, reservation windows through actual handoff, expiry during flush, malformed provider evidence, duplicate wrong-control vectors, oversized line-dense patches and replay identity. The fixes provide local evidence only. No Git staging, promotion, model spend, training or delivery.

### P1.4 · synchronized deadlines and dispatch

[Trial and artifact index](handoff.md#parent-p14--deadline-and-integrity-corrections). The fourth controller revision passed 921 V13 tests in 83.74 s and 962 combined V12/V13 tests in 99.39 s. All five checks, five pinned verifications and the deliberate refusal of execution matched the expected scope. Ruff passed, and the file inventory reconstructed with all 56 matching hashes. The bundle covers 15 history objects. The no-cache test commands and pre-existing Python installations remain the same. Git HEAD is still `cd36b5e714ef63e4041de7489db9192c0ece68f0`. All V13 source, tests and specifications were untracked at entry. There are no staged changes.

The [P1.3 review](handoff.md#independent-implementation-review-p13--withheld) found that an invalid clock could leave local work open. The fixed controller requires explicit signed clock restoration before any new claim. It stops new work on detected corruption or a failed object flush. A programmatic stop at the last durable time takes precedence over new work. Jobs carry an operation deadline, a lease and an episode or grading deadline. The earliest expiry wins. A second scheduler cannot dispatch the same physical job again. Time equality is now a timeout in both scheduling and session transitions. All these observations concern simulated tools and a real local SQLite store.

### P1.5 · restart, settlement and cleanup

The [P1.4 findings](handoff.md#independent-implementation-review-p14--withheld) now have directed regression tests. All 54 ledger tests passed in 8.08 s. Fourteen focused workflow cases passed in 1.84 s. V13 ran 933 tests in 83.83 s. The combined V12 and V13 suite ran 974 in 99.24 s, all passing. Used the two existing Python installations with bytecode, pytest cache and plugin autoload disabled, warnings treated as errors and isolated temporary directories. Ruff passed for V13 source and tests. Five independent reference hashes matched. All five fixture checks verified with new hash seeds and the execute command refused with exit 2.

The [P1.5 evidence index](handoff.md#parent-p15--interrupted-work-and-disputed-grades) records all five fixture roots, the source overlay and 17 test histories. All 56 inputs reconstructed correctly. Inspected the five untracked file diffs since P1.4 and the 12 source/test changes since the preserved validation-12 freeze. The controller now checks cleanup before a new worker can claim an interrupted job. A conflicting result revokes the study, including after restart. Simulated delivery, synthetic examples, scripted actions and controller process measurements supply no additional qualifying tasks. Original family assignments and study evidence remain unchanged. No dependency, real model call, paid spend, training, staging, publication or completion email.

### P1.6 · synchronized replay and admission checks

[Review of the previous candidate](handoff.md#independent-implementation-review-p15--withheld) and [P1.6 local evidence](handoff.md#parent-p16--per-ticket-admission-episode-timing-and-replay). The sixth fixture revision passed 941 V13 tests in 87.47 s and 982 combined V12 and V13 tests in 106.56 s using the same no-cache, warnings-as-errors commands. Ruff passed. Five fixture report commands and five pinned verification commands passed, execution remained disabled with exit 2. Reconstructed the 56 files and checked 20 history objects. Verified all 42 job and receipt identities across the three repetitions. Checked all seven affected untracked source and test diffs since P1.5. The session formatting pass touched other lines. An AST comparison found function changes confined to `_dispatch` and the two localization tests in that pair of files.

Review feedback changed the start time to the first committed observation in the booted workflow. The public localization tool and the metric now agree on ranked intervals within one path. Busy queue refusal is accounted separately from an interrupted handoff. The new tests cover concurrent incident reports and retention of both holds. These results remain zero-cost fixture evidence. The immutable discovery study and the five-phase acceptance rubric are unchanged.

### P1.7 · grade-to-submission verification

[Prior review](handoff.md#independent-implementation-review-p16--withheld) and [current frozen inputs, commands and observations](handoff.md#parent-p17--grade-provenance-and-durable-host-stops). Seventeen focused tests passed in 3.17 s. All 953 V13 tests passed in 88.69 s. The combined V12 and V13 run passed 994 tests in 106.79 s. The warnings-as-errors commands used the existing interpreters, temporary test roots, no cache and no plugin autoload. Ruff and all five pinned smoke verifications passed. Deliberately disabled execution returned exit 2. All five independent reference hashes were unchanged. Verified 56 reconstructed inputs and 21 history objects. Reviewed the four untracked source and test diffs since P1.6 and inspected the append-only living doc changes.

The episode and private synthetic control study now have separate ledgers. A direct audit matched the three submitted draws with the corresponding actual grade artifact, including the reconstructed patch, seed, physical parent and final tree. On the new revision, grade swapping fails, boot rejection runs no probe and unresolved host incidents prevent simulated handoff across restart. These are local tests only. No V12 result changed. No credentials, dependency installation, paid calls, training, staging, push or completion email.

### P1.8 and P1.9 · integrated receipts

[P1.7 findings and P1.8 proof](handoff.md#parent-p18--budget-limits-and-trusted-grade-receipts). P1.8 passed 961 V13 tests in 96.36 s and 1,002 combined V12/V13 tests in 115.30 s. All nine named cap, orphaned pregrade, infrastructure and malformed grade tests passed in 2.72 s. The frozen bundle reconstructed all 56 inputs and 22 history references. The integrated ledger now checks the exact fixture data and ancestry before issuing a receipt and on cold replay. Simulated exhaustion on a correct workspace yields (0,1). On a partial workspace it yields (0,0). A simulated infrastructure ambiguity has no binary score.

[P1.8 review and P1.9 proof](handoff.md#parent-p19--draw-isolation-and-invalid-requests). P1.9 passed 968 V13 tests in 95.70 s and 1,009 combined V12/V13 tests in 116.53 s. All seven draw, retry and invalid-envelope tests passed in 1.19 s. A single boot can now distinguish separate public draws and reject copied action evidence. An invalid envelope can consume one action without losing the next permitted action. The frozen bundle reconstructed 56 inputs and all 23 test history references. Both revisions retained the same no-cache commands, warnings-as-errors policy, five fixed reference hashes, five verification successes and refusal to execute. Ruff passed. Inspected the four untracked file diffs in each revision and the tracked document diffs. No staging, publication, provider activity or new claims about real-task difficulty.

### P1.10 · predecessor receipts and diagnostic retests

[Previous review and new immutable evidence](handoff.md#parent-p110--causal-admission-and-two-file-failures). A premature grade can no longer acquire a future submission as input. An episode admission now records its exact committed predecessor. Two known pre-collection failures reached the comparator from complete two-file workspace submissions. Each used two distinct simulated diagnostic and reference starts. Damaged evidence was rejected. The three new tests passed in 0.57 s, 18 focused tests passed in 5.39 s, all 971 V13 tests passed in 97.02 s, and the V12 and V13 suite passed 1,012 tests in 116.45 s. Used the existing isolated Python environments and the no-cache commands above. Ruff passed. The five reference vectors matched, all five fixture locks verified with different hash seeds and the disabled execution path exited 2. The bundle and archive reconstructed 56 of 56 inputs and all 24 history references matched. Inspected the four untracked code and test diffs since P1.9. Git reported no staged changes. No live admission, model calibration, training, payment, publication or completion email.

### P1.11 · refused jobs and time budgets

[Findings and byte-level evidence](handoff.md#parent-p111--start-clocks-at-admission). Under a controlled clock, refused attempts no longer shorten the later tool or grading budget. The interrupted grading job kept its first deadline after cleanup and retry. The three renamed receipt checks now report just the observed counts and configuration. Both directed red/green runs and the 23-test focused pass in 5.97 s are in the fixture index. The initial T01 history includes three failures before one implementation, documented in the P1.10 review.

The V13 suite passed 975 tests in 105.37 s. The combined V12 and V13 suite passed 1,016 tests in 134.29 s. Both ran under the recorded no-cache commands with isolated directories and warnings treated as errors. All five fixture checks and verifications passed with different Python hash seeds and all five reference hashes matched. The disabled execution command exited 2. Ruff passed. Compared the three changed files against the previous index, inspected the living document changes and checked all 12 overlays for whitespace issues. No Git staging or release. The discovery snapshot remains unchanged. The current Windows Docker engine reported 10 CPUs and 2,057,805,824 bytes. Production capacity was zero. No live agent, host installation, training or paid calibration.

### P1.12 · invalid control slots and failed grades

[Review findings, evidence hashes and commands](handoff.md#parent-p112--retain-inconclusive-grades). An invalid control slot now stops before claim. A null infrastructure result is a durable failure. A success or a different cause cannot replace it. A repeated failure under the same ID is idempotent. An independent draw can start after restart. The command-line check saved the failed policy or control stream and retained its previous successful pointer in two isolated fault tests.

The focused suite passed 22 tests in 5.19 s. With warnings as errors and plugin autoload disabled, V13 passed 980 in 108.76 s and V12 plus V13 passed 1,021 in 130.03 s. The five fixture stages verified with alternate hash seeds. All five reference vectors matched, execution refused with exit 2, and Ruff checks and formatting for the four changed files passed. Compared the three modified modules and one modified test file to the P1.11 object, checked the 56 archived inputs, inspected the living document diffs and verified no staging. No attempt to run a live workload, spend, train, publish or email.

### P1.13 · complete fixture failure records

[Reproduction and findings](handoff.md#parent-p113--recover-the-full-grading-history). The 33 focused tests passed in 11.53 s. V13 passed 1,004 tests in 116.34 s and V12 plus V13 passed 1,045 tests in 132.04 s. Both used warnings as errors, temporary storage and no plugin autoload. The five alternate-seed fixture verifications, the reference hashes and the disabled-execution check passed. Inspected both code diffs and the test diff against P1.12. Ruff and formatting checks passed. Five separate command-line injections retained every preceding grade under the correct physical ID. The last fault left all 42 job receipts available for reconstruction. This verifies handled local failure paths, with no live host guarantees. No publication or paid work.

### P1.14 · startup, retries and accounting boundaries

[Reproduction and evidence](handoff.md#parent-p114--nonoverlapping-studies-and-fixed-retry-budgets). The 25 additional cases failed before the corresponding changes and passed afterwards. New history entries include test IDs and fixture and code digests. The three component suites passed 204 tests. V13 passed 1,029 in 123.35 s. The combined V12 and V13 suites passed 1,070 in 143.16 s. Used warnings as errors and isolated storage. Ruff, six-file formatting, five reference digests, five alternate-seed verifications and disabled execution passed. Inspected all six file changes against the previous index. The local discovery snapshot was left intact. No spending, training or release.

### P1.15 · retain intact records and enforce late-write limits

[Commands, review findings and immutable hashes](handoff.md#parent-p115--partial-records-and-late-write-limits). Retested both reported data-loss cases. A damaged file leaves the remaining bytes recoverable for inspection only. A late response or signed resolution retains the full pending amount on a failed flush. The original handoff regression and all new targeted tests pass. The ledger module passed 68 tests and the pipeline module passed 142. V13 passed 1,053 tests in 129.08 s and the combined V12 and V13 suite passed 1,094 in 146.32 s. Both ran in isolated directories with warnings as errors. Verified all five fixture locks and reference vectors with blocked execution. Compared the four changed files with P1.14 and checked formatting, Ruff and Git whitespace. No staging, provider calls, training or release. The discovery results remain unchanged.

### P1.16 · check the entire job before dispatch

[Reproduction and decision record](handoff.md#parent-p116--broker-owned-scheduling-metadata). The broker now creates the only accepted routing profile. Eight altered inputs were rejected without consuming a job. The valid job committed once. Ledger passed 69 tests in 12.79 s. V13 passed 1,054 tests in 138.42 s and V12 plus V13 passed 1,095 in 157.62 s with warnings as errors. Verified all five fixture stages, unchanged reference vectors, no execution and all seven extra fault cases. The ledger and its test were the only source changes. Inspected both, ran Ruff, checked formatting and reviewed the document changes. No staging, spending or publication.

### P1.17 · forced stop and separate workspace grade

[Six timeout cases, hashes and prior reviews](handoff.md#parent-p117--time-cap-grading-on-the-durable-workspace). At 600 s, a correct saved workspace earned terminal reward 0 and diagnostic 1. A correct edit that arrived at expiry earned 0 and 0 on the last durable partial workspace. No action was added and no expired edit was accepted. Tests include cold replay after verified cleanup. The four targeted modules passed 250 tests in total. V13 passed 1,060 tests in 141.43 s, V12 and V13 together passed 1,101 in 169.95 s. Used isolated storage and warnings as errors. The five locked stage verifications, five fixed reference hashes, seven injected command failures and disabled execution matched expectations. Inspected the three changed modules and the test diff. Ruff, formatting and Git whitespace checks passed. No live host, model, payment, upload or delivery.

### P1.18 · late observations and first scheduler

[Evidence and review](handoff.md#parent-p118--scheduling-authority-and-disputed-usage). Preserved each distinct late observation and bound signed resolutions to the conflict. Prevented first scheduler acquisition by a stale claim. Ledger passed 77 tests. V13 passed 1,068 in 139.23 s and V12 with V13 passed 1,109 in 167.66 s, both with warnings as errors. Reconstructed the five linked T01 test records for this change, including the intermediate two failures. Ruff lint passed. Broader formatting check flagged the grading test, addressed in P1.19. All three production evaluations scored 0/10. An advancing clock could refuse a valid claim. Established queues still accepted reports from invalid jobs. Retained the failed review and original bytes.

### P1.19 · scheduling and restart checks

[Reproduction, stage locks and measured timings](handoff.md#parent-p119--validating-every-dispatch-on-the-broker-clock). The ledger validates every ticket before reporting incidents and uses one admission time for both watchdogs. All 100 default-clock local boots completed and passed cold audits. The two new regression groups covered ten conditions. The filtered scheduler run passed 49 in 2.93 s, ledger and grading passed 104 in 14.42 s, V13 passed 1,078 in 143.11 s and the combined V12 and V13 run passed 1,119 in 168.35 s. Used warnings as errors and separate temporary directories. All 45 V13 Python files passed Ruff lint and formatting. The grading test changed only in layout, with identical parsed syntax. Inspected all three file differences relative to P1.18, verified all six linked test history entries, compared the documentation hashes to the five actual lock files and verified the 56 input digests. Git whitespace checks passed with line-ending warnings. The five checks remain fixture-only. No provider calls, model training, new installation or external delivery.

### P1.20 · source and runtime identity

[Evidence and review](handoff.md#parent-p120--receipt-identity-includes-the-runtime). All 59 checked receipts now carry the same runtime-bound producer. Changed SQLite version metadata forces new fixture identities. The targeted runs passed 88 ledger tests in 25.96 s and 149 pipeline tests in 102.82 s. V13 passed 1,080 in 178.27 s, V12 with V13 passed 1,121 in 201.61 s. Warnings were errors. Reviewed all four changed files and 38 history references. Ruff lint, format and Git whitespace checks passed. Two production scores of 0/10. One assignment stopped by automated safety review. The reported tool dispute problem remained visible in both reviewer and independent reproductions.

### P1.21 · disputed actions

[Stage locks, test commands and recovery evidence](handoff.md#parent-p121--replay-of-competing-tool-actions). A second legal tool response for the same slot now quarantines the contested result and descendants while preserving the ability to audit unaffected work. Both new tests first failed with the reviewer's error. The same tests passed after the fix. All 90 ledger tests passed in 26.81 s, V13 passed 1,082 in 187.68 s and the combined V12 and V13 run passed 1,123 in 203.28 s. Both suites ran with warnings as errors and separate temporary directories. All 45 files passed Ruff lint and formatting. Compared ledger and test changes to the prior index. Confirmed the documentation against the five reverified stage locks, the 59 receipt producers, the 39 history references, 56 inputs and the latest two test records. No new spend, training or publication.

**P1.21 decision** · [Three independent reports](handoff.md#independent-implementation-review-p121--production-withheld). Each reviewer ran 1,082 passing V13 tests and verified the same frozen inputs. None reproduced an additional P1 runtime defect. The original T01 development-order deviation is preserved. Each scored the production implementation 0/10. The controller is a local simulation. No verified corpus, authorized live host, model draws or eligible exports. Keep production blocked and retain all raw results. The next constraints are the pre-outcome source roster, reviewed runtime decision and dedicated worker described in the handoff.

## 2026-12-23 · LG1 local task generation, blocked

Rohan approved the local generation protocol. The current baseline is branch `feature/coding-rl-v1` at `cd36b5e714ef63e4041de7489db9192c0ece68f0` with a pre-existing dirty tree. No staging, publication, provider calls, training, assessment access or completion notification. Local evidence remains in the ignored `results/full-application-rl/v13/local-generation-v1` tree. See the [architecture](../architecture/file_map.md#lg1-discovery-replay-and-scope), [commands and measurements](handoff.md#lg1--open-evidence-and-reproduction), [fixed criteria](../../specs/008-production-repair/local-generation-v1/checklist.md) and [review record](../../specs/008-production-repair/local-generation-v1/review.md).

`prepare` locks source plans and the producer. `check` runs reviewed Python packages under the offline Docker BuildKit profile and records intents and results in SQLite. Native execution is serial. `verify` replays source selection, mutations, named test checks and timing joins locally. Slot assignment, hidden evaluation, policy reward and production promotion remain unavailable. The local producer and tests are under `experiments/full_application_rl/v13/local_generation` and `tests/full_application_rl/v13/local_generation`. No new package installation or other framework.

* Both `cohort-03a` and `cohort-03b` used 11 open projects, 213 fresh native builds per run, 6,684 passed and 39 skipped baseline tests. Of 9,173 commits, 814 leads gave 748 reversible overlays and 747 distinct static starters. Only 12 reviewed histories reached execution. Four regressed on the expected side, one reference failed, seven did not qualify. Of 168 behavioral proposals, 66 executed and 13 failed a designated assertion twice while preserving a separate check. Only four transitive code groups remained. These are discovery counts. The required independent 45 H, 45 B, 60 D cohort is at zero qualified representatives.
* No dependency nomination, qualified stateful task or isolated feature. Four traces overflowed. An additional five public bare repositories were acquired for development feasibility only. The required direct comparison form is absent from 247 inspected files across 15 projects. A broader ungraded adjacency check on the complete traces found just 23 potential line pairs with a scalar observation. New hardware alone cannot resolve the proof gap.
* Both release locks re-verified separately. The [strict comparison failed](handoff.md#strict-repeat-failed-on-one-time-dependent-trace) on a clock-dependent JMESPath node. Keep the failure. Both cohorts are disjoint in physical attempts. Measured warm CPU ratios were 1.61× and 0.87×. No consistent scaling conclusion. All 130 altered observation probes lost positive status. No independent hidden mutant rate, empirical model difficulty or RL learning result is available.
* Tests passed 81 local plus 1,082 parent V13. Ruff lint and formatting passed on 19 local files. T13 fixture verified under its original lock. Review freeze `5cf63d93c03176453ad284397b8e267727b608037a54aeeae6b8075d59523fca` records 24 scoped files, 80 producer inputs, 15 release locks and 184 supporting files. Earlier producers remain in their own directories. Every independent implementation review is formative until a complete eligible cohort exists.

Owner decisions needed to move beyond the frozen boundary concern the cross-file proof design and separate human custody. No additional Docker memory, API spending or training is required to examine the present evidence. Do not publish or infer transfer success from these diagnostics.

### LG1 development reruns, 2026-12-23 · local qualification on hold

Formative-04 restored a stricter rule requiring one known native assertion before mutation. Two seven-family screens agreed on eight native hits out of 33 attempted behavioral mutations. All eight were Boolean toggles from one family. A fresh reviewer exactly repaired five using the starter source alone. The other reviewers identified an incomplete historical location check, missing evidence in older schemas, record admission failures and a timing interval that missed the result write. The three independent decisions were HOLD. See the [row scores and retests](../../specs/008-production-repair/local-generation-v1/review.md#independent-implementation-reviews-of-formative-04). All previous failures remain in their original run directories.

After these findings, the next build checked the target module for preservation, recorded source-only predictions before mutation trials, validated historical test locations, included the result commit in the measured clock, and compacted long ancestries without discarding commit membership. The local suite increased from 91 to 104 tests. All 104 and the separate 1,082 parent tests passed. Ruff check and format check passed on the 19 local files. The parent T13 fixture verified under the original lock with production still blocked.

The [formative-05 run](handoff.md#lg1--formative-05-local-evidence) repeated the seven open suites on two separate ledgers. Of 168 behavioral starters, 30 had a reviewed edit and a specific failure and preservation pair. Eight triggered the intended failure twice. Five matched the fitted shortcut and two more matched a subsequent exploratory rule. Retain all eight as exposed examples and do not train on them. The two additional historical hits also remain in discovery. All 11 baseline suites repeated on the same producer. CPU preprocessing took a median 250.0 ms with one warm worker and 136.0 ms with two on 118 files, including the result commit. Docker ran one job at a time.

The necessary-condition audit still found no eligible terminal comparison over 15 snapshots. The prior full-cohort raw trace drift remains unresolved. The real signed scoring pipeline, independent evaluation cohort and held-out controls are missing. No API calls, spend, production claim, publication or email. Local acceptance remains blocked at zero qualified tasks.

### LG1 review cycle through formative-07

Formative-05 exposed an eighth exact shortcut. The source-only rule restored every intended failure from this workload. Formative-06 checks of new ledgers confirmed the rule and retained the 22 other tried starters, seven clean controls, and the prior time-dependent full-trace failure. After the next review I added signed numeric generalization, complete role-index checks against a pinned input, stricter child validation, retrospective test inventory and location checks, and consistency across stateful search and shrinking. See [code map](../architecture/file_map.md#lg1-follow-up-after-formative-06), [review scores and retests](../../specs/008-production-repair/local-generation-v1/review.md) and [latest execution evidence](handoff.md#lg1--formative-07-local-evidence).

At freeze `e298c0d1f83323a8eec7106b58e77ff8672c41f795069794c16d6fe4ac94af80`, 120 local tests passed, 1,082 other V13 tests passed, Ruff check and format passed and T13 fixture integrity verified. All 40 deliberately malformed observation records were rejected. A producer-bound SQLite writer terminated after recording an intent. Recovery detected the unresolved job twice and left the original bytes unchanged. The two fresh seven-family runs agreed. The duplicate baseline across 11 families again passed with 39 upstream skips. No scored task was admitted. Do not aggregate earlier releases into this denominator.

The supported local delivery is an open development runner with historical reconstruction, mutation screening, replay and diagnostics. The 45 H, 45 B and 60 D qualification floors remain unmet. The registered comparison study lacks independent role and grading evidence. No model calibration, paid work, training or publication has been performed in this local study.

### LG1 formative-08

At `ad732e83307af08050b077b6d7d8f21985bbe261a785984d6f00608ec609287f` the three eligible reviewers all withheld acceptance. A fourth report is retained as diagnostic only after its author disclosed accidental exposure to review history. See [the cell scores, exclusions and findings](../../specs/008-production-repair/local-generation-v1/review.md#independent-implementation-reviews-of-formative-08) and [the run records](handoff.md#lg1--formative-08-local-evidence). 129 local and 1,082 other V13 tests passed. Two matched screens reproduced the same eight guard-rule shortcuts out of 30 trials. Each of those eight belongs to one connected component. No dependency proposal qualified. This is still discovery. The 11-repository CPU inventory and seven-repository screen measure different workloads. The warm 1.67× two-worker ratio applies only to parsing, processing and persisting CPU jobs. Per-file CPU counters are quantized and no accepted-task cost can be estimated. The 54 injected receipt errors used formative-06 inputs. No held-out invalid-repair test was performed.

### LG1 formative-09

**HOLD.** At `10d2783eeb09ba0eeb65be610f7bfe2a45183f0c734e78e2e5856b2aa974afe8` the three new independent reviewers gave generation 1/10, 1/10 and 2/10. All gave complexity 0/10 and CPU scaling 9/10. No row passed the integration requirement. See [individual scores, findings and reproductions](../../specs/008-production-repair/local-generation-v1/review.md#independent-implementation-reviews-of-formative-09), [code changes](../architecture/file_map.md#lg1-follow-up-after-formative-08), [execution evidence](handoff.md#lg1--formative-09-local-evidence) and [proposed scope](handoff.md#lg1-handoff-decision-and-scope-of-a-possible-successor).

The current local tests passed 139/139 and parent V13 passed 1,082/1,082. Both fresh screens reproduced exactly the earlier outcomes. There are at most 377 starter records per screen before comparable full-tree deduplication. H uses a Git inventory projection and B uses included-file hashes. Those records cannot be added as proven distinct trees. Only 30 behavioral proposals and three historical pairs were exercised. Eight targeted behavioral hits were exact guard-rule shortcuts. Retired all eight. There were zero dependency proposals. No independent qualification denominator is available. Seven helper concerns from P03–P06 were checked again on in-memory copies, including the two ancestry graph results. Preserved the freeze. No inspection of held-out examples, no paid calls and no public release. The existing Docker allocation worked for this workload.

### 2026-12-23 · LG2 local generation discovery

Rohan approved a separate observation protocol. [Design R5](../../specs/008-production-repair/local-generation-v2/contracts.md) passed two consecutive independent design reviews. [Implementation and review log](../../specs/008-production-repair/local-generation-v2/review.md). Design approval grants no task, training or production credit.

The previous direct-comparison rule could not follow a value into a local variable, numeric conversion and constructor. For a prospectively selected example we edited one literal in `webcolors.normalize_hex` and one in `webcolors.hex_to_rgb`. Under `lg2-d01b` and `lg2-d01d` the two complete sequences of 60 fresh offline Docker builds agreed exactly. No physical attempt was shared. Diagnostic `lg2-d01a` was excluded after a monitoring connection created two additional files. Its original manifest hashes still matched. All attempts are retained.

| Repair applied | Integer read by constructor | Result for `#fff` | Additional six-digit white failure | Navy |
| --- | ---: | --- | --- | --- |
| Neither | 255 | (0, 0, 255) | Yes | Pass |
| Consumer slice only | 4,095 | (0, 15, 255) | No | Pass |
| Producer expansion only | 1,048,575 | (15, 255, 255) | Yes | Pass |
| Both | 16,777,215 | (255, 255, 255) | No | Pass |

Every proper subset failed the native equality at `tests/test_conversion.py` line 83. Healthy and broken executions reached the same conversion. Substituting the other producer's actual output reproduced that donor's result. Replacing the excluded leading character had no effect, while toggling the last digit changed the returned tuple. The two-factor mixed difference was 15,724,800 before field extraction and 240 for the red field. Both are nonzero, supporting interaction in this path. Two runs and many controls still represent one exposed path. No estimate of the probability of agent success follows.

The first producer is `a06687cfed7cdd6e9c6ec43719f4a50393b8732bc6982dc038c78bc4fb48ee87`. Six altered in-memory copies of D01b were rejected after recomputing all event and job hashes. The original passed immutable verification before and after. Digest checks preserved the LG1 formative-09 snapshot, its 24 scoped files and the three final LG1 discovery roots. No model or training jobs were launched.

D01c used all 11 exposed families. Each of two builds per family reproduced the native inventory. One pass over the roster had 6,684 passing calls, 38 setup skips and one call skip out of 6,723 nodes. Packaging contributed 5,496 nodes. Pooling nodes would give this family disproportionate weight. The counts measure healthy suite execution. Repair rewards require independently graded interventions.

Of 9,173 historical commits examined, 8,377 were excluded and 796 yielded reversible unbound changes. The deterministic mutation scan produced 1,505 site edits. Among 118 production files and 584 starts, the extended static search found 85 two-step and 57 three-step paths. The original strict search found zero. No path prefix overflow. These populations overlap and use different units. **No independently admitted tasks.** There was no valid denominator for empirical task difficulty, alternative acceptance, unseen rejection, shortcut solution rates or cost per qualified task.

| Workers | Start | Median wall | Median worker CPU interval | Highest per-worker peak | Largest queue |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | cold | 421.25 ms | 226.56 ms | 42,221,568 B | 2 |
| 2 | cold | 340.59 ms | 234.38 ms | 42,582,016 B | 4 |
| 1 | warm | 231.65 ms | 234.38 ms | 43,147,264 B | 2 |
| 2 | warm | 134.80 ms | 195.31 ms | 42,774,528 B | 4 |

There were four matched pairs per start condition in alternating order. Every batch analyzed the same 118 files and returned the same ordered results. Totals include 1,888 CPU jobs and 142 physical builds across B, D and C. The two-worker median wall speed ratios were 1.24 cold and 1.72 warm. Corresponding two-worker rates were 346 and 875 files per second. CPU intervals sum first-to-last process CPU time per worker and are quantized on this Windows host. Cold means a fresh spawned pool. Warm reuses the same worker processes. Wall time includes durable results. The 201.3 s open collection and 69.7 s offline verification include the more expensive historical search. Neither the speed ratios nor the rates measure history or generation of accepted tasks.

### Local-02 postflight

The code and tests live at `experiments/full_application_rl/v13/local_generation_v2` and `tests/full_application_rl/v13/local_generation_v2`. [Review and attempts](../../specs/008-production-repair/local-generation-v2/review.md), [component costs](../architecture/file_map.md#v13-local-generation-second-observation-protocol) and [exact CLI reproductions](handoff.md#current-lg2-replay-for-local-02). Changes after Local-01 pin history and approvals, check bytecode and actual native receipts, rebuild complete ancestry, protect newcomer roles, and restrict transfer proofs by task. Keep Local-01 unchanged.

```text
Frozen public manifest + producer hashes
                    |
         bare Git read and mode check
                    |
    two clean native builds per repository
                    |
     +--------------+------------------------------+
     |                                             |
  open, 11 families                         flow, webcolors
  118 production files                      two traced baselines
  static H/B/D lead counts                  exact site + call path registration
  one/two worker trials                     four repair combinations, twice
     |                                      native + traced + direct probe
     |                                      identity / relevant / irrelevant / donor
     |                                             |
     +-------- per-dispatch intent and result -----+
                           |
                  SQLite WAL, sync FULL
                           |
      recompute from raw records, compare, checkpoint
                           |
         externally retained digest and offline verification
                           |
               discovery only, no RL reward issued

Protected scoring is separate
 signed catalogue and grants -> authorized lane checks -> evaluator -> HOLD
```

The three new ledgers independently reproduced the D01 observation table, 11 paired inventories, 9,173 revision visits, 796/1,505/142 unbound H/B/D records and zero confirmed tasks. The H history test used two real non-HEAD webcolors commits with separate authenticated-reader fixtures. The altered issue bytes, parent or regression overlay were rejected. No external issue author was inferred. Both live flow runs passed the general opcode and active-call check as well as the independent expected-branch check. Six rehashed negative ledgers were rejected and the original replayed.

New D02c medians for 118 files, four alternating matched pairs per start condition, on this Windows machine with Python 3.12.16. Peak is the maximum observed per worker, not total process-tree memory.

| Workers | State | Wall ms | CPU interval ms | Max peak bytes | Files/s |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Cold | 441.28 | 234.38 | 42,631,168 | 267 |
| 2 | Cold | 357.87 | 218.75 | 42,704,896 | 330 |
| 1 | Warm | 244.77 | 242.19 | 43,270,144 | 482 |
| 2 | Warm | 134.40 | 218.75 | 42,704,896 | 878 |

Two workers gave median wall time ratios of 1.23 cold and 1.82 warm. The queues peaked at two and four jobs respectively. The open check took 195.2 s and read-only replay took 68.0 s. In particular the fast AST pass does not predict the latency of an accepted repair. The 120-bundle controlled transfer exceeded the event limit and refused to write. [Storage scope and capacity rationale](handoff.md#proposed-follow-up-preflight-no-implementation-or-authority-change).

Verification used the venv with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`. `python -B -m pytest -p no:cacheprovider -W error -q --tb=short` with a new `--basetemp` on the local directory passed 204 tests. The same command on all `tests/full_application_rl/v13` passed 1,425 tests, including the local tests. Ruff check and format check passed on all 16 Python files. Parent `verify T13 --study fixture` with external digest `af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8` still blocked production. CLI scored check with no authority exited 2. Total model spend $0. No policy accuracy or RL training result was measured.

### Local-03 measurements

**Decision pending independent review at collection. No scored cohort.** The revised LG2 producer verifies the original assertion and import inventory in both unseen controls and both attack sweeps. It authenticates task-scoped rater and execution-witness evidence from the original lane. An abrupt SQLite process exit on either side of COMMIT with actual WAL growth now has regression coverage. See [the review register](../../specs/008-production-repair/local-generation-v2/review.md#local-02-triage-fixes-and-retests), [the code map](../architecture/file_map.md) and [the exact replay commands and locks](handoff.md#current-lg2-replay-for-local-03).

Two disjoint cold invocations (`lg2-d03a`, `lg2-d03b`) reproduced the same semantic digest `d8738aea32f788dccf6f39722830a7fb5e922675aa9e8efde78cac8c291e699b`. Both completed 60 isolated builds in 113.26 and 97.74 seconds respectively including orchestration. The original `#fff` native assertion at line 83 failed with neither repair or either repair alone and passed with both. In mask order the RGB values were (0, 0, 255), (0, 15, 255), (15, 255, 255) and (255, 255, 255). Navy remained (0, 0, 128). A standalone reader checked native cases, substitutions and the raw observations against a fixed table. Six modified copies failed after recomputing their hash chains. The original verified again. These are repeat observations on one deliberately selected path.

The 11-family census `lg2-d03c` took 196.28 s and replay took 68.89 s. It covered 22 separate baseline builds with identical ordered results per repository on each repeat. One pass over the roster had 6,684 passing native calls and 39 skips. Eleven repositories contributed 118 projected package files and 9,173 visited revisions. The stricter dependency predicate found no terminal. The extended predicate returned 85 pairs and 57 triples. All leads are unbound. Counts below describe inputs to further screening. H is a potential history reversal, B a behavioral edit, and D a static call path. These quantities have different units and cannot be added to claim distinct tasks.

| Exposed public source | H | B | D | Three-file paths within D |
| --- | ---: | ---: | ---: | ---: |
| hukkin/tomli | 14 | 41 | 3 | 0 |
| jmespath/jmespath.py | 51 | 83 | 0 | 0 |
| pallets/click | 250 | 268 | 61 | 32 |
| pallets/markupsafe | 13 | 3 | 0 | 0 |
| pypa/packaging | 223 | 592 | 27 | 0 |
| pytest-dev/iniconfig | 12 | 3 | 0 | 0 |
| python-hyper/h11 | 82 | 79 | 3 | 0 |
| python-validators/validators | 58 | 290 | 38 | 25 |
| tartley/colorama | 15 | 53 | 0 | 0 |
| tkem/cachetools | 63 | 48 | 0 | 0 |
| ubernostrum/webcolors | 15 | 45 | 10 | 0 |
| **Total** | **796** | **1,505** | **142** | **57** |

Only six families have any D path. The three largest supply 126 of 142 (88.7%). Every locked slot requires at least two D seats. A zero-path family cannot fill a slot under this search on this revision. Conversely, a path may admit several edits or none. Each of the eleven is already exposed. No inspection can turn one into an unseen source. The family catalogue currently allows only one distinct H starter per slot. The stage 6 transfer would exceed its fixed 16 MiB capacity with the minimum quota alone. The standalone bound and actual Git projection collision are preserved in `checks/lg2-size03/capacity.json`. Qualified tasks observed were zero. The denominator for independently challenged tasks is unavailable. No estimate of rejection rate, leakage rate, policy reward, pass@k or utility for post-training follows from this study.

**Local cost and scaling.** Four alternating matched one/two-worker pairs, each cold then warm. All sixteen batches had identical outputs. Wall and CPU interval are medians. Peak bytes are the maximum for a single worker. The backlog peaked at two and four respectively. The CPU comparison covers only the host analysis. Docker ran sequentially with 10 logical CPUs and 2,057,805,824 bytes reported by Docker 29.10.2. No configuration adjustment was needed.

| Workers | State | Wall ms | CPU interval ms | Max peak bytes | Files/s |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Cold | 415.53 | 218.75 | 42,364,928 | 284 |
| 2 | Cold | 334.25 | 210.94 | 42,622,976 | 353 |
| 1 | Warm | 228.62 | 218.75 | 43,114,496 | 516 |
| 2 | Warm | 133.46 | 242.19 | 42,876,928 | 884 |

Median wall speedups were 1.24× cold and 1.71× warm. `checks/lg2-cross03/direct.json` checked 2,030 distinct attempt IDs, 142 for Docker and 1,888 for per-file analysis. Only the latter used parallel workers. Speed and accepted yield for a large independent task cohort remain unmeasured. No model calls or training, $0 model cost.

**Local-03 verification.** With `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` the matching producer passed `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -W error -q --tb=short` using separate fresh `--basetemp` paths on `tests/full_application_rl/v13/local_generation_v2` (223 tests, 186.00 s) and `tests/full_application_rl/v13` (1,444 tests including those 223, 432.24 s). `.venv/Scripts/ruff.exe check --no-cache` and `format --no-cache --check` passed for all 16 scoped Python files. `verify T13 --study fixture` with lock `af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8` returned production BLOCKED. Registry-free scored invocation returned code 2. No empirical difficulty estimate or model comparison was attempted. The [archived budget assumptions](handoff.md#cost-planning-under-a-zero-dollar-grant) are still historical estimates. The current cap is $0.

The three measurement snapshots and checksums remain separate. Rechecking the immutable Local-01, Local-02 and Local-03 bytes confirmed all nine release locks, scoped snapshots, command records and test transcripts. The new review packet hash is `d1b0d61286e85e99c3f22f4c3261374ae69c6e189c1e1c74eadfc64610076fbb`. The two changed implementation files relative to Local-02 are `custody.py` and `verification.py`, with associated tests and the new crash test in `test_audit.py`. The worktree still includes unrelated earlier V12/V13 and documentation changes. No changes to README, prior freezes, dependencies or owner role definitions in this round.

### Local-04 measurements

After Local-03, the R12 fix moved input size checks ahead of costly graph work and removed raw data from process startup arguments. See the [component notes](../architecture/file_map.md), [immutable replay instructions](handoff.md#current-lg2-replay-for-local-04) and [Local-03 finding dispositions](../../specs/008-production-repair/local-generation-v2/review.md#local-03-dispositions-and-retests).

The two disjoint 60-build studies took 143.18 s and 124.73 s. Their semantic ID was `f110b9a7ac8727296785883094837e5b13c07a83d006730fd7e69592a9fcfad4`. A separate standard-library reader independently reproduced the physical observations from both sealed discovery databases. The raw trace digest was `253a3fca2bca370e17c9787d2fdd46a55ceaaff036255148f03face5fa55aeee`, identical to Local-03. The assertion, mask, preservation and crossover table above remained unchanged on this one exposed example. All six rehashed modifications were refused. The 22-build census took 173.88 s, followed by 68.40 s of verification. All 11 family-level static counts and test and skip totals matched [Local-03](#local-03-measurements). The three run directories totaled 16,525,701 bytes including manifests and reports. This byte count describes three actual discovery runs and is independent of the theoretical minimum size for one private evaluation event.

| Workers | State | Wall ms | CPU interval ms | Max peak bytes | Files/s |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Cold | 417.61 | 203.12 | 41,951,232 | 283 |
| 2 | Cold | 338.85 | 218.75 | 42,881,024 | 348 |
| 1 | Warm | 229.22 | 218.75 | 42,364,928 | 515 |
| 2 | Warm | 131.14 | 218.75 | 43,024,384 | 900 |

Four alternating matched pairs each with cold and warm measurement, identical outputs on 118 files and maximum backlog of two/four. Wall time ratios 1.23× cold and 1.75× warm. CPU intervals and wall durations are medians. Peak is per analysis worker. The 1,888 file jobs and 142 single-builder Docker attempts had 2,030 unique nonces. No peak memory measurement of the private graph, accepted task throughput, empirical difficulty or training signal was obtained. CPU analysis speed cannot be extrapolated to Docker or full qualification. Docker 29.10.2 reported 10 CPUs and 2,057,805,824 bytes. No change required for this discovery profile.

**Capacity.** `checks/lg2-size04/capacity.json` reproves the one-starter collision, maximum 10 H against 45 required and minimum 16,872,960 bytes against a 16,777,216-byte stage event. The 796 H, 1,505 B and 142 D static leads across 11 already exposed projects yielded zero independently qualified tasks. The minimum eligible cohort, unseen challengers, complete archive comparison and independent actors remain unavailable. All percentages requiring qualified tasks are undefined. Budget spent on models or training in this cycle was $0.

**Local-04 checks and scope.** `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -W error -q --tb=short` with `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and separate fresh `--basetemp` directories passed 265 tests under `tests/full_application_rl/v13/local_generation_v2` in 190.89 s and 1,486 under `tests/full_application_rl/v13` in 428.24 s (includes LG2). `.venv/Scripts/ruff.exe check --no-cache` and `format --no-cache --check` passed on both LG2 trees. The parent T13 fixture stayed production BLOCKED at its original external lock. The 21 scoped files, 101 producer file digests, 26 command records and 176 development artifacts are registered in [the Local-04 review](../../specs/008-production-repair/local-generation-v2/review.md#implementation-review-local-04).

Compared with Local-03 the actual code and test changes were `verification.py` (+304/−79) and `test_verification.py` (+261). The LG2 scope remains eight implementation and eight test files, six specification and review documents plus updates to the approved living documents and ADR-028. Test and runtime data live in the ignored experiment directory. Readback verified all twelve discovery locks in the four review packets. `git diff --check` passed. A separate check with newline conversion disabled treated CRLF bytes in mixed Windows documentation as spaces. Repeating with `cr-at-eol` passed. No normalization of unrelated text. No staged changes. The existing branch remains `feature/coding-rl-v1` at `cd36b5e714ef63e4041de7489db9192c0ece68f0`. No paid execution or training, deployment, commit, push or completion email.

**2026-12-24 decision.** [All three independent Local-04 reports](../../specs/008-production-repair/local-generation-v2/review.md#local-04-independent-reports) returned HOLD on `1ce7c5cb83eb675f0d1e60594a1e49279e8bbc78cfdb925bbc2dd6b976364261`. Each scored source 8, execution 9, generation 0, semantics 5, verification 0, diversity 0, shortcuts 0, scaling 9 and integration 6 out of 10. Oracle scores were 4, 4 and 0. None awarded confirmation credit. [New schema and operator scope](handoff.md#lg3-decision-request) remains a proposal. The present pipeline can reproduce one exposed diagnostic. It cannot issue a qualified task set.

### 2026-12-24 11:30 PT

Rohan additionally approved multi-revision families and answer-reuse prevention. Designs 12–14 were reviewed and failed. Their raw packets and results remain in the LG3 review log. Design 15 is frozen with explicit enrollment, nomination, transfer and workload contracts. Its new independent review is pending. No implementation changes or paid calls. Preserve all original V13 tests and datasets.

### LG3 implementation update, 2026-12-24

Added the inherited V13 reuse population adapter for 7a/7b primary and comparison denominators, with train-only donors and the original primary lineage/component exclusions. Assembly now freezes all six inherited rule predictions, individual transfer and self-restoration candidates, strict-majority and unique-plurality predictions over distinct starter identities, full grade-key identities, a signed blind grade plan, and signed outcomes that require the exact planned grade roster and two ordered receipts per key. R22 input-class checks enforce typed predicates, exact finite fixture partitions and adjacent boundary pairs. Existing R16 family edit caps and 10,000-visit family enumeration remain in place.

The focused LG3 suite passes 19 tests. Ruff check and format check pass on the V3 implementation and tests; `git diff --check` passes. After restoring all 11 pinned bare inputs, the full V13 suite passed 1,458 tests with 47 skipped in 155.64 seconds. No failures remain in that run. The copied input tree lives under ignored `results`; macOS `/var` temp aliases trigger inherited link rejection, so full runs use `/private/tmp`.

LG3 is not at DOD. Remaining code includes pre-placement union ancestry and fixed family-seat replay, complete H/B/D associations, authenticated 15-store operator joins, full cold CLI replay and maximum-shaped workload admission. The policy classifier still lacks the full behavior-node, state-transition and independent-invariant proof rules. Production remains held because host authority is not provisioned and the three required fresh external implementation reviews have not been supplied. No staging, commit, push, email, model run or spend occurred.

### LG3 cold-reader correction, 2026-12-25

The later 2026-12-25 paragraph describing `store-chain-v1.json` was an implementation detour and is superseded. The frozen plan already defines lane-local `<root>/<phase>/store` directories and coordinator claim slots. The reader now reconstructs the 15 records from those files, and the frozen docs specify `approvals.json` as the canonical approval-envelope list beside each plan. The CLI derives each evidence database path from phase and lane. Focused operator tests pass 23; the LG3 suite passes 74. Ruff and diff checks pass. The full V13 run and three fresh read-only reviews are pending. Phase 8 aggregate semantics, external signatures and the maximum-shaped acceptance rehearsal remain unverified.

Fresh reviews found and this implementation now addresses a proposal roster gap: `reuse_workload` reconstructs every expected query/donor/rule/view slot and compares exact multisets before grading, so a substituted donor cannot hide behind unchanged class totals. The R22 trace also requires its first state snapshot to equal the named frozen fixture. This is validator-level evidence only; authenticated execution provenance remains a separate gate.

The population now carries the exact two authorized prompt-view IDs, and workload admission compares proposal views against those frozen IDs rather than inferring them from proposal rows.

Final local verification: LG3 tests pass 75/75. The complete V13 suite passes 1,514 with 47 skipped in 149.64 seconds using `/private/tmp`; skips require archived inputs or diagnostic runs absent from this workspace. Ruff check, Ruff format check and `git diff --check` pass. Three internal advisory reviewers scored the current code 6–7 in most areas, 4–5 for task generation, and 2–4 for integration; all returned HOLD. Their reports confirm the view-roster finding is resolved and identify missing task-generator wiring, production receipt resolver, scientific aggregate recomputation, maximum-scale rehearsal, trusted execution provenance and external authority/review gates. LG3 has not reached DOD. No commit, push or email was made.

The phase 8 path now checks three ordered evaluator/auditor aggregate signatures and requires identical bodies pinned to the final join. It still does not recompute scientific counts and checks from the underlying evidence, so this is a narrower integrity check and the aggregate gate remains incomplete. Grade outcome sealing now requires a receipt resolver callback with run/plan bindings and source receipt IDs; production does not yet connect that resolver to cold ledger replay.

### Task generation adapter, 2026-12-25

Added `execution.generate_task_packages` as the first connected nomination-to-task path. It consumes the exact family nomination output, requires one CandidateID-bound manifest for every selected row, rejects missing/extra/duplicate manifests, preserves the full nomination row and binds contract, acceptance checks, complexity evidence and two signed rater attestations into a deterministic package/generation root. Dropped and excess rows cannot be refilled. Core is 600 seconds and advanced is 1,200 seconds; all other limits remain fixed. Focused assembly and execution tests pass 26/26; Ruff and `git diff --check` pass.

This closes the deterministic package assembly seam. The actual task contract/template authoring and trusted production invocation still depend on candidate-specific, externally rated manifests and the fixed host trust root. Scientific phase-8 recomputation, production raw-receipt resolution, maximum-shape admission evidence, authenticated execution provenance, accepted cohort/census evidence and fresh external reviews remain open; no DOD claim is made.

### Generation replay and controlled scale, 2026-12-25

Task packages now retain the complete classifier evidence, and `verify_task_generation` rebuilds packages from the authenticated nomination plus the packaged contract, checks and attestations. A mutation to the frozen fixture fails replay. The grade receipt resolver now matches each source receipt to the authenticated sealed operation subject, task and exact canonical two-receipt position, then verifies the authorized grader signature binding run, plan, key and ordinal. `verify_cold_grade_outcome` is available, but `verify_production_custody` does not yet wire it to the replayed grade outcomes.

The controlled storage rehearsal measures representative 70 KiB records at 10, 1,000, 10,000 and 27,000 rows with streaming serialization. At 27,000 rows, candidate bytes are 1,940,355,000 and modeled two-receipt bytes are 3,880,710,000; the workload holds before dispatch against the frozen 1,024 MiB external quota. This is a synthetic serialization/admission fixture, not the required full maximum-shaped real planner and SQLite writer rehearsal.

Current local checks on the latest tree: LG3 78 passed; full V13 1,517 passed and 47 skipped in 150.88 seconds; Ruff check/format and `git diff --check` pass. The current test has representative 10, 1,000, 10,000, 27,000 and 32,760 row shapes; modeled two-receipt bytes are 4,708,594,800 at the 32,760 floor, so admission holds before dispatch against the 1,024 MiB external quota. This remains synthetic and does not replace the real planner/SQLite maximum-shape test. Three fresh internal code-slice reviews returned HOLD; their concrete findings are appended in `review.md`. The exact frozen acceptance rehearsal, production phase-8 scientific recomputation wiring, positive cold replay, external authority/signatures, authenticated execution provenance, final cohort/census packet and three authorized external implementation reviews are still outstanding. DOD remains unmet.
# V13 LG3 implementation checkpoint - 2026-12-24

Owner-approved implementation work has started under the Design 38 V3 scope. Added the initial `local_generation_v3` package with canonical helpers, bounded SQLite evidence storage, physical receipt bookkeeping, core/advanced policy-budget checks and fixed production authority-root checks. R22 policy limits are core 600 s and advanced 1,200 s, with the other V13 limits held fixed. Submission at the deadline is rejected. These local components do not create trusted rater or supervisor signatures.

Focused LG3 tests pass 13 cases. The full inherited V13 and LG2 suites pass 278 cases in 72.49 seconds with the approved macOS process-memory probe adjustment. Ruff is unavailable in the current offline environment. Two fresh webcolors native-flow runs verified with the same semantic outcome digest `c553141547af1a79a2aa509c4dcf750859ab0feb9ac60f278b1f0752542e7e1a`. A fresh 11-family open diagnostic verified with outcome digest `d5ca5aa12f45731f8583e4cac02aeadb600ef5bf9bffa409b52be824cc89ec1c`, 22 native attempts and 16 bounded CPU jobs. These run roots are diagnostic only and production remains blocked. The full LG3 operator, signed placement, H/B/D association pipeline, reuse matrix, grading custody, cold joined replay and independent implementation reviews remain incomplete. Prior scale-v09 logs were lost. Owner approved fresh inputs in their place, and the regenerated input matched the historical lock. No stage or commit occurred.

### LG3 implementation checkpoint, 2026-12-24

Implemented and integrated family-wide snapshot validation and ancestry checks, anchor-only placement, canonical shared-cap nomination, failed-seat no-refill behavior, separate inherited 7a/7b populations, all six reuse predictors, transfer and restoration candidates, starter-deduplicated consensus, full grade-key plans, two-receipt outcome checks, R22 task budgets and complexity classification, exact reuse workload arithmetic, capacity admission and serial 15-store operator replay. Earlier checkpoint statements that these code areas were unfinished are superseded by this entry.

Verification: the focused LG3 suite passes 70 tests. The focused transition and assembly suite passes 13 tests. The complete V13 run passed 1,509 tests with 47 inherited skips in 148.73 seconds using `/private/tmp`. The skipped cases require archived local inputs or diagnostic runs absent from this workspace. Ruff check, Ruff format check and `git diff --check` pass.

LG3 remains incomplete. The CLI has no LG3 physical-intent adapter or discovery cold verifier. The frozen transition record cannot prove fixture-by-fixture traversal of every state. The required maximum-shaped 27,000-plus grade rehearsal and storage measurement have not run. The two current flow runs and 11-family census have not been repeated as the final implementation acceptance packet. The fixed production trust root and authorized signer material are absent, and the three fresh independent 10/10 implementation reviews have not occurred. No staging, commit, push, email, model run or spend occurred.

### LG3 cold-reader amendment, 2026-12-25

Resolved the scored CLI record-location gap in the implementation and frozen contract. The coordinator root now has one canonical `store-chain-v1.json` record bundle; the CLI derives each lane database path from signed roots and the fixed 15-store ordinal, verifies the signed join, then replays all sealed ledgers. A successful automated replay remains `review_pending`, with qualification HOLD and production BLOCKED. The amendment is included in the producer pin and invalidates any prior implementation review for a different packet.

Focused LG3 tests pass 72/72. Ruff check, Ruff format check and `git diff --check` pass. The full V13 suite and three read-only independent agent reviews of this exact implementation packet are still in progress. Real host trust provisioning, authorized external signatures, maximum-shape storage rehearsal, final flow/census acceptance, and the state-by-state R22 transition proof remain open.

### LG3 generated-task live-agent diagnostic, 2026-12-25

The task path now has a candidate-bound public contract, deterministic finite template expansion, diversity accounting, public task rendering, and a local Codex CLI diagnostic runner. A controlled two-candidate nomination was passed through `generate_task_packages` and `verify_task_generation`; its generation root was `da418887fb963124593cadda949a9518ecc8f1004296cc4d9f8c72ec33601a26`. The diversity report recorded two task families, two templates, two parameter instances, two starter trees, and both core and advanced tiers. Core uses the frozen 600-second budget; advanced uses 1,200 seconds.

Both generated tasks were run through authenticated local Codex CLI in separate temporary workspaces. Core completed in 23.21 seconds with exit 0; advanced completed in 35.02 seconds with exit 0. Independent hidden behavior checks after the run passed 9 core cases and the advanced 8-line parse/validation plus refund, duplicate, zero-value and aggregation checks. CLI-reported usage was 111,225 input / 1,138 output tokens for core and 113,315 input / 2,056 output tokens for advanced. The CLI did not expose a model field in its event stream. These are controlled diagnostics using test-only rater signatures and one synthetic source family. They validate generator-to-agent behavior, not an authenticated production cohort or empirical difficulty across real repositories.

The Codex runner was corrected after the installed CLI rejected the combination of `--sandbox workspace-write` and `--approve-for-me`; the supported direct workspace-write invocation is now covered by a regression test. The outer restricted shell also blocked Codex local app-server startup, so the authorized diagnostics ran in the host execution context while each Codex child retained its workspace-write sandbox. Full V13 verification is being repeated with a canonical `/private/tmp` pytest base because macOS `/var` aliases fail the inherited path checks.

Production DOD remains unmet. The fixed authority root `/etc/capability-bench/lg3` is absent. Cold receipt verification is not wired into production custody, phase-8 scientific counts are not recomputed from raw 7a/7b evidence, and the maximum-shaped rehearsal has not yet exercised the real planner and SQLite writer. These are being worked as separate implementation seams. No staging, commit, push, email, or production qualification.

### LG3 final local verification update, 2026-12-25

At this checkpoint the capacity test used an earlier 10-query-per-phase slice with 800 proposals and 1,600 receipts. That measurement was superseded when the positive slice was rebuilt from `reuse_population` and its complete four-task donor fixture. Current measurement is recorded in the later “LG3 custody and reproducible diagnostic continuation” section below.

`recompute_reuse_aggregate` now has raw-row/join/selection/view/proposal replay and tamper tests. Production aggregate verification requires those cold scientific inputs. The fixed store layout does not supply them, so it cannot accept phase-8 signatures by themselves. Production custody likewise fails closed at phase 7a when the signed grade plan, full roster, receipt list and outcome packet cannot be derived from the frozen attachments and raw operation payload format.

Final local check: `TMPDIR=/private/tmp PYTHONPATH=. .venv/bin/pytest -q tests/full_application_rl/v13 --basetemp=/private/tmp/lg3-v13-final2-20261225` passed 1,531 tests with 47 skips in 215.56 seconds. Skips are absent local pinned inputs, discovery records, or private archives. Ruff check and format check, `git diff --check`, and the no-staged-changes check pass. The repository is still not at the approved production DOD: `/etc/capability-bench/lg3` is absent, three authorized external implementation attestations do not exist, and the frozen store contract does not persist the canonical phase-7 grade packet or phase-8 raw scientific inputs required for cold verification. No commit, push, email, or production qualification.

### Diversity floor and strict-generator live check, 2026-12-25

The production generation API now requires a finite template registry. It holds when a family lacks enough unique variants for its selected candidates, rejects duplicate public task variants across the cohort, and binds the sorted variant roster into `generation_root`. New tests cover both insufficient within-family grids and cross-family prompt duplicates. Focused assembly/execution tests pass 29/29.

The strict generator was then run end to end again. Generation root `7465d5fee5d43eae41b0abb81136ccac44b3a3b8663c189216d5dd3760296425` produced one advanced and one core task from two unique templates and parameter instances. Codex completed advanced in 35.79 seconds and core in 21.58 seconds, both exit 0. Hidden checks again passed 9 core cases and advanced parsing/aggregation cases. These remain controlled synthetic-family diagnostics.

### LG3 custody and reproducible diagnostic continuation, 2026-12-25

Cold custody now retains only explicitly selected canonical payload kinds (`reuse-phase-input`, `grade-plan`, and `grade-outcome`) while replaying each sealed ledger, with a 48 MiB combined payload cap per evaluation phase. For both evaluation phases it requires one of each payload, checks operation order and phase/run bindings, rebuilds the query/donor population and exact proposal workload, requires the signed grade roster and plan roots to match that recomputation, requires exactly two raw grade operations for each roster key, and restricts plan, outcome and receipt signers to authorized evaluation grading roles. It then passes the cold 7a/7b inputs into phase-8 aggregate recomputation. A two-phase integration fixture exercises that positive path and a tampered-roster case; the missing-payload fixture still holds before grading or aggregate verification. These tests use test-only keys and do not establish host-trust custody.

The bounded capacity rehearsal now builds the admitted slice with `reuse_population`, its full train donor universe, and `reuse_predictions` for both modes and views. A separate controlled 150-ID cohort is carried from 7a into 7b; the inherited 7b population contains 150 primary and 90 comparison queries. It generates 89,520 proposals and 93,252 physical receipts per phase. Under the exact 70 KiB receipt limit plus three 64 KiB cold-payload limits, quota admission holds before dispatch because the evaluation-store page and logical-byte reservations exceed its frozen share. The separate 32,760-query cap case calls the real proposal planner for 1,048,320 proposal rows and also holds before dispatch at the phase proposal cap. The bounded SQLite writer slice produced 448 proposal rows and 576 physical 70 KiB receipts across phases. Per phase it wrote 288 receipts / 20,643,840 payload bytes; measured database peak was 21,991,424 bytes, WAL peak 160,712 / 164,832 bytes, SHM peak 32,768 bytes, scratch 0, elapsed 1.07 / 0.87 seconds, and Python peak memory 2,201,866 / 2,220,687 bytes. The small writer fixture has complete donors for its four synthetic tasks but is not a faithful 7b selected cohort. Neither controlled cohort is evidence of fit for real source families or production store layout.

Added `tools/lg3_task_generator_diagnostic.py` to reproduce controlled finite-template generation, deterministic replay, local Codex execution, and post-run hidden behavior checks. Durable latest run evidence is in `results/full-application-rl/v13/local-generation-v3/diagnostics/controlled-agent-run-2026-12-25/`, with a SHA-256 manifest and retained workspaces, responses, events, and stderr. Both tiers exited 0 within their 600-second core / 1,200-second advanced budgets, and the hidden checks passed. Elapsed times were 32.65 seconds core and 40.36 seconds advanced. These tasks still come from one synthetic family, so the run demonstrates the integrated mechanism on controlled examples, not production source coverage, empirical difficulty calibration, or general task yield. The runner does not expose a model ID in its event stream.

Focused verification after these changes: `TMPDIR=/private/tmp PYTHONPATH=. .venv/bin/pytest -q tests/full_application_rl/v13/local_generation_v3 --basetemp=/private/tmp/lg3-focused-final-20261225` passed 96 tests in 63.48 seconds. Ruff check and format check passed for the LG3 package, tests, and diagnostic script. A complete V13 suite rerun is still pending. Production DOD remains unmet: the fixed trust root and real authorized signatures are absent; the production caller/template registry is not configured; source-template relevance and empirical diversity across real families have not been established; final external implementation reviews and full cohort/census acceptance remain outstanding. No files were staged or committed.

### LG3 custody and admission follow-up, 2026-12-25

Closed two review findings in the grade path. Custody now compares grade operations in canonical ordinal order rather than sorting away reordering. The physical receipt resolver binds each receipt signer to the grader role on its exact raw operation. A regression test rejects a receipt whose signer role differs from that raw operation. Operator tests pass 30/30.

Capacity admission now requires all three cold payload limits per phase to be positive and includes physical receipt limits, cold payload limits, and computed byte/page reservations in the admission root. The assembly test confirms changing a bound changes the root. Caller-supplied sizes are still not bound to a production signed operation plan, and no production dispatch caller exists. The 150-ID fixture carries a preselected roster rather than deriving 7b from 7a confirmed reuse results, so it is a capacity-shape check, not a full selection-transition rehearsal.

Latest verification on this tree: focused LG3 passed 96 tests in 73.80 seconds; full V13 passed 1,535 with 47 skipped in 225.29 seconds. Ruff check, Ruff format check, and `git diff --check` passed. The diagnostic script now writes generation inputs and a manifest with a fresh-directory rerun command and script hash after successful agent runs. An attempted rerun could not start Codex because the local in-process app-server returned `Operation not permitted`; the prior successful controlled run remains intact and was not overwritten. DOD remains unmet: source-grounded production generation, fixed trust/signing authority, complete production grade and phase-8 evidence, full cohort acceptance, and three authorized external reviews are still missing.

The controlled diagnostic was rerun successfully in the host execution context after the restricted-shell app-server denial. Advanced completed in 42.62 seconds and core in 23.23 seconds; both exited 0 and passed hidden checks. Durable bundle: `results/full-application-rl/v13/local-generation-v3/diagnostics/controlled-agent-run-repeat-2026-12-25/`. It includes the generator inputs, generation record, full agent evidence, workspaces, response/event/stderr files, script SHA-256, and a manifest whose 11 file hashes were independently verified. This is still a two-task synthetic-family diagnostic, not real-source or cohort evidence.

### H generator V4, December 25, 2026

The old estimate of four advanced tasks was wrong. Counting all bytes and all tests in a touched file credited unchanged work. V4 uses the actual added and removed line bytes after cancelling identical lines and compares test function syntax with the parent. The rules still require three production files, two test files, ten changed tests and 8,192 edited production bytes. Core and advanced time limits remain 600 and 1,200 seconds.

The full ten-project history contains 8,772 commits. The fixed-roster scan attempted 750 reconstructions and built 737 tasks. They represent 736 starters, 735 exact production edits and 730 normalized change patterns. The median task changes one test function. There is source concentration even with many distinct edits. The five biggest projects account for 86.4% of the pool.

Exactly three candidates meet the structural advanced threshold. Both h11 starters fail collection. Packaging passed 5,618 reference tests and failed 34 test bodies after reverting the production changes. Its selected suite needs the two additional checksum-pinned property-test wheels. The ten-project preview contains nine core tasks and one advanced task. Across the ten selected tasks, 6,423 reference checks passed and the starters had 78 failed test calls. Strict admission reports the three missing advanced projects. No seats were reassigned.

The full V13 run passed 1,552 tests and skipped 47 in 256.70 seconds after resource recovery. The first run saw 36 failures while disk and memory fell below capacity thresholds. We discarded only reproducible scale mirror caches and temporary environment files, restarted the unresponsive local Docker runner and preserved the original capacity gates. The focused regression command passed 34 tests with 10 skips. The V12 source test passed. Ruff check, formatting and whitespace checks passed.

On the ten matched V4 preview tasks, local Codex produced ten passing submissions in eleven attempts. The nine core solves had a median of 66.73 seconds. The first advanced CLI attempt exited 101 after 301.17 seconds and the fresh retry passed in 660.01 seconds. All ten passing submissions preserved public test coverage and passed 21 independent diagnostic cases. The local evidence manifest verified 1,849 files. A separate core Packaging task from an earlier preview is excluded. The fixed cohort remains short three advanced projects.

### Historical generation V5.1, December 26, 2026

[Study results](../../specs/009-h-task-complexity/results.md) and [ten task previews](../../specs/009-h-task-complexity/tasks-preview.md) cover the new H development study. V4's unfilled seats and the original LG3 qualification are unchanged. The 51-project scan reproduced 10,374 distinct historical starters in two fresh scans and one restart. The first 10,000 attempts yielded 9,550 distinct starters. Full behavioral validation covers ten selected project families with ten observed mechanisms. Two successful independent control passes each graded 53 variants across six core and four advanced problems. The separate native screen identified two additional regressions. Neither earned a seat.

The initial pilot and the revised one each scored 36/50 on the local Codex route. The first revealed an undisclosed exact error message. After updating the requests, agents solved 11/20 advanced attempts. JMESPath alone entered the confirmation band at 1/5 and recorded 0/5 in five fresh attempts. All nine advanced pilot failures involved compatibility on direct calls. No solver failed the efficiency limit. The 600 and 1,200 second limits remained fixed. Median elapsed times were 48.0 and 48.3 seconds respectively. SC-005 remains unmet.

The V13 suite passed 1,674 tests with 47 skips. After the interface audits and ungraded review copies were added, all 124 focused tests passed. The [aggregate](../../specs/009-h-task-complexity/study.json) contains shareable counts and evidence identities. The grading materials, SQLite ledgers and process evidence remain local.

### December 26, 2026 | H6 historical task generator

The [new development study](../../specs/010-h-difficulty/results.md) clarifies three contracts, adds two historical repairs, tests cache eviction after updates and checks whether changes in different functions have to work together. The [ten public tasks](../../specs/010-h-difficulty/tasks-preview.md) come from ten project histories. Two validation passes each exercised 49 source variants. All 50 fresh pilot attempts succeeded. Advanced attempts took a median 75.7 seconds compared with 39.3 for core. Each advanced task scored 5/5. None qualified for confirmation. A separate clarified query diagnostic scored 5/5. SC-005 remains open.

Both ordered full scans reproduce 10,374 different starters. The separate [discovery evidence](../../specs/010-h-difficulty/discovery.json) accounts for 82 multi-file trials and all 100 exact function splits out of 412 nominations. No additional interaction passed all requirements. In a supplementary pinned environment eight of 28 previously blocked reference suites passed. The second run reproduced every decision. No solver attempt, discovery diagnosis or previously exposed history confers production approval.

The full V13 suite passed 1,730 tests with 47 skipped after temporary project clones released disk space. All eight subsequent focused backlog and environment tests passed. The [handoff](handoff.md) lists preserved study directories. Raw submissions and grading inputs stay local.

### December 26, 2026 | H6 native environments and longer repairs

The [follow-up](../../specs/010-h-difficulty/native-results.md) verified registered offline dependencies and explicit plugin loading. In two discovery screens, 23 of 34 and eight of 11 references passed. Eighteen and eight starters respectively reproduced a defect. All 45 decisions replayed. No additional case supplied a full isolation and interaction proof.

Five fresh Filelock attempts lasted 456 to 624 seconds. All fixed the same 24 starter failures and introduced a previously passing cancellation failure. Both grades agreed on each submission. The starter's failure set varied by one case. The public contract did not fully specify in-flight cancellation. The diagnostic has no admission authority. SC-005 remains open.

The V13 run recorded 1,743 passes and 47 skips. The eight capacity and timing issues all passed separately. See the [verification notes](../../specs/010-h-difficulty/native-results.md#verification) for the environments and commands.

### H6 independent behavior checks | 2026-12-26

Both [shared-only repairs](../../specs/010-h-difficulty/contract-probes.md) received independent implementations and separately authored tests. Both alternative implementations passed the two control runs. Each run exposed three errors in the Boltons historical fix and one Click regression. All 24 control executions replayed consistently from disk. Neither problem entered the pilot.

### H6 full multi-file coverage | December 26, 2026

[The remaining 301 observations](../../specs/010-h-difficulty/remaining-files.md) brought accounted-for multi-file nominations to 413. One new SQLAlchemy repair produced joint and isolated native witnesses. The attrs converter repair required additional stage checks. Both subsequently received independent solutions, fresh challenges and two complete validation passes under the inherited classifier. A separate optimization search found no native case ready to calibrate. The public previews are [attrs](../../specs/010-h-difficulty/attrs-task.md) and [SQLAlchemy](../../specs/010-h-difficulty/sqlalchemy-task.md).

A default macOS temporary path exposed a fixture problem. Tests now resolve their temporary root explicitly, and the proof-path checker continues to reject linked children. The [verification notes](../../specs/010-h-difficulty/remaining-files.md#software-verification) record the full-suite capacity failures and separate reruns.

The separate agent checks solved attrs on all five attempts in a median of 68.48 seconds and SQLAlchemy on all five in a median of 141.98 seconds. Every pair of grades agreed. These results provide no new confirmation or efficiency failure. T010 remains open.

## 2026-12-26 | H7 historical task generator

[Spec Kit 011](../../specs/011-h-multistage/spec.md) covers S1, S2A, S2B, S3, S4 and S5. All three generator methods are wired through a separate V13 development study. The two source pools reconciled at 10,376 rebuilt historical candidates. A reviewed group of 22 verified designs yielded 20 primary representatives across 14 project origins under the two-per-family cap. The redesigned smoke harness yielded eight successes and two semantic failures across ten attempts, with 42 grades. Those development observations remain separate from the 100 primary and 100 comparison slots.

[Measured results](../../specs/011-h-multistage/results.md) include the exact frozen panel, known exposure, original regression failures and targeted green reruns. H7 passed 211 focused tests with archived controls enabled. The independent held-out and full production gates remain open. Do not count an unresolved calibration row, an old pilot observation or a source candidate as an accepted release task.

## 2026-12-26 | H7 calibration closed without qualification

The [final development evidence](../../specs/011-h-multistage/results.md) covers all 200 planned attempts. Primary outcomes were 96 solved and four interrupted, with 120.78 seconds median active time on the 96 scored observations. Comparisons were 98 solved and two semantic failures. All 393 completed stages and 786 independent grades replayed identically. Staging added a median 48.35 seconds across 91 matched B/C observations. All 91 scored staged primary attempts passed every stage.

One separately verified version-range task took 665.87 seconds and succeeded. The first ambiguous edition is withdrawn. The repeatable selection tool can group verified consecutive milestones, measure dependency links from omission controls and report supply shortfalls. The depth comparison passed in both configurations and has a timing confound. Expanded V13 verification passed 2,055 tests with 47 legacy skips. All 61 H7 Python files passed Ruff. The original 20 met the stated sample diversity requirement. Difficulty failed. No project in the current 25-design development inventory remains eligible for unseen-family confirmation.

## 2026-12-26 | H8 feature discovery

[Spec Kit 012](../../specs/012-h-feature-discovery/spec.md) and its [evidence ledger summary](../../specs/012-h-feature-discovery/results.md) cover automatic generation from working source snapshots. A repeatable development run produced four verified tasks in four projects with 94 fresh controls. A separate five-operation variant scored seven. Reference reconstruction passed 233, 679 and 682 checks across three cumulative steps twice. A second verifier experiment isolated fallback behavior in w3lib. Both observations used previously exposed features.

The latest screened search produced the same six drafts from 1,424 seed nominations in two output directories. Comparing earlier exposures left zero fresh lineages. The current documented route has only 37 possible combining functions among 60 readable development projects. It cannot supply 40 independent calibration whole features. No timing-qualified pilot pair or scored difficulty estimate exists. The 12 reserved families remain closed. The full V13 run passed 2,447 with 52 skips. The final focused H8 run passed all 405 tests.

### H9 feature pilot | 2026-12-27

**INCOMPLETE.** The [013 pilot](../../specs/013-h-feature-pilot/results.md) has local discovery, construction, partial-fix checks, quota selection, isolated scheduling and replay. The two discovery runs agreed. A separate replay through construction matched with zero dispatches. Of 82 registered development origins, 76 could be examined. From 13,977 changes, 712 structural leads became 542 after excluding prior exposure. Of these, 23 failed source checks and 513 lacked three supported, documented observations or an interaction. Only 26 of 4,369 newly named test functions mapped to a documented behavior. Six changes in four projects reached Docker. All failed the baseline or test inventory requirements. Five also lacked a usable partial-fix plan in a separate diagnostic.

No eligible starters, independent builds or real agent attempts. The target of ten verified difficult tasks across at least five independent projects remains open. The focused suite passed 368 tests including Docker. The V13 regression passed 2,804 with 63 skips before the final eight test additions. The separate H8 CLI run passed 32. No change to H8, production, protected sources or trial time limits.

### H10 generated checks | 2026-12-27

**INCOMPLETE.** [Spec Kit 014](../../specs/014-h-generated-checks/spec.md) now generates private checks from public evidence. The excluded rehearsal and one additional more-itertools change passed construction. Both partial solutions failed the same two combined assertions in each task. The 541 development changes yielded eight plans across five families and six independent features. One passed construction. None qualified. Zero of 30 agent attempts ran. Neither difficulty nor scale is established.

[Results and losses](../../specs/014-h-generated-checks/results.md) include 60 distinct Docker executions, two exact construction replays without dispatch and a separate filter diagnostic. All 256 final H10 tests passed. The broader local generation v3 run passed 1,619 tests before the final additions and the 16 opt-in skips passed separately. No change to the live time limit, historical producers or production pipeline.

### H11 empirical diagnostic | 2026-12-27

[Spec 015](../../specs/015-h-empirical-actions/spec.md) added native double grading, a restricted real-agent editor, a shared local cost ledger and a manual Actions mode. [Measured results](../../specs/015-h-empirical-actions/results.md) cover 72 slots, 45 submissions, 6 transport interruptions and 21 unstarted slots. The cumulative cost bound is $16.652804. All five complete groups showed zero within-task variance. Six groups were incomplete. Correcting the public Click request changed 0/6 to 6/6 with the same code and tests. Callback and seeded-sampling checks were unsuitable for difficulty claims.

The local public examples replay and package correctly. Hosted verification, difficult-task generation at scale and H9 confirmation remain open. No key upload or public release.

H11 postflight passed all 256 focused tests including real Docker and local source checks. The broader sweep passed 1,880 tests with 18 historical skips. The H5 timing benchmark passed separately. See the [verification record](../../specs/015-h-empirical-actions/results.md#verification-record) for the earlier storage interruption and concurrent timing failure.
### H12 developer follow-up | 2026-12-27

[Spec 016](../../specs/016-h-history-chains/spec.md) connects ranked real change pairs to H11 controls, six-attempt calibration and a manual workflow option. The [pilot](../../specs/016-h-history-chains/results.md) had 24/24 solves on four usable tasks across three repositories. One earlier under-specified Click prompt produced 3/6. Its corrected version scored 6/6. Difficulty remains unproven.

### H13 grading reliability | 2026-12-28

[Spec 017](../../specs/017-h-grading-reliability/spec.md) is implemented. H11 and H12 present raw diagnostic results. A separate H13 review verifies disclosure, the independent solution, targeted wrong versions and exact failure attribution. [Verification](../../specs/017-h-grading-reliability/results.md) withheld all 21 unsupported raw failures across five documented incidents, preserved 13 interrupted grades and checked three independent implementations and five defects twice each. The three reviewed tasks accounted for 13 previous agent solves. No new paid model calls. All 483 focused tests passed with private and Docker checks enabled. The overlapping broader regression passed 2,098 tests with 18 historical opt-in skips.

### H14 dependent history | 2026-12-28

[Spec 018](../../specs/018-h-dependent-history/spec.md) implements the five-stage runner, matched arm, qualification and score replay. The focused suite passed 495 tests. Five physical fixture stages proved continuity and four dependency omissions. Removing one fix from the historical cron task proved it had independent requirements. Ten real candidates entered preparation and none qualified. Mean binary variance is still unmeasured. See the [verification](../../specs/018-h-dependent-history/results.md).
