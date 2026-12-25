# Repository repair for agent training · PR13

**Design only · 22 December 2026 · Owner Rohan**  
Read [component contracts](contracts.md), [architecture and execution plan](plan.md), [test-first work orders](tasks.md), [frozen review criteria](checklist.md) and [review log](review.md). This follows the local Spec Kit 1.5.1 feature, plan, task and checklist templates. The approved modification scope is six Markdown documents. The proposed implementation is a later milestone with its own preflight.

## Decision and user scenarios

The first product is a local collection of independently verifiable repository maintenance episodes for a small coding policy. A data buyer should be able to replay how a policy diagnosed an issue, changed a real working tree, ran tests, and either recovered or submitted. An evaluation owner needs uncontaminated tasks and honest uncertainty. A training owner needs separate evidence that the teacher can demonstrate a skill, that the student has room to improve and that learning transfers.

**US1 · executable evidence.** A curator chooses a locked parent commit and linked change. A correct alternative can be different from the upstream patch. A known wrong answer must fail a hidden behavior check. A broken environment produces a missing reward and explicit reason.

**US2 · real interaction.** A learner sees the issue, the checked-out public repository and ordinary tools. A faulty edit survives until the agent fixes or restores it. A fresh grader receives the final allowed changes. A second reset reproduces the same initial state without files, processes or tool state from the previous attempt.

**US3 · trustworthy learning data.** A data consumer can trace every target token back to an observable model action. Exclusions, clusters, verifier versions and replay results are available separately. A successful episode can still fail the training admission rule.

**US4 · evaluation.** A study owner freezes exact policies, split, budgets and stop rules before first observation. The system reports paired outcomes and shortcuts on the same tasks. A new generation policy consumes development summaries only. Confirmation is sealed until the final comparison.

**US5 · operation.** A scheduler can restart after a crash without spending twice, accepting stale work or treating a provider timeout as an incorrect solution. A local worker can be replaced without changing the scientific protocol.

## Starting evidence and regression obligations

The audit reads [the original V12 review](../007-repository-sft-v12/review.md), [the earlier critique register](../006-critique-remediation/findings.md) and V12 release `3704940fd3df739e6104b92f576b9c0fcf8f66c6906c74e67c4f3d250c1424db` under `results/full-application-rl/v12/completion/`. SQLite was opened read-only. No fresh model calls. The following are observations from this checkout. Design thresholds later in this document are proposals.

| ID | V12 finding and reproduction | Production consequence |
| --- | --- | --- |
| A1 | From the public reports in each frozen prompt collect `m\.(\w+)\(`. The resulting sets exactly match both implicated functions on 10/10 tasks. Using the existing function-to-category table recovers 60/60 diagnoses. Five functions and six example expressions cover the entire campaign. | C06 must test blind shortcuts before model work. C07 scores localization before edits and exposes only behavioral evidence. Label selection cannot count as causal reasoning. |
| A2 | The 60 unique receipts are 30 successes per model on ten two-function tasks from one package, zero observed failures per triplet, six distinct final byte states. No coupled task was evaluated. | Preserve the successful fixes. With three successes the two-sided exact 95% lower bound for one independent Bernoulli rate is only about 0.292. Do not infer generalization or a teacher gap. C07 stratifies repositories and keeps uniform groups. |
| A3 | SQLite and train.jsonl agree on 52 rows, 97 edit operations, 55 distinct exact operations, 28 entirely reusable answers, 21 distinct final file sets and 38 exact upstream restorations. No tool messages or recovery trajectories. All recorded quality scores equal one. | C09 groups reusable components before counts. Reproduce leave-one-out lookup as specified below. Report both patch exact match and executable success. |
| A4 | In row `1253dcc705…` the rewarded boltons patch clamps `count`. V12 checks counts 1, 2 and omitted, leaving negatives untested. In the inspected function the final call is `itertools.islice(chunk_iter, count)`. A read-only standard library check gave `ValueError` for −1 and an empty list for `max(0,-1)`. | This is a demonstrated expression-level compatibility difference. A new isolated full-package test must reproduce it. A negative count becomes a requirement only under a documented preserve-errors contract. Otherwise label the domain ambiguous. Never change the old score. |
| A5 | In calibration.py, `inspected` first requires exact upstream syntax and a fixed submission digest. `paired_grade` raises `ValueError("revision needed")` before recording a visible failure. Every stored recovery flag is therefore false. | C08 makes a visible failure a normal transition. C05 accepts semantically correct alternatives. No preapproval of a solution digest during scoring. |
| A6 | Two historical, 53 procedural, 295 compound and nine coupled tasks remain out of 609 candidates. The 33 categories are manual. The live shell timed out. Reviewed replay accepts only a known answer prefix. | Retain previous data as audit fixtures only. C02–C04 must pass on previously unhandled repositories and unrestricted solution content within a real tool API. |

