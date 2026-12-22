# Qwen learned the opening moves of a repair but did not finish a transfer task

**V9 local study · 19 December 2026 · Decision for Rohan**

Keep the environment as a diagnostic benchmark. Hold off on scaling the current training recipe. Three independently initialized supervised adapters each opened correctly on all eight transfer issues and edited seven. Each exhausted its 12 actions on every issue. The base policy submitted one change, which crashed. No checkpoint solved a transfer issue.

The one correct sampled repair came from a **training** task. It was the only positive among 72 training draws and shared nine of ten commands with seven demonstrations. The protocol required mixed rewards on at least two tasks for a reinforcement update within one seed. No seed qualified. The study therefore measures supervised fine-tuning (SFT), syntax constraints, action limits and time limits. It provides no estimate of an RL treatment effect.

## 1. What was the decision?

The earlier V8 pilot and transfer runs ended at the action limit on 160 of 160 attempts. The follow-up question was whether a small model could learn to operate the editor and carry that skill into other application families. A changed submission was the prespecified behavioral endpoint. The product outcome is still a complete repair, measured by binary pass@1.

The matched experiment used one pinned Qwen3-1.7B base and three rank-8 adapters. Each policy faced the same eight transfer variants, four workflow and four cache. Each got one draw per ticket with unconstrained decoding, a 12-action limit, at most 170 tokens per response and 2,040 generated tokens per episode, and five minutes. The sampler used temperature 0.8. No checkpoint was selected using development or test scores.

### Transfer across two application families

Every entry except invalid commands counts episodes out of **eight** per row. A first valid command is a successful tool operation as defined in `metrics.OK`. An edit means at least one file changed during the episode. A targeted edit touched at least one file with an authored fault. A changed submission requires a different final workspace and explicit submission.

| Policy | First valid | Ran public test | Edited | Targeted | Invalid / actions | Changed submission | Solved |
|---|---:|---:|---:|---:|---:|---:|---:|
| Base | 2 | 0 | 4 | 1 | 68 / 96 | 1 | 0 |
| SFT 17 | 8 | 8 | 7 | 4 | 26 / 96 | 0 | 0 |
| SFT 29 | 8 | 8 | 7 | 4 | 28 / 96 | 0 | 0 |
| SFT 43 | 8 | 8 | 7 | 6 | 32 / 96 | 0 | 0 |

**Paired primary result.** For each seed, the trained policy gained zero submissions, lost one and tied seven. Each seed's change was −12.5 percentage points. The workflow difference was zero and the cache difference was −25 points. The same base attempt on `cache-014` accounts for all three losses. Its modified `edge.py` failed during private execution. Treating the three losses as independent replications would overstate the evidence.

First-command validity improved by 75 points per seed, with six wins and two ties. Editing improved by 37.5 points, with three wins and five ties. Every checkpoint had **0/8 pass@1**. No reward was missing, so worst-case bounds collapse to the observed 0% on these eight tasks. That is a statement about missing data, not a confidence interval. One ticket moves the rate by 12.5 points. These selected variants come from previously observed families. Population accuracy, generalization to unseen repositories and a comparison to another company's product remain unknown.

Source records are `analysis.json → study.paired`, `study.test_families`, `study.seed_variation` and `outcomes.jsonl`. The family-balanced estimate averages the mean paired differences within the two families. All three seeds share the eight issues and one base comparator.

## 2. What happened inside the episodes?

The following diagnostics were computed after the evaluation was sealed. They explain the measured failures without changing any grade.

- On the four workflow tasks the base made 48 invalid moves in 48 turns. On two tickets it echoed the first example output on all 12 turns. The trained policies opened with `read worker.py` then `test` on 23 of 24 transfer attempts. Their actions stopped echoing that output.
- Of 86 invalid commands across these 24 trained attempts, 59 repeated an edit with no change and 19 referenced a nonexistent file. All 19 missing-file errors came from two runs on `workflow-002`. Repeated failures on one issue can dominate an action-level statistic.
- In 16 of the 24 attempts, a public test exited with an error at least once. Eighteen attempts ended on an invalid action, three on a test process error and three on an edit. All 24 hit the turn limit. None produced a submit command.

### Trace A · The agent changed an expression when the error concerned indentation

