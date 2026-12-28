# Implementation plan | H8

[Spec and DoD](spec.md) · [Backlog](tasks.md) · [Experiment](contracts/protocol.md) · [Runbook](quickstart.md)

## Summary

The first deliverable is a runnable command that turns three ordinary working projects into three verified tasks without a case registry. Grow that path to a repeatable batch generator. The largest risks are losing too many features during extraction, overfitting to project fixtures, weak public requirements, and solving many tasks with one local edit. Measure those before spending hundreds of agent hours.

## Technical context and constitution check

Use the repository's Python 3.12 environment, standard library, pytest, Ruff, SQLite, safe source readers, offline guest and restricted local runner. No new service or mandatory library. Spec Kit scripts and templates at `d8c2c7ba2e54dfc1e0566f91bfbdbe744fb4ba53` scaffolded feature 012 in an isolated directory. The working branch stays unchanged.

Apply the isolation, replay and validity principles from the [constitution](../../.specify/memory/constitution.md) and [ADR-017, 029 and 030](../../docs/architecture/architecture_decisions.md). H8 is a development protocol with its own IDs. No change to existing task identity, production authority, role assignments, clocks or evidence. Preserve the uncommitted H7 sources when preparing a reproducible input snapshot. A Git SHA alone does not describe this working tree.

## Project structure and interfaces

New module paths are relative to `experiments/full_application_rl/v13/local_generation_v3/`. For each row create exactly the matching test in `tests/full_application_rl/v13/local_generation_v3/`. Begin with the smallest working subset. Keep policy in pure functions and put file, subprocess and database activity at the edges.

| Add module | Add test | Public function and result |
| --- | --- | --- |
| `h8_sources.py` | `test_h8_sources.py` | `register(catalog, exposures, rules)` returns immutable families, roles and exclusions. `qualify(snapshot, runs)` verifies the baseline. |
| `h8_trace.py` | `test_h8_trace.py` | `collect(events, inventory, tree)` returns attributed calls, source spans, parameter groups and exclusions. |
| `h8_discovery.py` | `test_h8_discovery.py` | `nominate(index, policy)` streams ordered test groups, protected neighbors and unique seed IDs. |
| `h8_extract.py` | `test_h8_extract.py` | `cuts(seed, tree, graph)` proposes reversible edits. `check_cut(before, after, restored)` evaluates preservation. |
| `h8_contract.py` | `test_h8_contract.py` | `compile_contract(evidence)` maps predicates to requirements. `project(contract, step)` emits the solver view. |
| `h8_controls.py` | `test_h8_controls.py` | `controls(case)` enumerates positive and negative controls. `admit(case, receipts)` verifies full coverage. |
| `h8_milestones.py` | `test_h8_milestones.py` | `schedule(requirements, witnesses)` returns an ordered dependency graph and executable cumulative endpoints. |
| `h8_cost.py` | `test_h8_cost.py` | `profile(history, workloads, samples)` returns stable reference and slow measurements, target and decisions. |
| `h8_select.py` | `test_h8_select.py` | `rank(proof)`, `lineages(proofs)` and `select(pool, split, policy)` return deterministic score vectors, groups and manifests. |
| `h8_store.py` | `test_h8_store.py` | `reserve`, `record`, `resume` and `replay` persist immutable artifacts, attempts, dispositions and budgets. |
| `h8_trials.py` | `test_h8_trials.py` | `plan_draws(manifest)`, `grade(submission, receipts)` and `decide(ledger)` implement the frozen protocol. |

Add `tools/lg3_h8.py` for the CLI and `tools/lg3_h8_guest.py` for guest bootstrap, collection and grading. Add `tests/full_application_rl/v13/local_generation_v3/test_h8_cli.py` for the end-to-end command, sandbox and resume tests. Reuse `v12/sources.py`, `v12/sandbox.py`, `source_tasks.py`, `h5_study.POLICY`, `h7_horizon.py` and `tools/lg3_h7_trials.py` behind narrow adapters when their invariants match. Do not extend H7's handpicked producer list or change the 20-task H7 panel in place.