**Exact A3 fixture.** Iterate the 52 rows in ascending task ID as exported. For each excluded row, iterate supplied function names in lexical order. Pool individual edits from the other 51 rows in exported order, matching repository and function, with exactly one occurrence of the original substring in that function excerpt. For each function choose one most frequent exact triple. Break ties by longest original substring, then first appearance. Omit an unmatched function. Compare the ordered list exactly. This reconstructs 21/52. Ties by last appearance also produce 21, by first 24 and by shortest 25. The longest-rule matching-ID vector hashes to a value beginning `6c826baa32` using the V12 canonical encoding. These are sensitivity checks reconstructed after reading the critique. The exact original tie rule is unknown. Freeze all four and use the strongest for future auditing. A training lookup is a redundancy diagnostic, not a new model trial.

## Scope, alternatives and non-goals

1. Enlarging the mutation list is inexpensive per candidate and reproduces narrow local repairs. It preserves the authoring bottleneck and teaches reusable strings.
2. Pure historical replay offers strong provenance but cannot control which interaction or ambiguity appears. Public fixes may have been memorized.
3. **Chosen design.** Combine linked historical repairs, independent behavior-driven counterfactuals and edits generated along exercised dependency edges. Use common execution, independent tests and split admission. A failure to meet diversity floors stops promotion. Pairing unrelated edits earns no novelty credit.

Target Python 3.12.16 on a single trusted coordinator, Python packages with deterministic tests and typed observable interfaces, one local SQLite WAL writer under ADR-017, no host execution of submitted code. Existing V12 inputs, V11 results, OA material, M7 funds and protected studies remain separate. No changes to ADRs are implied. ADR-027's reviewed BuildKit restriction stays in effect. A new runtime trust boundary requires separate implementation approval. No distributed service, general software agents with network access, private assessments, arbitrary languages, public publication or buyer claims in this pilot.

## Requirements and success criteria

The acceptance unit is a **task cluster representative**, chosen before the relevant sampling stage. Repeated samples, related tasks, scripts and control variants are different units. A control failure quarantines that version. Suppression from denominators is forbidden. Report every stage's input, accepted, quarantined, pending, rejected by reason and unique count. No minimum can override validity.

