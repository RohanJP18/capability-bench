# H11 development evidence | 2026-12-27

[Specification](spec.md) · [Protocol and amendments](plan.md) · [Inspect and replay](quickstart.md)

**Decision.** No group achieved 3 solves and 3 failures. All five completed six-attempt groups had zero observed within-task variance. Two were invalidated during review, one had an incomplete prompt and the other two were solved every time. The six other groups were incomplete. We have a working local diagnostic and no evidence of ten genuinely difficult tasks across five repositories. A hosted Actions result is still outstanding.

The strongest finding is the change in Click outcomes. The agent went from 0/6 to 6/6 when the renderer included an omitted public rule about long words. The starter, reference and test suite were byte-identical across groups. The original and corrected results must stay separate. Combining them would manufacture a 50% pass rate.

## What the pilot measures

An accepted task has the upstream solution passing twice, the unmodified starter failing twice, and a fixed native test suite. A submitted solution receives two grades on the same code. That is one agent attempt. The model sees only a Python production tree and a public request. No test feedback is returned. These are local development trials with `gpt-6.3-astra`, medium reasoning effort and up to 12 editor turns or 1,800 seconds. They do not measure an unrestricted coding agent.

The original H10 screen yielded eight proposals from 541 changes. We used their original group labels and the same native-test checks on both groups. An earlier rejection did not imply an easy task. The probes below are selected examples. Overlapping screens, revised prompts and repeat attempts never add new underlying tasks.

## First attempts

| Edition and task | H10 status | Oracle passed | Starter failures | Agent result |
|---|---|---:|---:|---|
| pilot-03, dictionary merge | Supported | 120 | 8 | Passed 120 in 13.88 s |
| screen-05, partitions | Supported | 333 | 9 | Passed 330 in 39.4 s |
| screen-05, numeric range | Filtered | 384 | 17 | Passed 378 in 51.3 s |
| screen-05, iterator recipes | Supported | 513 | 6 | Passed 513 in 13.63 s |
| public-demo, TOML limit | Public | 15 | 1 | Unscored after grading. Target value missing from request |
| public-03, Base16 | Public | 193 | 5 | Passed 193 in 6.15 s |

Even a 2/4 split across the first four different tasks says nothing about how often an agent solves the **same** task. All four came from just two projects. The first public run also exposed a missing numerical target. The new request screen rejects that form. The subsequent public run scanned eight changes to obtain one usable example. It retained seven exclusion reasons. Only submitted public patches go into the download.

## Fixed six-attempt groups

S is a solve, F a raw test failure and U an unscored or unstarted slot. A reviewer can invalidate a task even when all its raw grades exist. Variance is the empirical population value for one complete group. No unscored slot is a zero reward.

| Edition | S | F | U | Variance | Interpretation |
|---|---:|---:|---:|---:|---|
| repeat-01 | 0 | 3 | 3 | n/a | Partitions, interrupted on draw 4 |
| repeat-02 | 0 | 0 | 6 | n/a | Numeric range, interrupted on draw 1 |
| repeat-03 | 1 | 0 | 5 | n/a | Recipes, interrupted on draw 2 |
| disclosure-5 | 0 | 3 | 3 | n/a | Revised public example, 331/333 on each submission |
| disclosure-10 | 0 | 0 | 6 | n/a | Revised numeric range, interrupted on draw 1 |
| callbacks-01 | 0 | 6 | 0 | 0 raw | Ineligible for difficulty. A private field and a timing assumption affect grading |
| ranges-01 | 0 | 2 | 4 | n/a | 866 then 869 of 872. Response could not be decoded on draw 3 |
| click-01 | 0 | 6 | 0 | 0 raw | Incomplete prompt. All six passed 263/271 after recovery |
| sample-01 | 0 | 6 | 0 | 0 raw | Ineligible for difficulty. One exact random sequence was required |
| click-02 | 6 | 0 | 0 | 0 | Corrected request. All passed 271/271 in 8.00 to 12.47 s |
| length-01 | 6 | 0 | 0 | 0 | All passed 507/507 in 9.46 to 11.15 s |

## Audit notes

- **Callbacks.** The oracle passed 403 and the starter failed 6. Each agent passed 400 but two checks required the upstream worker's undocumented internal representation. A third assumed a particular thread schedule. Reject the task for any difficulty inference. The new screen checks the implicated native tests for direct private-state assertions before dispatch and checks submission evidence again. This bounded syntax check can miss indirect dependencies.
- **Ranges.** The two submissions each changed three files. The first took 62.49 s and the second 69.17 s. The reference passed 872. The starter failed 70. Neither the number of tests nor the 12 turns on each submission proves long-horizon difficulty. A later malformed response left the remaining slots unscored.
- **Click.** The oracle passed 271 and the starter failed 10. All six initial submissions were saved before a local Docker outage prevented grading. The first report retains all six U entries. The distinct recovery run performed two fresh checks per submission without any additional agent call. Count it once. A public parameter description and release directive explicitly cover words wider than the available line. The initial generator omitted both. The follow-up changes only that public request. This comparison is exploratory.
- **Losses.** The rehearsal on the schedule package had 40 active tests and 41 skips. It exposed a private API dependency. A further 48-change scan admitted two proposals. One had also appeared in an earlier screen. An additional scan stopped on a local disk error and has no complete roster. The collection-invariants probe failed test collection before dispatch. No abandoned control run is counted as a successful trial.
- **Sampling.** The starter failed 6 of 365. All agents passed 364 and missed the same hard-coded result for a seeded random sample. The upstream test explicitly allows for a correct algorithm to miss that expectation. A new review check identifies a seed call plus an exact expected literal sequence in the same test.
- **Final comparison.** The starter failed 5 of the 507 length-validation checks. Two other requests, split limits and slice support, had 4 and 1 unclassified errors on unchanged code. Neither had an attributable control witness. Both stayed out of the solver sample.
- **Exposure.** These tasks are exposed. Two different Click revisions in the private archive and public preview had identical starter and reference hashes. The suite hashes differed. It was sampled through the preview only. Report group membership by source identity, never by prompt text alone. Keep protected test evidence and all H10 artifacts local. No grading result here supplies a signature or the independent fairness review required by H9.

