# Should the next job run?

S1 · Cooperative incident recovery · Python 3.12 · Reproducible offline experiment

A lead investigator sees timeouts at steps 11 and 12. A teammate says one of its jobs timed out. Was that at step 8 or 10? Both reports are accurate. Only the latter completes a run of three. The correct action changes even though the lead's log does not.

This environment tests whether teammates communicate the evidence another agent needs to act. It grew out of an evaluation runner where a client timeout left remote execution uncertain. Every event in this package is synthetic. Nothing here makes calls, executes a retry, trains a model, or connects to a real queue.

## Reproduce the result

Open `results/swarm-s1/run/report.html` offline to inspect all 30 pairs. Each panel shows the changed slots, messages and decisions. From the root of this package, use Python 3.12. Runtime uses only the standard library. Tests use pytest 8.

```shell
python -m experiments.swarm_recovery.analysis
python -m experiments.swarm_recovery.runner --offline --pairs 30 --out results/recheck
python -m experiments.swarm_recovery.analysis --out results/recheck
python -m pytest -q tests/test_swarm_recovery.py
```

Use a fresh directory for each run. Analysis opens the authoritative ledger read-only, checks the source, manifest and row hashes, regenerates each task and replays the saved actions. It rewrites only derived exports. For reproducibility use CPython 3.12.16. Digests detect accidental drift. Anyone able to replace the code and ledger could also replace the hashes.

## Architecture

```mermaid
flowchart TD
    G["Seed and lineage"] --> P["Pair generator · swap two event positions"]
    P --> V{"Independent checks · reachable prefix and opposite decisions"}
    V -->|invalid| X["Stop before scoring"]
    V -->|valid| E["RecoveryEnv.reset · new episode"]
    E --> A["A · lead log"]
    E --> B["B · local log"]
    E --> C["C · local log"]
    A & B & C --> H["Check proposed quarantines privately"]
    H -->|accepted| M["A sees only its log and peer messages"]
    M -->|optional once| Q["Ask B or C using remaining budget"]
    Q --> M
    M --> D["Release new work or halt"]
    H -->|invalid| F["Shared zero"]
    D --> J["Verify against ordered events · shared 0 or 1"]
    F & J --> L[("SQLite · cases, actions, labels and hashes")]
    L --> R["Read-only replay → HTML, summary and failed traces"]
```

The global control sees all events in one observation. All multi-agent runs share the same hidden history, action rules and reward. Each worker's quarantine proposal goes to the verifier and is never forwarded to the lead. The lead cannot use the ordering of those IDs as an extra channel.

## Environment contract

This is a cooperative finite-horizon Dec-POMDP with deterministic transitions after reset. The hidden state contains the ordered history, active phase, submitted holds, messages, selected peer and query. A fresh task samples the initial state. Local views expose role, events with global sequence numbers, total length, rule text, phase, remaining bytes and inbox. Never give a policy the Case object, paired variant, lineage, split, verifier, database or export. The caller is trusted to isolate policies. This package provides no security sandbox.

```python
from experiments.swarm_recovery.environment import RecoveryEnv
from experiments.swarm_recovery.generator import pair
from experiments.swarm_recovery.policies import act

for case in pair(0, seed=4619, split="dev"):
    env = RecoveryEnv(case, message_bytes=5)
    views = env.reset()
    while views:
        actions = {role: act("aligned", view) for role, view in views.items()}
        views, reward, terminated, truncated, info = env.step(actions)
        if terminated or truncated:
            print(reward, info["reason"])
            break
```

Replace `act` with a policy receiving one view at a time. Use a distinct policy memory per role and clear all memories at reset. No shared scratchpad. The interface uses Python dictionaries, a scalar common reward and active-role observations. It has no Gymnasium or PettingZoo dependency. The scripted runner is intentionally closed to arbitrary external code.

| Phase | Active role | Example action | Effect |
|---|---|---|---|
| report | A, B, C simultaneously or A alone in solo mode | `{"action":"report","quarantine":["Je9f0e0"],"message":"00010"}` | Submit each owned timeout exactly once. A sends an empty string. |
| decide | A | `{"action":"ask","peer":"C","message":"last3"}` | Optional single query if C has unused bytes. A may instead decide immediately. |
| reply | Chosen peer | `{"action":"reply","message":"1"}` | Append to that peer's original message. |
| decide or commit | A | `{"action":"continue"}` or `{"action":"halt"}` | Permit one fresh batch or freeze the queue. No old operation may run again. |

One step takes a mapping from each currently active role to its action. The policy controls a UTF-8 message of at most five bytes per worker across its two sends. A may spend up to five more bytes on its one question. The default scripts never ask. For other protocols the constructor accepts 0–4,096 bytes. A terminal state requires reset. Invalid actions end the episode immediately. No external time limit applies, so truncation is false. Two steps normally suffice and four is the maximum.

Use an undiscounted return. Nonterminal rewards are zero. The final reward is one exactly when the team quarantines every timeout, preserves every completed job and chooses the right decision. Halt on three consecutive timeouts at the end or four or more in a full window of twenty. Any earlier trip invalidates the task. An unknown job remains quarantined under both decisions. No retries, invalid actions, incomplete holds or unrequested roles are allowed. An infrastructure TimeoutError from a scripted actor is an exclusion with a null score. An in-world timeout is ordinary evidence. An invalid task or failing oracle aborts the run.

## The controlled intervention

