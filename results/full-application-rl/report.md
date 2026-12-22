# What kept the agent from submitting a repair?

**Application Repair V8 · 19 December 2026 · local evaluation**

I built the environment to answer a question that a one-shot patch test cannot resolve. When an agent fails to repair an application, where does it stop?

**The first bottleneck was the command interface.** All 160 local Qwen episodes ended on turn 12. No agent made a valid submission. No episode hit the 300-second wall clock or the overall token limit. A longer timer by itself would have left all 160 terminal outcomes unchanged under the recorded sequence of actions.

The environment did successfully process complete solutions. The revised grading path accepted a reference and an alternate repair and rejected the starter for every one of 1,008 variants. The difficult question that remains is how often a model that can operate this interface can solve the underlying problems. This run provides no direct estimate of correctness conditional on submission.

## 1. Follow a failed attempt

In `new-base-0-workflow-040` the issue asks for a repair to warehouse fulfillment. The ticket contains a sample request and the expected JSON answer. The agent repeated that answer on all 12 turns. The environment expected an action such as `read worker.py`, so it rejected the JSON. The agent never opened the application.

Across workflow, **90 of 180 responses** exactly matched the example output after removing a supported command fence and parsing the JSON. Those responses occurred in nine of 15 episodes. Across cache there were zero matches. Agents read source in 12 of 15 cache episodes and edited it in 11. They touched a known faulty file in only two.

The historical pilot exposed a second pattern. In `pilot-base-0-1-0`, the first response repeated the command menu, including `submit`. Across ten pilot episodes, 84 responses contained a line consisting of `submit`. The parser rejected all 84 as multiple commands. Searching the trace text for `submit` would have overcounted real submissions. A valid submission requires the environment to accept the command and seal the current files.

These are post hoc observations. They explain the recorded trajectories and motivate a separate intervention. They do not show that every failure would disappear with a different prompt. The frozen results below preserve the original parser, scores and draws.

## 2. Two questions, two cohorts

| Measure | Development pilot | Held-out test |
|---|---:|---:|
| Issues | 2 historical applications | 10 settings across 2 families |
| Policy configurations | 13 | 3 |
| Sampled episodes per issue and policy | 5 | 1 |
| Scored / issued | 130 / 130 | 30 / 30 |
| Episodes with a successful read | 81 | 12 |
| Episodes that changed a file | 33 | 11 |
| Episodes editing at least one known target | 21 | 2 |
| Episodes editing every known target | 3 | 0 |
| Episodes repeating an invalid complete command | 68 | 26 |
| Valid public `test` calls | 0 | 0 |
| Accepted submissions | 0 | 0 |
| Episodes ending at turn limit | 130 | 30 |
| Wall-clock or total-token exhaustion | 0 | 0 |
| Infrastructure nulls | 0 | 0 |
| Observed pass@1 | 0 / 130 | 0 / 30 |
| Complete repeated groups solved, pass@5 | 0 / 26 | Not defined |
| Groups containing both reward values | 0 / 26 | Not estimable |

The preregistered endpoint gives zero for failing to submit. **No candidate from either policy cohort reached private grading.** There is no regression or partial repair rate for submitted programs. The 44 episodes with changed files are unsubmitted snapshots. Passing a public example or changing a target file would not independently prove a solution.

### Development pilot

The tickets cover gateway admission during deployments and reconciliation of capacity invoices. Each adapter family pools seeds 17, 29 and 43. The base has one configuration. The two tickets are the paired units. Five draws per ticket characterize sampling behavior within that ticket.

| Frozen V7 policy | Episodes | Read | Edited | Touched target | Invalid / actions |
|---|---:|---:|---:|---:|---:|
| Qwen3-1.7B base | 10 | 4 | 3 | 3 | 86 / 120 |
| Django SFT | 30 | 23 | 2 | 0 | 152 / 360 |
| Generated SFT | 30 | 18 | 11 | 6 | 191 / 360 |
| Uniform GRPO | 30 | 18 | 9 | 6 | 186 / 360 |
| Adaptive GRPO | 30 | 18 | 8 | 6 | 195 / 360 |

All 12 adapter-versus-base resolution differences were zero. The different editing frequencies are descriptive. For example, generated SFT edited more often than Django SFT on these two applications. It did not solve more tasks. The earlier adapters were trained on other tasks and action formats.

### Held-out evaluation

The study fixed five settings per family before evaluating the held-out cohort. Indices were 8, 40, 83, 121 and 159. The two adapters were the first V7 training seed by design. The pilot did not select them.

| Family and policy | Reads | Edits | Target edits | Resolved |
|---|---:|---:|---:|---:|
| Workflow · base | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 |
| Workflow · Django SFT 17 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 |
| Workflow · generated SFT 17 | 0 / 5 | 0 / 5 | 0 / 5 | 0 / 5 |
| Cache · base | 5 / 5 | 5 / 5 | 1 / 5 | 0 / 5 |
| Cache · Django SFT 17 | 3 / 5 | 2 / 5 | 0 / 5 | 0 / 5 |
| Cache · generated SFT 17 | 4 / 5 | 4 / 5 | 1 / 5 | 0 / 5 |

