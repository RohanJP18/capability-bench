# H10 | Generate private checks from real feature requests

**Spec Kit 014 | 2026-12-27 | Development only**

[Plan](plan.md) · [Sprint backlog](tasks.md) · [Runbook](quickstart.md) · [Results](results.md)

**Outcome**  Sprints 1 to 3 and the screening part of sprint 4 ran on real projects. The [development results](results.md) show one constructed candidate in 541 changes, zero qualified tasks and zero solver attempts. The difficulty goal remains open.

## Objective

Automatically reconstruct ten difficult coding tasks across five or more independent projects. H9 found 542 leads but could bind only 26 of 4,369 new test functions to documented requirements. This iteration changes how the evidence is generated. It retains the [H9 decision rules](../013-h-feature-pilot/contracts/protocol.md), time limits and the separation between development and release.

## User scenarios and acceptance

1. **Operator, P1.** From the frozen H9 discovery result I can generate a public request and separate private checks. Replaying an edition is offline and deterministic. Reject a changed input or producer and preserve failed reservations. A prior example cannot become an eligible task.
2. **Solver, P1.** I get the pre-change package and the required public behavior. The solution, tests, exact private values, raw remote text and grading hints remain hidden. Every test follows from a disclosed requirement or a preservation promise. An alternate implementation may pass.
3. **Reviewer, P1.** I can verify the upstream solution, starting failures, both partial solutions and their combination. A missing new API may explain a starter failure only. It cannot prove that two behaviors interact. An exception, timeout, unrelated failure or bad import cannot inflate difficulty.
4. **Owner, P1.** I can tell if construction improved before paying for a larger study. A single working example earns no live credit. I can distinguish incomplete work, invalid evidence, measured misses and passes.

## Requirements and sprint exits

| Sprint | Implementation | Definition of done |
|---|---|---|
| 1 | FR1. Bind the H9 scan, development pins, exposures, commit messages, related public PRs and issues. Extract API contracts and documentation examples separately from grading data. | Reconcile every lead including failed fetches. Verify source links, deterministic identities, safe paths and reproducible losses. No inspection of reserved families. |
| 2 | FR2. Generate new private cases by varying documented inputs and composing related operations. Use a separate proposal author for ambiguous natural-language behavior when enabled. Compile only bounded, reviewable test syntax. | On one excluded real feature produce two standalone obligations and a third requiring both on the same data. Preserve evidence citations and private/public isolation. No bespoke task edits or per-library templates. |
| 3 | FR3. Independently verify original and final snapshots, generated cases and controls in the pinned guest. Preserve parent regressions. | The real starter fails for intended reasons, the upstream implementation passes, A-only and B-only pass their own checks and both fail the same interaction. Neither passes none of the three. Detect executable shortcuts. Require two fresh executions of every scored tree. |
| 4 | FR4. Screen all remaining leads. Run witnessed changes through independent builds, external fairness review, overlap closure and deterministic quota selection. | Ten distinct eligible tasks in at least five families, at most two per family, at least four observed challenge types and at most three per type. No hand repairs or refill. Retain losses and measured work. |
| 5 | FR5. Freeze a single trial and replay its evidence from source. | Three fresh isolated attempts per task. Record all 30, time, grades, controls and audits. Recompute the decision without new dispatch. |

## Whole-pipeline definition of done

SC1 to SC6 inherit [SC-901 through SC-906](../013-h-feature-pilot/spec.md#success-criteria-for-the-whole-pilot). Each task must fail at least twice, or fail once and take at least eight minutes for each successful solve. Zero-solve tasks need an independent audit. Overall require 6 to 12 solves and a median successful time of 8 to 15 minutes. Each attempt gets 1,800 active seconds and two independent grades. An unscorable run or missing review keeps the claim open. No pooling with previous editions. A verified batch does not prove 10,000-task scale.

## Stop conditions

Run the construction experiment even if the first candidate fails. Keep actual trial dispatch closed without verified supply, pinned runtime, isolation, resources and signed reviews. Do not relax thresholds or move to another generator design after this phase. Report where time and candidates were lost so the next decision can be based on evidence.
