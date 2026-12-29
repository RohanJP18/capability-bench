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

## Repository boundary

The independent [Swarm Recovery benchmark](https://github.com/RohanJP18/swarm-recovery) owns the multi-agent environment, tests, traces and slides. Capability Bench retains the coding pipeline and evaluation scheduler. Neither runtime imports the other.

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

## V12 repository repair and supervised examples

All Python modules below are in `experiments/full_application_rl/v12/`. The [phase index](../../specs/007-repository-sft-v12/README.md) and [measured review](../../specs/007-repository-sft-v12/review.md) describe the operating protocol.

| Modules | Interface and ownership |
| --- | --- |
| `sources.py` | `get`, `extract` and `deps` acquire pinned inputs and check source identities without importing project code. |
| `sandbox.py` | `batch`, `native`, `baseline` and `Episode` implement the trusted Docker runner and separate interactive shell. |
| `contracts.py`, `generation.py` | `catalog`, `singles`, `compose`, `materialize` and `task_view` define cases, scoped interventions and the public projection. |
| `verification.py` | `qualify`, `observe`, `assess` and `score` produce controls, evidence and grades. `connect`, `replace` and `read` own the local SQLite evidence stages. |
| `partition.py` | `freeze` assigns repository groups, checks syntax fingerprints and removes redundant records. |
| `policy_worker.py`, `evaluation.py` | `solve` searches using public information. `campaign`, `replay` and `grade_campaign` persist the protocol, resume attempts and run paired scoring. |
| `runtime.py` | `controls` checks the joint alternatives and runtime. `collect` holds locally declared shell trajectories for review. |
| `curation.py`, `audit.py` | `curate`, `messages`, `export` and `audit` apply training filters, set message weights and recompute evidence consistency. |

Regression and integrity checks live in `tests/full_application_rl/v12/`. Local archives, SQLite evidence and private exports are under `results/full-application-rl/v12/` and excluded from Git.

### V12 local expert study

All modules are in `experiments/full_application_rl/v12/` with matching `test_<name>.py` files in `tests/full_application_rl/v12/`.

| Module | Entry points and data boundary |
| --- | --- |
| `provision.py` | `provision` binds locked projections to the local image. `smoke` and `tamper` check Docker. `ReplayEpisode` accepts only pinned action prefixes. |
| `coupled.py` | `generate` resolves imported call edges. `target` and `chain` use the development profile. `qualify` and `positives` check controls and native outcomes. |
| `experts.py` | `prepare` and `prepare_edges` generate public packets. `apply` replays scoped function edits as data. |
| `quality.py` | `collect` and `edge_collect` verify reviewed answer digests and record repeated fresh observations in SQLite. |
| `calibration.py` | `initial` is the separately authorized paid path and should not be used for replay. `paired_grade` and `summarize` use existing responses. |
| `release.py` | `build` checks controls, split membership, paired outcomes, replay, clusters, masks, exports and digests. |

The [engineering review](../../specs/007-repository-sft-v12/review.md) lists individual artifacts under `results/full-application-rl/v12/completion/`. No original discovery table changed.

## V13 · task generation discovery

The [versioned amendment](../../specs/008-production-repair/generation-v1/spec.md) and [gate ledger](../../specs/008-production-repair/generation-v1/review.md) accompany `experiments/full_application_rl/v13`. Tests use the same module names under `tests/full_application_rl/v13`, with `test_pipeline.py` exercising the CLI. Evidence remains local under `results/full-application-rl/v13/generation-v1`.

| Module | Responsibility and scope |
| --- | --- |
| `records.py` → `graph.py` → `capabilities.py` | Pin bare Git sources and roles, index definitions and call sites, join observed inputs, withhold credit without reviewed witnesses. |
| `history.py` → `features.py` | Reconstruct exact parent/child Git changes and reject ambiguous dependency closures. |
| `mutation.py`, `coupling.py`, `stateful.py` | Enumerate edits, compare restricted function projections, check every repair mask and minimize legal action sequences. Only reviewed projections may run in local network-disabled BuildKit. |
| `verification.py` | Check paired panels and challenge denominators from supplied records. A worker's identity and reviewer independence must be attested externally. |
| `partition.py`, `attacks.py` | Cluster by lineage and content, enforce joint quotas, detect public hints and attempt train-index transfer. |
| `calibration.py`, `selection.py` | Construct matched schedules, compute conditional metrics, allocate development sites and search a constrained demonstration pool. These functions make no requests to providers. |
| `benchmark.py` → `__main__.py` → `evidence.py` → `replay.py` | Admit bounded CPU work, dispatch discovery, preserve SQLite evidence and verify hashes. The CLI has no production execution authority. |

`inputs/` contains pinned bare objects. Each named trial owns a separate `evidence.sqlite3` and derived `report.json`. The external lock on `manifest.json` binds the hash chain, code, tests and amendment. Exact byte verification and repeat execution answer different questions. The local evidence excludes publication rights, credentials and paid authorization.

### PR13 parent P1 · fixture controller

The following paths are relative to `experiments/full_application_rl/v13/`. A matching `tests/full_application_rl/v13/test_<stem>.py` holds directed and adversarial tests. Discovery commands keep their own directory. All controller outputs are local and untracked.

```text
check T13 --study fixture
  T01  records.py + ledger.py        bind study, reserve, fence, record, replay
    └─ T12  operations.py           admit work within resource and queue limits
         └─ T04  sessions.py         mutate only the public in-memory workspace
              └─ T05  grading.py    evaluate a frozen copy with private cases
                   └─ T13  pipeline.py    run three fresh fixture trials
                         ├─ SQLite job, event and receipt rows in temporary storage
                         └─ proof/objects/<sha256>.json → atomic proof/T13.json
verify T13 --study fixture --lock <external SHA-256>
  resolve immutable parents → verify bytes and code → reconstruct assertions
```

Each report also binds all earlier fixture prerequisites. This order is a P1 proof dependency, with no qualification of a new source. `__main__.py` explicitly registers the five commands. `records.py` rejects noncanonical JSON, handles raw blob hashes and separates fixture receipts from live authority. Each generated report includes a fixed version, interpreter and SQLite identity, input map, typed payload and measured local timings. A new pointer never overwrites prior objects. The verifier takes its trust anchor from the separately recorded hash. An unanchored read checks internal consistency only.

| Component | Algorithm and alternatives | Cost and limits |
| --- | --- | --- |
| T01 | One SQLite WAL writer serializes claims and records intent before the simulated handoff. SQLite can atomically update balances and fences across a crash. An append-only JSONL file alone lacks this transaction. The fixture disposition signer is a public test vector. | With J physical jobs and E events, indexed claims and event insertion have logarithmic index costs plus scans of active attempts, the rolling quota window and matching episode rows. One write lock and full synchronization limit throughput. Audit scans records and payload bytes, uses indexed checks and keeps reconstructed rows and decoded payloads in memory. Historical draw search is linear. |
| T12 | Explicit queue, quota window, hard deadlines and supervisor signals separate resource exhaustion from a bad solution. The simulator can deterministically advance a clock. It cannot measure an actual guest. | At W slots the scheduler holds at most 2W ready jobs, W active slots and 100 pending writer events at the backpressure threshold. Selection scans O(W). Mass expiry can take O(W²). Sliding window updates are amortized constant per charge. Retained IDs grow with jobs. |
| T04 | Copy the file map at transitions, stage edits before publication and compare the request digest to replay a duplicate. The host records the registered probe result separately from arbitrary output. | For F paths, B public bytes and D patch bytes, hashing and ordinary edits take O(B + D + F log F) time. Distinct snapshots retain path maps and changed strings. A 32-action cap bounds history. No shell, interpreter or VM executes the submitted text. |
| T05 | Compare replicated typed observations against positive and negative panels. The billing adapter recognizes four exact fixture programs and withholds unsupported inputs. | For V variants, R repeats, P case checks, N native IDs and B evidence bytes, time and materialized evidence scale as O(VR(P + N) + B) with fixed-width values. Human independence and real process attribution require external evidence. |
| T13 | Check the expected public trajectory and grades, rebuild receipt and job IDs and compare semantic identities across separate runs. Preserve timing and boot IDs outside the semantic result. | For K proof bytes and F input bytes, a fixed five-stage graph needs O(K + F) reading and O(K + F) memory in this implementation. Stage checks may read earlier parents repeatedly. Full-file hashing and durable object writes limit larger runs. |

`results/full-application-rl/v13/fixture/proof/` holds the five pointers and immutable object revisions, including directed test histories. The temporary ledgers are destroyed after their event and audit projections are captured. This path has no supplier credentials, provider dispatch, guest launcher, model trainer or dataset release operation.

#### P1 replay identity and failure handling

- `ledger.py` applies the rate window through recorded handoff. Unknown dispatch, clock reconciliation and revocation are recorded separately. The last durable timestamp lets a stop instruction take effect even when the clock source fails. A failed flush fences its job outside the rolled-back write. The grade clock is independent of the action clock. Checking the transitive parent graph adds one indexed lookup per ancestor and reads the referenced bytes. Across a chain of J jobs, the aggregate number of checks can grow as J².
- `sessions.py` uses an issued session handle for local authority and a study-and-boot identifier for each public trial. Prefix and suffix removal and an application check cost linear time in touched content plus output. Single-hunk patches can reject widely separated changes that exceed the transport bound. `grading.py` keeps outcome vectors for each mutant and replay separately. Hand-calculated examples cover a closed family of programs.
- `pipeline.py` checks the normalized vectors before projecting invocation records onto the physical trial IDs. Replay verifies public and private observations without issuing jobs. The sampled clock, memory and commit times are local counters. The signed study, authenticated supervisor, independently reviewed outcomes and release graph do not exist in this fixture.

#### P1.5 recovery and evidence costs

- `ledger.py` owns dispatch for the integrated local path. A synchronous refusal returns a never-started claim to UNSENT. An admitted interruption becomes RECLAIM_PENDING. An independent fixture signer attests cleanup for that boot and incident. SQLite retains the pending state on missing, stale or late evidence. An expired watchdog requires a fresh study. This trades utilization for conservative accounting during restart. Each disjoint dispute is rare and scans prior accepted events in topological order. For R receipt events and E parent links, propagation takes O(R + E) traversal work plus decoding bytes, sorting D affected IDs and D indexed database updates. Extra memory scales with D and the largest decoded record. Cold integrity stops reside in the same fixture database, independently committed after failed open. Losing the whole store is outside this simulation.
- `operations.py` remembers completion time against its own in-process handle and holds interrupted slots until reclamation. Identity lookup has expected constant cost in the fixture maps, which retain O(J) audit entries for J physical attempts. The standalone simulator cannot enqueue a second attempt for a ledger-owned ID. The ledger allocates a fresh fenced identity for the single allowed retry.
- `pipeline.py` validates all 58 event positions in each billing trial, including the completion time before each receipt. Cancellation with cleanup uses full ledger replay including B stored object bytes and O(J) job records. The event and object scan is linear in encoded input before indexing and verification. Entire decoded objects remain memory-resident during replay. Successful trials do not pay a full additional replay per action. [Measured local evidence](../development/handoff.md#parent-p15--interrupted-work-and-disputed-grades) includes crash distributions and latency samples.

#### P1.6 controller interfaces

`ledger.py` anchors the clock of a booted workflow to the first committed control observation. The same per-episode indexed join covers jobs without a boot record using their first claim. `operations.py` tests the actual ticket state in expected constant time and checks the resource sample even on a synchronous rejection. `sessions.py` keeps each unique (path, first, last) in the original order. At most five intervals are validated with at most five linear scans of the files' lines. `pipeline.py` separates the replay ordinals within each fixture report. Hash-set uniqueness checks cost expected O(J) time and space across J jobs. See the [P1.6 results](../development/handoff.md#parent-p16--per-ticket-admission-episode-timing-and-replay).

#### P1.7 evidence ownership

[Worked example and timing](../development/handoff.md#parent-p17--grade-provenance-and-durable-host-stops). `ledger.Config.mode` distinguishes accounting, episode and control study digests. The latter two require a scheduler admission and completion. `operations.Scheduler.supervise` binds the fixture reporter to one writer boot. The ledger appends `HOST_HOLD` before an incident can be forgotten. Latest hold lookup uses a partial SQLite event index. The set of fixture causes is bounded. Recovery for transient incidents must match the boot and full set. A stale backup, lost host or unverified restart cannot self-clear. A hold adds a synchronized database commit when the signal set changes. This favors recovery correctness at the cost of a stalled grant if reconciliation is impossible.

`pipeline._trial` schedules the baseline and real fixture submission. `_control_trial` uses a second temporary SQLite database for the controls. `_grade_input` reconstructs the submitted files and checks the initial and final identities. `_validate_stream` rebuilds the expected receipt chain independently for each stream. For a patch of P bytes on a fixture tree of B bytes, materialization and hashing take O(B + P) work and memory under the bounded two-file program. Independent control inputs cost another study open and freeze per repetition. The small extra I/O keeps controls from parenting a trajectory and makes a grade join auditable.

#### P1.8 validation at receipt time

`ledger._parents` verifies durable object bytes. In an integrated study it also resolves the associated leases, payloads and parent IDs. `grading.verify_fixture_effect` validates those relationships before a result becomes visible and again from the event log in `ledger._replay`. Each episode starts with a boot, keeps the task, draw and seed fixed, and carries an ordered chain of at most 32 tool actions and a final grade. The control grammar is restricted to four separate inputs. The account-only simulation has no authority to supply either stream. `pipeline._grade_input` preserves original exhaustion reasons and restricts unsupported or inconclusive outcomes to diagnostics. The independent-of-clock simulated public action limit and ledger lease limit are both exercised in [the P1.8 checks](../development/handoff.md#parent-p18--budget-limits-and-trusted-grade-receipts).

Reconstructing the public prefix adds up to O(A²) transitions per complete bounded episode with A actions, plus decoding, hashing, indexed ancestry traversal and workspace checks. Each transition copies a bounded fixture workspace and reads the affected text. At most 34 records participate in a single chain. Storing each checkpoint can require O(A × B) bytes for B workspace bytes, plus event and receipt data. This deliberate replay cost supports inspection on one local fixture. Large live repos require separate qualification and profiling.

#### P1.9 public observations

`pipeline.public_execution` combines study, writer boot and the control attempt. The control job already incorporates the task, policy and draw. The physical ID includes the retry fence. `grading.verify_fixture_effect` independently reconstructs the required baseline and ordered actions for that control lease. Within an admitted public chain, `sessions._policy_payload` uses an inert digest for an invalid envelope. Each malformed turn stores a fixed-size digest. Creating that digest visits its bounded input and sorts dictionary keys. For N input bytes and K dictionary keys, processing is linear in bytes plus O(K log K) key comparisons in the worst case. The temporary serialization can use O(N) memory. This preserves failure provenance without retaining malformed text. It cannot recover the text, and a simulation running in one process still depends on its trusted writer. See [P1.9](../development/handoff.md#parent-p19--draw-isolation-and-invalid-requests).

#### P1.10 admission order and diagnostic coverage

`ledger._predecessor` checks the latest committed receipt for the episode seed. The control must precede tool zero. A later tool needs the previous ordinal and a nonterminal state. The grade requires a terminal tool submission. The ledger binds that receipt ID when admitting the child, checks it on receipt creation and reconstructs the expected parent at each admission during audit. The lookup filters by indexed episode seed and orders matching local events by sequence. Physical attempts per episode are bounded by the action and retry limits. Checking the predecessor scans its verified ancestry. This adds another bounded prefix traversal per admission, with quadratic cumulative visits over the action count in a linear chain. The simulated scheduler cannot use an observation from a later event even when two claims coexist.

`grading._declared_diagnostic` reconstructs the two pre-collection checks and reference health identities for a complete tree. Syntax and missing-module checks recognize fixed producer bytes while retaining the starter consumer. They do not execute or import arbitrary code. The two new cases add constant registry entries and require hashing all input bytes in the tree. They supply no native diagnostic evidence. [Current receipts and tests](../development/handoff.md#parent-p110--causal-admission-and-two-file-failures).

### P1.11 · time limits in the fixture

`ledger._workflow_deadline` uses the first committed control observation to cap tools at ten minutes. `_admitted_at` and `_cutoff` apply the dispatch watchdog. A refused job consumes no runtime allowance. An interrupted job requiring signed cleanup still inherits its first launch limit. The earlier grant expiry always wins. This separates queue time from execution time without granting extra time on a retry. The accounting-only fixture keeps its own claims clock.

The queries use SQLite indexes on episode, job, and physical attempt with event type. For N stored attempts and E events, each lookup costs a B-tree descent plus the matching rows and their event lookups. The episode scan is bounded by 32 tool positions, control and grading jobs, and two attempts per job. Additional timekeeping uses constant scratch space per active operation. Durable writes still serialize at one writer. [Measured fixture results](../development/handoff.md#parent-p111--start-clocks-at-admission) include the index and reporting overhead of local commits. The proof counters in `pipeline._assertions` describe the quantities actually observed. Negative behavior tests in the ledger, scheduler and pipeline suites remain separate.

### P1.12 · failure disposition

`ledger._workflow_job` applies the control slot rule at claim and cold replay in constant time. The ledger checks ancestry and the submission bytes for a failed grade as it does for a successful grade. `grading.grade_failure` binds an allowed cause to the physical grade execution and observed final tree. This permits only a quarantine with null terminal and workspace values. A bare unbound failure is insufficient. The reason is a trusted fixture observation and has no authority as a live diagnosis.

`pipeline._record` stops the failing workflow and retains the audited ledger trace and referenced objects before the temporary study closes. `GradeQuarantined` carries a failure digest to the CLI. The wrapper never updates the success pointer on that branch. For B bytes across the failure stream and E events, export adds an O(B + E) traversal plus canonical key ordering and filesystem synchronization. It buffers the bounded fixture in memory. The failure object is local and cannot satisfy the T13 verifier. A persistent native workflow must retain the underlying storage across process loss. [Reproduction](../development/handoff.md#parent-p112--retain-inconclusive-grades).

### P1.13 · rejected grades and earlier trials

The [P1.13 measurements](../development/handoff.md#parent-p113--recover-the-full-grading-history) include failures on the final grade. `pipeline._snapshot` binds a stream's receipts to the archived object bytes after a ledger audit. `billing_lineage` now starts from declared comparison vectors. Each grade comes from a separate invocation on the submitted files. `_recordable` permits the exact reference structure and bounded numeric deviations. Retain both vectors for a numeric disagreement. Unknown structure, unexpected text and exceptions receive a cause without forwarding arbitrary messages. `_record` preserves prior streams alongside the failed stream. `_stream` also handles ordinary interruptions in a still-open study. When even the current ledger audit fails, a missing trace leaves the workflow blocked.

Each nominal invocation buffers at most six bounded streams across three trials. Snapshot copying takes one pass over the materialized bytes plus the ledger audit and canonical encoding. The tradeoff is retaining earlier observations until the end instead of dropping them on closing each database. A failure object is local and cannot promote itself. Hard process loss before export or unavailable storage can still interrupt the temporary T13 demonstration. The separate T01 interruption results concern a persistent ledger.

The ledger validates a contradictory grade against the same job and parent identities at commit and on audit. A contradiction involving a previously successful result triggers a scan of the receipt graph and invalidates the result and dependent receipts. Time is proportional to the number of records, encoded bytes and dependency edges plus indexed updates. Retain at most one opposing success for an originally quarantined job. A duplicate can never publish that success.

### P1.14 · study boundaries and limits

`pipeline._stream` owns one SQLite lifetime. Entry and freeze precede the first record. A successful stream enters the ordered history once, before close. An error during close therefore preserves that stream. A failed startup records the stream index, mode and failure phase with an empty current trace. The preceding streams stay intact. The episode ledger closes before the synthetic controls start. This uses one writer handle at a time and retains the earlier six-stream memory bound. Simultaneous machine loss or failed storage remains outside the temporary demo's guarantee.

`operations.Scheduler.reclaim` carries the original absolute deadline for public probes, tool actions and clean builds into one retry. Recovery, requeue and dispatch can each exhaust the allowance. A fresh boot operation retains its separate startup ceiling. Computing an inherited deadline takes constant work and one time value per recovered job. `ledger._accounting_payload` checks scope and role at commit and replay. Policy scores cannot be stored on the opaque accounting path. Validation parses canonical bytes and visits the data once, using memory proportional to encoded size plus sorted key overhead. [Measurements and retests](../development/handoff.md#parent-p114--nonoverlapping-studies-and-fixed-retry-budgets).

### P1.15 · incomplete diagnostics and late responses

If a normal audit fails, `pipeline._partial` walks consecutive events from the study freeze. Check sequence numbers, time order, event links, receipt identity and independently addressed object bytes. Stop before the first unusable event. An unreadable object leaves a reason and identifiers. Its data is excluded. The fallback sets the audit to null and flags the entire observation as untrusted. The 128-event limit exceeds the largest normal fixture stream of 42 events. Processing and storage are proportional to the bounded records and verified bytes, plus JSON key ordering. This diagnostic path has no release authority.

`ledger._flush` measures elapsed time around a staged object write. For active work the earlier lease or operation limit wins. A signed late disposition is allowed after expiry of the original lease, with a separate 30-second write limit. A timeout or time reversal rolls back the disposition and retains an unknown send's full reservation. One file write supplies both the disposition and the receipt. Clock sampling has constant cost per operation. Serialization, hashing, SQLite synchronization and disk latency dominate. The simulation detects a slow return. It cannot preempt a blocked kernel operation or provide a live independent supervisor. [Verification results](../development/handoff.md#parent-p115--partial-records-and-late-write-limits).

### P1.16 · dispatch ticket

`ledger.dispatch_local` reconstructs a canonical `operations.Job` in the broker from the physical lease ID, operation and inherited deadline. It compares all fields before admission or supervision, then passes only the reconstructed value to the scheduler. The fixed profile excludes arbitrary workflow, study or family names. This costs one ticket per handoff and a comparison over the fixed fields. The profile is deliberately specific to the single-workflow fixture. It provides no routing authority for live work. [Retest and receipts](../development/handoff.md#parent-p116--broker-owned-scheduling-metadata).

### P1.17 · scheduler expiry

`ledger._episode_limit` derives the absolute public boundary from the committed baseline. Only a grade admitted after reaching that boundary may use a nonterminal checkpoint. `Ledger.grade_source` reads the parent fixed at admission. `grading.verify_fixture_effect` reproduces the public session and `sessions.Controller._timeout_submission` closes that copy with its original action list, production delta and TIME_CAP. The final grade receipt stores this submission. Audit derives the cap independently from the recorded observation and admission times. A previously committed terminal status is never overwritten. Pending cleanup, outstanding sends and expired action attempts retain their own disposition.

This adds an indexed search by episode seed and a bounded prefix replay. With A ≤32 actions, replay performs A transitions, hashing the visited workspace bytes and retaining bounded session snapshots. Grade admission requires no model inference or extra tool slot. The [six timeout tests](../development/handoff.md#parent-p117--time-cap-grading-on-the-durable-workspace) distinguish a late correct edit from a correct saved workspace. This covers a simulated clock, one fixture application and one writer.

### P1.18 · first scheduler and late evidence

`Ledger.dispatch_local` now confirms a current claim and clock, remaining lease life and outstanding holds before delegating incident reporting to a scheduler. A rejected worker has no callback to the durable host hold. `Ledger.queue_late` preserves each distinct, validated observation while the attempt is UNKNOWN. `Ledger.disposition` returns the content to sign. It confers no authority. `Ledger.reconcile` checks the adjudicator and verifies the prior event chain and observation bytes before releasing a hold with deposited evidence. It atomically records the disposition and selected object in SQLite. The other objects remain referenced by the ordered LATE events. A signed loss consumes the full reservation. The original single observation protocol still works. No migration or change to the frozen reference vectors.

For E events and D distinct observations of one physical attempt, the existing `by_attempt` index locates the ordered observations in O(log E + D) time with O(D) working memory. Each observation adds one event and one immutable object at most. Scanning the growing list for each insert and replaying duplicate checks can cost O(D²) across D deposits. Settlement adds a study replay and reads the committed objects. Stronger protection against damaged evidence costs writer time. The [disputed-usage tests](../development/handoff.md#parent-p118--scheduling-authority-and-disputed-usage) cover one and two deposits on a fixture writer. No provider throughput estimate follows.

### P1.19 · job authority and clock sample

`ledger.Ledger._admit` takes the previous durable time as a lower bound, lets the writer sweep expirations and takes that transaction's time as the upper bound. Reject any request outside this closed interval. Use only the upper bound to timestamp ADMITTED and set the scheduler's watchdog. The lease and episode deadlines still apply independently. The caller cannot lengthen a watchdog by supplying a timestamp. With observation at 100 ms and admission at 117 ms the 30 s boot watchdog ends at 30,117 ms, unless an earlier deadline applies.

`dispatch_local` checks complete claim identity, one-shot eligibility and episode parents before any job-supplied signal. If the first authorized supervisor has already placed a hold, another valid claim may add its own incident on that queue without starting work. Direct supervisor events still reach `_report_host` independently. The incident path and scheduler handoff remain serialized by the ledger lock. This uses constant additional memory and no extra durable transaction for a successful admission. Checking a stale caller can incur the normal expiration sweep over active attempts. Ancestry verification reads the bounded episode prefix before granting authority. The [regression results](../development/handoff.md#parent-p119--validating-every-dispatch-on-the-broker-clock) cover simulated clocks and default-clock local boots.

### P1.20 · producer identity

`ledger.fixture_inputs` returns the fixture lock with file digests, Python version, platform, SQLite version, scope and phase. `ledger._accounting_config` derives the tool and grade IDs from that profile in the crash child, reopener and ordinary accounting checks. `validate_fixture` recomputes the expected profile once per validation and passes it to the independent event constructors. `pipeline._inputs` uses the same profile in fixture packaging, billing execution and verification. `_build` rejects any supplied profile different from the running environment. Stage and job receipts bind the canonical profile with a producer-specific domain. The study and input identifiers retain their own domains. No field or storage migration. Earlier profiles remain reproducible with their corresponding archived producers.

If S is the total input size and F the number of lock entries, a fresh fingerprint reads S bytes and canonical key sorting takes O(F log F) comparisons. The lock stores O(F) digests, with file reads bounded by the largest individual input. Each independent process verifies local files. This costs extra reads during the process-cut series. Caching a single producer for the lifetime of a mutable checkout could miss runtime or source drift between assembly and verification. The [runtime identity regressions](../development/handoff.md#parent-p120--receipt-identity-includes-the-runtime) simulate metadata drift. Live binary and artifact attestation is outstanding.

### P1.21 · independent replay of a disputed action

`ledger.Ledger._replay` verifies both observations against the exact recorded episode prefix. For two valid tool actions in one physical slot, the second receipt can describe an individually valid outcome. It remains a CONFLICT artifact. Neither alternative can become the parent of new work. A malformed action still fails independent reproduction. For a grade contradiction the replay still requires the original verified failure or the counterclaim against a failed grade. Both paths must reconstruct the exact set of quarantined descendants. The change adds a constant-time comparison after the existing bounded action replay. Descendant invalidation scans the prior receipt graph in commit order and holds the affected set in memory. Its cost depends on receipt bytes and parent links. See the [two cold restart cases](../development/handoff.md#parent-p121--replay-of-competing-tool-actions).

## LG1 · local generation study

The [local design](../../specs/008-production-repair/local-generation-v1/plan.md) and [versioned rules](../../specs/008-production-repair/local-generation-v1/contracts.md) describe the target. The implementation is partial. Current path `experiments/full_application_rl/v13/local_generation/` has this division of responsibility.

| Path | Implemented interface and boundary |
| --- | --- |
| `__init__.py` and `__main__.py` | `prepare` pins open family subsets and a producer digest. `check` runs a discovery study. `verify` reads an externally pinned release offline. The protected path returns incomplete without executing it. |
| `sources.py` | `intake` validates regular Git objects, paths, license bytes, exact suites and ancestry. `historical` restores one parent under selected fix-side tests for the reviewed regression list. `place` and `issue_key` check projections, with no right to authorize roles. |
| `runtime.py` | `request` and `run` use the earlier V12 BuildKit wrapper for one nonroot build with network disabled. `validate` checks pytest phases, imports and file digests. `control` prepares fixed open variants for the reviewed range experiment. |
| `tracing.py` | `Trace` gathers lines and calls during tests. `joins` proposes nested calls. `causal` is a narrow two-site scalar check. Full causal registration against actual instruction offsets is outstanding. |
| `generators.py` | `sites` and `transform` create reversible edits. `propose` emits B and D leads. `history_leads` uses batched Git diffs. `restore` constructs exact inverse overlays. `sequence` uses parent bounded search. `screen` compares native cases with the healthy suite. |
| `oracle.py` and `verification.py` | Ordered typed frames, ticket and role validation, detached verification helper, range panel, local consistency checks and delegation to parent controls. No independently signed confirmation results. |
| `diversity.py` | Affected spans, duplicate graph estimates, quota assignment, static site keys, two lookup projections and rate checks. No evidence of completed global selection or attack clearance. |
| `audit.py` | SQLite intents and outcomes, SHA-256 chain, manifests, `schedule` for bounded process pools, `audit_pilots` for offline checks, test-only coordination transport. |
| `tests/full_application_rl/v13/local_generation/` | Corresponding eight test modules and package initializer. Local Git archives and Docker are required to reproduce the live subset. |
| `results/full-application-rl/v13/local-generation-v1/` | Local archives, source selections, independent run directories, timing trials, TDD receipts, review locks, replay utilities and diagnostic exports. These ignored local files will not accompany a source-only commit. |

```text
bare Git clones → reviewed package + selected upstream tests → fresh BuildKit subprocess
                    ↓                                       ↓
             history and overlays                    healthy baseline + trace
                    ↓                                       ↓
             older implementation                       AST edit
                    └────────── cold runs of the same native tests ────────┘
                                               ↓
                          host comparison + SQLite + external digest
                                               ↓
                                 offline audit of discovery
```

A separate registered coordinator, evaluators and independent authors are prerequisites to scoring. This diagram ends at demonstrated discovery. No earlier V13 fixture or sealed study supplies a real discovery outcome.

### LG1 discovery replay and scope

* `local_generation/__main__.py` expands each discovery request into two baseline attempts, an optional trace, the registered interventions, reviewed historical snapshots and matched CPU trials. Every job is recorded before dispatch. Protected execution remains unavailable.
* `audit.py` reconstructs the exact ordered jobs on publication and on offline verification. The 12 approved historical source digests are development-only. `generators.py` restores the full history in windows of 16 object batches with a per-lead fallback on an oversized batch. Each admitted behavioral edit gets a fixed witness and preservation case. An incomplete trace is ineligible for behavioral and dependency proposals. Static history remains separately auditable.
* `results/full-application-rl/v13/local-generation-v1/` is local evidence, excluded from Git. Read `review/<version>/freeze.json` with the externally recorded SHA-256. `tdd/` contains individual red and green receipts. `dependency_feasibility_03.py` inventories static and observed edges. `replay_transfer_03.py` compares exact repair transfers and duplicate groups. `control_coverage_03.py` checks the finite control grid. `paired_audit_03.py` compares two cold runs using their retained locks. These reports establish development measurements only. See the [handoff](../development/handoff.md#lg1--implementation-corrections-and-evidence-limits).

### LG1 follow-up after formative-03

`runtime._protocol` checks outer fields, test result types, resource counters and complete import ordering. `tracing.Trace` distinguishes normal return opcodes from unwinding and unsupported outputs. `oracle.unframe` accepts only explicitly declared exception types. `audit.register` can bind a behavioral nomination only to a single visible assertion line. `audit.paired_result` compares the entire repeat pair before interpreting the witness and checks the edited module was imported. `audit._recover` examines a temporary copy with committed SQLite WAL frames for an incomplete study. It never resumes an attempt. `audit.timing_receipt` checks the scheduler interval against the corresponding event latency.

`diversity._wire_budget` accounts for caller payloads and added literal fingerprints before process creation. `registered_sweep` checks an externally supplied commitment before lookup expansion. Its output contains plan digests only. `verification.diagnostic_bridge` exercises two fixed replacements on reviewed code. It returns aggregate counts, keeps eight physical receipts on the local test side, and has no scored authority. `forensic_04.py` replays previously observed positives against counterexamples. `diagnostic_04.py` recomputes the targeted comparisons and checks the independently persisted bridge receipts. The negative run `drift_03.py` remains authoritative on the unresolved larger replay failure.

### LG1 follow-up after formative-04

The 19 local Python files remain in the same locations. In `generators.py`, `valid_assertion` checks historical assertion lines, `bind` ties the control to the affected module, and `guard_transfer` applies a post-inspection source-only repair rule. `audit.register` commits its prediction before both interventions. `audit.paired_result` labels exact restorations separately. `runtime.guarded_build` serializes local builder access. An unresolved launch leaves a persistent hold. `Ledger.end` now returns elapsed nanoseconds through the result commit. `schedule` and `complete_plan` join that interval to its CPU attempt.

`diversity.isolated_graph` bounds the projected records and streams ancestry to an isolated graph process through a separate local file. `_literals` uses normalized identifiers as well as abstracted constants. `verification.check_controls` requires a distinct hidden behavior and untouched control. CLI verification excludes schema-less archives. The locked diagnostic reader handles the existing pilot set only.

Under the local results directory, `ceiling_05.py` checks the necessary terminal syntax against the earlier source inventory. `diagnostic_05.py` reads the current discovery and test-only receipts and computes the duplicate graph. `guard_05.py` and `disjunction_05.py` check exploratory Boolean repair rules on the same development examples. Only these local diagnostics read the fitted rules' results. They cannot populate a scored cohort.

### LG1 observed data flow and cost boundaries

```text
pinned open Git objects → package, test and wheel digests → duplicate Docker baselines
                                 ↓                                ↓
                         history overlays             trace → witness and control
                                 ↓                                ↓
                      reviewed revisions               bounded intervention pairs
                                 └──────────┬─────────────────────┘
                                   SQLite intent and result log
                                               ↓
                                   offline replay and attrition
                                               ↓
                          local graph and exploratory shortcut checks
                                               ↓
                                  HOLD · no task or reward export
```

Let P be package bytes, C screened mutations, A ancestry rows in the spool, F families and N graph records. The source-only rule walks package syntax again for each eligible Boolean toggle, about O(CP) time for ordinary Python trees and O(P) temporary space per mutation. This simple scan avoids leaking repair locations to the rule. Repeated parsing would dominate on large packages. A future incremental index would need equivalence checks against full recomputation. Each mutation and reviewed history still incurs repeated fresh Docker builds. There is no GPU or model work in that path.

The graph subprocess inserts ancestor pairs into a keyed SQLite table, O(A log A) index work with O(A) temporary storage. It streams shared IDs in order. Family union uses path compression and a lexical root, with worst case O(F) for a single find. It does not balance by rank. This avoids repeating thousands of ancestor strings in every serialized projection. For N records the exact graph still considers up to N(N−1)/2 pairs. At 10 and 1,000 records these are 45 and 499,500 pairs. A request for 10,000 is refused above the 4,096-record cap. The stricter fragment and byte caps can stop a smaller request. See the [plan](../../specs/008-production-repair/local-generation-v1/plan.md#r12--bounded-graph-cost) for nested comparison cost. No throughput at those larger sizes was measured.

### LG1 follow-up after formative-05

* `generators._parse` localizes the handling of historical SyntaxWarning messages. Genuine syntax errors still reject a variant. `ranked` scopes overlap and caps to family. The order for R proposals costs O(R log R) comparisons plus canonical edit encoding and hashing. `guard_transfer` now includes compound negation and comparison-chain checks. The additional per-function subtree scans can be quadratic in heavily nested syntax. Do not infer the number of independent tasks from the count of successful repairs.
* `oracle.Raised` separates exception outcomes from ordinary tuples. An explicit exception list is bound to the public domain. `ticket` and `verification.check_controls` check allowed cases against exact type-tagged bytes. The 64 KiB per-value limit also applies to the exception branch.
* `audit.compare` now takes two (path, external lock) pairs, verifies each release, checks exact input and report bytes, distinct run IDs and disjoint nonces. Beyond verification this costs a read of each ledger, O(B) for B serialized bytes, and O(A) memory for A distinct attempt IDs. `audit.stage` and `replay_joins` check test messages and lane parents. They cannot execute authenticated evaluation.
* `diversity.projection` checks the complete original query set and recomputes the selected assignment before committing selected queries, references and graph. Selected records require consistent family, lineage, training coverage and no quarantine. The underlying feasibility search remains capped at two million nodes. `registered_sweep` is a planning check. It does not run or grade repairs.
* `retest_06.py` checks retained Colorama overlays, known Boolean shortcuts and test authorization replay. `guard_06.py` compares package bytes for all attempted behavioral starters and clean controls. `diagnostic_06.py` reruns the two-root comparison, graph analysis and receipt counts. These research scripts stay with local data outside version control.

### LG1 follow-up after formative-06

`runtime._OPEN_PINS` binds the exact observed inventory of each of the 23 known development sources. Eleven have an additional digest over ordered site locations, call ordinals and offsets. `validate` requires a matching inventory with every selected module represented. A setup skip cannot contribute coverage. Comparing the complete trace projection costs O(T) serialization and hashing work and temporary bytes in the size T of the projection. This is sensitive to interpreter and instrumentation changes. It is a reproducibility check on the known snapshots, insufficient to authorize new source bytes or validate a counterfactual.

`generators._reached` refuses line-only evidence for scored associations. `sequence` preserves the bounded parent search and shrink traces, checks legal values through `oracle.frame` and rejects discrepancies for the same history. At most 4,096 evaluations, depth at most eight. For H probes with largest encoded observation size B, the added repeated-history comparison uses O(H) digest entries with bounded history length, plus O(HB) observation checks. `masks` is a typed truth-table helper only. `audit.stage` checks the complete child receipt structure before advancing the test coordinator.

`diversity._index` checks original training coverage against an upstream table including role, query and authorized reference. `assign` accepts a separate previous mechanism inventory and withholds a novelty claim if the evidence is absent. Only mechanisms missing from that inventory and non-pair families can count toward the five-new floor. The check uses expected linear time and space in the combined record and registry size with ordinary string hashes. `_literals` generalizes signed numeric constant nodes without changing the operand structure of a variable. `retest_07.py` repeats crash detection on this producer and injects inventory, line, call and skipped-node errors into copies of retained open receipts.

### LG1 follow-up after formative-07

The native pytest hook in `runtime.CHILD` uses the exact exception class for an assertion. `validate` binds observed setup/call skips and argument keys by source, in addition to the node and location checks. `generators.valid_assertion` excludes assertions inside unrelated nested functions. `sequence` carries typed frames across the parent search boundary and only decodes its returned example after checking consistent outcomes. `associate` indexes incoming routes by source and origin once, so lists and single-pass iterators have the same behavior. For R input routes, P proposals and M matching bucket visits, the join takes expected O(R+P+M) lookups plus sorting the output, with worst case M=RP. It refuses a route index over 8 MiB of canonical row bytes or above 100,000 associations. These are refusal limits and confer no task credit.

`diversity.static_parents` records both the comparison and literal anchors for bound shifts. `projection` checks selected references against the entire original role and content record, then binds the original digest into the selected commitment. The upstream roster is a test fixture until a custodian supplies and verifies it. `audit._check_join` checks the exact phase type and requires explicit success from the test authenticator. `schedule` limits each CPU pass to a shared 180-second job deadline. `_shutdown` uses CPython 3.12 process-pool internals for bounded teardown. Retest that adapter on interpreter changes. Warm PID continuity is checked in dispatch and replay. `watchdog_08.py` reproduces two deliberate worker stalls on this host. `retest_08.py` checks crash preservation and 54 altered open receipts. Both are separate local fault-injection studies.

### LG1 follow-up after formative-08

* `sources.place` requires explicit novelty and eligibility flags. An eligible newcomer has no prior role. `diversity._index` enforces one role per repository even across case variants. It uses one map entry per distinct repository and an expected linear pass over the records and their identifiers. The authority behind those assignments is still required.
* `generators.assertion_sites` resolves the direct class and function path in a pytest node before enumerating assertions. A nested helper and a class with a same-named method cannot provide the witness. Both historical and behavioral checks use this function. Enumeration is linear in the parsed test file plus sorting the distinct lines. A direct site alone proves no runtime reach. `associate` requires a passing-node list for all origins and disallows empty or repeated mutation spans. For M route visits, at most H healthy node IDs per proposal and K edits, allow O(M(H+K)) expected checks plus the earlier sort and input costs. `tracing.causal` rejects evaluated annotations and generic parameters in the scalar subset.
* `runtime._protocol` applies the native field set to collection failures too. `runtime.collection` verifies collection-only rows, suite and production membership, message bounds and absence of active tracing before returning an infrastructure receipt. `_OPEN_PINS` binds each exposed native node and import inventory jointly, including incomplete trace status for the prior truncations. It is a regression check against already explored sources. Values and future registries need independent attestation. Checks are linear in captured bytes plus sorting of sets. `verification.challenge` checks strictly increasing, positive exact-integer ordinals across registration and grading. Time and memory are linear in the two lists.
* `audit.stage` rejects an empty lane even under test authority. `audit.write` now syncs a same-directory, exclusive temporary file before publishing the manifest. Windows uses rename without replacement. The POSIX branch uses an exclusive link, removes its own staging link and syncs the directory. Only the Windows path was exercised. A failed sync leaves the attempted file in that run for diagnosis. Bytes and temporary space scale with manifest size, capped at 16 MiB. The visibility test covers an injected file-sync failure and an existing destination. It does not establish power-loss durability.

### V13 local generation, second observation protocol

[Spec Kit design and acceptance](../../specs/008-production-repair/local-generation-v2/spec.md) and [test matrix](../../specs/008-production-repair/local-generation-v2/tasks.md). Changes are confined to the new namespace. Each module below has matching tests in `tests/full_application_rl/v13/local_generation_v2`. A reproducible previously seen case can establish a property of the code path. Qualification has separate controls and evidence.

`experiments/full_application_rl/v13/local_generation_v2`

| Module | Responsibility and evidence | Bounds and bottlenecks |
| --- | --- | --- |
| `intake.py` | Resolve a registered public snapshot using bare Git, compare license, test and package bytes and modes, recheck parents and merge transitive ancestry. `starter` covers visible files. `workspace` also covers the actual harness. Generic bootstrap takes independently approved bytes and two matching native inventories. | Hashing is linear in total bytes. Traversal is linear in vertices and parent links plus sorting revisions and paths. Input bytes and adjacency lists stay resident. Cold Git subprocesses add latency. |
| `interventions.py` | Historical changes have one reversible hunk per changed file. Behavioral edits change one site. The dependency search orders call paths and computes mixed-radix ranks without materializing a skipped suffix. Controlled adapters test state histories, feature closure, proposals and interventions. | For P path prefixes and N admitted associations allow O(P log P + N log N) ordering after parsing, plus byte costs. Bound P by 100,000. At most 10,000 dependency tuples are visited after prefix limits. Retain unique axes and ranges. A k-file subset proof needs 2^k trees. Edge interventions make the job count grow as O(k × 2^k), with k at most three. |
| `tracing.py` | Dispatch the explicit public allowlist through the pinned offline Docker builder. Rebuild the original, each mask and translated source positions on the host without executing a package. In the guest record native assertions, executed instructions, exact typed locals and the returned class. The webcolors branch interpreter is specific to that source and interpreter. | Parsing and maps scale with admitted bytes and instructions. At T trace events replay and retention scale linearly in T for the fixed case. Limits include 100,000 events per case, 20,000 frames and 8 MiB output. The builder is serial. Each fresh child has a 512 MiB address-space limit. Docker startup can dominate execution. |
| `verification.py` | Check ordinary controls before opening an independent challenged pair. Preserve unresolved assignments and survivors. Build the leakage graph, reconstruct original attack populations, balance, then replay selection and the selected sweeps. | Work scales with variants, cases and two repetitions. For n candidates the worst-case pair count is quadratic before caps. The ancestry index lives in SQLite. Fragment and assignment search limits can leave work unresolved. Cost of executing the private attacks remains unmeasured. |
| `custody.py` | Independent approvals, salted commitments, one-time claims, local evidence, phase joins and separately verified aggregate. `Auditor` binds the trusted operator's local catalogue, receipt verification and replay. The CLI cannot provision that trust. | Local verification reads retained history again for downstream phases. For a fixed number of phases the cost follows evidence bytes and detached checks. Public commitments scale with phase and lane count. Per-record caps may require smaller independently authorized batches. |
| `audit.py` and `__main__.py` | `prepare` freezes code and inputs. `check` uses one durable SQLite writer. `verify` regenerates requests, validates raw observations and recomputes the report without a Docker launch. `compare` requires independently sealed releases and checks semantic equality and attempt disjointness. | At W workers queue at most 2W analysis jobs, capped at two workers on this host. Spawn adds cold latency. Hashes, synchronous commits and rebuilding the history search dominate some runs. Keep a 1 GiB free-space reserve, 8 GiB maximum run and 16 MiB maximum event. No resume of a partially recorded dispatch. |

`results/full-application-rl/v13/local-generation-v2` contains test transcripts in `tdd`, prepared payloads in `intake`, authoritative discovery ledgers in `runs`, commands and return codes in `checks` and implementation review material in `review`. Keep release digests separately. An ordinary check reports diagnostic status only. The protected registry and lane roots belong to the independent operator and remain outside this directory.

LG2 Local-03 tightened three checks. `verification._replay_ordinary` authenticates the original grade stream and derives a per-node assertion map, the original module inventory and the no-op observation. Both unseen variants and both attack sweeps use those identities. Time grows with the replayed bytes plus native rows, with O(R) additional index space for R distinct native nodes. A changed assertion on the same node invalidates the comparison even when both new repeats agree. `custody._rating_binding` constructs a read-only membership check for signed rating and witness fingerprints at the open operator. The evaluator binds it to the exact completion and task set. Three fingerprints per eligible task, expected O(1) set probes plus payload hashing, O(N) extra memory for N eligible tasks. Cold replay reconstructs it from authenticated predecessor records. No independent operator installation is included. `test_audit.test_actual_worker_crash` exercises `audit._unpublished` before and after a real WAL commit. It hashes the source and recovers a scratch copy. The copy, hashes and integrity scan grow linearly with the ledger and WAL bytes. The test does not resume an ambiguous worker.

LG2 Local-04 changes `verification.py` and `test_verification.py`. The parent calls `_admit` before signing requests or starting a worker. It accounts for immutable fields, affected lines that must appear in the projection and the exact raw canonical payload length. `_wire_size` counts each occurrence of shared content and escaped characters in bounded string slices. A large untouched module need not make a short repair exceed 64 KiB. A raw message above the whole worker budget holds before encoding. The child receives only an anonymous pipe handle at spawn. It applies the existing 512 MiB process limit before decoding. The same 180 s deadline covers send, receive and execution. `_projected` extracts actual affected scopes and applies the R12 canonical byte limits including the ancestry token across the entire union before parent graph analysis. Input above a guaranteed lower bound fails early. When scope depends on the Python syntax tree, exact size is knowable only after restricted source parsing. The admission limits are independent of measured memory.

For B serialized input bytes and N projected rows the counting pass is O(B), including duplicate occurrences. Encoding and decoding require O(B) space with multiple copies possible. The size counter uses nesting depth and a 16,384-character slice. Keep projected Content at most 4,096 rows, 64 KiB per row and 8 MiB aggregate. Source extraction and canonical sorting add parser and key-sorting costs. The ancestry index, AST and pairwise feature budgets remain separate. A crashed child, missing result or timeout gives no graph or policy credit.

| LG3 R15/R22 V13 scope | `specs/008-production-repair/local-generation-v3/` | Frozen design and implementation contract for ten family seats, multi-snapshot nomination, no-refill reuse veto, signed grades, policy-time budgets, 15-store replay and external review gate. See the latest checkpoint in `docs/development/handoff.md` for implementation status and blockers. |
| `experiments/full_application_rl/v13/local_generation_v3/evidence.py` | Bounded SQLite WAL ledger, operation intent/stream/finish events and immutable replay. | O(bytes) hashing and replay; 8 GiB ceiling, 16 MiB event limit and page reservation. |
| `.../execution.py` | Request-bound physical receipts; cross-snapshot source validation, union ancestry checks, anchor-only family seat placement, canonical family path nomination, no-refill failures, finite task-template expansion, candidate-bound package generation, and deterministic generation replay. | O(A log A + P log P + V × S + T + C), plus ancestry traversal; A edits, P paths, V visits, S path steps, T template instances and C selected candidates. Production source-template registry and generation invocation are not configured. External source signatures and full H/B/D evidence association are not provisioned. |
| `.../assembly.py` | Separate inherited 7a/7b populations and denominators; six-rule predictions, transfer, self-restoration and consensus; exact query/donor/rule/view slots and grade keys; blind signed plan and resolver-backed receipt outcomes; no-refill reuse veto; per-volume quota admission; R22 budgets and structural complexity rules. | O(proposal and fixture bytes) plus canonical ordering. R22 transition execution provenance is still external. |
| `.../operator.py` | Fixed authority-root registry and grants; serial 15-store permit, join, claim, receipt, grade-plan and raw-ledger replay validation. Custody retains only the three selected canonical cold payloads (48 MiB combined cap), rebuilds the proposal roster and workload, requires exact signed grade-plan equality, verifies two ordered raw grade operations per key and authorized signers, then passes phase 7a/7b inputs to phase 8 before checking three aggregate signatures. | O(cold payload bytes + proposal and donor replay); retained payload memory is capped at 48 MiB per evaluation phase. Production authority root and authorized signatures are not provisioned; no positive host-trust replay is available. |
| `.../__main__.py` | Fail-closed command parsing, authority pins, and scored cold replay. Reconstructs fifteen records from lane-local phase stores and coordinator claim slots and replays signed lane ledgers. | No dispatch or writes during verify. Physical-intent collection, LG3 discovery cold verification, candidate contract authoring, and production task-generator invocation remain unavailable. |
| `tools/lg3_task_generator_diagnostic.py` | Reproducible controlled template generation, Codex CLI execution, and independent hidden behavior checks for core normalization and advanced ledger/report tasks. | Runs are sequential. Model latency dominates; one core and one advanced run took about 28-40 seconds each in the latest repeat. Synthetic one-family results do not establish production yield or calibrated difficulty. |
| `.../source_tasks.py` | Restores actual upstream defects, measures changed lines and tests and checks reference and starter in networkless Docker. | Fixed ten projects. Strict mode requires four advanced tasks. Preview reports any shortage. |
| `tools/lg3_real_source_tasks.py` | Packages prompts and starters, checks source and manifest replay and grades diagnostic submissions. | Preview requires agents disabled. Returned trees must preserve tests and passing coverage. |
| `tools/lg3_h_scale_probe.py` | Compares exact and normalized edits, counts shared paths and writes an ordered public index. Use `--fixed-roster` to measure the ceiling on advanced projects before Docker. | Up to four source workers and 5,000 commits per source. Reports prefixes through 12,000 and the actual full pool. No Docker or agents. |
| `experiments/full_application_rl/v13/local_generation/h_source_pool.json` | Separate pinned, licensed candidate pool and retained rejected registrations for H scale measurement. | Extra projects do not create or replace the fixed ten LG3 family seats. |
| `tools/prepare_lg3_source_inputs.py` | Fetches full, non-shallow mirrors for the H candidate pool and verifies pins, ancestry, licenses and source-reader compatibility. | Network access and complete Git histories are required; failed registrations remain reported. |
| `.github/workflows/generate-h-tasks.yml` | Manual preview and scale modes with separate summaries and 14-day artifacts. | Preview uses Docker and preserves dotfiles and executable bits in a tar archive. Scale emits JSON and JSONL. |

### H V5.1 | Historical source tasks

The [specification](../../specs/009-h-task-complexity/spec.md) and [implementation plan](../../specs/009-h-task-complexity/plan.md) cover the separate development pilot. The generator modules below live in `experiments/full_application_rl/v13/local_generation_v3/`.

| Path | Responsibility |
| --- | --- |
| `h5_discovery.py`, `tools/lg3_h_profile.py` | Rejoin the ordered discovery export to Git blobs, measure code changes, resume SQLite profiles, and nominate unseen candidates for contract review. |
| `tools/lg3_h_screen.py` | Check one native project regression per queued origin separately from admission. |
| `h5_catalog.json`, `h5_release.json` | Versioned behavior contracts, private input commitments and solver-only release commitments. |
| `h5_validation.py`, `h5_design.py`, `h5_headers.py`, `h5_lfu.py`, `h5_workloads.py` | Build source-only workspaces, isolate real repairs and partial controls, and run independent checks and cache performance workloads in V12. |
| `h5_evaluation.py`, `h5_proof.py` | Convert observed tests into R22 fixtures and evidence, validate coverage, and select the development pilot. |
| `h5_study.py`, `h5_calibration.py`, `agent_runner.py` | Bind control replays and edition IDs, freeze agent slots, request the configured CLI policy and separate terminal outcomes. |
| `tools/lg3_h_v5.py`, `tools/lg3_h_report.py` | Recreate public previews, validate protected evidence, maintain the job ledger, launch development trials and export aggregate results. |
| `tests/full_application_rl/v13/local_generation_v3/test_h5_*.py` | Regression coverage for profiles, workload controls, selection, replay, calibration and public views. |

### H6 historical task difficulty

See [the specification and plan](../../specs/010-h-difficulty/plan.md). Paths without a prefix are under `experiments/full_application_rl/v13/local_generation_v3/`.

| Path | Responsibility |
| --- | --- |
| `h6_study.py`, `h6_catalog.json`, `h6_release.json` | Register the development roster and private commitments, reconstruct speed verdicts, and distinguish structural admission from measured solve bands. |
| `h6_query.py`, `h6_packaging.py`, `h6_efficiency.py` | Test plugin default propagation, prerelease scope and the first cache evictions after many updates. |
| `h6_units.py`, `tools/lg3_h_interactions.py`, `tools/lg3_h_functions.py`, `tools/lg3_h_recover.py` | Search whole-file and same-file historical edits, compare partial implementations, resume project receipts and fetch missing mirrors temporarily. |
| `tools/lg3_h_backlog.py`, `tools/lg3_h_remaining.py`, `tools/lg3_h_environment.py` | Check the remaining exact splits in local and temporary mirrors and retry reference failures with pinned test dependencies inside V12. Preserve the original survey. |
| `h5_study.py`, `h5_evaluation.py`, `tools/lg3_h_v5.py`, `tools/lg3_h_v6.py` | Share control execution, test identity, calibration binding and dispatch while preserving earlier editions. |
| `tools/lg3_h_review.py`, `tools/lg3_h_report.py` | Run the separate retired-contract diagnostic, reconcile submitted trees with fresh measurements and publish aggregate evidence. |
| `tools/prepare_lg3_source_inputs.py`, `tools/lg3_h_profile.py` | Prepare the H6 histories or temporary project mirrors for discovery. |
| `tests/full_application_rl/v13/local_generation_v3/test_h6_*.py` | Exercise partial repairs, workload validation, discovery, version separation, solver evidence and decision checks. |
| `tools/lg3_h_runtime.py`, `tools/lg3_h_runtime.json` | Verify wheel pins, build the SCM version file separately and load the registered test plugins in offline discovery guests. |
| `tools/lg3_h_native.py`, `tools/lg3_h_layers.py` | Track all scheduled historical checks in SQLite. Compare ordinary files, exact functions and corresponding synchronous and asynchronous modules. |
| `tools/lg3_h_wrapper.py`, `tools/lg3_h_wrapper_report.py` | Isolate the five Filelock attempts, check process evidence, repeat each grade and distinguish repaired starter failures from shared regressions. |

### Additional H6 contract and history checks

| Path | Responsibility |
| --- | --- |
| `tools/lg3_h_contracts.py`, `tools/lg3_h_contracts.json` | Bind two starter-only challenges and independent alternatives, execute all control variants and verify the saved run evidence. |
| `tools/lg3_h_remaining_files.py` | Subtract already attempted IDs, run the remaining two- and three-file repairs and record outcomes in index order. |
| `tests/full_application_rl/v13/local_generation_v3/test_h6_contracts.py`, `test_h6_remaining_files.py` | Exercise rejected controls, incomplete coverage, altered inputs, missing nominations and duplicate executions. |
| `specs/010-h-difficulty/contract-probes.md`, `contract-results.json`, `remaining-files.md` | Scope, contracts, aggregate results and reproducibility notes. |

### Verified development examples from the remaining screen

| Path | Responsibility |
| --- | --- |
| `tools/lg3_h_attrs.py`, `tools/lg3_h_attrs.json` | Restore the attrs pipeline defect, isolate stages, bind independent inputs and export the public starter. |
| `tools/lg3_h_sqlalchemy.py`, `tools/lg3_h_sqlalchemy.json` | Reconstruct the SQL operator case, support class-based collection, verify exact inventory and assess both units. |
| `tools/lg3_h_attrs_diagnostic.py`, `tools/lg3_h_sqlalchemy_diagnostic.py` | Bind five standalone solver processes and grade each submission twice under the frozen development policy. |
| `tests/full_application_rl/v13/local_generation_v3/test_h6_attrs.py`, `test_h6_sqlalchemy.py` | Cover independent changes, projection, collection, control and job integrity. |
| `tests/full_application_rl/v13/test_pipeline.py` | Resolve only the temporary proof fixture root and test rejection of linked children. |
| `specs/010-h-difficulty/remaining-files.md` | Protocol, links to aggregate evidence and exact solver requests for the additional diagnostics. |

## V13 H7 historical generation and calibration

[Spec Kit feature 011](../../specs/011-h-multistage/spec.md) contains the [runbook](../../specs/011-h-multistage/quickstart.md) and [evidence ledger](../../specs/011-h-multistage/results.md). The implementation root is `experiments/full_application_rl/v13/local_generation_v3/`. Operator commands are in `tools/`. Corresponding tests use the suffix of each module in `tests/full_application_rl/v13/local_generation_v3/test_h7_*.py`.

| Modules | Operator scripts | Responsibility |
| --- | --- | --- |
| `h7_discovery.py` | `lg3_h7.py`, `lg3_h7_recovery.py` | Historical stream reconciliation, bounded relationships, absent mirror recovery and exclusions |
| `h7_interactions.py` | `lg3_h7_interactions.py`, `lg3_h7_runtime.py` | Cross-module nomination, exact spans, cumulative native test diagnostics and pinned guest dependency checks |
| `h7_feature.py`, `h7_series.py` | `lg3_h7_feature.py`, `lg3_h7_series.py` | Materialization, stage controls, selected native tests and proof verification |
| `h7_projection.py`, `h7_calendar.py`, `h7_dependencies.py`, `h7_extension.py` | `lg3_h7_projection.py`, `lg3_h7_extension.py` | Single-module histories and reviewed INI, timezone, dependency and assertion requirements |
| `h7_construction.py`, `h7_protocol.py`, `h7_ranges.py` | `lg3_h7_construction.py`, `lg3_h7_protocol.py`, `lg3_h7_ranges.py` | Separately controlled class construction, protocol state and version range development features |
| `h7_performance.py`, `h7_joint.py`, `h7_cost_audit.py` | `lg3_h7_performance.py`, `lg3_h7_joint.py` | RRCache and LFU controls, CPU measurements, matched semantic coverage and raw evidence binding |
| `h7_sources.py`, `h7_sources.json`, `h7_extra.py`, `h7_extra2.py` | `lg3_h7_sources.py`, `lg3_h7_extra.py`, `lg3_h7_extra2.py` | Pinned newcomers, native witnesses, asynchronous, pathfinding and document behaviors |
| `h7_horizon.py` | `lg3_h7_horizon.py` | Verified omission links, stage grouping, public previews, matched depth comparison and first-failure diagnostics |
| `h7_trials.py`, `h7_panel.py` | `lg3_h7_trials.py`, `lg3_h7_panel.py` | Isolated solver processes, private receipt chains, matched comparisons, primary and comparison schedules, restart audit and verified checkpoint |

`results/full-application-rl/v13/local-generation-v3/h-v7/` is private local storage. The development roster has no production allocation authority. Access to private history and control databases is required for evidence replay.

## V13 H8 automatic feature discovery

[Spec Kit 012](../../specs/012-h-feature-discovery/spec.md) records the approved experiment. [Observed results](../../specs/012-h-feature-discovery/results.md) separate real guest evidence from protocol tests. The following Python modules live in `experiments/full_application_rl/v13/local_generation_v3/` and have matching `test_h8_*.py` modules in the V13 test directory.

| Module or command | What it does |
|---|---|
| `h8_sources.py` | Checks pinned source trees, lineage, exposure, license, package projections, exact version metadata and repeated inventories. |
| `h8_store.py` | Owns the SQLite ledger, single writer, byte budget, immutable reservations, content-addressed artifacts and recovery. |
| `tools/lg3_h8_guest.py` | Prepares hash-pinned pure Python dependencies for the offline V12 guest. Collects project tests, lifecycle traces, public doctests, failures and assertion locations. |
| `h8_trace.py`, `h8_discovery.py` | Index observed calls and lines, collapse duplicate paths, bound neighborhoods and require repeated dependency omissions for protected behavior credit. |
| `h8_extract.py` | Protects startup paths, removes reversible bodies including deferred synchronous generators or guarded branches, discovers documented groups and checks the target and retained inventory. |
| `h8_contract.py`, `h8_controls.py` | Link public requirements to observed tests. Check independent alternatives, typed wrong solutions, joint behavior and fresh control receipts. Evidence-backed ranking is currently limited to whole-feature development candidates. |
| `h8_milestones.py`, `h8_cost.py` | Validate stage dependencies, reconstruct cumulative reference checks and validate stable timing receipts. The historical timing command is diagnostic. Neither module independently promotes a scored task. |
| `h8_select.py`, `h8_trials.py` | Score requirements, cluster related behaviors, check quotas, match development pairs, validate draw ledgers, compute decisions and replay. These pure functions require a valid authenticated workload. |
| `tools/lg3_h8.py`, `test_h8_cli.py` | Run and test the development path, bind the worker and builder identities, separate public inspection from the private ledger, apply prior exposure checks before pilot matching and report shortfalls. |

The private root is `results/full-application-rl/v13/local-generation-v3/h-v8/`. Keep intake, guest traces, SQLite files, grader inputs, solver artifacts and run configuration local. No H8 task has production selection authority.

## V13 H9 feature pilot

[Spec Kit 013](../../specs/013-h-feature-pilot/spec.md) defines a development experiment separate from H8. [Results](../../specs/013-h-feature-pilot/results.md) distinguish code coverage from the live trial. The local command is `tools.lg3_h9`.

- Under `experiments/full_application_rl/v13/local_generation_v3/`, `h9_history.py` reads pinned first-parent changes, `h9_tasks.py` reconstructs the versions and separates public obligations from private checks, and `h9_controls.py` builds and verifies partial solutions and shortcuts.
- `h9_select.py` rejects overlaps and enforces family and challenge limits. `h9_trials.py` schedules, grades and replays the three attempts per task.
- `tools/lg3_h9_guest.py` isolates Docker checks and public solver workspaces. `tools/lg3_h9.py` owns the CLI, evidence ledger, reviews and dispatch. Private editions live under the ignored `results/full-application-rl/v13/local-generation-v3/h-v9/` directory.
- The seven matching `test_h9_*.py` files under `tests/full_application_rl/v13/local_generation_v3/` include synthetic campaigns and opt-in Docker checks. See the [runbook](../../specs/013-h-feature-pilot/quickstart.md).

### H10 generated checks | 2026-12-27

[Spec Kit 014](../../specs/014-h-generated-checks/spec.md) adds a development-only CLI. The [plan](../../specs/014-h-generated-checks/plan.md) maps interfaces and bounds. The [runbook](../../specs/014-h-generated-checks/quickstart.md) covers the excluded preview and offline replay.

- `tools/lg3_h10_sources.py` reads pinned H9 discovery and captures public references. `tools/lg3_h10_author.py` proposes standard collection behavior locally. `tools/lg3_h10.py` binds editions, runs construction, restricts previews to rehearsals and connects qualification and trials to H9.
- Under `experiments/full_application_rl/v13/local_generation_v3/`, `h10_requests.py` checks links, `h10_intent.py` extracts evidence, `h10_examples.py` varies examples and `h10_contracts.py` composes typed operations. `h10_checks.py` compiles and checks private cases. `h10_proof.py` constructs controlled partial fixes and `h10_validation.py` verifies grades and builds the task.
- The ten matching `test_h10_*.py` files live in `tests/full_application_rl/v13/local_generation_v3/`. Retain the private archive and edition databases under the ignored `results/full-application-rl/v13/local-generation-v3/h-v10/` directory.

### H11 empirical diagnostics | 2026-12-27

[Spec Kit 015](../../specs/015-h-empirical-actions/spec.md) adds a manual development experiment and keeps the protected confirmation study separate.

- `tools/lg3_h11.py` coordinates prepare, solve, grade, replay and bundle. The adjacent `lg3_h11_sources.py` reconstructs eligible source changes and public requests, `lg3_h11_agent.py` edits only a production projection, `lg3_h11_grade.py` runs native tests in V12 and `lg3_h11_bundle.py` exports exposed starters and submitted edits.
- Under `experiments/full_application_rl/v13/local_generation_v3/`, `h11_store.py` owns the SQLite evidence and budget, while `h11_report.py` computes denominators and renders allowlisted reports. Eight matching test files cover those components and the workflow.
- `.github/workflows/generate-h-tasks.yml` adds manual mode `h11`. The private database lives in the ignored `results/full-application-rl/v13/local-generation-v3/h-v11/` directory. The [runbook](../../specs/015-h-empirical-actions/quickstart.md) describes the only preview artifacts intended for distribution.
### H12 history-based selection

- `tools/lg3_h12.py` ranks pinned changes and reconstructs starter, historical partial fix, reference and native suite. `tools/lg3_h12_links.py` optionally resolves public issues and close/reopen events locally.
- `experiments/full_application_rl/v13/local_generation_v3/h12_proof.py` checks matching inventories and attributable resolved and remaining failures. H11 CLI, report, bundle and the manual workflow support history-chain. H11 keeps its single-change default.
- `specs/016-h-history-chains/` contains the protocol, commands and empirical outcomes. H12 evidence is stored in the same private h-v11 ledger to retain cumulative cost accounting.

### H13 grading reliability | 2026-12-28

- [Spec 017](../../specs/017-h-grading-reliability/spec.md), [operator guide](../../specs/017-h-grading-reliability/quickstart.md) and [verification](../../specs/017-h-grading-reliability/results.md) define the phase 1 score boundary.
- `tools/lg3_h11.py` and `tools/lg3_h11_sources.py` screen disclosures before dispatch. `experiments/full_application_rl/v13/local_generation_v3/h11_report.py` renders raw diagnostics without difficulty labels.
- `tools/lg3_h13.py` exports the blind input, inspects priors, checks new controls and replays immutable evidence. `experiments/full_application_rl/v13/local_generation_v3/h13_review.py` binds clauses to exact failure sites and decides rewards.
- `tests/full_application_rl/v13/local_generation_v3/test_h13_*.py` cover review, control rejection, privacy, historical incidents and replay. The manual workflow runs offline policy tests. Private inputs and the separate control database stay outside Git.

### H14 dependent history | 2026-12-28

- `tools/lg3_h14.py` mines five-stage sequences and replays their sandbox qualification receipts.
- `tools/lg3_h14_run.py` exports one blind stage at a time, pins the H13 review, and runs matched campaigns in the shared H11 cost ledger.
- `experiments/full_application_rl/v13/local_generation_v3/h14.py` defines the workspace transition, budget allocation, dependency test and variance calculation.
- `specs/018-h-dependent-history/` describes the protocol and actual calibration status. H14 input and evidence are local private artifacts.
