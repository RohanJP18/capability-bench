# H9 trial protocol v1

[Spec](../spec.md) · [Evidence keys](../data-model.md) · [Worked decisions](decision-examples.json)

Proposed rules for one development edition. Commit the exact protocol digest, policy, software and evidence inputs to the ledger before generation. Any change creates a new edition. The ten-task claim is conjunctive. All six success criteria must hold together.

## Admission

1. Record the full ordered development roster, prior exposures, reserved-family exclusions, source pins, offline recipes, access rights and resource limits. Do not inspect a reserved tree to determine its usefulness. Reject unknown ancestry. Treat repository mirrors, forks, ports of the same feature and shared origins conservatively.
2. Enumerate both declared streams in [the plan](../plan.md). Scan up to 200 first-parent entries per pin. Rank multiple-file leads ahead of single-file leads within each family. Within stream order by distinct requirement count capped at five descending, presence of a proposed cross-operation assertion descending, then seeded ID ascending. Visit families in seeded round-robin order. Retain all exclusions and cap hits. A qualification round takes at most one remaining candidate per family in that order. Freeze the complete scan before qualification.
3. Require a working parent, working child, exact production restoration and reproducible checks. The generator writes the workspace, ticket, requirements, examples, grade checks and controls from the frozen input. Generic rendering and extraction rules must work by syntax or behavior. Reject case-specific overrides, human patches and per-project prompt templates. Record every human access to private material.
4. Validate separately that every scored behavior follows from the ticket or an explicit preservation promise about observable parent behavior. Bind each clause to a public source and executable private observation. Audit the solver projection for answer text, future files, hidden examples, VCS, caches, credentials, host paths and grading metadata. No such bytes or equivalent access may survive.

## Proof of interaction

Require three distinct, publicly stated requirements or more. Examples differing only in values, labels or parameter count express one requirement. At least one check must observe the combined effect of two operations on the same input or evolving state. The table shows the minimum evidence, with all unrelated necessary edits held fixed.

| Restoration | A only check | B only check | Same combined check | Protected checks |
|---|---|---|---|---|
| Neither | Fail | Fail | Fail | Pass |
| A only | Pass | Fail | Fail | Pass |
| B only | Fail | Pass | Fail | Pass |
| A and B | Pass | Pass | Pass | Pass |

A combined check means one semantic observation, never a conjunction of unrelated test outcomes. Record relevant inputs, operation trace and actual result. Every failure must be a specific violated requirement. All four trees must collect the same suite and run twice. An unrelated crash invalidates the control. Collapse inseparable edits. Try group pairs in ascending combined changed syntax node count, then seeded pair ID. Stop at the first proven pair or eight proposals. Reject unproven interactions.

For each remaining independent requirement show a runnable omission that violates it. Require at least one executable, plausible shortcut beyond the untouched starter. Enumerate applicable constant-return, public-example lookup, branch omission and state-loss shortcuts in that order, then by seeded target ID. Reject an accepted shortcut when an independent counterexample proves it wrong. If a simpler solution is actually correct, accept it and record that fact. Never impose reference structure, file count or minimum runtime on a solver.

After cheap checks, run one independent builder on the exact public packet in a fresh session under the locked builder profile. It gets no hidden feedback, original patch, private tools, preceding attempts or human edits. Reject missing, failed or normalized duplicate implementations. Require two independent clean passes with the fixed suite. A separate reviewer checks the public packet against the requirement map before freeze, blind to solver outcomes. Audit decisions are accept, quarantine or unresolved. No repairs. Report selection losses from the builder and reviewer separately.

## Selection

Use seed `h9-feature-pilot-01`. A seeded key is the [canonical digest](../data-model.md) of the typed tuple of purpose, seed and ID. Break ties by canonical ID. Ordering must be independent of wall time, process completion order and filesystem order.

- Close lineages over all leads with sufficient evidence, including rejected relatives and prior exposures. Use [H8 lineage rules](../../../experiments/full_application_rl/v13/local_generation_v3/h8_select.py) for exact change IDs, contract plus behavior, mapped overlapping edit spans and the joint 80% Jaccard test on predicates and normalized five-token shingles. Compare edit spans only after mapping across renames and revisions to shared coordinates. Ambiguous mappings or missing comparisons quarantine affected candidates. Propagate exposure transitively. Source registration alone is not exposure. Any feature inspected as a worked example, solved, developed by hand or used in earlier H7/H8 tasks is exposed. Log blind builds separately from evaluated exposures. Independent protocol reviews may examine sealed evidence without sharing it with builders, selectors or solvers. They cannot edit or rank tasks. Include the inspected JMESPath examples and the separate development rehearsal in the exclusion set.
- Use one primary challenge type per task, derived from the combined witness. Freeze machine checks for the following H8 categories in this priority order. Graph traversal and resolution needs a multi-edge result, parsing and grammar needs composition of syntactic forms, incremental protocols needs a state-dependent sequence, compatibility and dispatch needs different public routes for the same operation, numerical or ordering boundaries needs a demonstrated boundary or tie, and error propagation needs an observable failure through a caller. Choose the first evidenced match. Record secondary types, without extra quota credit. Reject label-only or unsupported cases.
- Require exactly ten distinct lineages across at least five independent families and five repositories, at most two per family, at least four primary challenge types and at most three per type. Record a family by type matrix. A necessary early check is that the sum of each family's distinct eligible count capped at two is at least ten.
- Use deterministic include-first depth-first search in the established visit order, pruning impossible capacity and challenge counts. Search after each complete qualification round. Take the first feasible set, log unused leads and every choice, and stop qualification. Count every visited search node across the edition. A million visits without a decision means unknown feasibility. Exhaustion without a feasible ten means insufficient supply. Neither result authorizes solver dispatch.
- Reconstruct selected tasks and selection from clean inputs. Persist the ten public digests, private check digests, assignments, evaluator policy and exclusion report in a sealed manifest before the first trial. No roster change, outcome-dependent selection, early win, replacement or reroll. All exposed lineages are ineligible for a scored repeat.