Campaign manifests, catalogs, locks, ledgers, traces and private artifacts live under the ignored `results/full-application-rl/v13/local-generation-v3/h-v8/<campaign>/`. During implementation, add `specs/012-h-feature-discovery/results.md`, update `tasks.md`, `quickstart.md`, `docs/development/progress.md`, `docs/development/handoff.md` and `docs/architecture/file_map.md`. No deletes. No new package install or upload. Keep the H7 primary ledger read-only.

## Algorithms

### 1. Source admission and collection

1. Read a canonical catalog ordered by family and full revision. Admit only allowed licenses with full origin and ancestry evidence. Reject unsafe tree entries, external links, invalid path encodings and missing pins. Union shared histories before assignment. Keep invalid registrations in the accounting.
2. Start with the existing mirrors as development inputs. Expand using projects with active pytest suites, integration tests, clear public APIs, offline dependency availability and missing mechanisms. Register additional projects before scanning. Hash the held-out family list before the pilot. Only provenance and exposure checks may inspect reserved families until confirmation. Do no feature mining there during tuning.
3. Prepare reproducible guest layers from pinned offline artifacts. Key by interpreter, OS, platform, wheel hashes, image, test harness and project install inputs. A project fixture or packaging error is a shared baseline failure. Fix setup only via versioned project-wide recipes which cannot name a feature. Run two clean suite inventories. Save collected, passed, failed, skipped and expected-failure IDs with reasons. Only stable passing tests may supply evidence.
4. Inside the guest install pytest hooks for collection and runtest phases. Attribute Python call, return and executed-line events with `sys.settrace` and a scoped thread hook. Bound an event by test ID and phase. Mark background, native-only and subprocess work without reliable attribution unsupported. Never infer missing events as unused. Compare traced outcomes with the clean baseline. Discard untrusted paths. Keep bounded normalized records, never locals or captured credentials.
5. Build a syntax index of modules, qualified symbols, source ranges, imports, decorators and public signatures using `ast` and tokenized source. Resolve runtime filenames against canonical paths and code line ranges. Include raw file hashes and encoding. Exclude ambiguous dynamic definitions, generated files and import side effects from editing.

### 2. Grouping and extraction

- Collapse parameterized versions of the same test function into one seed anchor. Index distinct callable bodies to the test groups reaching them. Exclude fixture-only calls. Ignore a posting as a grouping signal above 64 groups or above half the suite when there are at least ten groups. Still protect shared code in the preservation pass.
- Add related groups sharing a public entry and at least one selective executed path or sharing two selective bodies and an observed call edge. Order neighbors by descending Jaccard overlap of selective bodies and then canonical group ID. Grow at most eight groups per anchor and require each added group to match the anchor directly. Normalize and deduplicate sorted member sets, role-equivalent aliases and identical behavior footprints before counting a seed. Track cap hits.
- Compute target-only spans using target coverage minus the union reached by preserved tests. Include public callers in the context, never automatically delete them. Try a bounded series of cuts in stable order. First try a complete private implementation body, then connected sets of bodies, then an exclusive branch behind a public entry. Edit by exact byte offsets in reverse order. Keep docstrings, signatures, syntax, imports and public registration intact. Replace only missing behavior with a neutral unimplemented operation. Show no answer scaffolding or private paths.
- Cap discovery at eight cut attempts per seed and twelve changed spans per cut. Reparse and verify byte-for-byte inversion before execution. For each candidate, run the target and its closest preserved neighbors first. Shortlist only cuts that break the intended assertion or explicit missing operation. Run the entire declared retained suite before admission. Reject disappeared diagnostics, unrelated failures, new skips and changes to test files. Choose the first admissible cut in deterministic order, recording every unsuccessful one.
- Keep the complete allowed production tree, assets needed for normal behavior and public documentation. Strip VCS metadata, generated answer artifacts, hidden tests and material that contains the implementation. Do not narrow the workspace to the files touched by a reference patch. Validate workspace limits before selection. Reject a case if safe projection destroys essential context.

### 3. Turning observed behavior into a fair ticket

