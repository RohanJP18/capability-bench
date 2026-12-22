# Can a verified repair dataset improve Qwen3-1.7B?

Read `results/capability-training/report.md` for results and `specs/002-capability-training/protocol.md` for the frozen question. The ZIP also contains top-level `RESULTS.md` and `slides/`. The two studies have different units of work. V2.1 is a full application with one JSON patch. The learning study is a contextual bandit that gives the model the position of a faulty line.

## Verify the package locally

Extract to a short path and run from the directory containing `CHECKSUMS.json`. Use Python 3.12. No API, GPU, Docker or third-party packages are needed for the first command. The second requires pytest.

```powershell
python -B -m experiments.capability_training.verification.offline
python -B -m pytest -p no:cacheprovider --basetemp "results/capability-training/qa-$([guid]::NewGuid().ToString('N'))" -q tests/capability_training
```

The first command checks the archive inventory against its SHA-256 manifest, regenerates the fixed task inventory, checks 270 control receipts and executes the byte-level mutation challenge. It matches scoring and GRPO exports to 344 SQLite jobs, validates the model and draw roster, rechecks adapter hashes and recalculates paired statistics. It replays the arithmetic without executing candidate programs. Archive integrity is different from an independent rerun. Never import an exported learner submission.

| Location under `results/capability-training/` | Use |
|---|---|
| `evidence/diagnostics.json` and `diagnostic-traces.jsonl` | Full-application prompts, visible responses, usage, failures and Harbor outcomes. Raw job folders remain on the original workstation. |
| `generation/manifest.json` and `controls.json` | IDs, task hashes, split, repair size, fixed counterexamples and independent control outcomes. `generation.tasks()` reconstructs private cases. |
| `generation/docker-controls.json` and `challenge.json` | Digest-bound execution receipts, comparator mutations and a CPU deadline probe. |
| `public/` | Frozen Django maintenance examples, license and provenance. |
| `adapters/` and `weights.json` | Twelve PEFT adapters, each tied to one base revision. The 4 GB-class base is downloaded separately. |
| `study.sqlite`, `grades.sqlite` and `pilot.sqlite` | Authoritative runs, execution cache and diagnostic request ledger. Never treat matching code as an independently sampled answer. |
| `evidence/grpo.json` and `training.jsonl` | Policy parents, group composition, rates, clipped updates, timings, visible decisions and outcomes. |
| `evidence/test.jsonl`, `scored-failures.jsonl` and `unscored.jsonl` | All fresh test draws, reward-zero subset and separate nulls. IDs link back to the task manifest. No use in training. |
| `evidence/analysis.json` and `supplement.json` | Main and stratified results, uncertainty, worst-case bounds and a fresh-fixture challenge. |

## System design

```text
Public V2 starter and ticket                      one JSON patch
         └── Qwen BF16 or paid diagnostic API ──────────┐
                    literal edit validation ◀───────────┘
                 Harbor app → artifact digest → separate verifier → pilot.sqlite

15 handwritten application specifications       Django maintenance patches
         │           │                                   │
    inject bug   independent case oracle            61 archived fixes
         │           └── private expected arrays         │
         ├── three executable controls                   │
         └── split by repository                          │
              │                                          │
    40 synthetic labels ── matched token budget ── 40 public labels
              │                                          │
     synthetic SFT × 3                             public SFT × 3
       ┌──────┴──────┐
  uniform GRPO   adaptive GRPO      10 development tasks → discarded smoke
       └── 3 each ───┘
              │
  12 sealed adapters + fixed base → 40 held-out tasks × 5 draws per policy
              │
  submit one line → disposable Docker → exact JSON match → 1, 0 or null
              │
   study.sqlite + grades.sqlite → provenance check → paired analysis
```

**Worked example.** Stockroom accepts an exact sellout. Deliver three units, then withdraw three. A balance of zero is legal. The starter's `if after <= 0:` rejects the second event. The reference `if after < 0:` and the integer alternative `if after <= -1:` both permit it. A separate oracle removes individual units from a list. The production-style worker tracks counts. They must return the same SKU and warehouse totals after every event.

### What the policy can access

- V2.1 shows all starter files and a ticket, once. It allows multiple literal replacements within existing files. The model has no shell, retries or private feedback. Harbor replays a valid patch using a local agent. The overlay disables networking, the solution is removed from staging, and the artifact digest and trial identity must match. The verifier runs separately. This does not reproduce an interactive terminal assessment.
- V3–V7 show the ticket, public two-module program, target filename and exact faulty line. The student returns one free-form line. An optional complete code fence is stripped. The environment supplies indentation. Each action ends an episode. It is deliberately simpler than fault localization and multi-turn debugging.
- Execution gives the child the repaired files and request array. The expected arrays, evaluation driver, model, keys and host mounts stay outside. The Linux container has networking disabled, read-only root, one CPU, 160 MiB RAM, a small writable tmpfs and no new privileges. Its supervisor can change UID and GID. The child runs as 65534 with resource limits. CPU soft/hard limits are 2/3 seconds, wall timeout is 4 seconds and output is capped at 128 KiB. The launcher has a 55-second deadline. An ambiguous kill stays unscored. A disposable local container is insufficient evidence of hostile multi-tenant isolation.
- Failure to finish by the 48-token generation limit is null under the preregistration. A completed but malformed or crashing program earns zero. Strict output comparison distinguishes integers, floats and booleans and rejects duplicate keys. This can reject numerically equivalent implementations when a ticket leaves types implicit.

### Why these resource choices