`eval-044-cache-014` is the seed-17 adapter under the transfer contract.

| Turn | What the policy did | Observable result |
|---|---|---|
| 1–2 | Read the entry point and ran the public examples | The starter ran. |
| 3–8 | Read and edited `inventory.py`, `responses.py` and `edge.py` | Three files changed, including line 22 of `responses.py`. |
| 9 | Ran `test` | Python reported an unexpected indent at line 23 of `responses.py`. |
| 10 | Set line 23 to `self.expires = deadline(now) + 1` | The editor preserved the line's original indentation. |
| 11 | Ran `test` again | The same indentation error returned on line 23. |
| 12 | Repeated the line-23 edit | The editor returned `no change`. The episode ended. |

The operation preserves leading whitespace by design. A repair could revisit the previous edit that changed the enclosing block or use a full-file write. The model instead repeated a command that could no longer change the workspace. A recovery task should test whether a policy revisits the cause of a failed test and checks the result.

### Trace B · One passing case can conceal a worse application

In `eval-013-inventory-007` the seed-17 adapter used masked decoding and a 12-action horizon. It edited three files, ran public tests twice, and submitted on turn ten. Only `fulfillment.py` was among the three authored fault locations. The patch left the expiry and ranking modules untouched.

| Outcome on the same 24 hidden inputs | Cases |
|---|---:|
| Starter passed and submission still passed | 2 |
| Starter failed and submission repaired the case | 1 |
| Starter passed and submission broke the case | 2 |
| Both failed | 19 |

The starter passed 4/24 and the patch passed 3/24. A reward for fixing any case would have paid for a net regression. The terminal reward was zero. Across the nine development submissions with aligned case flags, there were eight case repairs and fourteen regressions. Several submissions repeated across conditions. The other fourteen submitted development programs exited with an error and yielded no comparable case flags.

## 3. Did constraints or more time change the result?

### Development on eight inventory issues

Each base row covers eight attempts. Each SFT row pools **three seeds on the same eight issues** for readability. The paired per-seed results are in `analysis.json`. The grammar uses public command names, file names and line ranges. It cannot determine whether a syntactically well-formed edit repairs a defect. The 24-turn arm keeps the 2,040-token total and shows the model its new remaining action count.

| Policy | Actions | Grammar | Invalid / actions | Recovered / opportunities | Submitted | Submitted changes | Solved |
|---|---:|---|---:|---:|---:|---:|---:|
| Base | 12 | Free | 38 / 96 | 12 / 35 | 0/8 | 0/8 | 0/8 |
| Base | 12 | Masked | 13 / 96 | 6 / 11 | 0/8 | 0/8 | 0/8 |
| Base | 24 | Free | 121 / 192 | 13 / 114 | 0/8 | 0/8 | 0/8 |
| Base | 24 | Masked | 79 / 192 | 3 / 72 | 0/8 | 0/8 | 0/8 |
| SFT | 12 | Free | 64 / 283 | 5 / 50 | 3/24 | 3/24 | 0/24 |
| SFT | 12 | Masked | 61 / 283 | 6 / 47 | 3/24 | 3/24 | 0/24 |
| SFT | 24 | Free | 229 / 548 | 24 / 218 | 8/24 | 7/24 | 0/24 |
| SFT | 24 | Masked | 165 / 537 | 16 / 158 | 9/24 | 9/24 | 0/24 |

Recovery counts an invalid command immediately followed by a successful operation. A final invalid command lacks a following turn and creates no recovery opportunity. The denominator therefore changes with the action sequence.

At 24 turns, masking reduced the trained models' invalid action share from 41.8% to 30.7%. Changed submissions increased from seven to nine, with four paired gains and two losses. At 12 turns, masking left the three changed submissions unchanged. Across trained development attempts, 485 of 519 invalid actions were no-change edits.

Increasing the horizon from 12 to 24 increased changed submissions from three to seven without the mask and from three to nine with it. Under masking the per-seed counts changed from 2 to 5, 0 to 2 and 1 to 2. None of the 128 development attempts solved an issue. The intervention affected submission behavior. A longer horizon also changes the observable countdown and subsequent sampling path, so it cannot be interpreted as continuing the exact first 12 moves.

### Timing under fixed action and token limits

