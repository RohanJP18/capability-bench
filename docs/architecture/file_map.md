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

## M7-A | 2026-12-14

cli.py routes m7a to readiness.py for candidate inventory, dry run, simulation and explicit gates. design.py compiles normalized structures and job descriptors. evaluation/transport.py implements fixed-host HTTPS, adapters.py parses observable outputs, campaign.py coordinates one persistent allowance across stages. scheduler.py and ledger.py retain per-experiment job storage. analysis/readiness.py reconciles planned counts against observations. configs/m7a.json has deliberately unverified defaults. tests/test_design.py, test_campaign.py, test_transport.py and test_readiness.py cover offline behavior.

## M7-B.1 | 2026-12-14

readiness.launch checks the smoke envelope and repeats access verification. evaluation/adapters.request_body provides canonical bytes. evaluation/scheduler.Engine.request hashes those bytes and scopes each dispatch. evaluation/ledger.Ledger.admit forwards the binding. evaluation/campaign.Campaign enforces both stage and campaign limits, commits holds, then issues single-use Permit records for exact bytes, model, stage and physical identity. Existing transport consumes the permit. Tests in test_campaign.py, test_transport.py and test_readiness.py cover admission races, recovery, substitutions, fresh access and first-job stopping. No schema or dependency changes.

## M7-D.1 | Offline H3 preparation

src/capability_bench/design.py implements backward_slice, consequential_writes, relevance, check_control, h3_parents and h3_variants. Batch.schedule alternates treatment order within the four H3 pairs. readiness.py accepts a distinct followup stage with exact workload checks. evaluation/campaign.py requires completed screening in the same ledger. Existing transport, scheduler, analysis and schemas remain unchanged. tests/test_design.py, tests/test_readiness.py and tests/test_campaign.py cover the new paths.

## M7-D.2 | Compositional planning

- src/capability_bench/families/planning.py constructs deterministic recipes, normalizes structure, renders public text and grades by list replay.
- src/capability_bench/oracles/planning.py independently explores a bounded mask graph.
- probes.py, generation.py, oracles/cache.py and evaluation/validation.py handle typed catalog integration. design.py pins six public hashes. readiness.py binds source and approval.
- evaluation/recovery.py validates historical evidence and rehearses closure only on explicitly named copies. evaluation/campaign.py enforces stage and budget boundaries. evaluation/transport.py, adapters.py and scheduler.py emit restricted diagnostics through existing artifacts. analysis/readiness.py summarizes them.
- tests/test_planning.py, test_planning_pilot.py, test_recovery.py and test_transport.py cover parity, simulation, closure and transport safety. Local baselines and reports are under results/m7d2-readiness-v1/.


## M7-D.3 calibration readiness
- probes.py and families/planning.py accept Q levels and refine typed incidence signatures. P serialization, oracle and replay are unchanged.
- design.py pins the six accepted identities, imports exact public texts once and revalidates stored tasks at restoration. Baseline evidence stays local.
- readiness.py binds the stage and separates register from paid execution. evaluation/scheduler.py shares run_protocol. evaluation/recovery.py validates prefix history and records explicit ADR-022 authorizations. evaluation/campaign.py admits matching ordered requests only.
- analysis/readiness.py derives plan efficiency from observable artifacts separately from validity. tests/test_planning_calibration.py exercises controlled outcomes, restarts and later authorization. Reviewed private inputs are needed locally for inventory tests.


## ADR-023 continuation
- src/capability_bench/readiness.py builds the pinned dual-source continuation, exposes recovery-review, resolve-uncertainty and continue-remaining, and keeps regular restore strict.
- evaluation/recovery.py cross-checks evidence, manages backups, resolution records and chain validation. evaluation/campaign.py owns leases and prefix admission. evaluation/ledger.py preserves the recorded halt and exposes narrowly scoped effective state. evaluation/scheduler.py schedules the authorized suffix and records the executing source. analysis/readiness.py distinguishes recorded halt, exclusions and terminal coverage.
- tests/test_uncertainty_continuation.py uses local ignored original copies and the before snapshot under results/m7d3-recovery-v1. Never promote those copies.

