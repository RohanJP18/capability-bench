# V11 historical audit of V9 and V10

## Scope and interpretation

These are retrospective diagnostics. The source protocols and results remain frozen. Every original terminal reward, including zero for failure to submit and for agent deadlines, stays attached to its original attempt. Replaying one deterministic grade for equivalent workspaces creates no new model draws. No inference, optimizer step, paid service, dependency installation, upload or assessment access occurred.

The central distinction is between an explicit, timely correct submission and a correct workspace. An episode can also produce a runnable application with the wrong behavior. The audit checks each of these separately. The full panel here means the historical grader's complete case set, which includes the public example. Agreement on that finite panel leaves other inputs untested.

## F06 • scheduling-007 correction

A mask bit means the **fault remains**. Bit 1 uses the parent's start instead of its end. Bit 2 omits cleanup when reserving a bay. Bit 4 checks a job's start against its due time instead of its end. Each row ran in a fresh local Docker container against all 22 original requests. The three columns give bay and half-open processing interval on public case 0. No job was missed or blocked on this request. The last column gives every failed zero-based request index.

| Mask | Residual faults | cut | fit | trim | Pass | Failed requests |
|---|---|---|---|---|---|---|
| 0 | None | east 0–3 | west 4–6 | east 4–6 | 22 | None |
| 1 | Handoff | east 0–3 | west 1–3 | east 4–6 | 11 | 0, 1, 6, 11, 12, 13, 15, 16, 19, 20, 21 |
| 2 | Cleanup | east 0–3 | west 4–6 | east 4–6 | 12 | 2, 4, 6, 11, 12, 13, 14, 16, 17, 21 |
| 3 | Handoff, cleanup | east 0–3 | west 1–3 | east 3–5 | 7 | 0, 1, 2, 4, 6, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21 |
| 4 | Due | east 0–3 | west 4–6 | east 4–6 | 14 | 3, 8, 10, 13, 14, 15, 16, 17 |
| 5 | Handoff, due | east 0–3 | west 1–3 | east 4–6 | 6 | 0, 1, 3, 6, 8, 10, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21 |
| 6 | Cleanup, due | east 0–3 | west 4–6 | east 4–6 | 8 | 2, 3, 4, 6, 8, 10, 11, 12, 13, 14, 15, 16, 17, 21 |
| 7 | All | east 0–3 | west 1–3 | east 3–5 | 4 | 0, 1, 2, 3, 4, 6, 8, 10, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21 |

**Correction.** Repairing only cleanup changes mask 7 to 5. It delays trim to 4 but leaves fit at 1, so the public case still fails. Leaving only cleanup broken gives mask 2, where both dependents wait until 4 under the correct handoff and the example conceals the fault. Repairing only handoff changes 7 to 6 and matches the example while failing 14 of 22, consistent with the original worked example. Fit uses another bay so the flawed handoff lets it start when west opens at 1. Trim uses east, which the cut holds until 3 without cleanup and 4 with cleanup. The two constraints interact. The example does not exercise a late finish.

`masks.json` includes exact line assignments, all case outcomes, actual output values and state keys. The mask exercise uses authored faults and the original expected panel. It does not independently prove the oracle.

## Evidence path

```text
V9 / V10 read-only SQLite + evaluation locks + task generators
   -> replay sealed records and V10 setup -> original votes + state hashes
   -> SQLite states -> bounded Docker workers -> SQLite runs
   -> per-turn diagnostics + task-paired contrasts -> JSON / JSONL
V9 TRAIN groups only -> failed prefix -> privileged corrections
   -> full Docker grades on two panels -> separate teacher targets
```