Each issue ran alone at all three deadlines in rotated order. The initial sampler seed, policy (SFT 17), grammar, tools, 24 actions and 2,040-token total were fixed. The action sequence was identical across the three time budgets for each ticket.

| Issue | At 5 min | At 10 min | At 20 min | Turns | Tokens | Outcome in all three |
|---|---:|---:|---:|---:|---:|---|
| inventory-009 | 58.9 s | 57.3 s | 57.5 s | 24 | 268 | Action limit |
| inventory-014 | 24.3 s | 24.4 s | 24.4 s | 21 | 116 | Submitted, process error |
| inventory-008 | 19.0 s | 19.1 s | 19.0 s | 19 | 187 | Submitted, process error |

All nine runs used less than one minute. The 5-minute limit never bound here. Three issues cannot calibrate easy, medium and hard time allowances. A separate training slowdown is documented below. It would be misleading to attribute that hardware condition to application difficulty.

## 4. What the model learned during training

The generator produced 168 variants per family. The historical V8 release records 1,008 accepted variants across six families, 25,368 case instances and 9,072 control programs. V9 checked the stored admission decision, including 3,024 admission controls and zero failures. It reused those checks and regenerated the selected tasks. It did not rerun the entire historical admission campaign.

The old dry run allowed all six sampling scripts to appear among the supervised examples. For V9 we chose the sampling prompts first, removed every matching complete script and edit tuple, then sampled across the remaining script groups. Of 96 demonstrated trajectories, only 18 complete expert command sequences and 26 edit tuples were distinct.

| Training family | Demonstrations | Distinct scripts | Distinct edit tuples | Separate sampling tickets |
|---|---:|---:|---:|---|
| Scheduling | 32 | 2 | 4 | 123, 030 |
| Reconciliation | 32 | 6 | 12 | 108, 013 |
| Pipeline | 32 | 10 | 10 | 096, 112 |

All 96 expert runs reconstructed their reference files and passed terminal grading. They supplied 960 action targets, 6,570 assistant tokens and a maximum prefix of 1,603 tokens per epoch. The scripted policy had access to the authored fixes. These successes measure solvability and label integrity. They are excluded from student performance.

The local quantized model trained one LoRA adapter per seed from fresh initialization. The frozen base used NF4 and BF16 compute, with rank 8 and alpha 16 on query and value projections. AdamW used a learning rate of 0.0002, no weight decay and a global gradient norm limit of 1. Each seed made 96 updates. The loss averaged assistant-token cross entropy within each demonstration. End tokens were included and public prompts were masked.

| Seed | Mean loss, first 12 steps | Mean loss, last 12 steps | SFT seconds | Training submissions / 24 | Passes | Mixed groups / 6 | Deadline attempts |
|---|---:|---:|---:|---:|---:|---:|---:|
| 17 | 1.962 | 0.056 | 671.1 | 12 | 1 | 1 | 0 |
| 29 | 1.857 | 0.061 | 676.5 | 7 | 0 | 0 | 0 |
| 43 | 2.058 | 0.084 | 677.4 | 4 | 0 | 0 | 20 |

Loss describes shuffled training examples at different steps. The low final loss coexists with zero transfer solves. All three weight files passed a tensor-by-tensor reload test.

### Why there is no post-RL checkpoint

Each frozen adapter sampled four trajectories on each of six training prompts. The 72 draws ended in 23 changed submissions, 29 action limits and 20 agent deadlines. Of the submissions, 20 mismatched expected behavior, two exited unsuccessfully and one passed. There were no infrastructure nulls. Among the 13 groups completed within the clock, one had both binary rewards. Twelve were uniformly zero. Five more groups were ineligible due to the clock.

`group-17-5-0` solved `pipeline-112`. It repaired the reading identity, the flush condition and the time window. Another draw in the same group changed duplicate checking instead of correcting the identity and failed. The successful sequence exactly matched the expert plan for this prompt. Each individual command occurred in the demonstrations, and seven of the 96 scripts matched nine positions. The full-script holdout limits exact duplication while leaving a strong imitation opportunity.