## M7-D.4-B

- src/capability_bench/design.py imports the four reviewed public byte strings via interference_variants, validates lineage and reconstructs the eight-job batch through compile_batch.
- src/capability_bench/readiness.py binds the successor and financial limits, checks quiescent snapshots, retains D.3 compatibility under ADR-024 and exposes D.4 incident review.
- tests/test_design.py and tests/test_readiness.py cover identity, restore and evidence checks. tests/test_state_interference.py exercises independent grading, authorization, dispatch and interruption on local copies of the 93-call baseline.
- results/m7d4b-v1/ holds ignored local diagnostics, source snapshots, mock-only rehearsals, diff and review. results/m7a-v1/private/state-interference-d4-v1/ contains the four-task production inventory. Preserve these private inputs. Local rehearsals are never live evidence.


## M7-D.5 full inventory

- src/discovery_d5/tasks.py rehydrates pinned public inputs and grades generated and manual answers. policy.py validates the historical prefix and implements the pending ADR-025 epoch on Campaign. cli.py owns the check, registration, execution, progress and independent analysis entry points. reporting.py replays persisted outcomes and builds the private adjudication queue.
- src/capability_bench/evaluation/campaign.py and scheduler.py provide version-scoped admission, batch and grading hooks. analysis/readiness.py hashes the shared plan once. Existing provider, result ledger, oracle and verifier implementations remain.
- tests/test_discovery_d5.py exercises disposable full-inventory lifecycles. tests/test_state_interference.py reconstructs the pre-D.4 fixture from the immutable D.5 baseline.
- Ignored results/m7d5-v1 holds preflight, reconstruction, examples, evidence, before/after source, original campaign backup, frozen public bytes, private solutions and owner instructions. Future live evidence belongs only in results/m7a-v1/private/discovery-d5-v1. Do not publish.


## M7-D.5-R | Offline continuation

- src/discovery_d5/continuation.py verifies the incident and historical code, projects the exact tail, binds two grants, checks backup and recovery, governs v2 POST worker evidence and replays timeout exclusions and breaker state.
- src/discovery_d5/policy.py hashes current and archived source trees. cli.py exposes review-v2, recover-v2, launch-v2, resume-v2, progress-v2 and analyze-v2. reporting.py checks settlement, bounded usage and protocol-specific progress and coverage.
- src/capability_bench/evaluation/scheduler.py attributes deadlines and waits for durable evidence. ledger.py acknowledges only committed exclusions. campaign.py records closure with or without exclusions. Legacy adapters.py and transport.py are unchanged from the evaluated D.5 baseline.
- tests/test_discovery_d5_continuation.py exercises disposable database copies with virtual rate time. Focused checks extend test_campaign.py, test_scheduler.py, test_transport.py and test_discovery_d5.py.
- Local results/m7d5-recovery-v1 holds incident copies, source snapshots, the approved scope, implementation.diff, approval verification, Owner.ps1 and reports. Never publish. Future live results belong in results/m7a-v1/private/discovery-d5-v2 only.

## S1 | Standalone cooperative recovery experiment

All source paths below are relative to experiments/swarm_recovery/. This independent package uses the standard library and does not import the production runner.

| Path | Responsibility |
|---|---|
| __init__.py, generator.py | Package marker, frozen cases, canonical hashes and paired history generation |
| environment.py | RecoveryEnv.reset, step and pure transition for local reports, optional clarification and shared reward |
| verifier.py | Prefix reachability, pair invariants, hold checks and final decision |
| policies.py | Four deterministic controllers with one local observation per call |
| runner.py | Manifest freeze, version checks, isolated SQLite run and recorded joint actions |
| analysis.py | Read-only replay, coverage, paired results, JSONL exports and interactive HTML comparison |
| ../../tests/test_swarm_recovery.py | Hand fixtures, invariants, channel budgets, malformed actions, exclusions and replay checks |
| ../../docs/research/swarm_recovery.md | Environment contract, architecture and measured development results |
| ../../results/swarm-s1/ | Ignored evidence, fresh verification copy and allowlisted portable package |

