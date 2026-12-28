# Implementation plan | H9 feature pilot

[Spec and acceptance](spec.md) · [Protocol](contracts/protocol.md) · [Data model](data-model.md) · [TDD tasks](tasks.md) · [Runbook](quickstart.md)

**Scope** The local pilot has an implementation and a [recorded construction shortfall](results.md). Live difficulty remains unmeasured. The first deliverable is a single automatically reconstructed real feature with defensible tests. The next deliverable is one frozen batch of ten. Do not build a 10,000-task service before the pilot decision.

## Technical context

Use the existing Python 3.12 environment, pytest, Ruff, Git object reader, V12 offline guest, SQLite and restricted local agent runner. No new dependency, model service or distributed scheduler is planned. The base is `feature/coding-rl-v1` at `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d` with local H7/H8 files. Hash actual source and runtime bytes, including relevant untracked files, before experiments.

Spec Kit scripts and templates at `d8c2c7ba2e54dfc1e0566f91bfbdbe744fb4ba53` scaffolded 013 outside the worktree. Spec Kit selects this directory through `.specify/feature.json`. No branch change.

## System boundary

```text
development pins + prior exposure ledger + immutable policy
                 |
        single feature history change
                 |
    healthy parent and complete developer solution
                 |
     public intent <-> executable behavior checks
                 |
 partial repairs + alternate implementation + duplicate controls
                 |
       ten frozen public workspaces and tickets
                 |
        three clean agent attempts per task
                 |
     private double grading -> evidence -> replay -> decision
```

The solver sees exactly the public side. Source provenance, the reference delta, test changes, alternate solutions, execution evidence, acceptance checks and grading configuration remain on the private side. The verifier receives immutable submitted bytes after the solver process exits. It must never send failing hidden tests back to the solver.

## Planned file map

Add the following modules under `experiments/full_application_rl/v13/local_generation_v3/`. Each has a paired `test_h9_*.py` under `tests/full_application_rl/v13/local_generation_v3/`. These interfaces describe the intended design. See [implementation notes](results.md) for differences and measured behavior.

| Module | Responsibility and output |
|---|---|
| `h9_history.py` | `discover(pins, policy, seen)` yields stable candidate records and exclusions. `classify(parent, child, delta)` compares code and tests after normalizing moves. |
| `h9_tasks.py` | `reconstruct(change, inventory)` binds immutable parent, answer and check sets. `compile_ticket(intent, observations)` returns public clauses and a private evidence map. `project(task)` renders only allowlisted content. |
| `h9_controls.py` | `propose(task)` enumerates omissions, partial repairs and shortcut controls. `verify(task, receipts)` returns individual and joint evidence, challenge classification and exclusion reasons. |
| `h9_select.py` | `select(verified, exposures, policy)` closes lineages, applies quotas and returns a deterministic ten-task roster or measured shortfall. |
| `h9_trials.py` | `schedule(roster, config)`, `grade(draw, receipts)`, `decide(ledger)` and `replay(ledger)` implement the 30-draw study. Do not call H8's matched-pilot decision as though the designs were equivalent. |
| `tools/lg3_h9.py` | Local entry point for preflight, discovery, construction, inspection, qualification, freeze, evaluation, report and replay. Pair with `test_h9_cli.py`. |
| `tools/lg3_h9_guest.py` | Offline test collection, controlled overlays, outcome inventories, diagnostics and assertion locations. Pair with `test_h9_guest.py`. |

Reuse [H8 source registration](../../experiments/full_application_rl/v13/local_generation_v3/h8_sources.py), [the ledger](../../experiments/full_application_rl/v13/local_generation_v3/h8_store.py), [lineage tools](../../experiments/full_application_rl/v13/local_generation_v3/h8_select.py), [the guest](../../tools/lg3_h8_guest.py) and [the H7 runner](../../tools/lg3_h7_trials.py) through adapters where their guarantees match. H8's `construction_contract` rejects the assertion route. H9 needs an end-to-end contract compiler and admission path with its own identities, including its own replay. No edits to old producers, policy constants or ledgers.

Keep private data under the ignored `results/full-application-rl/v13/local-generation-v3/h-v9/<edition>/` directory. At implementation milestones update this spec's `tasks.md`, `quickstart.md`, a new `results.md`, and the project file map, progress and handoff. No changes to release rosters, dependencies, workflows or generated changelogs.

## Sprint 1 | Find genuine feature changes

