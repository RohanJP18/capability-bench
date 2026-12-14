# File map — proposed target tree, not implemented

Starter contains documentation and skill only. Create source paths only when their milestone is approved; no empty scaffolding for appearance. Each milestone updates actual path, public functions, callers/dependencies and status here. Add `__init__.py` files as needed for chosen package layout. All paths below are proposed except shipped Markdown.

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
