# Application Repair V8

A local environment for text agents that repair stateful Python applications. It includes a generator, an interactive workspace, binary grading, a frozen evaluation and an offline audit. The research question is whether a policy can locate and repair defects across several files after seeing only an issue and a directory listing.

Start with `RESULTS.md` at the archive root. The quantitative record is `results/full-application-rl/analysis.json`. The archive contains private grading data. Only give the policy its public observation and subsequent tool responses.

## Verify before running an agent

Extract to a short path on Windows. From the extracted root, use CPython 3.12. The following checks use the standard library. They do not start Docker or load the neural network.

```powershell
python -B -m experiments.full_application_rl.release
python -B -m experiments.full_application_rl.cli show scheduling 7
```

The first command checks the SHA-256 inventory, SQLite integrity, result seals, catalog regeneration, second-seed joins, oracle invariants, student control records, public splits, scripted trajectories, file transitions, action order, grade identities and all published aggregates. In the working repository use `cli verify` in place of `release` when the root lacks the archive manifest.

These checks detect accidental changes. The manifest is unsigned. Check the ZIP digest against the separate delivery record before trusting the code. The offline verifier consumes the archived tool observations, so it cannot independently regenerate language model responses, infer missing timing, or attest to the original machine. The original host's `cli analyze` additionally reads Harbor's trial records and tokenizes each public prompt and response using the pinned Qwen files. The archive excludes raw Docker profiles, raw Harbor job directories, the large base weights and Python environments.

The revised Docker grader persists digests, verdicts and case flags. The offline pass checks these against the sealed task and submission. It cannot reparse historical stdout because the Docker grader discards that output. The execution path records actions that reached the environment. A generation crossing the batch deadline can be discarded before it becomes an action. Reported token totals cover only logged actions. Each full panel includes the example as its first request.

`evidence/failure-modes.jsonl` is the final post hoc trace index. It links attempted commands, repeated public answers, per-response token caps and batch time to each failure. Example matches use parsed JSON, so pretty-printed and compact forms are treated equivalently. This diagnostic has no effect on any grade.

## Run one episode

The launchers target Docker Desktop for Windows, Linux containers, `npipe:////./pipe/docker_engine_linux` and the per-user Docker Desktop binary path. The image must already be local. The executor forbids pulls.

```powershell
docker image inspect python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
python -B -m experiments.full_application_rl.cli play scheduling 7
```

Type `read worker.py`, `test`, `find LAG`, `read handoff.py`, edit a numbered line, inspect `diff` and finish with `submit`. Use a JSON string for a multiline `write` command in the terminal. Each command consumes one turn. The public test displays output and the documented example. A zero process exit only means the program ran.

The following is a minimal host integration. The policy should run across a text boundary, outside the evaluator process.

```python
from experiments.full_application_rl.env import ApplicationEnv

env = ApplicationEnv(split="train")
try:
    obs, metadata = env.reset("scheduling", 7, seed=17)
    for action in ("read worker.py", "test", "diff", "submit"):
        obs, reward, terminated, truncated, info = env.step(action)
        if terminated or truncated:
            print(reward, info["reason"])
            break
finally:
    env.close()
```

`reset` checks the split and private version and discards previous state. The index fixes the issue. The seed labels the policy rollout and does not resample the issue. The controller keeps the conversation. Supply `generated` to `step` to record model tokens. It defaults to zero for human interaction. Model integrations must enforce tokenizer limits and mask non-EOS text at the response cap. The frozen GPU driver in `policy.py` does this directly against the same underlying `core.Episode`. The convenience API was tested separately. It never returns per-case outcomes.

### Decision process

```text
   host only                                        model observations
   ┌────────────────────┐         reset          ┌──────────────────────────┐
   │ family, index, seed├───────────────────────►│ issue, files, commands   │
   └─────────┬──────────┘                        └────────────┬─────────────┘
             │                                               │ one command
             │                                    ┌──────────▼──────────┐
             │         ┌──── read, find, diff ───►│ versioned workspace │
             │         │     edit, write          └────┬─────────┬──────┘
             │         │                   test / run  │         │ submit
             │         │        ┌──────────────────────▼──┐      │
             │         └────────┤ disposable Docker tool │      │ frozen files
             │      public text └─────────────────────────┘      │
   ┌─────────▼──────────┐       ┌─────────────────────────┐      │
   │ private input panel├──────►│ fresh grading container │◄─────┘
   │ expected responses │       └───────────┬─────────────┘
   └──────────┬─────────┘                   │ candidate JSONL
              └────────► strict host comparator ──► reward and sealed receipt
```

The task is partially observable. The policy sees the issue and filenames, then observations from prior actions. It does not receive automatic retrieval, a list of injected faults, private outputs or a shaping score. The public shell runs inside a disposable copy. Only `edit` and `write` persist changes to existing Python files. The policy cannot add dependencies, open a network connection or rewrite the harness via a workspace edit. This interface covers modular JSONL workers. It is narrower than general terminal access to a production repository.

