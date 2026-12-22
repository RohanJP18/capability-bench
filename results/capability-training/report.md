# Which data helped Qwen repair code?

**19 December 2026 · Local Qwen3-1.7B study · Rohan**

On a fixed test of Python repairs where the faulty line was identified, fine-tuning on 40 generated fixes raised repository-weighted pass@1 from **19.92% with Django examples to 43.67% with generated examples**. The paired difference was **+23.75 percentage points**, with a 95% repository bootstrap interval of **+16.83 to +30.42**. All eight repositories favored the generated examples. The preregistered two-sided sign-flip p-value was **0.0078125**. This clears the study's primary threshold.

**Decision.** Keep the synthetic SFT curriculum as the working baseline. Defer investment in this adaptive GRPO schedule. Its pass@1 tied synthetic SFT and fell 0.25 points below uniform GRPO. The next useful test is transfer to unfamiliar, independently sourced repositories with fault localization and tools. The data currently support a localized repair research result. They cannot support a commercial vendor ranking, sale-readiness claim or a general software engineering accuracy claim.

## 1. What happened on full applications?

The two existing Harbor tasks were gateway reservations during a rolling deployment and capacity invoice reconciliation after supplier corrections. The policy saw the full public ticket and starter files and had one JSON patch submission. A literal edit had to contain a filename, a uniquely matched old substring and its replacement. Valid submissions crossed a checked artifact boundary into a separate Harbor verifier. All six control runs behaved correctly. For each application the unchanged starter failed, and the reference and an independent alternative passed.

| Model and protocol | Gateway | Invoices | What the result measures |
|---|---|---|---|
| Qwen3-1.7B BF16, greedy, 1,536 new tokens | 1 invalid action | 1 invalid action | Two completed failures before application execution |
| GPT-6.1-Sol high, 16,000-token cap | 5/5 graded passes | 3/3 graded passes, 2 timeouts | 8 verified passes from 10 attempts. No observed scored failure. |

Qwen's gateway response contained 51 proposed edits. The third had only two fields. Its invoice response had 23 proposed edits and the sixth contained five fields. An invalid edit rejects the entire submission. We learned that this interface can produce failures without measuring whether the proposed program works. The full-application results are descriptive. The policies had different decoding and generation budgets. The Sol output never entered the training corpus, and neither task is established as a difficult Sol example or a qualifying assessment failure.

Each paid draw was reserved before dispatch, with $5 total reserved. Eight responses carried usage records, for an estimated **$0.413897** at the study's input, cached-input and output rate assumptions. Two timeouts left **$1 of reservations unresolved**. Neither was retried. The figure is an estimate. The invoice may differ. No paid GPU or Modal was used.

## 2. How the learning question was isolated

A small model can fail at editing, diagnosis or program semantics. For the controlled experiment it received two Python modules, a ticket and the exact defective line. It generated one replacement line without a menu. After insertion, a network-disabled disposable Docker worker ran the entire case array. Correct behavior earned 1. Incorrect behavior, completed malformed submissions, candidate exits and applicable deadlines earned 0. Incomplete generations remained null. There was no intermediate reward or test feedback.

The 90 tasks came from 15 distinct small programs. Five repositories yielded 40 training tasks, two yielded 10 development tasks, four yielded 20 confirmation tasks and four yielded 20 tasks from different program families. No training data were chosen using test reward. A development-only pilot scored 3/20 after correcting an inherited sampling default. An earlier exploratory run and smoke update were discarded.

- The base was the same pinned Qwen3-1.7B snapshot quantized to NF4 for every learning arm. PEFT rank-8 adapters trained 1,605,632 parameters in the query and value projections.
- The public control used 40 Django maintenance fixes selected from 61 distinct commits by shortest response length and ID. The treatment used 40 generated training repairs. For each of seeds 17, 29 and 43, both arms received 20 optimizer updates over four epochs, 71,680 padded positions and exactly 1,192 supervised response tokens. Seeded masks matched supervised tokens for each corresponding update. The domains, context, label density and similarity to evaluation still differed.
- Both GRPO variants started from each seed's identical synthetic adapter. Six rounds per seed each sampled eight tasks and four fresh completions per task. Scores were standardized within groups. The objective averaged token-level clipped surrogates by sequence, with two passes, clipping ratio 0.2 and no reference KL. The adaptive schedule favored uncertain and previously unsuccessful tasks using only training outcomes.
- All twelve adapters passed an exact first-token logit-vector digest check on the same probe in a fresh instance. Selected response-token log probabilities also matched. These are probe checks. They do not guarantee bitwise reproducibility of a new GPU training run.

## 3. The held-out comparison

We sampled 13 policies on 40 tasks, with five fresh draws per task and policy at temperature 0.8 and a 48-token limit. Each trained condition includes three seeds. The base has one checkpoint. Pass@1 is the success fraction over draws. Pass@5 credits a task and seed when any draw succeeds. The estimator averages within seed, task and repository so each repository has equal weight.

| Policy | All draws | Success | Failure | Null | Paired pass@1 | Paired pass@5 |
|---|---:|---:|---:|---:|---:|---:|
| Frozen base | 200 | 11 | 187 | 2 | 5.50% | 7.50% |
| Django SFT | 600 | 113 | 485 | 2 | 19.92% | 37.08% |
| Synthetic SFT | 600 | 268 | 332 | 0 | 43.67% | 65.83% |
| Synthetic SFT + uniform GRPO | 600 | 271 | 329 | 0 | 43.92% | 66.67% |
| Synthetic SFT + adaptive GRPO | 600 | 268 | 332 | 0 | 43.67% | 66.67% |

