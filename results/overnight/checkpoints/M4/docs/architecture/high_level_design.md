# High-level design (HLD) — discovery engine v0.1

Approved direction per ADRs 001–020. Local modular monolith, not microservices. Own research logic; reuse provider SDK and later Prime Intellect/Harbor execution if warranted. Python 3.12/uv on Windows proposed; exact dependencies and versions checked at M0. No Docker/GPU/cloud for discovery unless approved.

## Requirements
FR-01 generate three diagnostic families; FR-02 configurable complexity; FR-03 stable seeds; FR-04 independent oracles; FR-05 quality gates; FR-06 paired multi-model; FR-07 static and interactive modes; FR-08 repeated rollouts; FR-09 persist evidence/provenance; FR-10 metrics and curves; FR-11 observable failure taxonomy; FR-12 separately confirm Sol failures if available. NFR: reproducibility, extensibility, testability, fault tolerance, cost control, portability, isolation and security. Load targets 10k generated tasks/20k mock rollouts; not measured yet.

```mermaid
flowchart TD
  CLI[CLI + validated experiment config] --> G[Lazy task generator / family registry]
  G --> Q[Bounded validation queue]
  Q --> O[Oracle + deterministic cache]
  Q --> V[Verifier + quality gates]
  O --> V
  V --> T[(Immutable validated tasks / SQLite)]
  T --> S[Lazy job scheduler + quotas + budget]
  S --> W[Bounded async rollout workers]
  W --> P[Public projection / static runner]
  W --> E[Interactive environment / fresh state]
  P --> C[ModelClient protocol]
  E <--> C
  C <--> A[Authorized API adapter or mock]
  W --> R[Final grading + diagnostic evidence]
  R --> J[Bounded result queue / single writer]
  J --> D[(SQLite job/results)]
  J --> F[Raw trajectory artifacts]
  D --> N[Independent analysis + JSONL export]
  F --> N
  N --> X[Metrics / reports / targeted subset]
```

## Boundaries and ownership
- Research core: schemas, randomness, family strategies, generators, public renderers, transitions, oracles and direct verifiers. No API/database/framework imports in pure family logic (Pydantic and approved solver library are acceptable). Input task immutable; oracle data evaluator-only. Separate adapter for future framework, not stubbed now.
- Evaluation: orchestrate static and interactive modes, clients, bounded scheduler, provider quota/retry policy, validation and persistence. Fresh context per attempt. Runner depends on protocols, injected implementations, not concrete provider. Mock client allows offline tests. Single host local SQLite + files are authoritative; no remote data store needed.
- Analysis: read persisted artifacts, no model calls; deterministic metrics, plots, failure categories, curated manifests. Export JSONL for portability. Changes to metrics do not rerun inference; changes to verifier require versioned regrade with sufficient saved evidence.
- CLI/config: composition root wires dependencies and chooses family/experiment/protocol. Explicit commands rather than a GUI; no secrets in args, configs or outputs.

## Deployment and data flow
First vertical slice runs one task, oracle, direct verifier, mock model, persisted record and metric on one machine. Expand by approved milestones. Task data and hidden answers separated at prompt projection; only public view and allowed tools reach provider. On later general-purpose sandbox, enforce actual filesystem/process/network isolation. Persist immutable prompt, model config, hashes, raw observations and terminal scores; no hidden reasoning expected. Avoid sensitive data; synthetic entities only. No public uploads or paid runs without approval.

## Scaling and migration
Bounded async workers + producer/consumer, streaming/lazy IDs, versioned oracle cache, lightweight state, SQLite WAL on local disk, single writer. Optional CPU pool only after profiling. To migrate horizontally, serialize jobs and replace local storage/scheduler with coordinated durable queue, leases and shared object store/database, central quota control. No sharing WAL database across hosts. See scalability design for thresholds and load tests.

## Design principles
Separation of concerns, high cohesion/low coupling, strategy for task families, adapter for models/framework, dependency inversion and injection for runner/tests, composition over inheritance, pure transitions. Explicit contracts before code; avoid abstractions not motivated by actual variation. Architecture decisions tracked with owner review. Final environment architecture follows empirical selection, not this exploratory plan by default.
