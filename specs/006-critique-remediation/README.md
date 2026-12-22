# V11 · Program repair, calibration and release checks

Private research package for Rohan. [Read the results](../../results/full-application-rl/v11/report.md), [browse the evidence](../../results/full-application-rl/v11/review.html) or [review F01–F43](findings.md). In a ZIP extraction use these canonical paths for linked documents. Top-level aliases are provided for quick reading.

**Decision.** The local environment is usable for controlled experiments. The current Qwen distribution fails the training gate. No new RL checkpoint exists. Untrusted production deployment remains blocked. The project has no evidence of superiority to a commercial environment.

## Start with the evidence

Extract the private ZIP into an empty short path with Python 3.12 available. Run from that directory. Retain the original ZIP and compare its SHA-256 to the adjacent delivery receipt before relying on the files.

```powershell
python -E -B -S -m experiments.full_application_rl.v11.bundle --verify
```

The offline command checks file digests, the frozen source and study chain, both historical ledger fingerprints and per-row seals, diagnostic grades and exports, the original verifier rejection, the revised control matrix, study summaries, teacher-forced losses, public projection and stress-test hashes. It needs no model, Docker, credentials or network. Run in a writable extraction because the journal readers may create transient SQLite files. This recomputes analysis from recorded data. It does not execute candidate programs or repeat model inference. SQLite holds the authoritative attempts. JSON and JSONL are secondary exports.

For a **new, live** local check use a trusted host with the exact image present in Docker. The image is `python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b`. The runtime passes `--pull=never`. Each invocation writes its own smoke directory.

```powershell
python -E -B -S -m experiments.full_application_rl.v11.gateway
```

Expected on success are version `repair.v2.1`, grade `repair.grade.2`, 24 public tasks, two scripted passes and 2,346 requests per execution. A script verifies the apparatus. Never include it as an agent draw. The base model is omitted from the ZIP. The local clean-17 adapter and base revision manifest are included for provenance. The frozen protocols, tests and source are included. This package is for trusted review. Keep the private grader, references, traces and reserve tasks outside agent workspaces.

## Actual architecture

```text
                      Trusted host                                     Public channel
     ┌────────────────────────────────────────────────────────┐
     │ contracts.answer ──> private cases and expected values │
     │ tasks.build ───────> starter + alternate repairs       │
     │          │                                             │
     │          ├──> qualify ──> challenge ──> revision.panel │
     │          │                                  │          │
     │          └──> tasks.public ──> gateway.reset │          │
     │                                     │       │          │
     │      session.observe <───────────────┤       │          │──> text, public example
     │      session.step ──> patch or tool ─┘       │          │<── action + token count
     │             │                                │          │
     │        public tool ──> disposable Docker     │          │──> capped visible output
     │                                              │          │
     │ closed session ──> snapshot ──> private grade <┘         │
     │                                  │                      │
     │     official reward, final-state correctness, nulls     │
     │                                  │                      │
     │    SQLite attempts + sealed grades ──> audited exports  │
     └────────────────────────────────────────────────────────┘

     Separate research paths
     V9/V10 immutable SQLite ──> action replay ──> Docker diagnostics
     single-reply prompt ──> frozen Qwen ──> atomic line edit ──> grade
     registered tasks ──> repeated four-draw groups ──> eligibility gate (failed)
     toy categorical policy ──> CPU gradient controls (passed)
```

This is a local Python interface. A trusted host owns the episode and measures generated tokens. Agents receive public text and results over the caller's transport. Never give an untrusted policy a live Python object or run its code in the coordinator. Shell commands run in disposable sandboxes and cannot persist edits. File operations are committed by the host. A test failure is visible. Private grades and per-case outcomes remain hidden until termination. Candidate programs necessarily observe the inputs supplied to them when being graded. There are no subsequent policy actions or private grader outputs in their context.

### Interface walkthrough

```python
from experiments.full_application_rl.v11 import gateway as g

public = g.public_release()
assert len(public) == 24
ep = g.reset(0, version=g.VERSION, seed=42, turns=12, tokens=480)
before = ep.snapshot().identity
event = ep.step("req-01", "read worker.py", 5)
assert ep.step("req-01", "read worker.py", 5) == event
assert ep.snapshot().identity == before
text, meta = ep.observe(len)  # Character counter for this illustration only.
assert meta["size"] == len(text)
ep.step("req-02", "submit", 1)
result = g.grade(0, ep)
assert result["official"] == result["semantic"] == 0
```

The intentionally unchanged starter fails. A real integration must count the full rendered chat with the actual tokenizer and use actual completion lengths including EOS. The example uses illustrative command costs. A conflicting request ID, overlapping writer or out-of-budget request is rejected. The same request can be retried idempotently. Use a fresh reset for each episode. Limits are 1–64 commands and 1–8,192 generated tokens, defaulting to 24 and 2,040. Contextual patch operations must match uniquely or the transaction fails. Use undo to recover. Submitting freezes the snapshot. Budget termination leaves the semantic score available for diagnostics and yields official zero on a valid grade. Cancelled, infrastructure and failed-grader outcomes receive null. A program error is a scored failure. The internal v1 API and original grader are retained for study replay only.