Each cell counts episodes. All three matched comparisons had ten ties, zero wins and zero losses. Equal weighting of the two family differences gives 0 percentage points for each comparison. With no missing outcomes, the worst-case missing-data bounds collapse to [0, 0]. This says nothing about sampling uncertainty on new repositories. The sample has only two held-out designs, one adapter seed and one draw per issue. Neither statistical superiority nor equivalence follows.

## 3. What ran out?

Each model request could generate at most 170 tokens including EOS. An incomplete reply consumed its turn and executed no command. The sum of all per-turn ceilings is 2,040, so the separate 2,048-token ceiling could never bind. The context window for public observations was 4,096 tokens. Inference used Qwen3-1.7B in NF4, non-thinking mode, temperature 0.8, no top-k or top-p filtering, and matched initial RNG schedules. A batch shares a random stream. The active positions are repacked as episodes end.

| Recorded quantity | Pilot | Held out |
|---|---:|---:|
| Invalid actions | 810 / 1,560 | 275 / 360 |
| Rejected for multiple commands | 382 | 91 |
| Responses truncated at the per-response cap | 108 | 13 |
| Episodes with at least one capped response | 77 | 10 |
| Maximum generated tokens in any episode | 1,099 | 932 |
| Logged generated tokens | 37,954 | 15,176 |
| Median / maximum five-slot batch | 82.30 / 232.97 s | 61.10 / 78.31 s |
| Accumulated rollout wall time | 2,570.41 s | 341.33 s |
| Peak allocated GPU memory | 4.60 GiB | 2.79 GiB |

The rollout timer excludes model loading and final grading. A crossed deadline could omit a late generation from the log. No observed batch crossed it. The observed rollout total is 48 minutes 32 seconds. New external API and cloud compute charges were $0. Local machine time and electricity are outside that figure.

### Proposed timing study

Rohan requested three time limits by difficulty. A working design uses **5 minutes for easy, 10 for medium and 20 for hard**. Thirty minutes is reserved for a possible separate frontier study. The mapping is a proposal. This run only used five minutes.

1. Establish difficulty on disjoint development data with a policy that can submit. Freeze tier assignment from those tasks or independent structural rules before using any new test outcomes.
2. To estimate the effect of time alone, run the same task and checkpoint under each of the three clocks, with the same initial seeds, command grammar, tool access, hardware, turn and token limits. Counterbalance clock order. Use per-episode elapsed time for the future study, record queue time separately, and distinguish runner failures from candidate timeouts.
3. Measure paired differences in resolution, changed submission rate and deadline incidence within each tier. Stratify by family. A slow run is censored only by the budget it actually hit. A chosen tier alone confounds time with task difficulty.
4. Address the binding constraint in a separate development experiment. Compare the current interface with one constrained action per turn, keeping the same budgets. Track valid first action, recovery after a rejection, test invocation and submission. Then vary the action horizon under an explicit new token allocation if turn exhaustion persists. Never silently change the recorded run. Reserve unseen families for confirmation after tuning.

## 4. How the environment establishes a valid reward

The generator combines six hand-authored application designs with 168 rule settings each. Each variant has a worker and nine supporting Python files. I checked that the import graph from `worker.py` reaches all ten files in every starter and reference. Each panel has 21 to 30 requests. Three different files contain injected faults. The solver can produce any behaviorally correct repair. The split holds out whole families. Scheduling, reconciliation and pipeline supply 504 training variants. Inventory supplies 168 development variants. Workflow and cache supply 336 test variants.

Every family had 168 different outcome signatures on identical within-family requests. The 1,008 variants share **62 repair profiles**. This is controlled diversity within six code designs. It cannot support a claim of 1,008 independent production repositories.

| Check | Evidence | Result |
|---|---|---|
| Independent domain model versus authored implementations | Reference, alternate, seven nonempty residual fault masks per setting | 9,072 program executions met their acceptance conditions |
| Second fixture seed | Same issue and starter, regenerated private requests | 9,072 additional controls with 11,088 new task–input pairs |
| Domain properties | Conservation, timing, exclusive resources, accounting and cache capacity | 25,368 checks satisfied |
| Equivalent-input transformations | Permutations, duplicate delivery, flushes and harmless writes | 21,840 changed inputs retained the same answer |
| Comparator mutation testing | Ten challenge inputs per variant | 10,080 probes, all nine faulty comparators caught on each variant |
| Supplementary wire tests | Duplicate keys, numeric types, ordering and other edge cases | 11 probes caught five flawed comparator designs |
| Execution behavior | Syntax, exit, timeout, role visibility, UID and malformed stdout | Nine expected diagnoses under the revised runtime |
| Fresh per-submission Docker isolation | Reference, alternate and starter for all variants | 3,024 / 3,024 expected on each of two runtime versions |
| Harbor 0.28.0 | Six original controls and 18 new portable-task controls | 24 expected results with zero retries |
| Interactive API | Starter and complete reference on one setting per family | 12 / 12 expected rewards |