## Coding RL release 1

| Path from repository root | Responsibility |
| --- | --- |
| experiments/coding_rl/contracts.py and environment.py | Seeded assignment identity, observation isolation and one-step scoring |
| experiments/coding_rl/rack/ and billing/ | Generated Python defects, independent reference checks, replay graders, mutation tests |
| experiments/coding_rl/sandbox/ | Pinned Docker image and bounded source transport |
| experiments/coding_rl/validation.py and runner.py | Assignment audit, SQLite catalog, bounded process pool and CPU benchmark |
| experiments/coding_rl/analysis.py and evidence.py | Group metrics, exclusion accounting and fresh samples |
| experiments/coding_rl/live.py and reconcile.py | Primary edit experiment, durable reservations and fail-closed interruption handling |
| experiments/coding_rl/learning.py | CPU policy gradients with leave-one-out baseline |
| experiments/coding_rl/source_run.py | Single-submit model programs in Docker |
| experiments/coding_rl_temperature.py, coding_rl_diagnosis.py and coding_rl_wire.py | Temperature sensitivity, controlled replay and separate streaming example pilot |
| experiments/verify_coding_rl.py | Portable offline release verification with opt-in Docker |
| tests/test_coding_rl*.py | Agent boundary, families, recovery, training, execution and replay checks |
| docs/research/coding_rl.md | Release decision, experiments and verification commands |
| results/coding-rl-delivery/ | Ignored release bundle, validation copy and presentation |

## Coding RL V2 · Specific Labs, local candidate release

| Path | Responsibility |
|---|---|
| .specify/memory/constitution.md and specs/001-coding-rl-v2 | Spec Kit requirements, design, work breakdown, research, execution record, exclusions, rubric and cost |
| experiments/coding_rl_v2/cli.py | Local entry point for generation, export, verification, scaling, receipt review and packaging |
| experiments/coding_rl_v2/engine.py and pipeline.py | Proposal stream, residual fault coverage, process pool, SQLite audit trail, selection, version freeze and paired CPU experiment |
| experiments/coding_rl_v2/systems/ | Gateway replay, alternate strategy, certificate validation, exhaustive oracle, mutation checks and fixtures |
| experiments/coding_rl_v2/data/ | Original invoice application, two index designs, private direct and tiled checkers, workload and ticket |
| experiments/coding_rl_v2/package.py and harness.py | Harbor 1.4 packaging, worker constraints, strict response parsing and sparse terminal reward |
| experiments/coding_rl_v2/quality.py and independent.py | Recompile finalists, replay trusted workers, check the single-failure rule and run an independent small-input challenge |
| experiments/coding_rl_v2/protocol.py and release.py | Fixed-size rollout metrics, receipt validation, development sample, control verification and portable ZIP |
| tests/coding_rl_v2/ | Namespaced generation, verifier, protocol, CLI, restart, replay and packaging tests |
| results/coding-rl-v2/ | Ignored ledger, exports, scoped Harbor tool environment, raw local trials, balanced drafts, presentation and candidate bundle |

The operator manual is `results/coding-rl-v2/release/workspace/README.md`. Its links are relative to the packaged workspace. The same text is maintained in `experiments/coding_rl_v2/README.md`. The executable research core uses the Python standard library. An isolated Harbor installation handles the local Docker controls and optional offline import of previously authorized live evidence.

## Local repair training and transfer study · V2.1 to V7

[Experiment manual](../../experiments/capability_training/README.md) and [frozen protocol](../../specs/002-capability-training/protocol.md). All module paths below start in `experiments/capability_training/`.

