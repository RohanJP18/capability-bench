# Coding repair with verifiable rewards

**Release 1 · Single-host research environment · 19 December 2026**

A coding environment is useful when successful repairs earn credit and failed repairs expose a specific defect. This release has two generated Python task families, a deterministic edit-selection environment, a separate Docker path for complete programs and an offline learning experiment. It runs on one machine. The release includes the evidence needed to reproduce the recorded scores.

## Start here

Use CPython 3.12.16, the version used for release. The runtime uses only the Python standard library. Run from the root of the extracted package with Python 3.12 on PATH. The commands below do not call a model or read an API key.

```powershell
python -B -m experiments.verify_coding_rl
python -B -m experiments.verify_coding_rl --full
python -B -m experiments.coding_rl.runner validate --count 1000 --workers 4 --out results/my-audit
python -B -m experiments.coding_rl.runner benchmark --count 240 --out results/my-profile
python -B -m experiments.coding_rl.learning --out results/my-policy
python -B -m experiments.coding_rl.evidence sample --out results/my-policy
```

The quick check verifies the release hashes when present, regenerates 12 assignments, runs the grader mutations and regrades all saved edit decisions. The full check also regenerates all 10,000 assignments and reconstructs all 28,800 training rewards and policy updates. Add `--docker` to run all 24 model-written programs inside the configured Docker sandbox. Use an isolated machine for untrusted code. The release contains model output as inert JSON. Do not execute it on the host.

For the tests, use pytest 8.4.2. Ruff 0.17.7 was used for lint and formatting. The optional Docker tests need a Linux daemon and the pinned Python image. See `experiments/coding_rl/sandbox/README.md` for the tested Windows named pipe, hardening checks and image. Pull the image on the intended machine only if needed. The worker runner will never pull it automatically.

```powershell
python -B -m pytest -q -p no:cacheprovider tests
docker pull python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
python -B -m experiments.verify_coding_rl --full --docker
```

Keep the original archive intact. Use fresh output paths for new experiments. `SHA256.json` identifies release bytes and detects accidental changes. It does not authenticate the publisher. The original live databases and credentials stay with the operator. The portable package includes filtered observable responses and cost records, plus the offline training database.

## What changed from two hand-built tasks

The original tasks had generated inputs and fixed programs. This project generates a broken worker, instructions, an example, candidate edits and private cases for each new assignment. In the rack family, jobs occupy consecutive ticks in either a home or mirrored slot. In billing, the solver reconstructs the latest visible credit revisions and allocates integer cents across service days. Six rule switches vary the billing policy. These are bounded variants inspired by the earlier tasks.

```text
seed + split + family + defect count
    │
    ├── public rules, Python starter, example, four proposed edits
    │         └── one policy decision, a subset of those edits
    │                           └── rebuild from trusted templates ─┐
    ├── public rules, Python starter, example with no edits        │
    │         └── one submitted program in a fresh container ─────┤
    │                                                            ▼
    └── private requests and oracle ──> trusted semantic grader <─ replies
                                                 │
                           success 1 / candidate failure 0 / unscored
                                                 │
                              SQLite ledger → JSONL evidence → analysis
```

### Agent contract

```python
from experiments.coding_rl.contracts import Job
from experiments.coding_rl.environment import RepairEnv

env = RepairEnv()
observation = env.reset(Job("rack", 2, "development", 0))
result = env.step({"apply": [0, 2]})
print(result.reward, result.reason)
```

The caller serializes the observation across the policy boundary. Never give an untrusted process access to the environment object, grader or repository. Every call to `reset` creates a new task state. Four edits give 16 possible subsets. A policy may apply none or all. A valid answer receives 1 only if every hidden request passes. Candidate mistakes, including malformed actions, receive 0. An infrastructure or grader failure truncates the episode with a null reward. A second action without a reset fails.

