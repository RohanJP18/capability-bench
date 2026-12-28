# H8 evaluation and acceptance protocol

[Spec](../spec.md) · [Ranking](../plan.md#ranking) · [Ledger](../data-model.md)

## Order of operations

1. Record prior exposures, whole-family assignments and separate development, calibration and confirmation manifests. Hash the confirmation source list before any development agent draw. Include prior variants, mirrors, H7 diagnostics and interrupted runs in the exposure check. Reserve a separate source list for a future version. Never use held-out sources for generic rule tuning.
2. Prove stable extraction and admission. Development includes the three-task smoke, the 100-seed extraction trial and the ranking pilot. Those tasks and their lineages cannot enter either scored panel. Development and calibration may share a project only when lineages are demonstrably separate. They must never share a project with confirmation.
3. Freeze the generator, policies, taxonomy, caps, budgets, sampling seed, input order, binary and dirty-tree digests, model, runner, hardware class and analysis script. Materialize calibration. Audit for fairness and freeze all 80 IDs in one transaction before launching any calibration draw.
4. Evaluate calibration. If any calibration gate fails, record the failure and keep confirmation closed. If calibration passes, unlock the reserved sources once, run the identical pipeline and freeze 20 confirmation IDs. Reject an overlap without refilling a frozen slot. After opening, mark the entire confirmation source list exposed for future versions.
5. Score each split separately. Preserve all failures and raw assignments. Report aggregate results only after independent verdicts. The resource and generation counts combine the two final generation passes under one locked campaign. Development smoke, pilot and repeated prefixes contribute no additional scale credit.

## Development pilot

Use ten pairs of fresh verified lineages, one high-ranked task and one below the nomination threshold per pair. Match within family, dominant mechanism and presentation, then minimize public source-size ratio, breaking ties by seeded ID. Use eight whole-feature pairs and two performance-only pairs. Match without replacement before seeing results. Require three fresh draws per task. Randomize within-pair order deterministically and keep timing workers isolated. These are 60 development attempts excluded from the 500 primary attempts.

Require all 60 scorable for the pilot decision. Review any unscorable attempt and preserve exposure. A new pilot uses new lineages. Report both sets of raw scores, per-pair differences, solve times and reasons for failure. Ranking earns a larger run only when the high group solves 3 to 18 of 30, has at least six fewer solves than the ordinary group, and has median active successful time of at least 300 seconds. Require a genuine observed correctness error and an efficiency miss. This is an inexpensive screening rule relative to the primary campaign. It is not a significance test.

When the high group is too easy, compare short valid solutions with the claimed interactions. Strengthen demonstrated joint requirements, increase feature scope or seek more interdependent projects. When too hard, audit ambiguity, baseline failures, solution visibility and workload stability before attributing difficulty. If ranking fails to distinguish groups, compare individual signals with observed failure types. Change one rule per version and retest on fresh lineages. Keep negative editions. Never lengthen an unused timeout to increase measured difficulty.

## Assignment

Declare one primary presentation and one dominant mechanism per lineage. Apply presentation priority E, D, C, B within admissible slot constraints. Here B and D are presentation codes for H tasks. They do not refer to other V13 generator families. Select by the deterministic algorithm in the plan. The same feature cannot consume two seats.

| Presentation | Required evidence | Calibration | Confirmation | Total draws |
| --- | --- | ---: | ---: | ---: |
| B · Whole feature | All requirements together, joint witness | 40 | 10 | 250 |
| C · Staged feature | Three to five dependent steps with cumulative tests | 30 | 6 | 180 |
| D · Performance | Correct slow starter and verified speed target | 6 | 2 | 40 |
| E · Staged feature and performance | Same functional evidence as C plus a measured final cost gate | 4 | 2 | 30 |
| Total | One presentation per task | 80 | 20 | 500 |

This fixes 14 timed tasks, six combined tasks and 42 staged tasks. Counts exceed the minimum coverage in FR-814. Each split must satisfy its own family and mechanism caps. Zero refill after freezing. Secondary comparisons use separate predeclared IDs, budgets and denominators.

Assign one dominant mechanism using the first row with a distinguishing hidden test and an associated killed control. Store all secondary labels, including their witnesses. Reject unsupported tags. Names, filenames, repositories and prompt wording alone never qualify.

| Priority | Mechanism | Required observable difference |
| ---: | --- | --- |
| 1 | Concurrency and scheduling | Two legal interleavings distinguish correct synchronization from a race or deadlock. |
| 2 | Atomicity and rollback | Failure after a partial write leaves all prior values intact. |
| 3 | Resource lifetime | Cancellation or repeated close releases resources without invalidating other owners. |
| 4 | Incremental protocols | Splitting the same input changes how an incomplete implementation behaves. |
| 5 | Persistence and recovery | Restart, round trip or reconstruction preserves an invariant. |
| 6 | Cache coherence | Mutating a dependency changes a subsequent lookup without corrupting other entries. |
| 7 | Graph traversal and resolution | Cycles, competing paths or transitive changes affect a result. |
| 8 | Parsing and grammar | Nested syntax or boundary cases distinguish two parse results. |
| 9 | Compatibility and dispatch | Fallback, version or override order selects different public behavior. |
| 10 | Numerical or ordering boundaries | Precision, equality, tie breaking or endpoints change a result. |
| 11 | Error propagation | A nested exception affects recovery, attribution or visible state. |
| 12 | Algorithmic efficiency | Equivalent outputs under at least two workload shapes with measurably different scaling. |

## Timing controls

Use a real upstream workload or a documented operation with a reproducible public input generator. Publish operation, sizes, shapes, expected outputs or invariants, measurement rule and limits. Keep private sample values within the stated domain. Predeclare at least two distinct shapes and two sizes per shape. Verify the workload executes the intended path. No sleeping, loop padding, hidden setup charges or CPU contention as task content.

For each cell and each of two fresh control rounds, use an untimed warmup, instrument-free process CPU time, five independent samples and a fixed operation count. Alternate ordering of implementations using the frozen seed. Exclude input construction and grade code from the measured region. Bind image, CPU allocation, hardware, clock and harness to each receipt. Require the slow and expert outputs to agree. Reject if the slow median is below 1.5 times the expert median, median absolute deviation exceeds 10% of the median, or round medians differ by more than 10% of the smaller median in any cell.

Freeze a per-cell limit of the slower expert median divided by 0.90, rounded up to integer nanoseconds. This targets at least 90% of the reference speedup relative to the same slow baseline. Verify the threshold with two new admission executions after profiling. The independent alternative and expert must pass every cell. Both the correct slow and fast wrong controls must fail for the expected reason. In each physical grade require at least four of five samples at or below the limit to pass, or four above 1.10 times the limit to declare a miss. Otherwise record unstable timing. Independent grades must agree. Recheck reference health before each timing batch. Drift invalidates the batch.

Report continuous expert-relative speedup as reference time divided by submitted time for correct outputs in each cell. Also report the minimum across cells. Do not aggregate incorrect submissions as slow correct ones.

## Agent and grading controls

- Request the H7 profile from `h5_study.POLICY` with `gpt-6.3-astra`, medium effort and `codex-cli-0.180.0`. Pin the actual executable and restrictions. Record requested and observed settings separately. Explicitly flag anything the runner cannot attest. No substitution. If unavailable, mark the campaign blocked before spending and propose a separate version.
- Each draw uses a fresh restricted workspace. Provide the production view only. Disable web, subagents, execution of candidate code outside the guest, private feedback and access to other tasks. A staged request carries forward exact submitted bytes and previously issued clauses only. One active budget of 1,800 seconds covers the draw. Expiry at the deadline is late. Keep the original monotonic clock protocol. Record outages and stalls as infrastructure events without selectively adjusting observed times.
- For each stage capture identity, source before and after, process status, elapsed time, visible transcript and resource usage. Run the full applicable grader twice in independent guests. An independent identity binds phase, split, task, presentation, draw, stage, submitted bytes, environment, rule, workload, purpose, and physical ordinal. A receipt cannot verify another identity.
- Allow later recovery after an ordinary intermediate error. Score the final cumulative state. Report whole-chain success separately. Record first failure, regressions and recovery. No retries of exposed draws. A crash with an unresolved dispatch remains interrupted. Resume only work that provably did not dispatch.
- Scorable success means every final requirement passes twice. A valid final submission with two consistent, evidenced failures on a stated requirement is a scorable failure. A missing or late submission, infrastructure fault, ambiguous requirement, broken reference, changed suite, flaky result or inconsistent verdict is unscorable. A confirmed invalid task fails SC-804 regardless of coverage. Classify efficiency misses only after functional success. Reproduce failures on the exact submission and recheck the reference.

## Decision calculation

For each split let N be scheduled primary draws, S confirmed solves, F confirmed valid failures and U unscorable. Require S + F + U = N with unique draw IDs and a complete assignment ledger. Report S/(S+F), the lower bound S/N and upper bound (S+U)/N. Require both bounds inside [0.20, 0.40], U at most 2% of N, and at least four scorable draws per task. Use integer cross-products at boundaries. A task contributes to the 60% requirement only with five scorable attempts and exactly one or two solves.

| Check | Calibration | Confirmation |
| --- | ---: | ---: |
| Scheduled | 400 | 100 |
| Minimum scorable | 392 | 98 |
| Minimum S | 80 | 20 |
| Maximum S + U | 160 | 40 |
| Minimum qualifying individual tasks | 48 | 12 |
| Maximum tasks with zero solves | 16 | 4 |

Require the median active time over successful draws to be within 480 to 900 seconds inclusive in each split. Use integer nanoseconds, averaging the two middle observations for an even count. Report each outcome count, timeouts, median over all valid attempts, successful median by task, p10/p50/p90, error classes and configuration. Report the primary draw-weighted and equal-family rates separately. Bootstrap families with replacement within each split 10,000 times using the frozen seed, retaining all draws in each sampled family, and report percentile 95% intervals with the number of families. The intervals are descriptive, especially for the smaller confirmation panel.

Recompute every predicate independently from the raw records. The final decision is the conjunction of all gates in [the spec](../spec.md). Reject unverified labels and missing records. Artificially splitting a single origin, dropping an easy task or counting the same receipt twice must fail replay.

## Workload admission

With the fixed 100-task allocation, at most 5 × (58 + 42 × 5) = 1,340 primary solver processes and 2,680 physical primary grades. At three stages the corresponding counts are 920 and 1,840. The primary solver budget is bounded by 250 active worker-hours. The development pilot adds 60 draws, up to 30 active worker-hours and 120 grades. These are ceilings for one edition, not forecasts. Construction, alternatives, negative controls, profiling, grading, queue wait and retries of development experiments are separate costs.

Before each phase enumerate exact jobs, stage counts, bytes, dependency artifacts and evidence retention. Check actual free space, concurrency and authorized time, spending and inference limits. Reserve before dispatch. If any limit is unknown or insufficient, emit the deficit and perform only independent authorized work. Keep a complete ledger of aborted runs. No external evaluation, paid service or publication is authorized by a plan.