### Component map

All code paths below are under `experiments/full_application_rl/v11/`.

| Modules | Main responsibility and output |
|---|---|
| `tasks`, `contracts` | Build applications and public views. Implement independent contract algorithms, examples and challenge panels. |
| `qualify`, `diversity`, `revision` | Grade valid and invalid programs, quantify structural overlap, reject the original grader and qualify a separate expanded panel. |
| `api`, `gateway`, `smoke` | Session state, tools, action receipts, public export, sandbox boundary probes and local release. |
| `submission`, `scoring`, `analysis` | Single-turn parser, grade identity, execution results, per-task aggregation and paired resampling. |
| `journal`, `loadcheck` | Leases, bounded child waits, expiry, single-writer load and crash recovery tests. |
| `draw`, `inference`, `calibrate`, `probe`, `replicate` | Row-level random streams, local inference worker, sampling receipts, width checks and follow-up. |
| `budget`, `interpret`, `legend`, `reference` | Interactive rollout design, diagnostic analysis, matched filename experiment and reviewer reply checks. |
| `history`, `history_metrics`, `history_teacher` | Rebuild earlier states, grade each distinct identity, replay reports and validate privileged continuations. |
| `objective`, `control`, `grammar_check`, `loss` | Reference objective, CPU trainer checks, grammar differential test and first-edit likelihoods. |
| `bundle` | Allowlisted private packaging, source pins, file integrity and offline evidence review. |

## Why the components are bounded

| Component | Cost model | Limit or alternative |
|---|---|---|
| Cases and oracle | For n ≤ 64 events, wallet O(n), hiking up to O(n²), receiver up to O(n³) time and O(n) extra space. Enumeration to depth d with alphabet a takes O(d·a^d) input bytes. | Independent slower algorithms are tractable for short lists. Fix depth at six. Never enumerate the full 19-value alphabet through 64. |
| Diversity | For U new tasks, R total and G distinct features per task, exact comparison takes O(URG) expected time and O(RG) storage. | The 540-row audit is small enough for exhaustive search. At 10,000 rows, profile and validate a blocking or indexed search against exact neighbors first. |
| Workspace and observation | For B bytes and H turns, snapshots and hashes scan O(B). Up to eight patch operations per request. History plus retained snapshots are bounded by O(HB) plus logged output. Repeated rendering may scan O(H²L) text per observation for L characters per event, plus tokenizer work. | Snapshots simplify rollback. Avoid unbounded terminal logs. Profile incremental prompt assembly before raising the 64-turn cap. |
| Generation | For batch b, context c, output m, and vocabulary V, row sampling and full support normalization scan O(bmV). Decoder attention with a KV cache scales with O(bm(c+m)) interactions after prefill, at fixed model dimensions. KV space grows with b(c+m). | Width four bounds local device demand. A stable stream per row separates stochastic identity from scheduler order. Log-probability drift can persist with floating point batching. |
| Private evaluation | One isolated process per distinct deterministic grade identity. U workspaces and C requests produce U·C case evaluations. Candidate time is separately capped. Three workers replayed 1,975 historical grades in 617.58 s. | CPU launch cost and the single SQLite writer can dominate. Reuse only identical deterministic grades. Every policy draw retains its own receipt. |
| Journal and exports | W running slots, at most 2W ready in the load harness, O(W) active jobs, O(N) persisted rows, O(N log N) exact latency sorting for N jobs. Indexed lookups and durable syncs govern writer throughput. | Local leases and clear failure states suit one host. At 1,000–10,000 jobs measure serialized commits. Avoid treating synthetic queue capacity as model throughput. |
| Archive | Linear scans over input bytes plus compression, with the largest file in memory during scanning. Manifest memory is linear in file count. | Copy only quiescent SQLite files and reject links and sensitive content. Hashes detect drift. Someone replacing data and manifest together could bypass them. |

## Protocols and checks

[Plan](plan.md) · [Original screen](protocol.md) · [Follow-up](replication.md) · [Budgets](budget-protocol.md) · [Filename intervention](legend.md) · [Teacher forcing](loss.md) · [Reviewer instructions](solvers.md)

[Historical analysis](history.md) · [Quality and oracle design](tasks.md) · [Trainer and grammar](trainer.md) · [Load tests and incident runbook](reliability.md) · [Postflight](postflight.md)

Keep the old study paths sealed. In the project checkout, use `python -B -m experiments.full_application_rl.v11.bundle --audit` for the recorded diagnostics, with `--verify` reserved for an extraction. The original model environment can additionally run `python -B -m experiments.full_application_rl.v11.analysis --local` to verify the local policy identity and tokenizer. New live sampling would require an independent run directory and a separately frozen protocol.