This is a one-decision contextual bandit. It supplies no terminal, tools or intermediate feedback to the model. For full-source operation, pass the program string to `env.submit_source` with an approved image digest. Use `experiments.coding_rl_diagnosis.wire_message(observation)` to expose the actual input and output lines without the edit choices. The trusted parent sends only source and hidden requests to the disposable container. The program sees its batch and can correlate requests. Expected answers and reward computation remain outside. This separation is unsuitable for mutually hostile tenants without further hardening and review.

## Release evidence

| Gate | Result | Evidence inside results |
|---|---|---|
| Generator validity | 10,000 of 10,000 assignments admitted, 90,000 request occurrences | coding-rl-scale/validation.json and audit.jsonl |
| Repair uniqueness | Exactly one accepted subset out of 16 on each assignment, 160,000 decisions checked | Each audit row contains the passing subset and gate results |
| Oracle comparison | 60,000 cross-checks across the two families, no recorded disagreement | coding-rl-scale/audit.jsonl |
| Grader sensitivity | All 9 rack and 8 billing mutants rejected by independent fixtures | coding-rl-scale/validation.json and family tests |
| Alternate solutions | 40,885 alternate rack schedules accepted, 5,000 billing tasks checked with the alternate implementation | Counts include repeated controls |
| Tiny domain | 504 two-job rack problems and 14,112 candidate schedules | tests/test_coding_rl_rack.py |
| Reproduction | Same manifest across 12 timing runs, one authoritative ledger per run | coding-rl-release/benchmark.json |
| Sandbox | Reference programs passed and unchanged starters failed for both families. Identity, resource checks and timeout tested | coding-rl-docker/proof.json and sandbox tests |
| Target-model calibration | Only 8 of 59 complete tasks had both outcomes at temperature 0.8 | coding-rl-live/replayed.json |
| Local policy learning | Validation-selected checkpoint gave 348 mixed groups of 360 in fresh sampling | coding-rl-learn-release/sampled.json |

The 1,000-assignment validation set is a prefix of the 10,000. Never add these counts. Request counts refer to executions or checks, including repeated controls. They do not count distinct real-world problem types. The marker `level` denotes the number of repairs needed and is never included in the policy prompt.

### How the verifiers were checked

For rack scheduling, the oracle uses a breadth-first search of occupied slot-time bitsets. Equal occupancy at the same job depth gives equal legal futures. A separate checker replays positive answers one tick at a time. A null answer requires oracle infeasibility. The audit independently enumerates small placement combinations on six of the twelve requests per task. It accepts alternate feasible schedules. Example with three slots and jobs `[[1,2,2,0],[1,1,1,0],[2,2,1,2]]`, both `[[1,0],[1,2],[2,2]]` and its reflection `[[1,2],[1,0],[2,0]]` work. Putting the third job in slot zero in the first plan double-books tick two.

For billing, the primary oracle chooses the last visible revision by key and computes amounts using integer interval overlap. The second implementation eliminates dominated revisions pairwise and expands daily allocations. All six requests in each billing bundle are compared. For example, seven cents over three days with the earliest day receiving the extra cent pays 3, 2, 2. The latest-day rule pays 2, 2, 3. An incorrect tie-break or one-cent tolerance can change the score.

The mutation suites change grader logic itself, including overlapping reservations, invalid timestamps, false infeasibility, incorrect tie handling, lost queries and one-cent tolerance. Named fixtures must reject those mutants. Finite mutation coverage cannot prove arbitrary implementations correct. A passing mask is unique within the four offered edits. Other valid programs and many valid schedules can still pass. See each family README for boundaries and implementation details.

## What the real model did

All live requests used `gpt-4.1-mini`, resolved to `gpt-4.1-mini-2025-04-14`, through Chat Completions. Each request had fresh messages, no shared context and no automatic retries. The model returned JSON. No training of the API model took place. Edit selection used a 128-token completion limit. Program generation used 2,048. The prompt contents, orders and configurations are in the corresponding manifests.