The first seed therefore had only one useful group. The other seeds had none. Under the two-group threshold the run performed **zero reinforcement steps**. We retained all outputs and did not reroll the timed-out samples. A group-relative advantage is undefined for constant returns. The proposed update would have used a single on-policy step with standardized returns and equal trajectory and group weights. Its optimizer path remains untested on a qualifying live batch.

## 5. Capacity, timing and verification

### Measured on one workstation

The run used one NVIDIA RTX 5060 with 8,151 MiB reported memory, an Intel Core Ultra 5 225F, Windows, Python 3.12.16, PyTorch 2.9.1+cu128, Transformers 4.57.3 and local Docker. The model revision was `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`. No paid service, remote training, package installation or external upload was used for V9. Electricity and hardware cost were not measured.

| Stage | Recorded measurement | How to interpret it |
|---|---|---|
| Expert preparation | 65.4 s from roster claim through input seal | Four CPU workers, 96 scripted applications and label construction. Excludes earlier catalog verification and model checks. |
| Supervised fitting | 2,025.0 s combined, 8.53 optimizer steps/min | 288 steps on one GPU, including save and reload. Peak allocated tensor memory during fitting was about 2,297 MiB. |
| Training sampling | 2,193.6 s of active group time | 18 batches of four. Five slow groups dominate the total. Final grading is outside this clock. |
| Evaluation | 2,237.6 s from evaluation lock to final seal | 169 episodes in 49 batches. Observed throughput was about 272 episodes/hour on this mix. Median active batch time was 30.5 s and nearest-rank p95 was 113.6 s. |
| Training lock through evaluation seal | 6,507.9 s, about 1 h 48 min | Elapsed time against the 24-hour budget. Includes idle intervals. Excludes expert preparation and subsequent audit. |
| Regrade | 33 unique grading keys, 53 matching trial grades | Fresh Docker execution. All 23 training submissions and all 30 evaluation submissions were covered. |

The evaluation spent 1,949.1 seconds in sampling and 247.7 seconds processing tools and workspace actions, about 89% and 11% of active batch time. It recorded 38,428 generated tokens in 2,803 actions and 864 batch checkpoints. Eleven replies hit their response cap. No evaluation episode reached the total token limit or wall deadline. Peak allocated evaluation tensor memory was 3,806 MiB. Allocator reservations, other processes and host-shared GPU memory are outside this tensor measure.

**Separate training bottleneck.** The first 12 sampling groups had a median active time of 22.0 seconds. Five seed-43 groups crossed the 300-second deadline, recording 326.3–441.7 seconds. During one overrun, Windows reported approximately 7.86 GB dedicated and 1.60 GB shared GPU memory for the training process. Memory pressure is a plausible contributor. A causal diagnosis would require a controlled profiling run. The inherited training sampler checks elapsed time between generation calls, so a late call can cross the budget before its result is discarded. Discarded generations lack complete token telemetry. Those 20 attempts are deadline outcomes under the protocol and cannot establish model difficulty. Evaluation ran in a fresh process, retained a separate late-output log and recorded zero late calls.

**Scaling choice.** Keep one quantized base resident, switch small adapters, limit inference to four simultaneous slots and submit independent public tools to at most three CPU threads. Four workers can grade independent programs. Model sampling is the dominant measured cost here. More grader processes alone would leave most of that time untouched. The next throughput experiment should compare fresh sampler processes and smaller packs on development tasks, with peak reserved and shared memory, per-token latency, p95 batch latency and deadline frequency recorded. That experiment would require a new lock. This study has no multi-GPU throughput measurement.

### What the audit establishes

1. Every evaluated ticket regenerated with its frozen task hash. Training and evaluation records matched the configuration, policy and source identities. The local tokenizer reconstructed prefixes, assistant labels, end tokens and masked actions. SQLite integrity and all 1,072 record seals passed.
2. Replay reconstructed submitted files from observable actions. The grader executed each unique submitted program and case panel again in an isolated Docker container. All 53 original submission grades matched on key, exit, reason, binary reward and available case flags. There were zero disagreements and zero missing rechecks. Re-execution establishes reproducibility against the same oracle. A shared oracle error could survive both passes.
3. The historical verifier controls include the starter, complete reference, alternative repairs and defective subsets. V9 additionally used real Docker in a scripted handoff that rejected a starter and accepted a reference repair. Unit tests separately cover malformed evidence, horizons, token caps, grammar and archive integrity. Some tests use synthetic samplers or fake ledgers. The policy outcomes above came from live local Qwen inference.
4. The study used the local editor loop and Docker for execution. Harbor compatibility belongs to the preceding environment work. No new Harbor or Modal run is counted here. The archive includes private solutions and the grader, so it belongs with a trusted reviewer. Serve only the public task view to an agent.