## Execution

Use the [existing policy identifiers](../../../experiments/full_application_rl/v13/local_generation_v3/h5_study.py) as the proposed solver and blind-builder profile. Verify actual availability before launch. Pin `gpt-6.3-astra`, medium effort, `codex-cli-0.180.0`, ephemeral workspace-write, no web, no subagents, no task network or cross-session state. Lock exact model revision or provider identifier, prompt and tool flags. A missing or changed configuration blocks that edition. No fallback. Keep credentials outside the guest. Execute untrusted repository code only within the offline guest.

Schedule three rounds, each visiting every task once, ordered by seeded (round, task) ID. Use separate workspaces, sessions, process IDs and request IDs. No shared transcripts, caches of outputs, hidden feedback or previous edits. A single active solver avoids timing contention. Retain observable tool events and final submitted bytes. Never require private reasoning.

Use a monotonic clock from release of the ready workspace and request through completed submission. Include model latency, tool calls and thinking time. Exclude provisioning, waiting for a worker and private grading. No pauses or subtractions during a healthy attempt. The public workspace is fixed during setup. Apply the same 1,800-second limit to every draw and blind build. At the deadline stop access and seal the last complete workspace atomically if possible. Accept no late writes. Record deadline stops separately. A missing or untrustworthy snapshot cannot count as an agent failure.

For each sealed submission run two fresh, isolated private grades with identical inputs. Require complete inventories, matching normalized results and separate physical receipts. Reproduce alleged failures using the same input against both correct controls. Do not rerun the solver to cure an error. Ordinary failures leave later assignments unchanged. Halt unsafe execution immediately.

| Code | Meaning | Evidence |
|---|---|---|
| S | Solved | Both grades pass all obligations and preservation checks. Include legitimate simpler solutions. |
| F | Behavioral failure | Both grades agree on at least one named, disclosed violation, controls pass and the failure is attributable to the submitted change or unchanged starter. |
| U | Unscorable | Missing or late evidence, agent transport failure, broken setup, collection error, nondeterminism, ambiguity, unresolved grading, unknown timing or absent submission. Record a reason even for unstarted slots. |

A deadline by itself never gives F. A completed, sealed workspace at the deadline is graded normally. Record any access breach, identity mismatch, manipulated grader or reused physical receipt as an integrity violation. Preserve affected draws and stop unsafe dispatch. A new experiment cannot overwrite them.

## Decision

Evaluate evidence in the following order. List all failed conditions and the first decisive reason.

1. **INVALID** if provenance, isolation, uniqueness, integrity or frozen-policy checks fail.
2. **INCOMPLETE** if the roster is short, evidence is missing, replay is unavailable, any draw is U, or an audit is pending. State whether supply, resources or measurement are responsible.
3. **MISS** if valid complete evidence fails any quality gate.
4. **PASS** only when all of SC-901 through SC-906 hold. This allows planning a separate larger test.

A completed negative fairness audit invalidates the affected measurement. Count it as U and report the defect. For a zero-solve task require an extra independent review of the exact public task, the recorded distinct blind success, both fresh grades, and all three failure reproductions. The reviewer must first evaluate the public requirements without the answers or solve counts, then check the evidence and sign a no-defect decision. This review is separate from construction, cannot edit the packet and never grants production approval.

| Solves on one task | Required evidence for individual difficulty |
|---|---|
| 0 of 3 | Three F outcomes and the additional audit above |
| 1 of 3 | Two F outcomes |
| 2 of 3 | One F and each S taking at least 480 active seconds |
| 3 of 3 | Always misses, including three slow successes |

All ten rows must qualify. Across exactly thirty draws require 6 through 12 S inclusive. Sort successful durations in integer nanoseconds. Use the central value or the exact mean of the two central values. Compare twice the median against twice the inclusive 480 and 900 second bounds without rounding. Zero successes misses the count gate and has undefined median. Report S, F, U, raw times, per-task evidence, first failure and costs. With missing draws show bounds S/30 through (S+U)/30 for the locked roster, never a pass from a reduced denominator. Do not infer a population solve rate or generalize across models from three trials per task.
