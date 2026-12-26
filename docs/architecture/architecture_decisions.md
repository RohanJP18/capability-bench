# Architecture Decision Records — ADR-001 to ADR-020

Owner approved all 20 design directions on 2026-12-13. Implementation not started. Operational defaults in accompanying docs are proposed refinements, reviewed per milestone. ADR-007 is retained for history; ADR-017 supersedes its backend choice. Any significant deviation requires new owner approval and an ADR amendment or superseding ID; never silently edit history.

| ID / status | Context and alternatives | Decision and rationale | Trade-offs / verification |
|---|---|---|---|
| ADR-001 Accepted | Build all infrastructure vs direct Prime Intellect coupling vs hybrid | Hybrid: own research core; lightweight custom discovery runner; consider Prime Intellect adapter for selected environment later. | Small adapter overhead; avoid two full engines; smoke-test integration at formal phase. |
| ADR-002 Accepted | Dicts vs dataclasses vs Pydantic | Typed Pydantic contracts, explicit public/private views, canonical JSON; JSONL export. | Runtime validation overhead; validate at boundaries; test no private leakage and serialization round trip. |
| ADR-003 Accepted | Manual/LLM generation vs procedural | Seeded solution-first and perturbation-based generation, independent validation. | Synthetic patterns may be repetitive; grouped splits and structural variety; no evaluated-model calls in generator. |
| ADR-004 Accepted | Exhaustive search vs matching vs CP-SAT/Z3 | Matching for basic assignments and remaining-state feasibility; deterministic state interpreter; CP-SAT only for approved richer constraints. | Matching cannot model arbitrary higher arity; solver timeout != infeasible; brute-force cross-check tiny tasks. |
| ADR-005 Accepted | Database/Docker/external application vs memory | In-memory episode state; pure transitions and stateful wrapper; immutable shared definitions. | Lower realism; fresh episode state and no cross-rollout mutation; sandbox required if later arbitrary code access. |
| ADR-006 Accepted | Separate SDKs vs gateway vs adapter | ModelClient protocol, provider adapters and mock via dependency injection; exact model ID, configs. | Provider equivalence imperfect; separate CLI vs API protocols; test unsupported settings and no silent substitution. |
| ADR-007 Superseded in part | JSONL-only vs SQLite/Parquet | Original: JSONL persisted results, separate execution from analysis. Backend superseded by ADR-017; retain independent analysis and portable JSONL. | Do not implement two authoritative stores. |
| ADR-008 Accepted | Sequential vs async vs distributed | Bounded asynchronous execution with durable job identity, controlled retries and explicit errors. | I/O concurrency not CPU parallelism; test rate limiting and resume. Refined by ADR-013/015/018. |
| ADR-009 Accepted | Random prompt search vs controlled research | 27-task screening (up to 162 static rollouts), matched follow-ups and fresh confirmation; separate Sol targeted set. | Small sample descriptive; budget and protocol gates; no post-selection generalization claims. |
| ADR-010 Accepted | Monolith vs elaborate directory hierarchy | Modular Python package, cohesive family modules, file map, thin vertical slice. | Target tree not required immediately; split only when concrete need. |
| ADR-011 Accepted | Oracle-only validation vs diverse quality gates | Oracle, NOP, alternatives, mutations, property tests, boundaries, isolation and invariant checks. | Finite checks not proof; quarantine invalid tasks; independently verify fixtures. |
| ADR-012 Accepted | Agent autonomous implementation vs controlled milestones | Explicit preflight, scoped approval, actual diff review, tests and authorized commits; complexity/scaling explanations mandatory. | Review overhead deliberately accepted; no automatic progression. |
| ADR-013 Accepted | Unbounded task scheduling vs producer–consumer | Bounded queues, backpressure, fixed workers, one durable writer. | Queue sizes tune after measurement; no task-per-job explosion; test peak outstanding work. |
| ADR-014 Accepted | Materialize all jobs vs streaming | Lazy iteration of tasks and Cartesian rollout IDs, incremental analysis/export. | Some storage/index state scales with total count; memory for active jobs bounded; test 10k+ items. |
| ADR-015 Accepted | One execution strategy vs CPU/I/O separation | Async network I/O; lightweight local operations inline; process pool only after profiling expensive CPU work. | Windows spawn/serialization overhead and solver threading; cap total CPU parallelism. |
| ADR-016 Accepted | Repeated expensive solving/deep copies vs efficient algorithms/cache | Sparse graphs, sets/maps, version-keyed deterministic oracle cache, immutable static data, isolated mutable state, compact observations specified by protocol. | Cache invalidation and memory limits; never cache stochastic model answers; full final verification. |
| ADR-017 Accepted | JSONL-only vs server DB vs embedded SQLite | SQLite authoritative task/job/result metadata and canonical task data; portable JSONL export and referenced trajectory artifacts, local WAL, dedicated writer, transactions. | One writer, same-host DB; recovery and artifact consistency required; migrate storage adapter for multi-host. Supersedes ADR-007 backend. |
| ADR-018 Accepted | Retry all vs classified failures | Job lifecycle, bounded backoff+jitter, transport attempts separately recorded, recovery/unknown state, unique logical result, graceful shutdown. | No exactly-once guarantee for external API charges; do not auto-retry uncertain remote outcomes without policy. |
| ADR-019 Accepted | Assume scale vs measure | Structured timing/throughput/memory/cost telemetry; mock load tests 10k generation and 20k rollouts; fault injection. | Mock != live; report hardware/workload; prioritize live evidence over nonblocking stress targets. |
| ADR-020 Accepted | Immediate distributed infra vs portable single-host | Local modular monolith, serializable self-contained jobs, isolated workers and storage interface; future queue/DB/object storage if measured need. | Avoid Kubernetes/Redis/distributed training for discovery; horizontal migration requires coordination, not simply sharing SQLite file. |