* `experiments/full_application_rl/v11/history.py` opens each source with read-only immutable SQLite after excluding nonempty WALs. It checks integrity, published seal digests, locks, task hashes, evaluation checkpoints, trial links, transitions, before and after hashes and final snapshots. Sampling uses the original training episode contract. V10 challenge replay restores all three public setup events before the first learner turn. Setup actions never enter student counts. Replay consumes recorded feedback without executing recorded shell commands.
* The separate V11 ledger stores full workspace contents once per grade identity. Each key commits to task, source version, snapshot, fixture panel, expected answer digest, image digest, flags, supervisor and comparator. The original worker runs in a disposable no-network container with one CPU, 256 MiB memory and a seven-second candidate wall limit. A diagnostic compile check inside the container reports syntax failures by filename. It checks even unused modules and does not change the execution outcome. Rechecks use the historical comparator and panel, so they independently rerun programs but share the historical oracle. A candidate deadline is a failure. Infrastructure errors remain null.
* `history_metrics.py` rechecks episode and grade identities and writes `analysis.json`, `episodes.jsonl`, `grades.jsonl` and `masks.json`. Episode records link policy, RNG, task, original record digest, setup, official grade, final diagnostic grade and per-step states. Public output matching compares the recorded public response against the displayed answer. A successful process alone cannot establish a match. Unaligned panels have no case deltas. Cases are compared with the ordinary starter and, where possible, the supplied initial workspace.
* `history_teacher.py` branches only from six verified V9 training prefixes. It uses the reference implementation as privileged supervision. No evaluation workspace, score, correction or answer enters a training target.

## F14 and F32 • five paired traces

The following pairs illustrate failure modes selected after replay. Counts are full-panel requests passed. A nonzero exit gives no aligned case count. Episode IDs appear in `episodes.jsonl` with version prefix and, for evaluations, the ticket appended to the job.

1. **V9 pipeline-112, same SFT-17 sampling group.** Draw `group-17-5-0` progressed from 4/29 to 6, 18 and 29 on turns 4, 6 and 8. It matched the public test on turn 9 and submitted on turn 10. Draw `group-17-5-2` stayed at 4 on turn 4 and exited unsuccessfully on the full panel from turn 6 onward. Its turn 9 public test ran but gave the wrong answer. It also submitted on turn 10. These are distinct draws within a single mixed group.
2. **V9 inventory-004, SFT-17 at 24 turns.** Masked `eval-008` and free `eval-010` both went from 5/24 to 6 on turn 4, back to 3 on turn 6 and then lost executability on turn 8. Both ended with syntax errors in fulfillment and intake. Only the free run submitted. Their identical early edits explain both observed transient improvements in development.
3. **V9 workflow-021, unconstrained transfer.** Base `eval-041` returned JSON instead of commands on all 12 turns and preserved the starter at 7/25. SFT-17 `eval-043` read and tested the files, then introduced a failing delivery edit on turn 4. Its final tests exited unsuccessfully with delivery and fulfillment syntax errors. Both hit the turn limit. Following the action format was insufficient.
4. **V10 parcel-008, challenge seed 17.** Clean `eval-005` ended at the turn limit with the injected worker syntax error still present. Recovery `eval-016` edited the worker on turn 1, ran the public process on turn 6, broke the application on turn 11, restored execution on turn 15 and submitted on turn 17. Its 7/22 exactly preserved the ordinary starter's seven passes and repaired none of the other fifteen.
5. **V10 quota-001, fresh seed 17.** Clean `eval-007` hit a public exit on turn 12 and ended without submission. Recovery `eval-018` hit a public exit on turn 9, ran again on turn 12, oscillated between broken and runnable states and submitted on turn 24. It fixed one case but lost three of the starter's four successes, ending at 2/26.

The V9 sampling group also illustrates why mistakes can remain hidden behind a passing example. On pipeline-112 with seed 29, `group-29-5-1` reached 18/29 at turn 6. Editing statistics_policy.py on turn 8 reduced this to 13. Its public answer still matched at turn 9. The explicit submission failed.

## F24 • denominators and censored outcomes

The V9 sampling roster consists of six training tickets, each sampled four times from each of three frozen adapters. Every slot was claimed, begun and sealed. The table reports per-seed counts. A complete attempt includes a turn-limit zero and excludes a clock-truncated result. The original score still includes all 72.

