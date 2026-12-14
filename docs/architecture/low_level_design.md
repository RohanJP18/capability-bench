# Low-level design (LLD) — discovery engine

This is the proposed concrete contract under approved architectural decisions. Review exact signatures, dependencies and commands in each preflight. Code snippets/signatures are illustrative interface design, not implementation. Use typed Python, minimal composition and explicit errors.

## Interfaces and dependency directions
| Component | Interface / contract | Invariants and failure handling |
|---|---|---|
| Config | load(path) -> ExperimentConfig | validates family params, mode, quotas, approved spend; missing values fail early |
| Seed derivation | derive(master_seed, namespace, canonical_parts) -> int | stable across runs/processes; no Python salted hash |
| Family strategy | generate(config, seed) -> TaskSpec; render(task) -> PublicTask; verify(task, outcome, oracle) -> VerificationResult | deterministic; never provider calls; direct checks; public projection explicitly allowlisted |
| Oracle | solve(task, solver_config) -> OracleResult | feasible/infeasible/unknown; solution and version; no response to evaluated agent |
| Environment | reset(task) -> Observation; observe() -> Observation; step(action) -> StepResult; is_terminal() -> bool | fresh state; deterministic per action/event seed; invalid action contract; observable history; explicit termination |
| ModelClient | async generate(messages, model_config, tools=None) -> ModelResponse | normalized content/tool calls, usage, actual model ID, provider request ID; typed error; no silent option loss |
| Validation | validate(task, oracle, family) -> ValidationReport | independent checks; gate failures reject/quarantine; NOP and alternative semantics documented |
| Runner | async run(job, task, client, family, protocol) -> RolloutRecord | one logical attempt, fresh context; separate static/interactive; no global mutable episode state |
| Scheduler | iterate_jobs(manifest, models, attempts); async execute(jobs) | bounded queue, admission limits, stable IDs, fair quotas, stop/resume |
| Store | put_task; reserve_job; record_request; finalize_result; query/export | transactional unique IDs, one writer, versioned data, no duplicate logical result |
| Analyzer | summarize(records, frozen_protocol) -> report | no inference; coverage/denominators explicit; pair/group-aware uncertainty |

Family-specific payloads as discriminated Pydantic unions rather than an untyped parameter blob. Task family registry (strategy) selected at composition root. The oracle may be a separate callable/protocol, even when a convenience family wrapper exposes `solve`. Direct verifier may receive reference state for state tracking, not for matching equality. See contracts and probe specifications.

## Core algorithms and complexity
| Component | Algorithm | Time / space and bottleneck |
|---|---|---|
| Basic allocation generation | cycle partition, planted matching, seeded relabel/order | O(n+E) time and space for n projects, E eligibility edges; rejection attempts multiply cost |
| Allocation oracle | Hopcroft–Karp on remaining graph after fixed pairs | O(E sqrt(V)) time, O(V+E) storage (V both sides; isolated vertices may require O(V) initialization); dense graphs and repeated checks dominate |
| Allocation verifier | sets for eligibility/uniqueness + fixed requirements | O(n+E) setup; O(n+f) expected checks with indexed eligibility and f fixed pairs; O(n+E) total storage |
| Commitment transition | remaining resource set, allocation stack, current index | O(1) expected membership/update if mutable owned state; pure copying of n-sized map/set costs O(n); disclose actual approach; full oracle feasibility check adds matching cost |
| State interpreter | exact integer updates over register map | O(n+t) for n registers and t transitions with bounded ints and direct updates; O(n) current state; O(nt) full snapshots vs O(n+t) initial state+delta log |
| Static renderer | deterministic serialization | O(public task size) time/space; tokens and prompt length dominate inference cost |
| Job scheduler | lazy nested iteration plus bounded queue | O(J) total jobs, O(Q+W) queued/active descriptors for J logical rollouts, Q capacity, W workers; persisted metadata scales O(J); avoid loading completed IDs without bound |
| Result store | unique indexes, batched transactions | B-tree operations roughly O(log J) lookup/insert plus payload I/O; disk use O(J + artifact bytes), one-writer contention |
| API adapter | reused connection/session, async requests | network and quota limited; measure input/output tokens, request latency, RPM/TPM, provider errors, per-turn calls; not a made-up Big-O |
| Metrics | group task outcomes, compute ratios and pass@k | O(J) scan plus group state; O(k) stable product per task for pass@k; bootstrap adds resampling cost; avoid full trajectory loads |

All complexity above assumes the described implementations; Codex must explain actual costs and differences after code. Use profiling before process pools, caching expansion, incremental verification or other optimizations. Exact integer magnitude is bounded in the initial register family. Separate amortized/average hash lookups from worst case. CP-SAT not assumed polynomial; explicit timeout and unknown result.

## Execution sequence
```mermaid
sequenceDiagram
  participant S as Scheduler
  participant R as Runner
  participant F as Family/Env
  participant M as ModelClient
  participant V as Verifier
  participant D as Store
  S->>D: reserve logical job (atomic)
  S->>R: immutable task + config + attempt
  R->>F: render public task / reset
  loop static once or bounded interactive steps
    R->>M: public messages and allowed tools
    M-->>R: response + usage or typed error
    R->>F: apply allowed action if interactive
    F-->>R: observation / terminal status
  end
  R->>V: outcome + private evaluator reference
  V-->>R: reward + diagnostics or invalid evaluation
  R->>D: durable artifact and transactional completion
  D-->>S: acknowledgement
```

## Failure handling and security
Malformed answer or invalid model actions: protocol-defined score/diagnostics. Provider/network/auth/verification errors: typed infrastructure/invalid states, reward null; no conversion to model failure. Cancellation must propagate, persist status, close clients and queues. Retry bounded and only for eligible physical requests; uncertain outcomes require separate policy. Avoid arbitrary `eval`, subprocess/terminal for tested static model, shell interpolation, secret logging and hidden oracle inclusion. Never trust model-supplied tool arguments; validate schema and allowed state actions. No external side effects in simulated environment.

## Proposed CLI surface (approve during M1/M4)
`capbench generate --config ...`, `validate --manifest ...`, `evaluate --config ... --dry-run`, `analyze --experiment ...`, `export --experiment ...`, `load-test --config ...`. Separate `--execute` / explicit approval for real inference; mock default, show predicted costs and exact task/model counts first. Each command supports explicit run/split/version and stable output paths. Commands are planned, not available today.