Build a small typed representation for calls, preconditions, result predicates, exceptions, order, sequences of state changes and performance constraints. Parse only supported assert forms and documented interfaces. Bind each observable predicate to unmodified upstream evidence. Normalize equivalent predicates before scoring. Fail closed on unclear fixtures or private helpers. A generic renderer describes requirements in ordinary language with public examples from separate values. An unsupported behavior cannot silently vanish from grading.

Each contract row stores a public clause, executable example, hidden positive, counterexample and scope. Validate examples on both solutions. Reject predicates requiring reference internals, latent hidden assumptions and clauses with no evidence. Scan starter, docs and prompts for direct copies of solutions, answer-bearing fixtures, debug identifiers, future stages and exact private test content. Add a real read-boundary canary. Run the grader on a separate copy of the submission with a trusted supervisor. Student code cannot write tests, verdicts or receipts. Treat unverifiable isolation as ineligible.

Seek alternatives in compatible independently implemented upstream paths with a different normalized algorithm and no shared solution ancestry. When unavailable, a pre-admitted isolated builder may solve the public problem once without access to reference materials, grader feedback or evaluated draws. Freeze its identity, caps and output. Require separate context and a distinct implementation with evidence of different logic. Report difficulty and yield by alternative source. If alternatives are systematically missing, this is a measurable construction bottleneck. Human-written solutions and trivial renames are ineligible.

Generate negative controls by reverting one requirement's spans at a time and systematically removing boundary handling, resetting state, bypassing a branch or substituting an example response. A negative must compile, collect, reach the relevant check and fail a stated behavior. Reject equivalent mutations as evidence. Require a valid witness for every clause. Retain failed mutations and selection order. Rerun all admitted controls in two independent uninstrumented guests.

### 4. Milestones and performance

For each requirement pair with an observed data or state dependency, run a joint counterexample. Omit the predecessor while preserving the successor change. A later observable must fail beyond a direct repetition of the earlier assertion. Require the complete and alternative implementations to pass. Merge strongly connected components and group compatible independent nodes in canonical topological order. Require three to five stages with at least one witnessed chain of depth three, a working reference at each boundary, no premature future disclosures and unchanged earlier checks. When stage isolation is impossible, only the whole-feature presentation is eligible.