| SFT seed | Begun | Complete | Submitted and graded | Action limit | Wall limit | Pass | Complete groups | Mixed groups | Update groups used |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 17 | 24 | 24 | 12 | 12 | 0 | 1 | 6 | 1 | 0 |
| 29 | 24 | 24 | 7 | 17 | 0 | 0 | 6 | 0 | 0 |
| 43 | 24 | 4 | 4 | 0 | 20 | 0 | 1 | 0 | 0 |
| Total | 72 | 52 | 23 | 29 | 20 | 1 | 13 | 1 | 0 |

The 23 submissions yielded 20 mismatches, two program exits and one pass. No grader failed. All five censored groups were on seed 43, with three recorded actions per slot. Treating only those twenty outcomes as unknown gives an extreme range of **1/72 to 21/72** for an uncensored success fraction. The official result is 1/72. Complete attempts gave 1/52. Neither sensitivity calculation identifies what a longer budget would actually have produced. The final recorded files in those twenty attempts were unchanged. Discarded late responses lack token telemetry.

Of 13 complete groups, only one had both rewards. Among all 18, assuming any mixture for the five censored groups bounds the possible mixed fraction at 1/18 through 6/18. The gate required two complete mixed groups within the same seed. No group entered an update. One observed signal-bearing group and zero groups eligible after the seed gate are distinct counts. V10 has one draw per checkpoint, task and panel. Its mixed-group rate is unobserved. Neither pooling checkpoints nor counting deterministic regrades can recover that rate.

## All terminal and intermediate states

All 529 claimed attempts began and produced sealed records. The replay covered 9,853 policy actions, 433 distinct final grade identities, all initial workspaces and every state reached by an accepted edit. The full set including scheduling controls contained 1,975 distinct identities. All 132 submitted regrades agreed with their original reward, reason, exit status and case flags. The 397 unsubmitted attempts yielded **zero** full passes. None of the 457 evaluation episodes ever reached a full pass, including at an intermediate step. The sole passing sampled program was already submitted in V9 training. No policy received any additional feedback from this audit.

| Cohort | Begun | Submitted | Turn limit | Clock | Files changed | Executed | Syntax errors | Exited | Official passes | Final passes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V9 training sample | 72 | 23 | 29 | 20 | 46 | 56 | 6 | 16 | 1 | 1 |
| V9 development | 128 | 23 | 105 | 0 | 120 | 30 | 91 | 98 | 0 | 0 |
| V9 clock | 9 | 6 | 3 | 0 | 9 | 0 | 9 | 9 | 0 | 0 |
| V9 transfer | 32 | 1 | 31 | 0 | 25 | 7 | 22 | 25 | 0 | 0 |
| V10 fresh | 144 | 25 | 119 | 0 | 141 | 14 | 91 | 130 | 0 | 0 |
| V10 challenge | 144 | 54 | 90 | 0 | 140 | 8 | 114 | 136 | 0 | 0 |

Files changed counts episodes with at least one net change relative to what the policy received. Executed means the full-panel worker exited successfully. The syntax column counts workspaces with at least one module that failed compilation. All 333 occurred among the unsuccessful exits in this sample. No total-token limit, candidate deadline, null grader result or missing replay was observed. Every submitted program received an official grade. The separate diagnostic pass flags agree with the official pass counts even though non-submissions were never originally run through the full grader.

| Cohort | Aligned final panels | Unsubmitted, executed / total | Cases repaired / lost | Episodes ever / finally above starter |
|---|---:|---:|---:|---:|
| V9 training sample | 56 | 35 / 49 | 141 / 14 | 32 / 27 |
| V9 development | 30 | 21 / 105 | 14 / 46 | 2 / 0 |
| V9 clock | 0 | 0 / 3 | unavailable | 0 / 0 |
| V9 transfer | 7 | 7 / 31 | 0 / 0 | 0 / 0 |
| V10 fresh | 14 | 4 / 119 | 5 / 25 | 1 / 0 |
| V10 challenge | 8 | 2 / 90 | 1 / 14 | 0 / 0 |