**Why the percentages differ from the raw counts.** All 2,600 draws are shown above. The preregistered paired estimates require 65 observed rewards per task. Four truncations affected three ballotbox tasks, leaving 37 tasks in eight repositories, including two in ballotbox. On the entire 40-task inventory, treating each missing outcome first adversely and then favorably bounds the primary difference at +25.50 to +25.83 points. These are missing-outcome bounds on a different task set from the paired confidence interval.

| Contrast | Difference in pass@1 |
|---|---:|
| Generated versus Django, seed 17 | +26.00 pp |
| Generated versus Django, seed 29 | +21.75 pp |
| Generated versus Django, seed 43 | +23.50 pp |
| Four confirmation repositories | +21.33 pp |
| Four additional program families | +26.17 pp |
| Generated SFT versus frozen base | +38.17 pp |
| Uniform GRPO versus generated SFT | +0.25 pp |
| Adaptive versus uniform GRPO | −0.25 pp |

There were 10,000 bootstrap resamples of paired repository differences. The sign test enumerated all 256 sign assignments to those differences and two assignments reached the observed absolute mean. Its interpretation depends on sign exchangeability across repositories. These eight programs were selected by design and share authoring conventions. Eight clusters give limited uncertainty resolution. The data cannot identify whether the advantage came from the generator, closer domain alignment, target length or exposure to healthy lines in sibling tasks. Secondary contrasts are descriptive.

## 4. Was the binary reward informative?

| Curriculum | Passes / draws | Mixed groups | All pass | All fail | Updates | Training time |
|---|---:|---:|---:|---:|---:|---:|
| Uniform | 496 / 576 | 42 / 144 | 98 | 4 | 34 | 108.14 s |
| Adaptive | 496 / 576 | 46 / 144 | 95 | 3 | 36 | 104.06 s |

Both curricula solved 86.1% of their training draws after SFT. Only 29.2% and 31.9% of groups supplied relative reward information. One uniform round had no mixed group and made no update. All groups completed. Adaptive selection generated four additional mixed groups and did not improve held-out pass@1. This evidence argues for harder, more varied training tasks before scaling RL compute. A test pass rate near 44% does not establish a useful on-policy training distribution.

## 5. What failed, and how the verifier was challenged

- The test grid contains **931 successes, 1,665 scored failures and four truncations**. Failures comprise 1,169 output mismatches, 479 candidate exits and 17 malformed actions. Twelve tasks had no successful sample across any policy. See `evidence/failures.md` for every task and specific trace IDs. The failure count includes repeated lines from independently generated samples.
- In the notepad redo task, one sampled line stored the document being restored instead of the current document. After typing a and b, undo and redo should return to ab. The faulty worker returns a. Another sampled repair passed by checking `len(past) < 1` instead of `not past`. Source equality would have missed that success.
- Every reference and alternative matched the direct oracle over 1,329 task–case pairs. The 90 starters produced 906 wrong outputs. The 270 Docker controls ran from an empty cache in 47.75 seconds. All 180 valid programs passed and every starter failed by mismatch. A real CPU loop received deadline status and zero reward.
- The judge classified 3,895 labeled inventory probes and 17 supplemental JSON probes without error. Twelve of 13 intentionally faulty comparators were exposed by the inventory. A supplemental duplicate-key case exposed the last one. No finite test suite proves correctness against arbitrary submissions.
- Model output was never replayed as a new draw. There were 372 distinct scored task and line pairs. A second audit bypassed the execution cache. **All 372 rewards and reason codes reproduced** in 66.33 seconds, including seven format rejections before Docker. All 42 distinct passing programs across 28 tasks also passed expanded fixtures with 96 new seeded draws per repository plus fixed examples. All 120 expanded controls behaved as expected. The same generator supplied the new inputs, so correlated oracle errors remain possible.

## 6. Limits on scale and commercial use

Five CPU workers handled Docker checks on a single Windows host. The 130 held-out batches used 258.31 seconds of sampling and 84.01 seconds of grading, excluding setup. Torch peak allocation was 4.02 GB during SFT, 3.42 GB during GRPO and 2.30 GB during test sampling. The GPU was an RTX 5060 with 8 GB of VRAM. The full test path benefited from repeated programs. Throughput on novel programs will be lower. SQLite is suitable for this single-writer setup. Distributed scheduling, crash-resumable optimizer state and multi-tenant isolation were outside the measured scope.

No token-normalized held-out reference, alternate or starter line matched the synthetic training and development files or the 61-example Django pool. However, each training reference occurs in seven sibling prompts and each held-out reference occurs in four other tasks from the same repository. Inference samples had separate contexts. The principal safeguard is a whole-repository split. A larger benchmark needs independent authors, unfamiliar repositories, separate evaluation infrastructure and stronger contamination review.

**Product recommendation.** Offer the software and evidence as a private pilot for localized Python repair. Keep these test traces sealed for audit. For a saleable training corpus, create a separate licensed training inventory, match the customer's tool environment, validate more independent task families and measure downstream improvement on the customer's hidden evaluation. Do not claim to beat Specific Labs or Abundant without identical inputs, agents, budgets, graders and a paired comparison.

## Reproduction and scope

The archive includes the code, model revision and adapter files, corpus provenance, command manual, analysis, detailed trials, SQLite snapshots, verifier evidence and test logs. The source and packaging checks are described in `experiments/capability_training/README.md`. The broader regression passed 633 tests, with two protected legacy constructors excluded. Six later tests plus a replay check brought the focused suite to 120 passing tests. The full regression predates those final packaging checks. No changes were committed, uploaded or sent externally.