| Location | What it does |
|---|---|
| `pilot.py`, `diagnostics.py`, `rollouts/` | Bind full starter prompts and usage to a request ledger, enforce literal edits, replay with Harbor and verify artifact handoff. |
| `generation/` | Fifteen small application definitions, trusted input generators, independent oracles, injected faults and public/private manifests. |
| `execution.py`, `verification/` | Isolated Docker worker, cached program grades, three controls per task, comparison mutants and CPU deadline test. The offline checker verifies portable evidence. |
| `fetch.py` and `training/public_data.py` | Hash-check one public base model snapshot and Django repair provenance. |
| `training/{records,policy,compute,experiment,rl}.py` | Persist claims and verified results, construct public observations, train token-matched SFT adapters and run uniform and adaptive GRPO. |
| `evaluation/{run,paired,evidence,diagnostics}.py` | Freeze and sample test policies, match every draw to its execution, compute repository-weighted estimates, export separate diagnostics and challenge passing programs. |
| `release.py` and `replay.py` | Assemble a checked ZIP from named inputs and stage a separate run without original trained weights or keys. |

The separate test package is `tests/capability_training/`. Ignored local artifacts include `results/capability-training/{pilot,grades,study}.sqlite`, `adapters/`, `evidence/` and the final report. The archive includes the exact V2 input task trees, but no base model weights or cloud credentials.

## V8 application repair

Local study under `experiments/full_application_rl/`. It keeps the earlier V2 assessment-style task trees and V7 adapters read-only. No change to the discovery service, shared schemas or prior frozen protocols.

| Module | Responsibility |
|---|---|
| `generation/`, `catalog.py` | Six deterministic domains, public projections, fault masks, semantic signatures and CPU queue |
| `core.py`, `env.py`, `cli.py` | Workspace transitions, host-side text environment and operator commands |
| `sandbox.py`, `runtime.py`, `handoff.py`, `portable.py` | Public Docker tools, revised grading supervisor, original Harbor submissions and export of new Harbor tasks |
| `independent.py`, `gates.py`, `validation.py`, `invariants.py`, `example.py` | Isolated controls, independent workload seed, judge challenges, oracle properties and worked API examples |
| `policy.py`, `pilot.py`, `transfer.py`, `store.py` | Local inference, two locked schedules, SQLite claims and seals |
| `demos.py`, `dataset.py`, `training.py` | Scripted training-only traces, assistant-token labels, guarded training plan and optional fitting code |
| `checks.py`, `replay.py`, `metrics.py`, `diagnostics.py`, `evidence.py`, `release.py` | Control joins, replay, estimates, exports and offline review archive |

Specs and frozen protocols live in `specs/003-full-application-rl/`. Tests live in `tests/full_application_rl/`. Ignored outputs are under `results/full-application-rl/`. Only `catalog/release/` is the accepted catalog. `public/` holds learner projections. Treat `evidence/`, `jobs.sqlite` and the review bundle as privileged material. The operator guide is `experiments/full_application_rl/README.md`.

## V9 interactive training and evaluation · 2026-12-19

The local V9 experiment reuses V8 application generation, isolated execution and public tool transitions. All V9 Python modules below are in `experiments/full_application_rl/v9/`.

| Module | Responsibility |
|---|---|
| `prepare.py` | `verified_split` checks admitted tasks and separates complete expert scripts and edit tuples. `build` collects scripted demonstrations and token targets. |
| `train.py` | `supervise` fits one adapter per seed. `eligible` checks mixed returns and `step` implements the conditional single-step objective. `load_adapter` verifies tensors. |
| `grammar.py` | `Processor` applies the command mask. `validate` replays a token sequence against public file names and line counts. |
| `trial.py` | `Episode` and `play` enforce action, token and clock budgets. `judge` delegates submitted workspaces to the isolated terminal grader. |
| `evaluate.py` | `schedule` fixes matched issues and batch membership. `inputs` validates policy identities and gates before `run` records fresh attempts. |
| `metrics.py` | `summary`, `diff` and `panel` report observed outcomes and family-balanced pairs, including null bounds. |
| `regrade.py` | `targets` reconstructs unique submitted grading keys. `report` retains original verdicts and reports discrepancies from fresh Docker runs. |
| `audit.py` | `run` verifies sources, records, control flow and aggregates. Local mode additionally checks the original model and tokenizer. |
| `bundle.py` | `build` exports an allowlisted review ZIP with a SQLite snapshot. `verify` checks the extracted inventory and reconstructs the analysis. |