Repairs count cases switching from failed to passed against the ordinary starter. Losses switch from passed to failed. Improvement requires a positive net change on a comparable panel. No final evaluation panel with aligned results improved overall. Failed executions have unknown case breakdowns. None of the supplied challenge baselines ran to completion, so deltas against those broken baselines are undefined. The two transient development gains began on turn 4. The sole V10 gain, fresh `eval-017-parcel-008`, began on turn 9 and ended in a worker exit. In training, first gains appeared on turns 4, 6, 11 and 12 in 27, 3, 1 and 1 episodes respectively.

### Command validity and recovery

The five command categories partition recorded student actions. Accepted includes well-formed commands whose programs failed. No-change edits, invalid file or line targets, other parser rejections and capped replies are distinct. A repeat means the same nonempty normalized failing command, status and feedback appeared earlier in the same workspace state. The repeat column counts episodes with at least one such cycle. The next-turn rate uses nonterminal invalid commands as opportunities and counts successful tool actions or submissions on the very next turn.

| Cohort | Accepted | No change | Bad target | Other malformed | Incomplete | Repeat episodes | Successful next turns |
|---|---:|---:|---:|---:|---:|---:|---:|
| V9 training sample | 490 | 148 | 1 | 0 | 1 | 19 | 26 / 132 |
| V9 development | 1,457 | 640 | 26 | 95 | 9 | 87 | 85 / 705 |
| V9 clock | 162 | 30 | 0 | 0 | 0 | 9 | 0 / 27 |
| V9 transfer | 230 | 72 | 19 | 61 | 2 | 21 | 19 / 130 |
| V10 fresh | 2,912 | 273 | 112 | 26 | 0 | 101 | 230 / 389 |
| V10 challenge | 2,479 | 357 | 184 | 64 | 3 | 94 | 306 / 585 |

Restoration requires a subsequent successful public test process following a failed public test. Challenge starts exposed to an injected error at step zero. Matching additionally requires the public answer to agree. No successful test output was too long to classify. These rates concern tests actually requested and cannot describe untested public behavior.

| Cohort | Public processes executed / requested | Output matches / executed | Restored episodes / exposed |
|---|---:|---:|---:|
| V9 training sample | 100 / 119 | 14 / 100 | 1 / 13 |
| V9 development | 126 / 311 | 0 / 126 | 0 / 65 |
| V9 clock | 9 / 63 | 0 / 9 | 0 / 9 |
| V9 transfer | 24 / 49 | 0 / 24 | 0 / 16 |
| V10 fresh | 204 / 766 | 0 / 204 | 17 / 131 |
| V10 challenge | 26 / 675 | 0 / 26 | 13 / 144 |

## F31 • matched estimates and uncertainty

`analysis.json` gives separate policy, family, job, task, seed, budget and submission breakdowns. The paired calculations compare the same tickets within each seed, average families equally and average the paired seed effects. The V9 base observation for each ticket is shared by all three SFT comparisons. V10 uses the same clean and recovery seed. A deterministic task bootstrap resamples tickets within each family 5,000 times, carrying every seed and both treatments for a ticket together. The intervals below are the descriptive 2.5th and 97.5th percentiles in percentage points. They do not include new-family, checkpoint-selection or retraining uncertainty. Closely related variants may still be dependent across tickets.

| Contrast and endpoint | Distinct tickets | Seed 17 | Seed 29 | Seed 43 | Mean | Task interval |
|---|---:|---:|---:|---:|---:|---|
| V9 transfer SFT minus base, first valid | 8 | +75.0 | +75.0 | +75.0 | +75.0 | +50.0 to +100.0 |
| V9 transfer, final executable | 8 | −37.5 | −37.5 | −37.5 | −37.5 | −50.0 to −12.5 |
| V9 transfer, changed submission | 8 | −12.5 | −12.5 | −12.5 | −12.5 | −37.5 to 0.0 |
| V10 fresh recovery minus clean, final executable | 24 | 0.0 | −4.2 | +12.5 | +2.8 | −6.9 to +11.1 |
| V10 fresh, changed submission | 24 | 0.0 | −41.7 | +20.8 | −6.9 | −16.7 to +2.8 |
| V10 challenge, final executable | 24 | +16.7 | −8.3 | 0.0 | +2.8 | −4.2 to +9.7 |
| V10 challenge, public process restored | 24 | +12.5 | −4.2 | −12.5 | −1.4 | −8.3 to +6.9 |