A completed correct submission earns 1. A mismatch, candidate error, program deadline or failure to submit earns 0. Intermediate rewards are zero. The training objective is undiscounted terminal return. An ambiguous execution or transfer failure yields null and must be excluded from the policy loss while remaining in coverage counts. At an action horizon the wrapper returns `truncated=True` and the benchmark assigns a terminal failure. Treat that as a zero return for this finite-horizon task. Never bootstrap from an infrastructure failure.

The sandbox accepts at most 50 named Python files and 256,000 bytes total. Each fresh container has one CPU, 256 MiB of memory, 24 PIDs, no network, read-only root, no project bind mounts and a 12 MiB no-exec temporary filesystem. The supervisor retains only SETUID and SETGID so the application can run as UID/GID 65534 with no supplementary groups. Child limits include 64 file descriptors, 12 processes, 262,144 output bytes, four soft CPU seconds and seven wall seconds. Expected values remain outside the candidate container. Docker shares a kernel with its Linux VM. This is an internal runner, with no external security audit or mutually untrusted tenant guarantee.

A timeout probe uncovered a supervisor permission error when killing a process under a different UID. The revised final grader exits PID 1 on timeout and lets Docker tear down the namespace. The rubric names the initial `sandbox.grade` function. The transfer lock binds `runtime.grade`, the corrected implementation, before any transfer actions. Both received a full baseline control pass. Public exploration and the historical pilot retained their frozen tool implementation. A public command crossing that timeout can surface as infrastructure failure. Uncertain kills stay null. A host-side CLI timeout alone cannot guarantee prompt container cleanup. Operators should inspect Docker state after infrastructure errors.

## How the workload is built

Six authored application designs each have 168 rule combinations. A family has a private domain model, a separately written modular worker, deterministic request generation and three defective lines in different modules. Both implementations share the task definition and authoring process. Agreement is evidence of consistency. It cannot rule out a common interpretation error.

| Family | Split | Behavior that can fail | Independent check |
|---|---|---|---|
| Scheduling | Train | Parent handoff, cleanup and deadlines | Feasible windows and exclusive resources, reversed input order |
| Reconciliation | Train | Refund corrections, per-sale fees and bank dates | Integer totals against rational arithmetic, permutations of unordered postings |
| Pipeline | Train | Deduplication and durability across crashes | Accepted, duplicate and lost sample conservation, terminal flush |
| Inventory | Development | Grants, expiration and retries | Unit balance and stock permutation |
| Workflow | Held out | Retry tokens, compensation and stock recovery | Reverse undo order, conservation and duplicate delivery |
| Cache | Held out | TTL, tag invalidation and weighted eviction | Capacity and lifetimes, zero wait and an oversized write |

Each variant has ten application files including `worker.py`. The split unit is the complete application family. Settings produce different outcomes on the shared requests within each family. There are 62 exact three-line repair profiles across the catalog. Sibling settings are correlated. Counting all variants as independent repositories would overstate generalization.

**Worked example.** In `scheduling-007` the cut finishes at minute 3 and handoff takes one minute. Both dependent jobs can start at minute 4. The starter uses the cut's start for handoff. Correcting that one line makes the example pass. Two defects remain in bay cleanup and deadline checks. Mask 6 still fails 14 of the 22 requests. The hidden panel therefore assigns 0. A model may use any valid implementation that matches the interface.

For each variant, mask 0 is healthy, bits 1, 2 and 4 preserve the corresponding defect, mask 7 is the untouched starter and 8 uses alternate equivalent lines. Require both correct programs to pass, a counterexample to each defective subset, isolated witnesses for individual faults, and a joint output distinct from the reference and each singleton. A joint output does not prove nonlinear interaction. Recompute the controls with a second fixture seed. Verify malformed JSON, duplicate fields, number types, ordering, cardinality, nonfinite values, inappropriate acceptance and rejection. The independent wire and mutation suites overlap. Their counts should be reported separately.

## Execution and scaling

| Component | Work and state | Practical bound |
|---|---|---|
| Family enumeration | For N variants and d faults, (2^d + 1) program runs per variant per seed. Runtime depends on request cost. | d = 3. At 10, 1,000 and 10,000 variants the same design implies 90, 9,000 and 90,000 authored executions per seed. Only the recorded corpus was measured. |
| Domain models | Let n be events per request. Workflow history, pipeline duplicate scans and payout matching can be quadratic. Tick-based inventory also depends on the horizon. Scheduling checks the candidate time grid, resources and dependency frontier. | These deliberately simple references trade speed for a second implementation. The optimized workers use event state and indexes. Workloads have 12–32 requests by construction. The timing study includes both models and execution. |
| Admission queue | At most twice the worker count in flight. Eight variants per trusted container. Single-runner metadata and final sorting use O(N) records and O(N log N) time. | Python threads wait on independent Docker processes. Trusted code shares a container only during authored control sweeps. A submitted program always gets a fresh isolated process unless an original NOP receipt is reused. |
| File transitions | With B source bytes, hashing, scanning and copying are linear in B. A line diff can be quadratic in line count. At most 12 actions per episode. | One command can display at most 3,200 characters. The working map is isolated per slot. |
| Model sampling | Five active slots at most, with a shared resident NF4 model and up to three tool workers. Re-render recent complete turns to fit 4,096 prompt tokens. | Repeated context assembly can be quadratic in turns per prompt. Generation is autoregressive. One long slot delays its batch. Separate grades are outside the 300-second policy clock. |
| Grading and audit | Linear parsing in bounded JSONL bytes plus sorted object keys. O(C) flags for C cases. Hashes bind source, requests, expected values and model outputs. | SQLite WAL stores job claims and results. Each driver serializes its own writes. Long-lived writers can contend. JSONL files are derivatives of the ledger. A partially claimed job requires operator review. |