1. Load the stable origin list from the earlier coverage study. Verify ancestry, licensing at both endpoints, safe paths, tree digests and complete object availability. Fold aliases and forks into one family. The twelve reserved families cannot be searched or used as a source of examples.
2. Freeze the development roster, the first-parent history bound of 200 entries per repository, source order, tie-break seed, permitted environments and exclusions. Classify a merge by comparing its final tree with the first parent. For ordinary changes compare the commit to its only parent. Skip roots. Do not chain windows across commits.
3. Reproduce the [preliminary screen](research.md). Then compare old and new production syntax and test behavior across the trees. Drop generated files, relocations, formatting, typing-only edits, duplicated tests and parameter-only expansions. Normalize local names and compare assertion forms, call targets and expected result classes, retaining the original evidence. Classify changed tests separately from newly added tests.
4. Require a real public intent source and proposed executable evidence for it. A linked request, documentation change or unambiguous public API contract can supply intent. Missing issue metadata alone does not kill a valid change. Never depend on an executable example inside a function. Use cached, immutable, sanitized issue or PR snapshots if available. No mandatory network access.
5. Use the multi-file screen first. A single-file case may enter a separately reported second stream only if it changes distinct production operations with separate obligations and a shared integration outcome. Freeze both streams in advance and deduplicate their union. Multiple changed files earn no difficulty points.
6. Filter known exposures, then visit candidates in family round-robin order. Within a family prefer more distinct proposed requirement groups, capped at five, then stronger evidence of behavior across operations, then seeded ID. The ranking is for scheduling expensive checks only.

**Exit** Count feasible family capacity after preliminary grouping. Ten leads concentrated in three families cannot pass. If supply fails, report the loss table before launching builders. A newly registered batch of development projects requires a separate recorded edition. Keep original counts.

## Sprint 2 | Rebuild the actual request

1. Materialize the exact parent tree as the starting point. Keep its normal public interfaces and unrelated code. Never create missing-body markers or copy solution-era production files into the starter. Restoring the complete production delta must recover the pinned post-change production bytes exactly.
2. Establish two clean native runs on each unmodified endpoint. Different inventories across revisions are expected. Within each endpoint demand identical collected IDs, outcomes, skips and dependencies. Separate added behavior from unchanged neighbors and intentionally superseded assertions. Exclude an unexplained disappearance or altered guarantee.
3. Build one fixed evaluation suite consisting of the new acceptance evidence, all applicable unchanged tests, and explicit preservation checks for the replaced behavior. Verify identical collection and skip policy for every candidate implementation. A target test that imports a new API at collection time must either be transformed by a general, tested, semantics-preserving adapter or rejected. The first version rejects it. Never remove a failing case to make a task valid. Reject cases where an existing public test contradicts the requested feature or the new acceptance suite. Keep the public workspace usable without access to the private test set.
4. Compile a typed map of public operations, inputs, outcomes, edge cases and preservation promises. Map each requirement to a distinct executable observation. Extract only supported calls, values, exceptions, state transitions and order relations. Link helpers and parameters by identity. Reject dynamic or ambiguous assertions. Private test literals and reference code cannot supply public examples or solution instructions.
5. Render the ticket automatically from sanitized public intent and the map. The public examples, if present, must use separate values and pass independently on both correct solutions. Verify every scored behavior is disclosed. Require at least three distinct obligations including one involving multiple operations.
6. Run the same fixed suite twice on the parent and twice on the reconstructed solution. Require intended failures only on the parent, all preserved behavior green, and all applicable checks green after restoration. Compare observed failure sites. If the project cannot run under one offline verification recipe, record the cause and continue to the next eligible project.

**Exit** Touch a real case before generalizing. Replay its contract, starter and two execution pairs in a new directory. Then produce ten eligible starters meeting the family target, including a case that exercises the new path without an executable function example.

## Sprint 3 | Prove partial fixes are insufficient

