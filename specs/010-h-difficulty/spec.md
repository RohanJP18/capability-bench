# Feature specification | Historical repairs with measurable difficulty

**Branch** `feature/coding-rl-v1` | **Created** 2026-12-26 | **Status** Implemented for development. [Measured results](results.md) leave SC-005 open.

[Runtime follow-up](native-runtime.md) | [Additional measurements](native-results.md) | [Separate Filelock diagnostic](wrapper-diagnostic.md)

**Input** Continue the historical generator until it produces complex, diverse, scalable tasks. Preserve the [original acceptance conditions](../009-h-task-complexity/spec.md#measurable-outcomes). The [previous experiment](../009-h-task-complexity/results.md) found comparable core and advanced completion times, undisclosed interface expectations and zero solver efficiency errors.

## User scenarios and testing

### US1 - A clear problem with real interactions (P1)

A solver must be able to identify the observable contract without seeing the patch, upstream tests or private grading cases. The input must be a historical broken tree with a matching known fix.

**Independent test** Reconstruct an ungraded review copy. Confirm its public identity differs from the measured request while its starter stays byte-identical. For example the HTTP writer must preserve header order even when called directly.

1. Given a changed API, when a caller uses the lower-level form that the project tests, the request must state that requirement.
2. Given a reference that fails to collect or a starter that already works, screening must identify the actual reason. No admission or agent failure is awarded.
3. Given two proposed changes, when either by itself passes the joint endpoint, the evaluator must reject a claim that both are necessary.

### US2 - An actual algorithmic choice (P1)

A task author needs to distinguish efficient fixes from correct but slow ones. Independent controls must reproduce the separation on legal workloads before any solver sees a task.

**Independent test** On cache eviction, exercise updates before removing a victim. Compare all observed results with a state model. Test a reference, an independent fast solution and a deliberately slow correct implementation. Any unstable comparison or semantic disagreement prevents the claim.

### US3 - Review many candidates without counting copies (P2)

An operator needs a reproducible way to find repairs where multiple components must change together and to explain how many survived each stage.

**Independent test** Reorder worker completions, resume the search, and compare identities and statuses. Measure candidates, executable defects, coupled repairs, fully verified seats and actual trials separately. An unreviewed project cannot enter a pilot on the strength of static signals.

### US4 - Determine difficulty using agents (P1)

A researcher needs to see whether independent agents actually struggle with the work. Retain every result even if it disproves the hypothesis.

**Independent test** Rebuild the plan from the controls and independently regrade incorrect submissions. A changed contract, stale receipt, second use of a slot or missing group member must never yield a favorable decision.

## Functional requirements

- **FR-101** Inherit FR-001 through FR-016 unchanged. A separate development edition may use an exposed history. Preserve V5.1, its five confirmation outcomes, and the production roster.
- **FR-102** Freeze reviewed examples and constraints before dispatch. Run the three clarified requests with fresh agents. If a repair is outside the new roster, evaluate it separately as a diagnostic. Never combine those counts.
- **FR-103** Probe real interactions by applying only subsets of historical file changes or by isolating operations in reviewed controls. Record collection and coverage losses explicitly. A failing import or missing dependency is insufficient.
- **FR-104** Preserve project tests and independently authored challenges. No task qualifies on a diff statistic, runtime alone, private interface guess, or deliberately weak control.
- **FR-105** Use documented input sizes, units and thresholds, two independent efficient controls, one correct slow control, and fresh checks of the submitted source. Any threshold change requires a new edition.
- **FR-106** Preserve the local diagnostic policy, CLI version, 600 and 1,200 second limits, model request, tool set, five attempts per task, and separate five-attempt confirmation for every screened advanced task.
- **FR-107** Publish aggregate evidence and runnable public previews only. Keep protected evidence local. No production promotion, changes to B or D, CI, paid calls, or sealed data.
- **FR-108** Search single-file histories too. Only separate functions when the historical change can be reassembled byte for byte. Reject overlaps, missing or renamed functions, unrelated edits and unparseable combinations. A possible call between two functions is a nomination signal only.

## Key entities

A candidate is one original indexed change. A probe compares native checks across source variants. A reviewed edition binds the restored tree, ticket, tests, controls, environment, tier and scoring. Each planned attempt belongs to exactly one phase, edition and draw.

## Success criteria

Apply [SC-001 through SC-006](../009-h-task-complexity/spec.md#measurable-outcomes) separately. In particular, six core and four advanced tasks must span ten independent project histories. Each advanced task must score one or two successes out of five in **both** groups. At least one genuine semantic error and one efficiency error must occur on advanced submissions. Report the wall-time distributions alongside solve rates. Do not substitute a synthetic control failure for a solver failure. Stop counting at the frozen trial boundary even when a target is missed.

## Edge cases and assumptions

Treat startup failure, inconsistent timings, missing receipts and interruptions separately. The catalog contains real public histories with uneven environment support. The model route is a locally authenticated diagnostic. A new problem requires a new historical change or revised evidence. Repeatedly sampling an unchanged problem until a preferred rate appears would invalidate the study.

## Follow-up after the runtime screen

[Independent contract checks](contract-probes.md) apply FR-103 and FR-104 to the two repairs that had a shared failure without complete isolation. [The remaining multi-file screen](remaining-files.md) accounts for the distinct unused nominees. These studies leave the original pilot, confirmation eligibility and SC-005 unchanged.
