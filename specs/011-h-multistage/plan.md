# Implementation plan | H7

[Specification](spec.md) · [Tasks](tasks.md) · [Quickstart](quickstart.md)

## Summary

Keep the H6 baseline immutable. Build a separate H7 development adapter. Use existing offline execution, source checks and archived profile replay. Confirm whether preserving state, combining a whole feature and timing real workloads produce more substantive agent failures.

## Technical context

Python 3.12, standard library, existing pytest and Ruff, pinned local source readers, SQLite, V12 Docker graders, authenticated local Codex CLI. Preserve existing host and guest boundaries. No training, package deployment or edits to previous graders. Spec Kit upstream scripts at d8c2c7ba2e54dfc1e0566f91bfbdbe744fb4ba53 scaffolded feature 011 using isolated templates. Preserve the existing working branch.

## Constitution check

Use ADR-017 for SQLite, ADR-029 for existing clock and trust rules and ADR-030 for the separate history pool. Apply the repository constitution's specification, validity and isolation principles. This is a V13 development study, outside the earlier OA claim. No external authority or private assessment material is created here.

## Project structure

```text
two saved pools -> stream checks -> project and feature nominations
                                     |                   |
                    real historical workspaces     workload controls
                                     |                   |
supplemental registry -> admission -> frozen public + private task
                                               |
                 one ticket or accumulating stages under one budget
                                               |
                 isolated grades -> SQLite evidence -> scoped report
```

| Files | Role |
| --- | --- |
| `experiments/full_application_rl/v13/local_generation_v3/h7_discovery.py` | Verify profile identities, index project-local relationships, report deterministic coverage. |
| `h7_feature.py`, `h7_performance.py`, `h7_sources.py` in the same package | Reconstruct exact sources, verify features, measure cost and register supplemental projects. |
| `h7_trials.py` in the same package | Define task identity, matched arms, state continuity, time, outcomes, report and replay. |
| `tools/lg3_h7*.py` | Operator entry points, host subprocess integration, isolated execution and summaries. |
| `tests/full_application_rl/v13/local_generation_v3/test_h7*.py` | Protocol invariants, failure modes, command integration and replay. |
| `results/full-application-rl/v13/local-generation-v3/h-v7/` | Ignored private ledgers, controlled workspace snapshots, timing records and logs. |
| `specs/011-h-multistage/` and living development docs | Contract, sprint checklists, evidence, handoff and boundaries. |

## Complexity tracking

For N profile positions, B input bytes and L changed symbol and path postings, load in O(B + N log N), then link by project and commit in O(L + N × W) dictionary probes with a bounded ancestry window W plus evidence-set intersections. Working memory O(B + L + output). Avoid a quadratic join on every pair of commits. A first pass over the local ledger does not require checking out every repository. Nomination is cheaper than executing an entire project.

For K milestones, rechecking each accumulated requirement takes K(K+1)/2 sets per draw, bounded at 15 for K at most five. Compare against a single terminal check and retain per-stage attribution. Solver time is capped by one total budget. For P variants, R repetitions and S workload cells, execution is O(P × R × S) calls times measured code cost. Isolate timing work from concurrent CPU-heavy jobs. For J agent stages and M bytes of submissions plus grade evidence, append and replay take O(M + J log J) with indexed writes. Never copy all historical Git trees into a trial database.

At 10 records semantics and identity dominate. At 1,000, avoid one checkout per row. At 10,000, parse once, group by origin and materialize only nominated histories. Process one supplemental source at a time. Reject low-storage admission before expensive dispatch and keep existing user files. Startup overhead, unavailable dependencies, time variance and exposure of development repos are the main threats to interpretation.

## Example and alternatives

A real feature first permits an operation, then adds a cancellation guarantee, then retains compatibility under concurrent requests. Present all requirements at once in B and introduce them one by one in C. If C breaks an accepted operation in its last stage, preserve the earlier success and record a regression. Add E only if the same feature has historical performance evidence. The example supplies no task or grade. Using file size alone failed on H4. Randomly concatenating unrelated repairs and resetting to the expert state each round confound the intended comparison.

## S1 and S5 follow-up

The first 20 development attempts showed that 14 agents never edited more than one file in a stage. Investigate coupling without using individual grades to change the roster. A screening pass builds an acyclic graph of previously proved links. Traverse at most 12 preceding commits per edge, at most five changes per sequence, and at most 128 paths per endpoint in nearest-parent, depth-first order. Retain a truncation count. Require adjacent test overlap, changes to tests or assertions at every stage and a possible call crossing files whose caller or callee is revisited. Rank by revisited endpoints, distinct candidate calls, stage count and function count, breaking ties by source positions. Remove overlapping changes, duplicate starters and identical normalized edit sequences from the representative set. These are hints derived from syntax. Substantive coupling still requires independent behavioral controls.

For N source rows, E links, P emitted paths, bounded per-row feature payload F and depth D, search costs O((N + E + P D) F + P log P) including sorting and set membership under ordinary hashing. The frontier is bounded by D. The retained graph and audit records require O(N F + E + P D) space. The first probe forbids intervening target edits. The next restores exact endpoints only when every intermediate production edit is confined to the same module set, licenses and file modes remain fixed, and ancestry is linear. Retaining previous tests costs at most ten additional guest calls for five endpoints. A changed inventory, missing dependency or superseded API receives its own diagnostic outcome. No probe grants automatic admission.

Crash accounting adds one append-only SQLite row per reviewed interruption, keyed by the original slot. Replaying a decision rechecks its event digest. The process lock is held by the dispatcher rather than a timer. Read-only checkpointing copies a single SQLite snapshot into memory to avoid holding a reader lock during control verification. For L ledger bytes and R referenced event bytes the snapshot requires O(L) extra memory and reads O(L + R) bytes, in addition to rebuilding the input cases. Prefer the lighter progress counts for routine monitoring.

The follow-up comparison is one frozen B/C pair per new validated feature in class construction, protocol transitions and version range handling. It is for mechanism testing only. The same source, policy, original time allowance, final checks and acceptance rules apply to both presentations. It cannot contribute to the original calibration. All development exposures stay out of independent confirmation.

## Depth selection and matched grouping

Read verified two-pass stage omission evidence, derive forward edges and compute the longest path in increasing stage order. The dependency count includes the starting node. A case with three independently verified stages can have depth one, two or three. An unavailable measurement is distinct from depth one. For an explicit grouping request enumerate increasing subsets of the first N - 1 boundaries and always keep N. Fold the endpoints of every measured dependency through this partition. Discard edges within a group and recompute depth. Use the deepest qualifying grouping, with the first lexicographic boundary list breaking ties. Keep the original identity for unchanged groupings. Bind changed groupings to the parent identity, exact requests, contraction and source. Translate every grade and every replay to its original cumulative endpoint. A three-step view can therefore end at original checkpoints 1, 3 and 5 while consuming all five requirements and the same total budget. The last ticket is byte-identical to the ungrouped one.

For C eligible cases, N at most five, E at most ten edges and B bytes of controls, replay is O(B) plus environment reconstruction. After validation, each depth computation costs O(N + E log E) with canonical edge order. There are at most six partitions for a particular requested stage count in this edition. Sorting costs O(C log C). Selection stores at most one variant per source and rejects duplicates and overrepresented families. Keep missing cases visible. Any extension to much longer chains would need a new search bound or a dynamic program.