| Component | Work and bottleneck | Implementation and measured context |
|---|---|---|
| Generation | For K variants of source size B and serialized cases S, O(K(B+S)) plus oracle work per repo. Fixtures are copied into memory. | Domain-specific oracles favor simplicity over scale. See `generation/README.md` for cost by family. More fixture draws expand coverage within the same tasks. They do not create new independent repositories. |
| Execution | U distinct candidate programs, W parallel slots. Wall time tracks roughly the sum of per-container times divided by W plus the slowest tail. Key hashing scans task bytes. | Five CPU slots, blocks of ten futures, one writer. On a Core Ultra 5 225F the 270-control run took 47.75 s, 5.65 controls/s. Median 844 ms and p95 969 ms per launcher. Persistent workers would lower startup overhead and complicate isolation. |
| Scheduling | With N training tasks, one exponential draw per weight and a sort take O(N log N) time and O(N) extra space per round. History is bounded by this experiment's 1,152 draws. | Adaptive weights use only the last eight scored outcomes per task. A bounded heap would reduce the sort to O(N log 8) for a much larger catalog. Selection never sees held-out outcomes. |
| Optimization | The frozen NF4 base fits one RTX 5060. Each update processes microbatches of two. Attention work grows quadratically with padded length. The vocabulary projection runs only at labeled positions. | 1,605,632 trainable LoRA parameters. Supervised width 448 and batch 8. Peak Torch allocation 4.02 GB during SFT. Measured training times exclude initial model loading. Memory figures exclude non-Torch allocations. |
| Ledger and analysis | Storage grows with sampled tokens plus execution receipts. A single SQLite writer and one GPU are throughput limits. Bootstrap and exact sign enumeration operate on eight repository differences. | SQLite WAL and unique job claims prevent duplicate submissions. An interrupted claim is retained and blocks automatic resampling. There is no multi-node scheduler or automatic mid-optimizer recovery. See `evaluation/STATISTICS.md` for estimands and computational cost. |

### Learning and inference details

The supervised loss is token cross-entropy on seeded response masks. Each example retains at least one supervised token. The longer side of each paired update loses randomly selected labels until counts match. All context tokens still condition the model. This controls optimizer steps and supervised token count. The domains, context lengths, target distributions and label density differ.

Both GRPO branches use the exact same synthetic SFT parent for a given seed. Temperature is 0.8. Within a four-sample group the advantage is (reward minus mean) divided by population standard deviation. Flat groups give zero and an all-flat round skips optimization. Each update averages the signed clipped objective over tokens per sequence and then all 32 sampled sequences. Incomplete groups would contribute zero under that denominator. None occurred in training. Teacher-forced likelihoods recomputed before the first update must agree. This tests internal consistency, without recording per-token generation logits. Two passes use the original log probabilities, ratio clipping at 0.8 and 1.2 and no reference KL penalty. The matched random schedules induce dependence between arms.

## Reproduction boundaries

1. The portable checker above is the quickest entry point. `specs/002-capability-training/plan.md` documents chronology. `execution.py`, `training/experiment.py`, `training/rl.py` and `evaluation/run.py` are pinned in successive freezes. Preserve byte-level line endings.
2. For a new local run use a fresh extracted copy, Windows Python 3.12 with an NVIDIA GPU, CUDA-compatible driver and Docker Desktop Linux engine. The pinned Python image must be present locally. Install the separate ML and Harbor environments from `experiments/capability_training/requirements-win.txt` and `results/coding-rl-v2/harbor-tools/requirements-windows.txt`. The Torch CUDA wheel uses the PyTorch cu128 index. The Harbor runner expects `results/coding-rl-v2/harbor-tools/.venv/Scripts/harbor.exe`.
3. Download the pinned public snapshot with `python -B -m experiments.capability_training.fetch`. The downloader fails on repository revision drift. The snapshot must match `weights.json`. Probe and training use local safetensors. To use an adapter, instantiate `training.compute.initialize()` and call `training.experiment.load(model, db, arm, seed)` inside `with Study() as db`. Adapter paths are relative to the project. Keep the Apache 2.0 model license and the Django BSD license with derivatives.
4. To reproduce the learning runs in a **separate workspace**, use the included `replay.py` staging command below. It copies only required inputs, preserving the diagnostic gate and measured development evidence. It creates fresh student and grader databases, then runs the three stages locally. This does not call the paid provider or repeat Harbor diagnostics. Local kernel versions can affect sampled tokens. Reproducibility of archived analysis and bitwise reproducibility of new GPU training are different properties.

```powershell
python -B -m experiments.capability_training.replay --stage results/capability-training/replica
Set-Location results/capability-training/replica
python -B -m experiments.capability_training.fetch
python -B -m experiments.capability_training.verification.audit
python -B -m experiments.capability_training.training.experiment
python -B -m experiments.capability_training.training.rl
python -B -m experiments.capability_training.evaluation.run
python -B -m experiments.capability_training.evaluation.evidence --supplement
```

Each stage stops on an inconsistent upstream record. Do not rerun the audit over the original evidence. Keep the original copy immutable. A fresh attempt changes timing and grade evidence even when rewards are unchanged. The supplied diagnostic traces contain provider output and identifiers for private review. Redistribution, third-party model training and commercial use require separate rights review.

## Repeat executable grading without a model

From a fresh extraction with the pinned image already present and Docker Desktop running, use `python -B -m experiments.capability_training.verification.regrade`. It starts with an empty cache in a new `results/capability-training/audit-executions/` directory, checks each distinct scored task and line once, and verifies both reward and reason against the original test traces. The shipped audit is in `evidence/replay-grades.json`. Seven distinct invalid formats require no Docker execution. To review specific failed submissions and inspect coverage before reading the full traces, use `evidence/failures.md`.