Published speed is for one local machine. The 96-variant sweep uses a fixed panel and a fixed 1, 2, 4 order. It includes local contention, caching and startup effects. No cluster or steady-state service throughput was measured. Scaling beyond one host would need storage coordination, tenant isolation, resource quotas and resumable attempts with preserved random streams.

## Reproduce specific stages

Do not run research stages inside the sealed extraction. Use a fresh working copy containing the source, specs and earlier V2 and V7 dependencies only. Preserve historical results separately. The existing Python environments in the project are `.venv/Scripts/python.exe` and `results/capability-training/v/Scripts/python.exe`. Pin sets are included at `experiments/capability_training/requirements-win.txt` and `results/coding-rl-v2/harbor-tools/requirements-windows.txt`. The Harbor runner expects Harbor 0.28.0 under `results/coding-rl-v2/harbor-tools/.venv`. Obtain base model files separately at revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e` of Qwen/Qwen3-1.7B and verify `weights.json` before inference. All recorded inference was local.

```powershell
$run = 'experiments.full_application_rl.cli'
$py = '.venv/Scripts/python.exe'
$ml = 'results/capability-training/v/Scripts/python.exe'
$env:HF_HUB_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
& $py -B -m $run controls
& $ml -B -m experiments.full_application_rl.policy
& $ml -B -m $run pilot
& $py -B -m $run grade
foreach ($stage in 'generate','bench','expand','isolate','admit','invariants','public','demos') {
    & $py -B -m $run $stage
    if ($LASTEXITCODE) { throw $stage }
}
& $py -B -m experiments.full_application_rl.portable controls results/full-application-rl/portable --workers 2
& $py -B -m experiments.full_application_rl.example
& $ml -B -m $run encode
& $py -B -m experiments.full_application_rl.training
& $ml -B -m $run transfer
& $ml -B -m $run analyze
& $py -B -m $run verify
& $py -B -m experiments.full_application_rl.diagnostics
```

This produces a new run. Job identities, timings and trajectory hashes may differ. An existing run is never an extra independent draw. The archived strict command smoke is a historical parser diagnostic and is excluded from inference estimates. Use `python -B -m experiments.full_application_rl.portable export workflow 8 NEW_DIRECTORY` for one Harbor-compatible package. Each package includes a solution and private tests and must remain on the trusted side.

## Training and statistical interpretation

The plan generator is a dry run by default. The 120 scripted trajectories use privileged knowledge to choose edits. Each includes a public test before and after repair and a final submission. `sft.jsonl` contains only the ID, turn, prefix IDs and target IDs. Its 1,200 assistant commands include EOS and exclude the prompt from the loss. No evaluation labels, original tickets or policy outputs enter this corpus.

The optional fitting path uses a fresh rank-8 LoRA on Q and V projections over the frozen NF4 base. For each of seeds 17, 29 and 43 it reserves 32 demonstrations per training family and two other tasks per family with four fresh draws each. This caps the design at 120 trajectories per seed. The trainer checks elapsed time at rollout and optimizer boundaries and budgets eight hours per seed. It is a cooperative limit. The separate training directory refuses reuse. Running the plan performs no weight update. Actual fitting needs a separately approved protocol.

An eligible group for training has at least one 0 and one 1 on the same prompt and policy, with no missing or deadline-truncated actions. A single on-policy group-relative step normalizes returns by the group standard deviation and each trajectory by its completion length. There is no replay epoch or KL penalty. All-equal groups provide zero within-group contrast. The presence of positive scripted demonstrations says nothing about reward variance under a sampled learner. No V8 learning gain is established. Pilot mixed counts use completed scores. The analysis separately reports deadline-free mixed groups.

In the pilot, pass@1 is solved divided by scored draws. Observed pass@5 is the fraction of complete five-draw application/checkpoint groups with at least one success. In transfer there is one draw per issue per checkpoint and no pass@5. Comparisons use matched settings. Missing-score bounds range from every missing trial failing to every missing trial succeeding. They describe the range consistent with missing scores. They do not estimate population uncertainty. Batches share random streams and tasks share implementations. Two held-out families do not support population-level inference.

Method context includes [SWE-agent](https://arxiv.org/abs/2405.15793) for agent–computer interfaces and [SWE-Gym](https://arxiv.org/abs/2412.21139) for executable software engineering training environments. V8 uses authored synthetic workers and its own terminal contract. No scores here are comparable to published benchmark leaderboards.