**A partial repair that fools the example.** In `scheduling-007`, a job ends at minute 3. Its two dependents can begin at minute 4 after the handoff delay. The starter incorrectly uses the parent start time. Replacing that one expression makes the example match. Bay cleanup and deadline validation remain wrong, and the program fails 14 of 22 requests. The API returned 0. The readable trace is in `evidence/scheduling-007.json`.

Across the catalog, 1,540 of 6,048 partial repairs passed the example while failing private checks. At least one such repair existed on 616 variants. The full panels include the public example and additional hidden requests. These checks support using private tests in place of rewarding the example alone. They cannot exclude all possible shortcuts, shared interpretation errors or gaps beyond the enumerated cases.

A timeout control exposed a permission error in an early supervisor. The revised Docker grader tears down the process namespace on timeout. The transfer freeze binds that grader. The original public tool runtime stayed frozen. Harbor used a separate verifier environment for the original tickets and the six exported control tasks. The new transfer cohort used the revised local Docker grading contract. See the operator guide for the precise boundary.

## 5. Throughput and operational constraints

Local machine measurements used an Intel Core Ultra 5 225F, NVIDIA RTX 5060 with 8,151 MiB, Docker 29.10.2, Python 3.12.16, PyTorch 2.9.1+cu128 and Transformers 4.57.3. The scheduler bounds active futures to twice the worker count. Each launch thread waits for an independent Docker process. SQLite serializes writes, and each recorded job has a unique claim and a content seal.

| Same 96 interleaved variants | Wall seconds | Variants per second | Relative to one worker |
|---|---:|---:|---:|
| 1 worker | 11.35 | 8.46 | 1.00× |
| 2 workers | 5.91 | 16.26 | 1.92× |
| 4 workers | 3.16 | 30.37 | 3.59× |

The speed test ran the trusted authored controls in batches of eight. The entire catalog took 35.36 seconds on that path. Running each program in a fresh isolated container is materially slower. The revised 3,024 controls took 702.63 seconds, about 4.30 container grades per second. The 18 portable Harbor checks took 361.58 seconds on two family workers. The study did not measure distributed throughput. Local contention and the fixed worker-count order limit inference.

## 6. Training readiness and release decision

The corpus contains 120 scripted demonstrations across 38 repair profiles, 40 examples per training family. Each replay ended at the reference file map and earned 1. Tokenization produced 1,200 assistant-only targets and 8,074 target tokens including EOS. The maximum target and prompt lengths were 24 and 1,597 tokens. The scripts use privileged defect locations. They establish reachability and supply imitation data, with no evidence of earned reward from an independently acting learner.

The optional dry-run recipe reserves 96 demonstrations and 24 new training-only rollouts per seed for seeds 17, 29 and 43. It checks a persisted plan before fitting and skips group-relative updates without opposite outcomes on the same training task. No new V8 adapter was trained. The three earlier seeds per V7 arm were used for inference only.

For binary reward with success probability p, the variance is p(1 − p), largest at p = 0.5. With independent four-draw groups the probability of seeing both outcomes is 1 − p⁴ − (1 − p)⁴. The actual draws share batched sampling and the empirical pilot had zero mixed groups. The reward is too sparse for these policies at this interface. A strong next result would show that a train-only formatting intervention increases valid submissions and that a nontrivial fraction of training prompts produce mixed rewards. Resolution gains would still need a fresh held-out comparison.

**Decision.** Use this release for local task generation, verifier research and agent-interface debugging. Do not advertise an accuracy improvement, commercially validated training set, production-grade multi-tenant service or competitive advantage over another company's benchmark. Those require additional evidence.

## 7. Audit trail

The full local check reconstructed all 1,920 logged actions from their prompts, token IDs, response decoding, active batch positions and file changes. All 3,206 SQLite records passed their seal checks. The archived portable controls also include artifact hashes. Historical candidate stdout from the revised Docker grader is unavailable for independent reparsing. The offline verifier joins the retained case records, source hashes, public tool observations and verdicts.

- `analysis.json` includes the per-policy and per-family cells, all matched comparisons, admission records and timing.
- `evidence/failure-modes.jsonl` indexes each failed trial. Match `id` to `pilot-traces.jsonl` or `transfer-traces.jsonl` to inspect the exact observable history.
- `catalog/release/` contains the accepted manifest, both isolation passes, throughput and property checks. Earlier development controls in SQLite are preserved for provenance and excluded from the final catalog.
- `public/` holds separate task projections. `portable/tasks/` contains the six Harbor packages with private material.
- `evidence/training-plan-v2.json` is the guarded dry-run recipe. No earlier draft recipe is used.
- `regression-final.txt` records 782 passing repository tests and two protected legacy tests excluded. `checks-final.txt` records 145 focused passes including three later diagnostic tests. Ruff lint and formatting passed on all 66 Python files in the V8 source and test packages.
- `specs/003-full-application-rl/` records the decision rules and frozen protocols. See `README.md` for architecture, operator commands and reproduction limits.