Actual and diagnostic pass differences are zero for every evaluation comparison. With no observed within-family variation the bootstrap interval is withheld. This sample cannot establish equivalence or a population success bound. V9 development estimates separate grammar from action horizon and keep the base apart from the trained checkpoints. The three V9 singleton clock tickets showed no measured differences between 300, 600 and 1,200 seconds. They provide no evidence for a mapping between difficulty and a particular timeout.

## F20 • privileged continuations from real failures

Six hand-selected training branches use one failed V9 trajectory per training sampling ticket. Each starts after a real prefix which the separate Docker audit verified was still wrong. Only the teacher suffix enters the assistant targets. The teacher compares the actual workspace with the canonical reference, reverses new damage and repairs remaining lines, preserving exact existing corrections. It supports line replacements without indentation or line-count changes. It can overwrite alternative implementations and can use locations the agent has not inspected. These are privileged demonstrations of possible recovery. They cannot estimate autonomous recovery, and these six tickets should be treated as training-exposed in any future study.

| V9 training source | Prefix length | Failure | Teacher targets |
|---|---:|---|---:|
| group-17-0-0 | 6 | Doubled bay cleanup | 6 |
| group-17-1-0 | 4 | Extra function argument | 8 |
| group-17-2-0 | 7 | Repeated no-change command | 5 |
| group-17-3-1 | 6 | Undefined variable | 6 |
| group-29-4-0 | 8 | Syntax error already observed by the agent | 4 |
| group-29-5-1 | 8 | Regression in a previously correct file | 4 |

All six branches explicitly submitted within 12 total turns, including their policy prefix. The syntax branch had room for three edits and submission, without another public test. Two branches used a public test to expose a runtime error before the fix. Every submitted program passed fresh Docker grading on seeds 8191 and 781231. The 12 grades covered 288 case comparisons with overlapping fixtures and a shared oracle. The distinct panels do not imply independent validation of the underlying business rules.

`teacher.json` links source trace, prior snapshot, privilege label, teacher actions, feedback and grade evidence. `teacher-targets.jsonl` contains 33 assistant-only labels with 284 tokens including EOS and maximum context 1,668 tokens. Prefixes were rendered with the frozen local tokenizer and rechecked against a second replay. No optimization or checkpoint selection occurred. The label digest is `51edb2a903de1c8763858d8abe6172f17d4e888b1f8bd0795caa5e1f41aaa739`.

## Cost and scale

Historical active times come from the original batch records. Each batch is counted once regardless of slot count. Elapsed time is the original study wall interval and includes idle periods. Fitting time and supervised token totals come from the published training summaries. Allocated GPU memory is the maximum reported evaluation tensor allocation, excluding allocator reservations and host-shared memory.

| Historical quantity | V9 | V10 |
|---|---:|---:|
| Elapsed study seconds | 6,507.94 | 7,824.68 |
| Fitting seconds | 2,025.00 | 3,148.33 |
| Supervised tokens | 19,710 | 39,192 |
| Training sampling seconds | 2,193.56 | No sampling phase |
| Recorded training sample tokens | 5,447 plus unknown discarded tokens | No sampling phase |
| Active evaluation seconds | 2,198.34 | 4,350.94 |
| Evaluation generation seconds | 1,949.06 | 3,663.85 |
| Evaluation tool seconds | 247.72 | 684.00 |
| Evaluation tokens | 38,428 | 58,238 |
| Peak allocated evaluation bytes | 3,991,202,304 | 3,880,086,016 |
| Paid inference | $0 | $0 |

The 20 censored attempts contributed 200 recorded tokens across five batches taking 326.3–441.7 seconds each despite a nominal 300-second clock. The historical sampler checked the deadline at generation boundaries. These overruns confound interpreting the wall limit as a measure of task difficulty. The V11 staging ledger records only observed late tokens. The diagnostic export reports unknown late tokens as null for those twenty attempts.

