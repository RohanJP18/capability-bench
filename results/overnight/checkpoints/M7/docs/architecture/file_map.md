# File map — M1 implementation and proposed target

M0 tooling exists. The following M1 paths are implemented in the working tree. Source paths are relative to `src/capability_bench/`. Package markers are `__init__.py` in the root, families, oracles, evaluation and analysis.

| Actual path | Responsibility and caller |
|---|---|
| `configs/m1_mock.yaml`, `config.py` | CLI calls load_config for the strict offline fixture |
| `cli.py` | main, demo and analyze compose dependencies. provenance hashes source, config and tooling and reads Git state |
| `schemas.py`, `randomness.py` | Shared immutable Pydantic records, canonical_json, digest and derive_seed |
| `families/base.py`, `families/constraints.py` | Family protocol and AllocationFamily.generate, render, verify with parse_assignment |
| `oracles/matching.py` | MatchingOracle.solve calls iterative maximum_matching without verifier access |
| `evaluation/validation.py` | CLI calls validate before admitting the task |
| `evaluation/clients.py`, `evaluation/runner.py` | ModelClient and MockModelClient.generate, make_job and StaticRunner.run with injected family, client and store |
| `evaluation/result_store.py` | SQLiteResultStore.put_task, reserve_job, finalize_result, iter_scores and close. Inline evidence in ignored results/m1.sqlite3 |
| `analysis/metrics.py` | analyze calls summarize on persisted score rows |
| `tests/test_generation.py`, `tests/test_oracles.py`, `tests/test_verification.py` | Cross-process identity, graph cross-checks and assignment cases |
| `tests/test_runner.py`, `tests/test_result_store.py`, `tests/test_metrics.py` | Injection, CLI replay, integrity, rollback and scoring |

## Target tree

The following design inventory includes deferred features. Only the M1 subset above is implemented.

```text
capability-bench/
├── README.md / PROJECT_ROADMAP.md / CODEX_START.md / AGENTS.md
├── .agents/skills/research-engineering-copilot/ (shipped)
├── docs/{research,architecture,development}/ (shipped)
├── pyproject.toml / uv.lock / .gitignore / .env.example
├── configs/{models,execution,exp_001,exp_002,exp_003}.yaml
├── src/capability_bench/
│   ├── schemas.py / config.py / randomness.py / cli.py
│   ├── families/{base,constraints,commitments,state_tracking}.py
│   ├── oracles/{matching,state_interpreter,cache}.py
│   ├── evaluation/{clients,runner,validation,scheduler,rate_limiter,retry,result_store}.py
│   ├── analysis/{metrics,failures,reporting}.py
│   └── performance/{instrumentation,load_test}.py
├── tests/
├── datasets/{discovery,development,confirmation}/
├── results/ (local DB, artifacts)
└── reports/
```