For timed candidates find a performance change, pair a real workload with matching functional outputs and run before/after versions in the same environment. Freeze shape, input construction, output checks, clock, calibration hardware and cost rule before dispatch. Use an existing historical slow version for D. For E use the extracted starter, a verified correct slow implementation and the final expert implementation on identical workloads. A staged control without the cost criterion must have identical functional tests. See [timing controls](contracts/protocol.md#timing-controls).

### Ranking

After cheap filtering, require at least three independently checked behavioral requirements and a joint witness involving at least two for feature work. For performance-only work require a stable bottleneck and two distinct correctness invariants. Require valid controls in both cases.

Compute the following seven integers from zero to two. Count independent controls, never repeated tests of one fact. Use the equal-weight sum from zero to fourteen. Record all raw measures. Re-evaluate the score with final control evidence before freezing.

| Signal | Zero | One | Two |
| --- | --- | --- | --- |
| Longest witnessed requirement path in nodes | 1 or less | 2 | 3 or more |
| Production modules involved in a joint witness | 1 or less | 2 | 3 or more |
| Distinct required state transitions | 0 | 1 | 2 or more |
| Distinct contract requirements | 0 to 2 | 3 to 4 | 5 or more |
| Boundary classes killed by targeted controls | 0 | 1 | 2 or more |
| Expert speed advantage on the slow version | Unmeasured or below 1.5x | At least 1.5x and below 3x | At least 3x |
| Distinct protected neighboring behaviors sharing a dependency | 0 | 1 to 2 | 3 or more |

Start with a high-rank threshold of seven. For performance-only tasks use five with a mandatory measured speed signal. Each threshold is a pilot hypothesis. Before the main campaign bind the exact version and thresholds. Break ties by seeded stable digest within the diversity policy. A high score supplies a nomination only.

For example, a protocol switch with three dependent steps, two interacting modules, two state transitions, four requirements, two boundary classes, no measured speedup and one protected adjacent behavior scores 2 + 1 + 2 + 1 + 2 + 0 + 1 = 9. This illustrates a calculation. Only real controls can supply these values.

### 5. Scale and select

Use ancestry only for family membership. Group tasks when they share the same feature history, have identical public contract structure plus matching normalized solution behavior, or overlap on the same required production spans within an origin. Classify near-duplicates for conservative grouping when both the normalized predicate set and the normalized implementation token shingles have Jaccard similarity at least 0.8. Use five-token shingles, normalized identifiers and stable literals by type. Preserve operators and control flow. Generate possible pairs from shared postings with size bounds and verify similarities exactly. Group transitively, including prior exposures, before selection. A truncated comparison is an unresolved candidate.

Assign the first supported dominant mechanism from the ordered policy in [the protocol](contracts/protocol.md#assignment). Sort verified candidates by increasing eligible supply per required slot, then descending score and seeded ID. Fill the most constrained slot first, rejecting lineage, family, mechanism and split conflicts. Use deterministic backtracking with forward capacity checks and a one-million-state cap. Record a cap hit separately from proven infeasibility. Never reorder by agent outcomes. Freeze the complete roster before dispatch.

## Complexity and resource tracking

| Component | Cost and bounds | Measurement |
| --- | --- | --- |
| Trace and index | For B source bytes, E observed events and P unique group-symbol pairs, O(B + E) expected processing. Stream O(B + P) state for a snapshot plus bounded buffers. | Guest startup, clean vs traced seconds, total events, compressed bytes, peak resident memory and truncations. |
| Group discovery | For posting sizes p, O(sum of p squared) pair visits before capping. With 64 as the maximum selective posting, at most 64P visits plus set intersections. | Volume of omitted common helpers, maximum posting, unique groups and graph size. |
| Extraction and controls | At most eight edits tried per seed. Cost is dominated by real suite seconds, control count and guest launches. With K stages, cumulative rechecks touch at most K(K+1)/2 stage groups per draw, at most 15. | Cold time per healthy tree, per seed, per verified task and per rejection. Include alternatives and both physical rounds. |
| Deduplication and selection | Near-duplicate comparisons may be quadratic in verified candidates. Index by postings, check exact pairs and spool to SQLite. Assignment is exponential in the worst case with an explicit search cap. | Pair count, pruning, unresolved overlaps, explored states, cap hits and peak disk. |
| Evaluation | Five draws per task and one to five processes per draw. Storage grows with retained submissions, transcripts, checks and reports. | Workers, queue wait, active time, grading duration, compressed bytes and total cost by phase. |

Process one snapshot per worker. Begin with two non-timing guest workers, a queue of four, one database writer and an exclusive timing lane. Use one solver worker until isolation and budget admission support more. Record overrides before launch. Start with at most 2 million call/line events per test, 50 million per snapshot and 256 MiB of normalized trace data per snapshot. Mark truncation. Never rely on missing coverage. Check constraints against the stricter existing sandbox limits. Enforce per-phase physical storage, time and approved spending ceilings from the immutable run configuration. Do not invent an available budget.

At 100 seeds establish viability. At 1,000 measure reuse, repeated rejection and storage forecasts. At 10,000 publish actual throughput and the cost of the slowest stage. Stop generation only at the predeclared end of the source manifest or an explicit resource ceiling. Reconcile every scanned seed and test that 100 times the unique eligible lineage count is at least the seed count. An interrupted partial scan cannot claim the full campaign. Measure incremental registration and audit time per project. A manual review cannot repair a candidate. Compare a cold replay with a warm resume and never treat a cached grade as new evidence.

## Recovery and rollout

Keep the previous implementation callable throughout. Start with development data only. Pilot reruns require a new generator version, a short diagnosis and fresh development lineages. No migration of H7 records into H8 eligibility. When both final splits pass, write the handoff with exact commands and caveats. Any production adoption uses the independent LG3 process.
