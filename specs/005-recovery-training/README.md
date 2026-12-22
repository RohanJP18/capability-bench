# Learning to recover from failed repairs

The private review archive includes `RESULTS.md`, the [frozen protocol](specs/005-recovery-training/protocol.md), a searchable presentation and an editable PowerPoint in `results/full-application-rl/v10/deck/output/`. Use the protocol to interpret the measurements. The report distinguishes the business outcome of a completed repair from successful use of tools.

## Review the study without a GPU

Compare the ZIP's SHA-256 with the delivery receipt before running its code. Extract to a new directory on a short Windows path. Keep other files, including editor backups, outside the extraction. Use CPython 3.12 from that root.

```powershell
python -E -B -S -m experiments.full_application_rl.v10.bundle --verify
```

The standard-library verifier checks the inventory, byte digests and adapter identities. It reads both SQLite snapshots, verifies result seals and reconstructs the controls, training assignments, evaluation schedule, commands, workspace changes, grade references, recheck comparisons and aggregate tables. It compares the new exports to the archived bytes. It does not launch containers, load model weights or resample outputs. An unsigned checksum manifest detects accidental changes but cannot authenticate the publisher.

The original host also ran the privileged checks requiring Docker and the local base model. The `audit --local` stage verifies file hashes and applies the tokenizer and chat template to the recorded observations and answers. The `regrade` stage separately runs each distinct submitted solution and case panel in a fresh container. The same grader is used in both passes. Agreement is evidence of repeatability. Independent expected-output algorithms, control programs and mutations address separate questions about correctness.

**Do not mount this archive inside an agent sandbox.** It includes the private implementations, prompts used for supervised learning, expected answers, candidate programs, test cases, model adapters and traces.

## Study design

```text
     Training only                                         Evaluation only
  96 admitted V8 tasks                            12 parcel + 12 quota tasks
          |                                                    |
  Fix order and target IDs                       Independent oracle + second seed
          |                                                    |
    +-----+----------------+                        Nine program controls per panel
    |                      |                                    |
  Inspect a diff       Try a failed edit                       |
    |                      |                                    |
  Identical supervised read / repair / retest / submit          |
    |                      |                                    |
  Clean LoRA           Recovery LoRA                   Seal public starter views
  seeds 17,29,43       seeds 17,29,43                           |
    |                      |                                    |
    +----------------------+----------------------------+-------+
                                                       |
                                   6 policies × 24 issues × 2 start states
                                                       |
                                  Fresh copy         Same public failure
                                         \              /
                                      24 learner actions
                                               |
                                      Explicit submission
                                               |
                                     Docker + private cases
                                               |
                                   Binary grade or missing
                                               |
                              SQLite → paired analysis → audit
```

The same three policy seeds see the same expert goals and target order in both arms. The intervention changes what the model observes before the final corrective read. Added trace events receive no direct prediction loss. The training examples differ in context length, even though the target IDs and total supervised tokens match. This controls supervision while retaining information in each failure message.

### Worked example

A student sees the public contents of `worker.py`. A recorded edit appends a closing parenthesis to an otherwise complete statement. A public test then shows a Python syntax error. In the standardized challenge every model receives the same three earlier events on that ticket. It can inspect the file, repair the line, run the public example and address the original application defects. It still has all 24 learner actions. The setup does not include a private solution.

A successful `test` after that error counts as **process restoration** even if the printed result is wrong. For a complete repair the policy must explicitly submit and pass every private case. Editing the same line to its existing text returns `no change` and consumes an action. The line editor preserves indentation. The full-file write tool can also change indentation. The test command shows example output to the learner. The grader keeps the full expected panel on the host.

### Two applications

- **Parcel routing.** Every shipment competes for capacity on scheduled legs. The worker indexes departures by hub and searches journeys with at most three legs. A separate oracle enumerates chronological leg combinations. The policies vary parcel ordering, transfer time and priority among price, arrival and number of legs. Tests cover reordered inputs, clock shifts, exact fits and competing reservations.
- **Quota allocation.** Teams share daily compute slots and carry forward a limited number of unused credits. The worker updates live balances. The reference recomputes allocation from accepted jobs. The policies vary queue order, the rate for GPU work and the rollover cap. Tests cover reordered inputs and conservation of credits and slots.

Each variant has eleven application files and three single-line defects in different modules. There are 24 configurations and two code families. A repeated family is a meaningful source of dependence. The numbers of configurations, fault profiles and independent codebases answer different questions.

## Verifier checks

Mask 0 uses the complete reference. Mask 7 leaves all three faults in place. Masks 1 through 6 retain one or two faults. Mask 8 uses three alternate repairs. Each primary and secondary fixture panel must accept masks 0 and 8, reject masks 1–7, expose each individual fault separately, contain a joint case with behavior distinct from all singletons, and surface a starter failure on the public case. Each truth table is checked with both grouped authored controls and individual student-runtime executions. Equality uses strict JSON types and order. In particular, the inherited wire contract distinguishes an integer from a numerically equal floating-point value. The parcel ticket describes nonnegative fees without spelling out this encoding rule, a limitation of the workload.

`quality.py` checks public, reference, starter and rule identities against previous families. These hashes detect exact duplicates. They cannot exclude every equivalent implementation. `independent.compare` tests whether the evidence exposes deliberately faulty scoring rules. `validation.wire` separately checks malformed and ambiguous encodings. The two mutant suites overlap.

## Runtime and scaling