| Condition | Scope | Observed result |
|---|---|---|
| Edit pilot, temperature 0.8 | 12 tasks × 4 | 14/48 passed. One mixed group |
| Primary edit evaluation, temperature 0.8 | 59 complete groups × 6 | 133/354 passed, pass@1 37.6%, pass@6 45.8% |
| Rack subset | 30 complete groups × 6 | 96/180 passed, 7 mixed groups |
| Billing subset | 29 complete groups × 6 | 37/174 passed, 1 mixed group |
| Temperature 1.3, exploratory | 59 matched groups × 6 | 128/354 passed, 9 mixed groups |
| Complete programs, original example | 12 pilot assignments, one attempt each | 7/12 passed, four program failures and one incorrect answer |
| Complete programs, separate stdin and stdout | Same 12 assignments, new samples | 11/12 passed, one incorrect answer |

A session interruption left one request with an unknown outcome. Its identity was matched to the saved prefix. The full reservation was retained and the request was never repeated. The group lost one of six responses. Its five scored answers are excluded from the primary complete-group analysis, giving 138/359 when all scored primary attempts are included. The 95% percentile bootstrap interval for pass@1 was 26.3% to 49.4%, resampling whole assignments 2,000 times in execution order. Small groups and repeated templates limit inference. Pass@6 here is the fraction of complete groups with at least one success.