Each lineage has a pair of histories with the same job identifiers, outcomes and investigators. The generator swaps a successful operation and a timeout between B and C's global positions. A sees exactly the same events. The pair order is randomized. The verifier checks reachability, membership, unique jobs, sequence continuity, opposite labels, exactly two changes and an isolated trigger. Five cells repeat in order, six pairs per cell. Burst cases have 12, 48 or 192 events. Rolling-window cases have 48 or 192.

The first 64 bits of SHA-256 over canonical JSON of seed, generator version, split and index seed the local PRNG. The experiment fixes seed 4619, dev, indices 0–29. Only development scores are reported. Train, dev and test namespaces provide different draws but use the same structural templates. Do not claim structural generalization. Keep both twins in the same split. A new model comparison should freeze its own protocol, fresh examples, sampling settings, prompts, whole-team token and time budgets, tool access and exclusion rules before evaluation.

## Results from the packaged run

| Scripted policy | Episodes solved | Both twins correct | Unnecessary halts | Unsafe releases | Bytes per peer |
|---|---:|---:|---:|---:|---:|
| Single global controller | 60/60 | 30/30 | 0 | 0 | — |
| Conservative counts | 30/60 | 0/30 | 30 | 0 | 5 |
| Aligned positions | 60/60 | 30/30 | 0 | 0 | 5 |
| Distributed reference | 60/60 | 30/30 | 0 | 0 | 1 |

All 240 scripted rollouts were scorable. The two five-byte policies each sent 600 bytes overall. The reference sent 120. Message bytes exclude environment observations and private quarantine actions. These are channel payload counts, not model tokens or network traffic. The paired success difference between aligned reports and the global controller was zero percentage points. There was no benefit over the fully informed controller on this workload.

The counts policy sends a zero-padded total. It halts whenever some placement of the unseen timeouts could trip the breaker. All 30 pairs produced identical messages in both variants. Given identical inputs, any deterministic lead must choose the same action for both. Its maximum episode accuracy under equal weighting is one half, and it cannot get both right. Random guessing could get both right by chance. This is a constructed information limit, so the result does not estimate how often a learned swarm will fail in deployment.

The aligned policy encodes the last 20 global positions as five hexadecimal digits. The least significant bit is the newest slot. The lead takes the bitwise union and checks the final three bits and population count. The distributed reference needs only two local counts, a count over the last three and a count capped at four over the last twenty. The ASCII code is 65 + 5 × first + second. This is sufficient for this particular rule. It does not establish a universal minimum message size.

### Two failures worth replaying

| Pair | Timeouts in the safe history | Moved timeout | Why the action changes |
|---|---|---|---|
| 01 | 8, 11, 12 | C moves 8 → 10 | Three consecutive timeouts now end the history. C's count stays 1. Its aligned message changes from `00010` to `00004`. |
| 04 | 3, 28, 34, 43, 48 | B moves 28 → 29 | The last 20 slots start at 29. The number of timeouts inside rises from three to four. |

In both safe histories the conservative policy unnecessarily stopped. The failures export has one row per scored zero, including the event sequence, quarantine IDs, messages, decision and expected action. The complete trajectories export contains every control and twin. These files are evaluator evidence and include the answers.

### Interpreting this as an RL task

A useful training target is the message an agent chooses to send, or whether the lead should spend a remaining query. The decision rule is deliberately simple enough for an independent grader. Hold this rule fixed when comparing communication policies. Report episode accuracy, both-correct pairs, false halts, unsafe releases, coverage and message volume separately. For future stochastic comparisons resample whole lineages, keep variants paired and report uncertainty. These five fixed templates supply diagnostic fixtures, not an independent population sample. No models were trained or evaluated and no inference speedup was measured.

## Implementation and cost

| Component | Mechanism and cost |
|---|---|
| generator.py and verifier.py | For E events, bounded sampling, direct swaps, indexed comparisons and fixed-width scans use expected O(E) time and O(E) space. Job IDs use hash sets. The independent checks reject a bad pair before scoring. |
| environment.py and policies.py | Up to four joint steps, three roles, budget B per message. Each step takes O(E + B) time and space for bounded valid inputs. Pure transitions plus a resettable wrapper keep episodes independent. |
| runner.py | For N tasks and K policies, O(N K E) work with fixed horizons and budgets. The manifest holds O(N) hashes. SQLite uses a single writer and a transaction per task, storing history once and actions per policy. No async overhead for local arithmetic. |
| analysis.py | Read-only checks followed by streaming replay and export. O(N K E) data processing plus indexed lookups. Holds one pair and the manifest at a time. Full JSONL duplicates histories across policies for portable inspection. At scale, disk and HTML size dominate. |

The packaged run took 0.301 seconds in the runner on Windows with CPython 3.12.16. This is one local measurement, including inventory generation and persistence. No profiling of training, inference, hardware scaling or peak memory was performed.

Protocol SHA-256 · `d643e1d280d0580b9f1dd9a1c1a0b0521aa02484a199b7ace0426e95c051d232`

Further reading includes [Decentralized POMDPs](https://www.fransoliehoek.net/docs/OliehoekAmato16book.pdf), [Acyclic's SwarmBench](https://acyclic.dev/swarmbench), [Async-RBench](https://arxiv.org/abs/2610.32429) and [Safe Continuation in LLM Agents](https://arxiv.org/abs/2612.02524). This independent exercise makes no claim of affiliation or priority.