| Requirement | Product gate and reason | Owner and tests |
| --- | --- | --- |
| FR01 | No spend by default. Exactly one durable disposition per physical attempt or an explicit outstanding liability. No stale commits. Duplicate work corrupts both budget and sampling. | C01 T01 |
| FR02 | Ten independent repository families, five training, three development and two sealed test. This uses the upper end of the V12 target and allows three development clusters of repositories. Each baseline reproduces twice. | C02 T02 |
| FR03 | At least 500 distinct candidate starters and 150 qualified independent task representatives, including 90 training, 30 development, 30 test. At least 30 reviewed behavior mechanisms and three independently productive generators. These are pilot capacity floors. | C03 T03 |
| FR04 | Zero observed boundary escapes or reset drift over 300 paired live reset trials. Three hundred independent clean trials would give a one-sided 95% upper bound near 1% on the exercised failure rate. Correlated trials weaken that inference. | C04 T04 |
| FR05 | Every admitted task passes two clean positives, independent valid alternative, no-op, every required incorrect and incomplete patch, full declared regression inventory and repeated private oracle checks. One unexplained disagreement blocks that task. | C05 T05 |
| FR06 | No known split collision or unresolved shortcut alert. Report tested coverage. Never claim absence of pretraining exposure. | C06 T06 |
| FR07 | Matched calibration on 30 development tasks across three repositories, including half coupled. Freeze equal attempts, report missingness and give training its own selection rule. | C07 T07 |
| FR08 | At least 50 selected, independently verified, tool-using expert trajectories on distinct training tasks, including at least 15 observed recoveries. A minority recovery quota makes the failure branch testable without manufacturing unsuccessful actions. | C08 T08 |
| FR09 | Zero target tokens from private, failed, forced, user or tool content. Bound redundancy and concentration before labeling data usable. | C09 T09 |
| FR10 | Train only after separately authorized data and trainer gates. Require a fresh task-level comparison to claim transfer. A gain on training examples is insufficient. | C10 T10 |
| FR11 | Exact round-trip, complete provenance and zero unresolved rights or secret flags for the named distribution scope. Keep an internal research tier. | C11 T11 |
| FR12 | Recover from every specified interruption with reconciled counts and bounds. Measure real execution separately from transport simulations. | C12 T12 |
| FR13 | Run a cold integrated walkthrough covering acceptance, counterexample, recovery, version drift and sealed evaluation. | I T13 |

**Promotion ladder.** A replayable task, an admitted SFT trajectory, an RL-eligible prompt and a validated checkpoint are separate outputs. A research export requires FR01–09, FR11–13 with T10's offline trainer checks. An RL run also needs C07's mixed-group evidence and C10's live controls. A checkpoint claim needs the fresh transfer study. External distribution additionally requires explicit rights and owner authorization. Insufficient evidence is HOLD. A confirmed integrity violation is FAIL for that version. Record a successor with a changed identity and rerun impacted descendants. Never downgrade denominators to pass.

## Primary evidence informing the choices

- [SWE-bench](https://arxiv.org/abs/2310.06770) grounds historical tasks in linked repository changes. [SWE-smith](https://arxiv.org/abs/2504.21798) motivates amortizing environment preparation and generating tasks across repositories. We count independent repair mechanisms separately from instances.
- [SWE-Gym](https://arxiv.org/abs/2412.21139) motivates environment-backed trajectories. [Failure-conditioned SWE training](https://arxiv.org/abs/2610.07898) motivates separation of initial and recovery outcomes. Here only public feedback enters the next turn and the current failed workspace persists.
- [UTBoost](https://arxiv.org/abs/2506.09289) documents defects missed by incomplete suites. [A SWE-Gym label audit](https://arxiv.org/abs/2611.30207) examines rejection of valid patches. [OpenAI’s benchmark audit](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) highlights misaligned tests and exposure. Both false positives and false negatives require executable counterexamples.
- [SWE-Bench+](https://arxiv.org/abs/2410.06992) motivates issue-hint controls. [Deduplication and memorization](https://arxiv.org/abs/2107.06499) and [SourcererCC](https://arxiv.org/abs/1512.06448) inform exact and token-based comparisons. We include repair actions and tool transcripts.
- [Evaluating models trained on code](https://arxiv.org/abs/2107.03374) motivates the pass@k estimator. [REINFORCE with leave-one-out baselines](https://arxiv.org/abs/2402.14740) motivates the on-policy estimator. [DAPO](https://arxiv.org/abs/2503.14476) motivates monitoring the yield of informative groups. Keep uniform groups in the sampling ledger.
- [SQLite WAL](https://www.sqlite.org/wal.html), [Docker security](https://docs.docker.com/engine/security/) and [Firecracker](https://firecracker-microvm.github.io/) inform trust and deployment choices. The numerical thresholds in this package are local design decisions. None is presented as a paper's guarantee.
