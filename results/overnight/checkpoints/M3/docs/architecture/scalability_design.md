# Scalability and performance engineering

Approved ADR-013–020. Goal: support thousands of tasks and rollouts without loading every job or trajectory into memory or rebuilding the architecture. Targets are tests, not measured capacity. Core optimization must preserve evaluation semantics and correctness.

## High-level optimization plan
```mermaid
flowchart LR
 G[Lazy generation] --> B[Bounded task queue]
 B --> V[Validation / oracle cache]
 V --> T[(Validated task store)]
 T --> S[Lazy job iterator]
 S --> Q[Bounded async queue]
 Q --> W[Fixed worker pool]
 W --> R[Bounded result queue]
 R --> D[Single SQLite writer + artifacts]
 D --> A[Streaming analysis / exports]
```
HLO-01 producer–consumer and backpressure: `asyncio.Queue(maxsize=Q)` for pending work/results; await puts, don't create one asyncio Task per logical rollout. HLO-02 streaming/lazy generation and job iteration; persist manifests, read tasks in chunks; don't preload entire results/traces or completed ID set. HLO-03 CPU vs I/O separation; reuse async clients/connection pools, CPU work inline if trivial; process pools only for measured expensive work, bounded submissions; Windows spawn-safe entry point, avoid solver thread oversubscription. HLO-04 global and per-provider concurrency, RPM/TPM and token/spend admission controls; limits apply to physical API calls (including retry/interactive turns), not just episodes. HLO-05 local vertical scaling first; serializable jobs and storage boundary support future horizontal scaling. No Redis/Kubernetes/cloud service now.

## Low-level optimization plan
- LLO-01 use matching for capacity-one tasks, solver pruning/propagation or CP-SAT only where semantics need it. Solver timeouts -> unknown; finite generator rejection caps. Measure acceptance rate and solver time separately.
- LLO-02 sets/maps and sparse adjacency lists; index static constraints once, avoid repeated O(n) membership scans; prefer small typed payloads. Define actual time/space costs per component.
- LLO-03 cache deterministic oracle results by canonical task hash + solver version + settings; cap in-memory cache or store on disk. Do not cache model answers or reuse as independent attempts. Record hit rate, verify content and invalidate version changes.
- LLO-04 immutable shared task definitions and isolated mutable episode state. Pydantic frozen does not recursively freeze mutable nested objects; enforce immutability or defensive copies. Pure transitions can copy state, costing O(n); use owned mutable wrapper or deltas only when justified and independently tested.
- LLO-05 profile hot path (validate action, transition, observation, log); minimize redundant serialization and synchronous disk writes, preserve evidence. Use connection pooling and avoid CPU blocking in event loop. Measure first.
- LLO-06 incremental invariant checks only if dependency indexes complete and verified against full reference; always full final validation. Defer until complexity warrants it.
- LLO-07 concise structured observations/deltas and stable eligible prompt prefixes. Observation visibility is part of frozen protocol; no hidden prompt truncation or semantic change to save tokens. Provider prompt caching, if allowed, is not result caching.

## Proposed execution defaults (approve before live runs)
Global workers 10; queue 100; result queue 100; initial per-provider 2–5 concurrent physical requests subject to verified limits; CPU inline initially (optional pool cap 4 after profiling). Up to 3 physical attempts total for eligible retryable calls, exponential backoff starting 1s capped 30s, jitter, honor Retry-After and global deadline. SQLite write batch up to 50 or periodic flush, with completion acknowledged only after commit. Live cost/rollout/token limits must be explicitly set; no implicit $50 allowance. Mock workload limit proposed 20k. Rate limits configured from actual provider or conservative documented values; no invented quota. Respect provider terms and never circumvent limits.