### Reproduce and inspect

The review guide at the archive root contains the data-flow diagram, algorithms, operator commands, resource bounds and evidence map. `specs/004-interactive-training/protocol.md` records the frozen design. The ledger digest is `dcebdc45c2e5229f8a3ca425ccdcbb26cb6e41f54d93ed752ecd29ed9dd71bb1`. Compare the archive digest with the separate receipt before running the offline verifier.

From an unmodified extraction root run `python -E -B -S -m experiments.full_application_rl.v9.bundle --verify`. To inspect the transfer example using Python's standard library, run the following in a separate interpreter from the same root.

```python
import json
import sqlite3

db = sqlite3.connect("file:results/full-application-rl/v9/jobs.sqlite?mode=ro", uri=True)
payload = db.execute("SELECT result FROM runs WHERE name = ?", ("eval-044",)).fetchone()[0]
trial = next(row["trial"] for row in json.loads(payload)["rows"] if row["task"] == "cache-014")
for event in trial["log"]:
    print(event["turn"], event["status"], event["action"])

def load(name):
    data = db.execute("SELECT result FROM runs WHERE name = ?", (name,)).fetchone()
    return json.loads(data[0])

logs = [
    row["trial"]["log"]
    for job in load("eval-lock")["jobs"]
    if job["phase"] == "test" and job["policy"].startswith("sft-")
    for row in load(job["job"])["rows"]
]
invalid = [e for log in logs for e in log if e["status"] == "invalid"]
assert len(logs) == 24 and len(invalid) == 86
assert sum(e["output"] == "no change" for e in invalid) == 59
assert sum(e["output"] == "unknown file" for e in invalid) == 19
assert sum(log[-1]["status"] == "invalid" for log in logs) == 18
assert sum(any(e["status"] == "candidate_exit" for e in log) for log in logs) == 16

winner = load("group-17-5")["group"][0]
assert winner["grade"]["reward"] == 1
commands = [event["action"] for event in winner["log"]]
scripts = [
    [e["action"] for e in load("demo-" + item["id"])["log"]]
    for item in load("roster")["demo"]
]
matches = [sum(a == b for a, b in zip(commands, s, strict=True)) for s in scripts]
assert len(scripts) == 96 and commands not in scripts and matches.count(9) == 7
assert all(any(cmd in script for script in scripts) for cmd in commands)
db.close()
```

The host ran `ruff check --no-cache` and `ruff format --check --no-cache` on the V9 source and tests. All 22 Python files passed. The ML environment passed 109 focused tests in 18.97 seconds, including all 51 CPU grammar checks. The broader repository interpreter passed 843 tests in 320.55 seconds. It skipped the grammar module because PyTorch was unavailable in that interpreter. The two historical protected data tests `tests/test_design.py::test_split` and `tests/test_readiness.py::test_manifest_integrity` were explicitly deselected. The suites overlap. Their counts cannot be added. An initial collection failure from a duplicate module name was fixed by isolating the V9 tests in a package before the passing runs.

## 6. Next decision

Test whether **recovery demonstrations** improve repair accuracy. Keep the terminal reward binary and match model, initialization seeds, target-token exposure, public tools, action limit and sampling settings. Compare the current clean demonstrations with a training set that includes a failed edit, an observable error, a corrected edit, a public retest and a submission. Hold out new issue families and cluster near-duplicate command sequences together before splitting. Use fresh tasks because the current transfer failures informed this recommendation.

Use pass@1 as the primary endpoint and record no-change repetition, recovery after process errors, regressions, changed submissions, null grades and deadline rates separately. Keep a training-only calibration panel to measure how many prompts produce both rewards at four draws. Expand the RL workload only after a fixed pilot finds enough within-task variation and confirms the runtime can honor its budgets. The present evidence supports a failure diagnosis. It does not support a production-readiness claim or a claim of higher accuracy than a competing environment.