## Accounting

| Quantity | Observed |
|---|---:|
| Fixed agent slots across all paid editions | 72 |
| Submitted / interrupted / unstarted | 45 / 6 / 21 |
| Raw solves / failures / unscored, including unstarted | 16 / 28 / 28 |
| Attempted provider calls | 146 |
| Distinct usable response IDs | 140 |
| Confirmed token count | 537,332 |
| Calls with estimated charges from usage | 139 |
| Calls held at maximum cost | 7 |
| Usage-based estimate | $6.228620 |
| Uncertain-call reserves | $10.424184 |
| Combined cost ceiling consumed | $16.652804 of $25 |
| Unallocated headroom | $8.347196 |
| Open reservations | 0 |

The ledger gives a conservative upper bound. The provider invoice may be lower. Six responses had no usable evidence. One earlier cache-write charge also retained its entire reserve. No uncertainty was refunded. The [model pricing reference](https://developers.openai.com/api/docs/models/gpt-6.3-astra) and [cache rules](https://developers.openai.com/api/docs/guides/prompt-caching/) inform the cost implementation. Charges are integer microdollars rounded upward per request. Do not infer a pooled solve rate from the raw totals. They include invalidated tasks, repeated prompts and partial cohorts. No further API use is scheduled.

## Reproducibility

The local baseline is `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d` plus the H11 work. The original working tree includes uncommitted H7 through H10 changes. The public diagnostic was checked in a clean extraction without those additions. Private H10 reproduction requires the earlier checkout, history mirrors, registration, request archive and retained study databases.

- A clean rehearsal of the manual job's shell steps regenerated the corrected Click request and task identity at offset 12. It exercised preparation, both control pairs, grade, replay, export and summary. The local rehearsal did not contact the GitHub Actions service.
- Sixteen original reports and the separate Click recovery report matched on replay with model and grader dispatch disabled. The SQLite integrity check returned `ok`. The budget was unchanged. All 140 available response identifiers were distinct.
- Three public ZIPs passed archive checks. Applying each of the 13 patches to a fresh copy of its starter yielded the exact tree that was graded. The ZIPs contain the public requests, license, original package files, agent patches and allowlisted report. The private archive and model exchanges are excluded.
- The [manual runbook](quickstart.md) documents how to reproduce these checks. Publication and an actual hosted run remain open. The repository had no dedicated Actions key at inspection. No local secret was transferred.

## Decision for the next experiment

The existing source screen still rewards small, well-tested utilities. The main bottleneck is finding a real dependency between requirements with complete public descriptions. Do not scale the current hit counts to a forecast of 10,000 difficult tasks. Start by identifying changes where one public operation produces state another consumes. Require an explanation of every asserted behavior from public documentation. Validate at least one different correct implementation, then freeze the prompt before independent evaluation. Reserve separate unseen sources for any later confirmation. This is a recommendation, outside the current pilot.

## Verification record

Python 3.12.11 and Docker 28.3.2 on the development Mac. All checks below used the paths and environment in the [runbook](quickstart.md).

| Check | Observed outcome |
|---|---|
| Spec Kit prerequisite check with required tasks and included tasks | Located feature 015, quickstart and tasks |
| H11 tests with Docker, local study reads, warnings as errors and no pytest cache | 256 passed in 18.60 s |
| H11 portable tests on the patch applied to a clean base with the Actions environment enabled | 248 passed, 8 explicitly gated checks skipped |
| Broader V13 local generation suite with H11 Docker and local flags, excluding the timing benchmark below | 1,880 passed, 18 skipped, 1 deselected in 309.27 s |
| H5 isolated pinned controls and submission decisions, run alone | 1 passed in 13.39 s |
| Ruff check and format check | Passed on all 15 H11 Python files |
| Git patch and diff checks | 24 intended files reproduced from the base without unrelated changes. No staged changes |

A first broader run hit physical storage limits and was interrupted. Docker Desktop was restarted while idle. The subsequent concurrent run had one H5 timing failure. The performance case passed separately after removing competing workloads. The rest passed together. Keep that check isolated when comparing timing. No historical test, threshold or implementation was changed. Before further experiments check free disk and Docker health. The regenerated public workflow, script validation and local real-agent artifacts provide local evidence only. The remaining 18 broader skips are opt-in historical integration checks.