## Throughput and complexity model
J = T tasks × M models × K attempts. Average C physical calls/episode (plus retries). With W concurrent episodes and mean duration L seconds, upper steady-state estimate W/L rollouts/s; provider RPM/(60*C) and TPM/(60*mean tokens per rollout) may further limit it; use per-provider numbers and min bottleneck. Cost ≈ sum(input/output/cached token usage × corresponding verified prices), not rollout count alone. In-flight reservation estimates may be wrong; reconcile actual usage and stop admission before cap. No exact guarantee of remote billing. Bounded scheduling memory O(Q+W) descriptors plus active episode states/trajectories, model buffers and DB/cache; disk O(tasks + jobs + artifacts). Generation and oracle complexity detailed in LLD. Long episodes/slow-tail and rate limiting may reduce realized throughput. Track both latency and throughput.

## Job lifecycle and failure recovery
```mermaid
stateDiagram-v2
 [*] --> pending
 pending --> running: durable reservation
 running --> completed: valid score + durable artifact
 running --> retryable: safe transient failure
 retryable --> pending: backoff within budget
 running --> failed_infra: nonretryable/exhausted
 running --> invalid_task: verifier/task error
 running --> uncertain: interruption/unknown remote outcome
 uncertain --> pending: explicitly authorized retry
 uncertain --> failed_infra: quarantine
 completed --> [*]
 failed_infra --> [*]
 invalid_task --> [*]
```
Completed means a legitimate score, both success and model failure. A transport retry is not a new logical attempt. Unique result ID + transaction makes local persistence idempotent, not exactly-once API execution. Record physical attempts and unknown cost. On restart identify stale running jobs (single-process ownership, timestamp/lease); mark uncertain if a remote call may have run; reconcile artifacts then resume only safe jobs under approved policy. No silent duplicate payment. Graceful stop: stop admission, let/cancel outstanding work according to deadline, drain result queue, commit, close connections and mark unfinished jobs. Retry queues bounded; no infinite retries. Avoid retrying auth, malformed request or invalid model result. Log retry reason/latency. Separate provider-specific limiters from global semaphore; reserve request/estimated tokens then reconcile usage with documented limiter policy. A token estimate is not an exact provider token count.

## Observability
Structured logs with experiment/rollout/task IDs, UTC timestamp, stage, status, latency, queue depths, retry class, cache hit, cost/tokens when reported. Never log keys or private prompt headers. Record generated/accepted/rejected tasks/sec, validation latency P50/P95, rollout latency P50/P95, throughput, max queue depth, active workers, peak Python allocations (tracemalloc; not total RSS), process RSS if supported, CPU time, disk bytes, DB write batch time, retries, cache rate, tokens/rollout and cost per valid evaluation. Use monotonic `perf_counter`, `cProfile` where useful. Record machine/OS, Python, dependency versions, commit, workload, seed, queue/worker settings, mock latency distribution and error injection. Distinguish empirical from theoretical results.

## Load-test matrix (M6; not blocking early live discovery)
| Test | Target | Acceptance / evidence |
|---|---|---|
| Baseline | 100 generated tasks | correct deterministic tasks, gate outcomes and timings |
| Scaling sweep | 1k and 10k generated tasks | count attempts/accepted/rejected; memory and throughput by scale; no unbounded queues; if rejection prevents target report |
| Mock rollouts | 20k logical attempts, no network | exact expected completed + invalid/failed/uncertain counts, unique IDs, queue/active caps, actual throughput/peak memory |
| Concurrency | W=1,5,10 (mock same latency/workload) | compare throughput/latency, no state leakage or output changes; explain observed bottleneck |
| Interruption | terminate after committed subset, restart | completed IDs not re-executed; uncertain handled; no corrupt artifact refs; reconcile expected counts |
| Failure injection | deterministic rate-limit/network/auth/malformed/verifier cases | appropriate retry caps, status/reward, no extra calls for auth; backoff/jitter tested with controlled clock |
| Cache | repeated validation with same and changed solver versions | hit same deterministic result, miss changed version, no stochastic response caching |
| Memory | workload 1k vs 10k with same Q/W | report actual peak; queue cap invariant, no proportional in-memory job list; explain any growing cache/metrics |

Do not set arbitrary throughput guarantees without machine measurements. If targets fail, preserve raw evidence and propose a fix; only report successfully executed scale. Optional compressed artifact export and Parquet after need; full distributed work deferred. Protect two-day scope; M6 can run after initial discovery and is a stretch target, not evidence of live frontier throughput.