**Measured V11 cost.** On this Windows host using CPython 3.12.16 and the local Linux Docker engine, 1,975 distinct diagnostic launches took 617.58 seconds from first claim to final grade, with three workers. Median launch-to-grade latency was 0.864 seconds and p95 was 1.411 seconds. Throughput was 3.20 states per second. There were 1,754 unsuccessful exits, 219 mismatches and two passing states including the healthy scheduling control. There were no interrupted claims. The six teacher jobs took another 18.16 seconds from first to last claim, including seven public tests and twelve additional full-panel grades. Peak host memory, electricity and opportunity cost were not measured.

**Complexity.** For A recorded actions, maximum workspace size B bytes and fixed file count, transition hashing takes O(A × B) time. Rendering a requested diff can take quadratic time in line count in the worst case. State indexing additionally hashes the full task and panel for each edited or boundary state. With U distinct grade identities and C cases per panel, grading requires U container launches and U × C input rows. Actual program runtime depends on the candidate and is bounded by the worker limits. Three workers keep at most three grading futures in flight and one coordinator writes SQLite. Workspace storage scales with U × B plus logs. Keeping complete states avoids replaying all preceding actions to investigate one case. A repeated state reuses the deterministic observation only.

The reporting pass reads token arrays by batch and retains compact A-action summaries and O(U × C) case flags in memory. For T paired tickets, S checkpoints per arm and R resamples, a contrast takes O(T × S + R × T + R log R) time and O(T × S + R) space. The teacher scans each selected workspace linearly before sorting differing lines. Its dominant costs are bounded prompt rendering and independent Docker verification. Container startup and failed candidate runs dominate the local regrade queue. Full-state storage and in-memory report joins would need partitioning for much larger studies.

## Reproduction and checks

Run from the workspace root with the existing interpreters, frozen source, locked local image and prior ledgers present. All new result paths are under `results/full-application-rl/v11/history/`. The ignored SQLite database is authoritative. Its exports contain privileged material. Never feed diagnostic results, expected panels or holdout traces into a policy. Re-running the historical grader against the completed ledger scheduled **zero** additional grades.

```powershell
$env:DOCKER_HOST = 'npipe:////./pipe/docker_engine_linux'
$py = '.venv/Scripts/python.exe'
& $py -B -u -m experiments.full_application_rl.v11.history
& $py -B -u -m experiments.full_application_rl.v11.history_metrics
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HOME = (Resolve-Path results/full-application-rl/v11/history).Path
$env:CUDA_VISIBLE_DEVICES = ''
$env:TEMP = $env:HF_HOME
$env:TMP = $env:HF_HOME
& results/capability-training/v/Scripts/python.exe -B -u -m experiments.full_application_rl.v11.history_teacher
$checks = (Get-ChildItem tests/full_application_rl/v11/test_history*.py).FullName
$base = "results/full-application-rl/v11/history/tmp-$([guid]::NewGuid())"
& $py -B -m pytest -p no:cacheprovider --basetemp=$base -q $checks
$files = (Get-ChildItem experiments/full_application_rl/v11/history*.py,tests/full_application_rl/v11/test_history*.py).FullName
.venv/Scripts/ruff.exe check --no-cache $files
.venv/Scripts/ruff.exe format --check --no-cache $files
```

The focused suite passed 20 tests, including read-only WAL handling, transition tampering, challenge accounting, mask interpretation, comparator identity, no-op cycles, deadline uncertainty, paired estimators, duplicate attempts, grade coverage and train-only teacher guards. Static checks passed on all six Python files. Unit tests use an in-memory simulated public failure for the setup check. The measured grades and teacher verification above used Docker. The repository-wide suite belongs to the combined V11 review.

The published source ledger digests remained unchanged. V9 has 1,072 records under `dcebdc45c2e5229f8a3ca425ccdcbb26cb6e41f54d93ed752ecd29ed9dd71bb1`. V10 has 2,095 under `7029e8d3aacfe6615923fa99d5ccdb745c256cbf12a894a7fdbd6ded4b095dce`. The local V11 episode, grade and mask export digest is `74763e9a6ea278fb7145c414c08e20a6dec5e49b597901264d62e43837dcc9cd`. It includes timing data and therefore identifies this run only.
