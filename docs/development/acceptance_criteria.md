# Acceptance criteria and verification matrix

All tests below are planned, not passed. Owner reviews actual commands, output and limitations. Codex may propose additional tests, not weaken criteria to pass. Scope changes require approval. IDs trace to FRs and ADRs in HLD.

| ID | Milestone | Criterion / expected evidence |
|---|---|---|
| AC-00 | M0 | AGENTS and skill present, exact tool versions known or blockers, secrets ignored, no unrelated file changes, owner approval before install/Git changes |
| AC-01 | M1 | one allocation fixture generates/loads → oracle → verifier → mock rollout → persisted result → recomputed metric; positive and negative scores correct |
| AC-02 | M1 | same config and seed produce same semantic task hash in separate processes; canonical stable hash; no private fields in public payload |
| AC-03 | M1/M2 | matching solution valid; infeasible tiny fixture rejected; exhaustive enumeration agrees on small random fixtures; state interpreter agrees with hand trace and independent reference |
| AC-04 | M2 | three families have specified grammar, reproducible generation, finite rejection cap, per-config metadata; matched pairs preserve declared controls; record realized differences; INV mapping and DIR expected relationship verified |
| AC-05 | M3 | oracle receives 1 on accepted feasible tasks; NOP receives 0 when applicable; alternatives accepted; mutants rejected (reuse, missing field, stale value, illegal state transition); no false positives/negatives in fixtures |
| AC-06 | M3 | isolated episodes share no mutable state; reset reproduces initial state; concurrent mock interactions independent; invalid actions obey protocol |
| AC-07 | M3/M4 | private oracle/task metadata excluded from prompt/tool results and provider logs; synthetic data only; no arbitrary code execution by evaluated static agent |
| AC-08 | M4 | exact approved model configs, normalized response and usage, unsupported settings detected; no live call by default; auth stops; malformed agent vs transport error separated |
| AC-09 | M4 | pending/active/result queue caps respected under load; provider physical RPM/TPM/concurrency enforced with fake clock; retry count bounded, backoff and jitter tested; spend admission with no extra unapproved calls |
| AC-10 | M4 | stable logical rollout ID unique, transaction finalization atomic, restart skips completed; request attempts separate; uncertain remote status not silently re-executed; artifact hashes/recovery tested |
| AC-11 | M5 | exact pass@1, pass@k (including all/none/insufficient), macro/micro, paired differences, exclusions/null reward checked against fixtures; grouped resampling if implemented |
| AC-12 | M5 | analysis reruns from persisted records without inference; plots/tables label protocol, n, assumptions; target-filtered subset separate; failure labels grounded in observable evidence |
| AC-13 | M6 | scalability targets attempted under mock only; count, bounded queues, memory/latency/throughput and fault recovery recorded with hardware/version/workload; failures reported rather than hidden |
| AC-14 | M7 | immutable protocol/manifest, approved budgets and exact endpoints; common paired tasks, separate fresh confirmation and target subset; all statuses/denominators, uncertainty and limits documented |
| AC-15 | All | preflight and actual postflight, diff/untracked inspection, file map, diagrams, complexity/rationale/bottlenecks, tests and acceptance/commit gates; no silent deviations |

## Suggested test tooling (approve installation)
`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`; actual commands depend on M0 toolchain. `pytest` fixtures for deterministic cases; Hypothesis for generated invariants if installed. Avoid forcing a flaky real-provider test into offline suite. Paid smoke tests opt-in with approved caps. Test mock faults deterministically via injected clock/client. Cross-check metric and oracle fixtures independently; no tests that only duplicate faulty implementation. Record exit codes and failures.

## Non-goals and deferral policy
No requirement for novelty, full IRT, external criterion/domain validation, distributed services, public leaderboard, GPU training or 500 real paid tasks. Report actual completed scale; mock target is not live scale. If time runs short, choose narrower supported claims, not invalid verifiers or unapproved budget. Completion requires a reproducible core and truthful report; post-training optional.