`specs/004-interactive-training/` contains the frozen protocol and operator guide. `tests/full_application_rl/v9/` covers the experiment and private release. `results/full-application-rl/v9/` is the ignored evidence root. `jobs.sqlite` is authoritative. Only the public view from `generation.factory.expose` goes to the policy. The roster, supervision, adapters, evaluation lock, report, presentation and archive are private review material.

## V10 · Paired recovery training

`experiments/full_application_rl/v10/` adds the following paths to the V8 task, Docker and SQLite interfaces and V9 episode implementation.

| File | Inputs, responsibilities and outputs |
|---|---|
| `__init__.py` and `__main__.py` | Package and stage CLI. `main` and `resolve` load only the requested stage. |
| `curriculum.py` | `select` groups V8 training examples by script. `demonstrate` runs paired public histories. `encode`, `parity` and `verify` check masked target IDs and export training rows. |
| `parcel.py` | `build(index, seed=...)` supplies a timed delivery application. `_reference` enumerates feasible itineraries independently of the application's index. |
| `quota.py` | `build(index, seed=...)` supplies compute admission and rollover tasks. `_reference` recomputes remaining balances from accepted jobs. |
| `quality.py` | `run` schedules bounded Docker controls on two fixture seeds into the admission ledger. `verify` reconstructs expected verdicts and returns the primary manifest. |
| `fit.py` | `profile` measures the longest paired microbatch. `run` launches one `worker` per adapter. `checkpoint` and `identities` validate tensors, paired initializations and files. |
| `sampler.py` | `schedule` defines slots and budgets. `intervention` and `setup` produce an observable failure. `play` and `rollout` run policy turns from public views. |
| `evaluate.py` | `freeze` seals task, policy, setup and runtime identities. `resume` checks existing receipts. `block` and `seal` record generation ticks and terminal verdicts. |
| `reconstruct.py` | `rebuild` and `collect` replay public transitions. `run` regrades submitted programs in Docker. `verify` compares original and repeated grades. |
| `metrics.py` | `project` creates one outcome per learner attempt. `paired` and `cluster` compute family-balanced differences and task-level resampling intervals for `panel`. |
| `audit.py` | `run` verifies ledger seals, schedules, training records, evaluation states, rechecks and byte-identical exports. Local mode also applies the base tokenizer. |
| `bundle.py` | `build` snapshots two SQLite ledgers and packages the private review materials. `verify` checks a fresh extraction before CPU reconstruction. |

`specs/005-recovery-training/` holds the study requirements, frozen protocol, plan, implementation record and operator guide with the architecture and complexity analysis. `tests/full_application_rl/v10/` mirrors these stages. Under the ignored `results/full-application-rl/v10/` root, `admission/jobs.sqlite` holds admission evidence and `jobs.sqlite` holds the study records. JSONL and JSON files are exports. Adapters, private cases, report, deck and release ZIP stay outside learner workspaces.

## V11 · Calibrated repair probes and historical audit

Under `experiments/full_application_rl/v11/`, `history*.py` reconstructs old attempts, `contracts.py` and `tasks.py` define private applications, and `qualify.py`, `diversity.py` and `revision.py` audit controls and shape overlap. `gateway.py` is the trusted local release entry. `api.py` provides session mechanics. `draw.py`, `journal.py`, `inference.py`, `calibrate.py`, `scoring.py` and `analysis.py` separate sampling from grade replay. Follow-ups, trainer and load controls, plus the private evidence builder are described in the [module map and architecture](../../specs/006-critique-remediation/README.md).

`tests/full_application_rl/v11/` contains regression and negative controls. `specs/006-critique-remediation/` holds protocols, evidence notes and a review tracker. Private ledgers, JSON exports, interactive report and review ZIP live under ignored `results/full-application-rl/v11/`. Only material returned by `gateway.public_release()` and the public episode channel is intended for a policy.