## Change log
- 2026-12-13: original ADRs 001–012 approved in principle; scale extension 013–020 approved in same handoff. Effective architecture uses ADR-017. No code or benchmarks yet.

## ADR amendment template
ID, status, date, context, alternatives, chosen decision, rationale, complexity/scaling implications, migration/compatibility effects, research validity implications, acceptance test, affected files, approval evidence. Record rejected alternatives and superseded ADRs. Owner approval required before implementation.

## ADR-021 | Audited incomplete closure and a separate planning stage

2026-12-14. Owner approved the design, additive schema and disposable-copy rehearsal in the M7-D.2 readiness preflight. Actual application remains unapproved.

An unresolved D.1 request has no known provider outcome. Retain the entire liability, original calls, fingerprints and done=0. A single resolutions event binds the exact call, D.1 hash, canonical historical records, maximum retained charge, decision, scope, authorized manifest and time. Update/delete triggers guard against accidental edits. This is local audit evidence, not a cryptographic signature. Only a separately authorized decision may allow a later stage. Never replace the ledger, infer success, reopen D.1 or subtract the hold.

evaluation/recovery.py uses the existing exclusive lease and BEGIN IMMEDIATE. Its only writer accepts campaign.copy.sqlite3 and simulation scope. Existing campaigns have no implicit migration. evaluation/campaign.py checks the event against history at pilot admission and completion, seals earlier stages and bounds the new pilot to 12 single attempts and 556380000 nanodollars within global ceilings. AuthorizedPost rejects simulated copies. All subsequent unknowns halt again. A release affecting real history needs a separately approved owner-scoped transaction.

Linear scans over at most 162 calls simplify independent verification and avoid maintaining another counter. SQLite serialization is appropriate for one local coordinator. Tests require concurrent exclusion, rollback, restart, drift rejection, financial boundaries and continued uncertainty protection. This extends ADR-017 without changing the authoritative backend or scoring missing observations.


## ADR-022 | Explicit successor authorizations

2026-12-14. Rohan approved the M7-D.3 offline engineering preflight and additive stage_authorizations schema. Applying it to the original campaign and paying for execution each require a separate decision.

Historical clarification for ADR-021. Its original owner transaction was subsequently approved and completed. The D.1 stage stays incomplete with one unknown outcome fully reserved. The separate D.2 pilot finished. Its authorization cannot authorize a new stage.

A new row binds a unique stage to its predecessor, sorted history, manifest, source, scheduler protocol, policy, physical and monetary limits, scope, approval and creation time. An exclusive execution lease and BEGIN IMMEDIATE cover explicit registration. Validate the prefix before DDL and again after insertion. Update/delete triggers protect authorization records. Readiness opens only a quiescent read-only snapshot. Launch requires a distinct paid digest. No implicit migration, recovery or retry. No new service or dependencies.