The software uses the existing offline Qwen runtime with NF4 weights, BF16 compute, rank-8 LoRA, SDPA and gradient checkpointing. The local Docker runner pulls no image during the experiment. It uses the pinned Python image, no network or host mounts, a read-only root, a 12 MiB temporary filesystem, one CPU, 256 MiB memory and a 24-PID ceiling per container. The child runs under UID/GID 65534. Credentials and expected output stay outside. Docker shares the Linux VM's kernel. No hostile multi-tenant security guarantee is claimed.

| Component | Algorithm and scaling | Limiting resource and chosen tradeoff |
|---|---|---|
| Training selection | For N bounded-size candidates, generation and hashing plus O(N log N) ordering and O(N) task storage. Each base script has six possible repair orders. | Ordering raises sequence diversity. The number of underlying defects is unchanged. Inspect unique profiles before expanding N. |
| Parcel rules | P parcels, L scheduled legs. At most three legs per route yield O(P log P + L log L + PL³) worst-case time and O(P + L) auxiliary space. | The index skips many impossible links. Dense timetables still create many choices. Unbounded route length would invalidate the bound. |
| Quota rules | A accounts, J jobs per day, bounded ID lengths and expected constant map operations. Worker O(A + J log(J+1)) per day, reference O(A + J² + AJ). Both use O(A + J) auxiliary storage excluding output. | The slower reference trades speed for an independent calculation. |
| Admission | Two independent fixture panels and nine controls per variant. At most four active workers, eight outstanding assignments and one writer. | Runtime startup dominates short commands. Docker isolates applications. A new fixture seed does not create a new independent application. |
| Fitting | Five two-action passes per trajectory step, 96 steps per adapter. Dense attention work scales quadratically in prefix length at fixed model size. | Smaller microbatches and recomputed activations reduce peak tensor memory. The optimizer steps only after all ten labels contribute. Separate processes retire allocator state. |
| Sampling | At most four live slots share a GPU call, sorted into packs by remaining response capacity. At most three public tool transitions execute concurrently. KV cache grows with active context. | Long replies hold other slots in their batch. Fixed membership controls that source of variation across policies at the start. Later termination can change pack composition. |
| Storage and replay | Total serialized evidence V requires O(V) storage and I/O per full scan. Replay also rebuilds workspace hashes. Six fixed process blocks check previous completed work. | Rechecking every prefix would become quadratic in the number of blocks if this were extended to many policies. Larger runs should use verified block receipts. SQLite is suited to this local single-writer study. |
| Estimation | N distinct issues and S paired seeds require O(NS) indexing. B stratified bootstrap draws cost O(BN) after aggregating each issue across seeds. | Resampling whole issues avoids counting seeds as fresh tasks. Two families do not support estimating across-repository uncertainty. |

## Operating procedure

These are stage commands for an already provisioned research checkout with a new, authorized study directory. Use the offline verification command above for normal review. Preserve the original result tree. The ZIP intentionally excludes the large base model files, Docker image, Python environments and raw temporary folders.

```powershell
$python = "results/capability-training/v/Scripts/python.exe"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:HF_DATASETS_OFFLINE = "1"
$env:WANDB_DISABLED = "true"
$env:TOKENIZERS_PARALLELISM = "false"
$env:PYTORCH_ALLOC_CONF = "expandable_segments:True"
$env:DOCKER_HOST = "npipe:////./pipe/docker_engine_linux"
foreach ($stage in @("prepare","validate","profile","train","evaluate","regrade")) {
    & $python -B -u -m experiments.full_application_rl.v10 $stage
    if ($LASTEXITCODE) { throw "Stopped at $stage" }
}
& $python -B -u -m experiments.full_application_rl.v10 audit --local
```

The local configuration also disables Hub telemetry. The pinned packages and model metadata are in `experiments/capability_training/requirements-win.txt` and `results/capability-training/weights.json`. The runner uses a 4,096-token input cap, plus up to 170 response tokens. A response without EOS consumes tokens but cannot execute. The batch clock includes public tools and excludes setup, model loading and private grading. Late responses are logged separately and never committed to the workspace. A successfully started tool can finish after the clock expires. The next action then cannot start.

Interrupted policy jobs are preserved. The runner checks the sequence of completed jobs and its journal before resuming at a fresh batch. A partial claim or orphaned action receipt stops sampling. The operator must preserve that evidence. Never replace a failed draw or add samples to improve an observed score.

## Reading the evidence

All paths are relative to `results/full-application-rl/v10/`.

| File | What to inspect |
|---|---|
| `inputs.json`, `clean.jsonl`, `recovery.jsonl` | Data fingerprints and each public prefix with its target token sequence |
| `training-lock.json`, `adapters/` | Frozen source and hyperparameters, exact schedule, adapter configurations and weights |
| `admission/jobs.sqlite` | Authored wires, student-runtime verdicts, mutation tests and final admission record |
| `evaluation-lock.json` | Frozen task, prefix and model identities, random seeds and job order |
| `jobs.sqlite` | Authoritative training, setup, evaluation, tick and regrade receipts |
| `outcomes.jsonl` | One record per issued evaluation. `diff_supplied` uses the model's starting files. `diff_starter` uses the original unmodified starter. |
| `analysis.json` | `study.fresh` and `study.challenge` contain separate paired results, seed-level breakdowns and bootstrap summaries. |
| `rechecks.json` | Unique grading keys, matched submissions, disagreements and missing rechecks |
| `checks.txt`, `regression.txt` | Focused and broader test outputs with overlapping test populations |

For more detail see `specs/005-recovery-training/plan.md` and `tasks.md`. The host generates the archive only after both writers have stopped and the report and presentation are ready.