The aggregate pass rate masked an important failure. On the primary run, 32 tasks always failed, 19 always passed, and only eight produced both outcomes. For group-relative methods with binary rewards, a constant group provides zero within-group reward advantage. The observed 13.6% mixed fraction is therefore a warning about this model and task distribution. See [DAPO, section 3.2](https://arxiv.org/abs/2503.14476).

The temperature follow-up kept the same tasks and content. Among matched pairs, four gained variation and three lost it. The difference was +1.7 percentage points with a paired bootstrap interval of −6.8 to +10.2. All 60 follow-up groups scored 134/360. This follow-up used three simultaneous senders in a later time window, compared with a serial primary run. It gives no clear evidence for increasing the temperature.

### The most informative failure

The first worked example displayed the input and answer together. The actual worker receives a raw JSON request. Four generated programs indexed a nonexistent `request` field. In a post hoc Docker check, removing just that lookup at the call to `solve` made three of the four pass. The fourth also attempted to read the wrapper when printing. The original scores remain intact. See `coding-rl-source/diagnosis.json`.

The revised prompt shows stdin and stdout separately. New programs on the same 12 tasks passed 11 times and none crashed. These are development observations from the same assignments with new stochastic outputs. The observed change cannot isolate a causal effect or establish generalization. The program pilots and edit-selection runs have different action spaces and token limits.

## Local RL experiment

The local policy has four independent Bernoulli choices per assignment. Its logit features encode edit text with normalized variable names and selected rule phrases from the public prompt. The policy sees neither the number of faults nor a target mask. It learns with REINFORCE using a leave-one-out baseline. For a sampled group of eight, the advantage of action i is its binary reward minus the mean reward of the other seven. The gradient averages each advantage times the action bit minus its predicted probability. The learning rate is 0.65.

Three policy seeds each saw 1,200 distinct training assignments with eight draws per assignment. The same 120 validation and 120 test assignments were reused across seeds. We evaluated six checkpoints and selected the checkpoint with highest **expected mixed-group fraction on validation**. All three chose step 600. The last step was 1,200. Separate seeds and duplicate checks prevent exact prompt and lineage reuse within this experiment. Its hand-designed features and rules recur across splits. This measures interpolation on fresh instances within two families.

| Policy | Exact test pass probability | Observed test passes | Observed mixed groups of eight |
|---|---:|---:|---:|
| Initial | 6.25% | 176/2,880 | 143/360 |
| Selected at 600 | 52.92% | 1,508/2,880 | 348/360 |
| Final at 1,200 | 86.70% | 2,485/2,880 | 254/360 |

Exhaustive testing identifies one valid action per assignment. Multiplying the policy probabilities of its four decisions gives exact success probability p. The probability of observing both rewards in G independent draws is `1 − p^G − (1 − p)^G`. With G = 8 the selected checkpoint averaged 97.39% expected mixed groups and 96.67% sampled. These test draws share random numbers across checkpoints to support paired checks. The 360 groups represent 120 tasks × three seeds. More variation supports learning. Higher pass probability measures success. These different aims select different checkpoints. A uniform mask has success probability 1/16. A uniformly random single edit averages 1/12 on the balanced level mixture. The observed learning improvement does not establish transfer to unrestricted code writing.

## Scale and cost

On Windows with 10 logical CPUs, Python 3.12.16 and the same 240 assignment IDs at every setting, median rates across three runs were as follows. The clock includes process creation, validation and result collection. Background verification was active. No API or Docker throughput is implied.

| Worker processes | Fully checked tasks/s | Speedup | Median within-run p95 processing latency |
|---:|---:|---:|---:|
| 1 | 105.6 | 1.00× | 15.4 ms |
| 2 | 173.7 | 1.65× | 15.7 ms |
| 4 | 298.1 | 2.82× | 15.9 ms |
| 8 | 390.7 | 3.70× | 23.0 ms |

The separate 10,000-task sweep took 15.53 s with eight processes, including validation and database work. Longer batches amortize process startup. A separate 50-task single-process tracemalloc sample peaked at 1,190,202 bytes in tracked Python allocations. That number excludes native and child process memory and is not a service capacity guarantee.

* Generation and verification are CPU work. The process pool permits at most twice the worker count in outstanding futures. Ordered collection is deterministic but can wait for a slow early job. SQLite uses one writer, WAL and batches of 32 for the offline job ledger. Each logical request is reserved durably before transmission. The report, deduplication indexes and payload archive still use O(N) space for N assignments. Multi-host execution needs a different coordination layer.
* For J rack jobs, H ticks, W slots, S states in the largest layer, and A placements per job, search visits at most O(JSA) transitions. Stored paths add up to O(J) time per new state and O(SJ) path memory, plus occupancy bitsets of WH bits. The number of states can grow exponentially. Caps of six jobs, eight ticks and five slots limit exposure. Replay is linear in occupied ticks. Independent enumeration can take A to the power J on tiny cases.
* For Q billing queries, R revisions and K live keys, the primary oracle takes expected O(QR) time and O(K) scratch space using hash tables. The independent small-case implementation can require O(Q(R² + RD)) work for D service days. Input bounds keep that comparison affordable. Testing every subset is exponential in the edit count. The production contract here fixes it at four.
* Each code submission gets its own Linux container with one CPU, 256 MiB RAM, 32 processes, no host mounts or external network, read-only root, user 65534, dropped capabilities and a ten-second worker deadline. The grader only receives bounded replies. Docker create and teardown have separate limits. A shared kernel, malicious submissions and lost-daemon cleanup still require operational safeguards.

The 791 scored model calls used an estimated **$0.24581** at the [standard GPT-4.1 mini rates](https://developers.openai.com/api/docs/models/gpt-4.1-mini) of $0.40 per million input and $1.60 per million output tokens. All inputs were charged at the full rate in this estimate. A separate $0.43 provision covers the interrupted request. The conservative combined amount is $0.67581 against the authorized $40 budget. Only the provider's invoice can settle actual charges. No automatic API actions run on import, replay or testing.

## Release decision

Use this release for single-host experiments, grader regression tests and curriculum development. The local checkpoint meets the proposed 20–80% pass band on 99.4% of task-seed combinations. The API policy rarely had mixed rewards. Keep the target-model question open. Training a richer policy requires new training data, an untouched test split and a separate budget. Do not optimize on the existing confirmation set.

Before a shared production rollout, verify independent capacity and cost limits across concurrent campaigns, worker isolation under hostile inputs, host-loss cleanup, multi-host scheduling and restore procedures. The current stores protect the recorded serial campaign and bounded follow-ups. They are not a general shared billing service. The container's 70-second host-loss watchdog was not tested by killing its host. Additional task families and held-out bug grammars are needed before claiming out-of-template generalization.