Every predecessor digest covers all previous policy, resolution, stage and call records and any earlier authorizations. Reject unrecognized partitions. Project the original ADR-021 evidence over the sealed three stages, accounting separately for the pilot and validated successors. Check an open successor against the expected ordered job prefix, bodies and full original reservations before further admission. Require all approved calls settled and all logical results scored for normal CLI completion. Validity remains binary regardless of plan length.

This avoids another recovery exception per experiment. Each new experimental design still needs a reviewed compiler and limits. Current dispatch supports one static attempt per model in alternating order. Hashing prior prefixes costs O(A(N+A)) per check for A successor rows and N historical calls, acceptable under 162 total calls. Hashes and triggers aid local audit and cannot authenticate a malicious database administrator. Test rollback, restart, drift, concurrency, hard ceilings, interruptions and a hypothetical later successor on disposable copies. See results/m7d3-readiness-v1/ADR022_VALIDATION.md.


## ADR-023 | Job-level uncertainty and restricted continuation
Rohan approved offline implementation, additive schema and disposable rehearsals. ADR-022 registration had already occurred in production. Four D.3 calls include three successes and an unscored Q2b timeout. No original migration or inference is authorized here.

Keep the physical call, unknown outcome, null reward and entire liability. Require both exclusive leases, exact ordered history, backed-up databases, verified artifacts and explicit incident approval. Append one immutable uncertainty_resolutions row per call and release only the matched campaign uncertainty halt in that transaction. Keep the original experiment halt as historical data. A leased continuation projects it away only for exactly the acknowledged jobs and no new campaign halt. Every later incident stops execution and requires a new approval. No campaign reset or generic skip flag.

Bind the original scientific source and protocol separately from the continuation software. Reconstruct the original descriptors only after verifying the archived source and unchanged scientific files. Use domain-separated recovery and execution approvals. Stage done=2 means sealed with exclusions. Normal fully observed completion remains done=1 and incomplete remains 0. Future successors must bind prior sealed decisions into the predecessor history. SQLite is authoritative, with no claim of exactly-once provider execution. Partial cross-file writes fail closed. For N calls, J jobs and U incidents, bounded scans and repeated prefix hashing cost about O(U(N+J)) plus prior chain checks, sorting and artifact I/O. Avoid new services at 162 calls.

Affected paths and acceptance evidence are in results/m7d3-recovery-v1/M7D3_RECOVERY_POSTFLIGHT.md. Tests cover lock exclusion, rollback, duplicate rejection, exact ordered requests, full financial boundaries, repeated uncertainty, restart and original evidence retention. This is an audited exception for a verified serial protocol. No blanket resumption of uncertain jobs.

## ADR-024 | M7-D.4 state interference and quiescent inspection

Approved for offline integration under the D.4-B scope. This narrows the compatibility rule in ADR-023 and reuses ADR-022. No schema, authorization, scoring or budget change. The new experiment state-interference-d4-v1 uses stage state_interference_d4_v1, design state_interference_v1, four byte-pinned public programs, eight single-attempt jobs and a 430110000 nanodollar envelope. Require the sealed planning_calibration_d3_v1 predecessor and its exact historical prefix, including exclusions. Leave at least 24 physical requests for independent confirmation. Diagnostic controls are offline only.

The scheduler recompiles stored tasks. Add this importer to design.py so admission and restoration share the same scientific checks. D.3 replay admits only the reviewed design.py transition from efd61c9a5d9524d4403596a3309ace773aa85f3bfaa6e4bb3b60e15eb017dfe6 to 35c1bc41a6b8a19c0208e32309f2259f1da4d50c3f43ba5aec6bf5569111c437 in addition to exact equality. Retain the archive, file set, remaining scientific hashes, original manifest, protocol and distinct continuation source. Future compiler hashes require explicit review.

For successor inspection require the existing exclusive lease, stable nonredirected single-link files, no journal or nonempty WAL, immutable main DB read, integrity and foreign key checks and unchanged identities through inspection. A stable empty WAL and SHM can remain. On Windows also hold a share-read-only main file handle to exclude other writable opens. Other platforms require cooperative writers. Never clear sidecars. Final transactional admission remains authoritative. D.4 exposes incident review only. Unknown attempts remain excluded with maximum liability, and require separate owner review. A generic design exemption or a writable readiness open would weaken provenance or alter evidence. See results/m7d4b-v1/M7D4B_POSTFLIGHT.md.