| Path | Responsibility / key interface | Dependencies and milestone |
|---|---|---|
| `pyproject.toml`, `uv.lock` | package, pinned resolved dependencies, pytest/ruff config | M0, lock generated from real resolution only |
| `.gitignore`, `.env.example` | exclude credentials, DB/artifacts/cache; variable names only | M0; never actual key |
| `configs/*.yaml` | approved model settings, experiment factors, limits | M1–M4; no secret values |
| `src/capability_bench/schemas.py` | task/response/job/verification typed contracts | M1 onward; Pydantic |
| `config.py` | load, validate configuration, reject unsupported flags | M1; schemas, PyYAML |
| `randomness.py` | canonical seed derivation | M1–M2; hashlib/json |
| `cli.py` | composition root and command dispatch | M1 onward; inject adapters/families/store |
| `families/base.py` | protocol and registry types | M1; schemas only |
| `families/constraints.py` | cycle generator, renderer, direct verifier | M1/M2; schemas/randomness, no provider |
| `families/commitments.py` | sequential environment and static task variant | M2/M4; pure transitions and matching diagnostic |
| `families/state_tracking.py` | operation generation, matched conversion, rendering/verifier | M2; state interpreter |
| `oracles/matching.py` | maximum matching, feasibility after fixed assignments | M1; no verifier/provider |
| `oracles/state_interpreter.py` | deterministic reference trace | M2; typed grammar |
| `oracles/cache.py` | version-aware cache key and interface | M2/M4; inject store, no API |
| `evaluation/validation.py` | validation gates, reject/quarantine | M1/M3; family and oracle interfaces |
| `evaluation/clients.py` | normalized model interface, mock, approved API adapter(s) | M1/M4; provider SDK only here or adapter submodule |
| `evaluation/runner.py` | static/interactive orchestration and grading | M1/M4; depends on abstractions |
| `evaluation/scheduler.py` | lazy jobs, queues, worker lifecycle | M4; store/client/limits |
| `evaluation/rate_limiter.py` | RPM/TPM and concurrency admission | M4; injectable clock |
| `evaluation/retry.py` | classify physical errors, backoff, bounded attempts | M4; injectable clock/randomness |
| `evaluation/result_store.py` | SQLite transactions, jobs, artifacts, export/recovery | M1 minimal; M4 full |
| `analysis/metrics.py` | pass@k, macro/micro, pairs, uncertainty | M1 basic; M5 full |
| `analysis/failures.py` | observed failure labels, unknown/multiple | M5; stored evidence only |
| `analysis/reporting.py` | tables/plots, targeted manifest, denominator reporting | M5; no model calls |
| `performance/instrumentation.py` | structured timing/counters/memory metrics | M4/M5 |
| `performance/load_test.py` | deterministic mock workloads, fault injection | M6; never paid |
| `tests/test_generation.py`, `test_oracles.py`, `test_verification.py`, `test_transitions.py` | fixtures, properties, gates | M1–M3 |
| `tests/test_runner.py`, `test_scheduler.py`, `test_resumability.py`, `test_rate_limiter.py`, `test_state_isolation.py`, `test_metrics.py` | mock/contract, crash, budget and statistics checks | M1/M3–M5 |
| `datasets/`, `results/`, `reports/` | generated manifests/exports, local persistence, evidence/report | runtime artifacts, retention/ignore rules at M0 |

Dependency direction: CLI → evaluation/analysis → research contracts; core never imports concrete provider or storage. Oracle/cache persistence via injected interface. Future Prime adapter belongs outside core and is not created now. Avoid cycles. Actual file paths and complexity must be reported with real diff after each approved change.

## Overnight M1 audit

cli.py local_head reads a loose branch or detached revision if Git fails. git_status unavailable forces conservative dirty=true. tests/test_provenance.py covers fallback and rejection.

## Overnight M2

configs/screen.yaml → cli.py generate → generation.load/Plan → candidates → registry (families/constraints.cycles, commitments.generate, state_tracking.generate) → transforms.rename → probes.Probe → oracles/cache.cached → direct verify → generation.build SQLite. inspect/export stream rows. oracles/state_interpreter.execute underlies explicit control construction. tests/test_probes.py covers the generation contract.

## Overnight M3

generation.build → evaluation/validation.quality → validation table. cli validate and generation.inspect → check_catalog → eligible (unique accepted records in a reader transaction). tests/test_quality.py and test_probes.py cover independent checks and projections.

## Overnight M4

cli.evaluate command → evaluation/scheduler.evaluate → stream (validated reader transaction) → Engine.run_one/request → rate_limiter.Window → adapters.Mock or Responses with injected async POST → Writer → ledger.Ledger. tests/test_ledger.py and tests/test_scheduler.py exercise failure boundaries.

## Overnight M5

cli report → analysis/reporting.reader (read transaction) → report (hash validation and score groups) → analysis/metrics.aggregate and paired → publish (summary, Markdown curves and separate selected_failures). evaluation/scheduler.py records verifier seconds for new runs. tests/test_reporting.py covers arithmetic and corrupt evidence.

## Overnight M6

performance/__init__.py and load_test.py main → catalog → generation.build → exercise → scheduler.evaluate → persisted checks. measure wraps the full async run. Delayed is a local Mock only. tests/test_load.py checks a five-job replay.

## Overnight M7

configs/confirmation.yaml → existing generation and validation → M7_SCREEN.json and M7_CONFIRM.json → set intersection → M7_DISCOVERY.md. Protocol and export digests in M7_FREEZE.json.
