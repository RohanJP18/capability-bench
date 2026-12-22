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

## S1 | Offline swarm recovery, 2026-12-18

Separate synthetic research exercise. Generated 30 matched pairs across five cells. All 240 scripted rollouts scored. Correct on both variants in 0/30 pairs for conservative count messages and 30/30 each for an aligned mask, a one-byte distributed reference and a global controller. Counts caused 30 false halts. Every controller avoided unsafe releases. The paired histories deliberately force count collisions. These results describe protocol behavior only. No model calls, training or claim of a speed advantage.

The packaged suite passed 32 tests. The applicable repository suite passed 289 with the two existing confirmation constructors deselected. Scoped Ruff checks passed. Fresh extraction and rerun reproduced six files byte for byte. See docs/research/swarm_recovery.md and results/swarm-s1/run/report.html. Original M7 status is unchanged.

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