## ADR-025 | Conditional full discovery inventory and policy epoch

Offline implementation authorized by the M7-D.5 instruction. Application to the real campaign and paid execution remain separate owner decisions. No changes to earlier stage scopes, original policy records, prior liabilities, receipts or observations. The exact six-table prefix after D.4 registration but before any D.4 calls hashes to 8d43a2eb8909acfb8224f105fb4c2f87d2c63c6626af4ff34e3ed4202f45a55c. No generic source compatibility exemption. Bind all Python sources in both packages, canonical manifest, plan, model settings, pricing and both approvals.

A single exclusive lease, guarded snapshot, verified fresh backup and BEGIN IMMEDIATE transaction add one sealed policy_epochs record plus the successor authorization and stage. Supersede the unstarted D.4 authority, retaining its row. Legacy admission refuses epoch ledgers. A new approved lifetime ceiling of 1403 and 50000000000 nanodollars would supersede the historical ceiling only through this path. At most 1262 static jobs with no retries. Hold back 24 confirmation calls and 1337280000 nanodollars, plus 24 unallocated reproduction slots without a promised cash amount. Cap D.5 admission at 48002082500 nanodollars. The sum of maximum individual reservations, 61607380000, describes the inventory and conveys no authority to spend that amount.

Give all 359 core prompts priority, then order 136 reconstructed suffix pairs by total bytes and lineage. Require funding for the remaining core or the next whole four-dispatch group. Check before creating the next job and recheck inside the serialized reservation transaction. Reconcile settled usage at approved upper rates. Any uncertain liability remains charged conservatively and halts the run. No automatic evolution of a stopped stage. Stop for review if the next group cannot fit. Keep full intended inventory and unexecuted jobs in coverage reports. Higher throughput requires actual quota evidence and a revised protocol. No service dependency, scoring change to historical runs or authorization to start independent confirmation.


## ADR-026 | Restricted D.5 successor and terminal worker timeout isolation

Owner approved offline implementation. Production recovery (A) and paid continuation (B) require distinct explicit grants. This amends ADR-025 only for discovery_d5_v2 on the exact four-call D.5 incident. Retain the 97 historical calls, 744630000 nanodollars and three unknown outcomes. Close v1 incomplete by an owner uncertainty resolution. Keep its stage row and results unchanged. Bind v2 to the archived source, both incident table digests, ordered 1258-job suffix and new protocol. Verify both backups before the campaign transaction under exclusive leases. No schema migration. Never reuse a prior grant.

Preserve strict static scoring, models, exact request bytes, serial execution, 1 RPM, 10000 TPM, no retries and all funding checks. Keep 24 confirmation calls and 1337280000 nanodollars protected inside 1403 calls and USD 50. The summed per-job bounds exceed available funding. Test affordability for the entire remaining core and then each four-call group. Stop before the first unfunded group.

Only the v2 inference POST uses 300/315/330 second transport/wrapper/scheduler deadlines. Preserve the pinned legacy adapter and metadata transport. A returned local worker with a bound send, headers or body timeout may permit a different job after full liability, null result, artifact and campaign event are durable. Never assume remote cancellation. Keep every other uncertain or critical failure halted. A three-consecutive or four-in-a-full-twenty breaker includes the four v1 observations and survives restart via ordered immutable evidence. A breaker requires owner review. Store completion as 1 for clean or 2 for terminal with acknowledged exclusions. Pending calls, cross-store gaps or inconsistent evidence fail closed. A second ledger, manual halt edit or automatic retry could lose liabilities or repeat inference.

Report both protocols separately. Exclude uncertain attempts from capability denominators and retain exposure, order and timing. Combined analysis is descriptive only. Deadline censoring and sequential selection complicate comparison.

## ADR-027 | Local V12 repository-repair discovery

2026-12-22. Rohan authorized the seven-phase local V12 scope. This record concerns repository repair and supervised data discovery only. V11, M7 and separate campaign controls remain unchanged.