1. Split the production delta by stable syntax and data-flow boundaries. Keep imports and inseparable edits together. Start with the smallest deterministic pair of interacting change groups A and B. Hold other necessary edits constant. Compare neither, A alone, B alone and both. All four states must run.
2. Require A alone to restore an A check and B alone a B check. The same integrated behavior must still fail with either part missing. Both together must pass. Record the failing assertion and observed result. An import error, two unrelated failures or an arbitrary exception cannot prove interaction. Merge inseparable changes or reject the candidate.
3. Independently omit each requirement-bearing change group, then try relevant shortcuts such as a constant, an example-only answer, an ignored branch or a lost state update. Require targeted observed failures and protected neighbors. Reject if all evidence for a clause comes from a crash or a duplicate check. Cap the number of distinct groups at eight, pair proposals at eight and shortcut proposals at twelve per candidate. Record any cap reached and hold cases with missing evidence.
4. After cheap controls, obtain a distinct implementation from a blind builder with the same public information, no reference access or grader feedback and no evaluated draw reuse. Count one attempt per candidate. A failed builder makes the feature ineligible and is a construction cost. Do not tune on builder speed. Report the selection bias towards features this builder can solve.
5. Repeat the unchanged starter, developer solution, blind solution, partials and retained shortcuts in two fresh physical rounds. Bind controls by full identity and require matching outcomes. Public tests, if offered, must be fixed before evaluation. Inspect submitted files for harness changes and bypasses.
6. Check alternate solutions and public evidence before freezing. A reviewer can quarantine ambiguity. No human may correct a generated artifact into eligibility. Run global lineage closure including exposed examples and earlier H7/H8 studies. Select using [the protocol](contracts/protocol.md#selection). Reconstruct all public views and roster order from an empty directory, reusing authenticated builder artifacts only for deterministic replay.

**Exit** Exactly ten independent, diverse, fully verified tasks. If ten cannot be found, publish the shortfall by family and challenge type. Do not proceed with a smaller denominator.

## Sprint 4 | Measure actual difficulty now

Build the complete solver adapter and test it on disposable fixtures before a real draw. Validate host isolation, image and model identity, clock, terminal submission rules and storage. Freeze all 30 assignments, attempt order and evaluation policy in one transaction. Run the complete single-request task three times in clean isolated workspaces. Never include builder evidence in the attempt count.

Run two independent private grades per submission. Recheck the reference after any unexpected result, isolate system problems and bind every valid failure to an observable requirement. Publish no intermediate solve feedback to the generator. Continue safe scheduled work after an ordinary solver error. Containment failure or an invalid measurement environment halts dispatch.

**Exit** Produce a reconciled matrix with ten rows and three outcomes per row. Include exact times, grades, costs and fault classes. The trial protocol defines when a draw is unscorable. Treat missing evidence as incomplete.

## Sprint 5 | Make the scale decision

Replay the public task hashes, controls, eligibility, exposure links, roster, draws, grade receipts and numerical decision independently of cached summaries. Report throughput at each step, raw and distinct feature counts, time per verified task, linked failures and project concentration. Compare clean regeneration with warm recovery. Report each reason a gate failed.

**Exit** Issue one of the decisions in [the protocol](contracts/protocol.md#decision). A full pass supports a new scale experiment. Do not use these ten tasks as later confirmation data.

## Resource limits and complexity

| Step | Cost and bound |
|---|---|
| History scan | For H first-parent entries and B bytes inspected, traversal and syntax scanning are approximately O(H + B), plus Git object access. Keep one pair of snapshots and bounded indexes in memory. Peak workspace storage scales with the largest pair and its guest image. Cache parsed immutable blobs by digest. |
| Contract and change grouping | For V nodes and E call or data-flow edges, traversal is O(V + E). Pair enumeration is O(G²) for G change groups before the explicit proposal cap. Store O(V + E) graph entries. Measure guest setup separately. |
| Controls | If C unique control trees are admitted, two rounds require 2C physical suite runs. Clean baselines, diagnostics and independent construction are additional. Deduplicate a proposal before freezing control identities, never a physical receipt. |
| Deduplication and selection | Sort I edited intervals in O(I log I). Similarity checks can be quadratic in candidates with shared predicates. Bound deterministic backtracking at one million states. Keep the interval and predicate indexes plus one search path in memory. The search can be exponential before capping. A cap hit leaves feasibility unknown. |
| Live evaluation | 30 primary processes at 1,800 seconds each give at most 15 active solver-hours. Up to 60 primary grades. This excludes builders, setup, verification, audits and queue time. Report elapsed and active time separately. |

For each version record candidate counts, full-suite runs, guest startup and test time, median and p95 job duration, peak memory and disk use, queue depth, requests, tokens and cost per verified task. The largest likely costs are historical environment setup and fresh control executions. Measure both before adding parallelism.

Use a single writer, at most two non-timing guest workers and one active solver. Freeze numeric disk, runtime, construction and authorized spend ceilings before starting each edition. Default paid spend is zero. Reserve space before dispatch. Avoid work that cannot fit the remaining budget. These are planning limits, not measured throughput.

## Constitution and integration check

Apply the [project constitution](../../.specify/memory/constitution.md) principles of deterministic generation, independent verification, replay and isolated episodes. Preserve [ADR-017, ADR-027, ADR-029 and ADR-030](../../docs/architecture/architecture_decisions.md). H9 is a local development diagnostic with its own manifest and clock, with no OA designation or production authority. Its 30 attempts are separate from H8's 60 matched attempts and 500 primary attempts. Historical IDs and decisions remain immutable. Rollback consists of switching off the new command and retaining its private records.