Use immutable Python and license projections, linked parent/fix revisions and explicitly authored behavioral contracts. Generate single-site changes and combine measured defects only if each has a separate observed witness. Keep expectations and native tests outside the public search workspace. Reject duplicate normalized edits after assigning repository groups. Qualify the grader with no-change, correct, alternate and negative controls. Only a complete behavioral and native pass can supply positive training supervision.

Persist observations and provenance in SQLite with one writer. Keep scripted demonstrations separate from any future human or model contribution. The local Docker BuildKit route is confined to pinned sources and reviewed scripts. A fresh interactive Docker worker is required for arbitrary shell sessions. Its start timed out on this machine. No fallback executes candidate Python on the host.

The [V12 review](../../specs/007-repository-sft-v12/review.md) records the workload, costs, alternatives and unresolved gates. A single scripted rollout supplies no evidence of target-policy dispersion. Moving to training, public distribution or paid model evaluation needs separate scope.

## ADR-028 | Local multi-statement repair evidence

2026-12-23. Rohan approved the LG2 local successor, including source, experiment and observation changes in [the preflight](../development/handoff.md#lg1-handoff-decision-and-scope-of-a-possible-successor). [Reviewed R5](../../specs/008-production-repair/local-generation-v2/contracts.md) retains ADR-017 storage, ADR-027 trusted offline execution, all original release floors and the strict LG1 proof. Keep earlier freezes immutable.

The earlier direct-comparison screen found no eligible terminal on its sample. Allow a second, restricted proof over deterministic local computations. Require actual native activation, explicit typed operand and position evidence, all repair subsets, a separate preservation case and same-site interventions including crossover with the observed operand from the other file's rollback. Require interaction before recoding and in the same registered endpoint field. Extra runs cost 60 builds for the studied two-file path. This catches independent faults that change separate parts of one result. A passing exposed example supports a path under the registered conditions only. Missing grading roles, ambiguous traces, unknown challenges and incomplete controls withhold qualification. No change to paid authorization, training or live-agent execution.
## ADR-029 | LG3 private evidence and policy-time primitives

**Status:** Accepted for the V13 local-generation-v3 implementation scope.

LG3 uses a bounded SQLite evidence ledger for private operation bytes, and binds each task's core or advanced policy-time budget to two distinct external complexity-rater attestations. Core tasks receive 600 seconds and advanced tasks receive 1,200 seconds; the existing action, token, context, per-turn and command limits remain fixed. Availability and terminal events must share the run, task, budget, supervisor and monotonic clock, and submission at the deadline is late. Physical receipt bookkeeping rejects nonce reuse and request substitution.

The repository does not provision authority keys or trust roots. The production adapter checks only the fixed host authority location and holds when its protected files are absent or unsafe. The V3 CLI remains blocked until the independent host authority and the remaining pipeline components are installed and verified. Local deterministic tests do not establish production trust or qualification.

## ADR-030 | H source-history scale pool and visible workflow output

**Status:** Accepted for the V13 local-generation-v3 H task-generation implementation.

Preserve the approved ten-family final cohort and its placement rules. Give H a separate, deterministic pool of pinned and licensed source projects for measuring history-derived candidate scale. Additional projects can contribute source-history candidates, but they never create family seats or refill failed seats in the final cohort. Retain every failed source registration with its pin and the source-reader rejection reason.

Keep the inherited source reader's path, object and tree-size safety checks. If a batch of history commits contains an unsafe path, retry that batch commit by commit, reject only unsafe commits, and report those skips by source. Preserve the existing candidate order and IDs. Report attempted candidates separately from reconstructed tasks, ten-seat admissions, and agent runs. Count path-sharing pairs exactly without materializing a quadratic pair list.

The manual workflow exposes two modes. Preview verifies ten fixed sources, checks both trees, replays each task and publishes the prompts, starter workspaces and provenance. Scale scans the wider catalog and publishes a report and ordered candidate index. Neither mode runs an agent. Preview reports the observed tier mix even when the strict six-core, four-advanced cohort is unavailable. A successful workflow means its diagnostic completed.

V4 measures the lines actually changed and compares Python test syntax with the parent. Counting all bytes and tests in touched files inflated difficulty for small changes to large modules. Keep the original thresholds, task IDs and budget limits. Compare production edits across projects before and after normalizing identifiers and literal values. These counts describe edit variety. Empirical solve times and independent behavioral checks remain separate evidence.
