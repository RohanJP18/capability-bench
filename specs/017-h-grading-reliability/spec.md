# H13 Phase 1 | Trustworthy grading for H

**Owner** Rohan. Scope covers H11 public tasks and H12 history chains. This sprint changes how evidence becomes a score. Sampling harder problems, changing model budgets, H14 and paid runs are out of scope.

## User stories

1. As a solver, I can implement a different solution using the public task alone. I am never charged for hidden formatting, private fields, an unspecified random sequence or timing accidents.
2. As an evaluator, I can trace every zero to an explicit public requirement and reproduce the failure. A genuine broken solution still earns zero.
3. As a researcher, I can distinguish a task defect from an incomplete run and replay the original experiment without rewriting its history.

## Acceptance criteria

- FR1. Keep the H11 frozen task, baseline, agent draws, recovery and cost ledger immutable. Authenticate them by existing replay before promotion. Show unreviewed observations as diagnostic only.
- FR2. Export only public production paths and the exact ticket. A separate solver needs to produce a distinct passing implementation without the reference, tests, logs or feedback. A trusted reviewer must attest to isolation and approve the semantic link from each exact public quote to the private checks. Mere keyword overlap is insufficient.
- FR3. Require the reference to pass, the starter to fail, all available history controls to retain their expected behavior, the independent solution to pass and one deliberately wrong implementation per obligation to fail on its intended check. Use two fresh matching physical grades per new control. Reject missing evidence, reuse, failed baselines, privacy violations and ungrounded assertions.
- FR4. Only reviewed sites may affect a binary score. Bind the task, source, suite, test identity, file, line, failure type and API. Treat remaining native tests as guards. An unexplained failure anywhere invalidates that task's scores, including its successes. No selective deletion of failures. Infrastructure or absent attempts remain unscored.
- FR5. Give the operator requirement IDs and actionable reasons, retain full evidence privately, never publish private assertions or alternate code. Preserve counts and suppress variance when evidence is incomplete. Replay without running Docker or the model. Reject edits, reordered controls or a different task.
- FR6. Cover the historical callback, sampling, wrapping, numeric limit and flag disclosure incidents. Preserve failed and recovered infrastructure attempts separately. Demonstrate a real accepted solution and a real rejected defect, including a multi-step task when available.

## Definition of done

Each historical incident is explained and earns zero unsupported failure labels. A clean-room alternative passes and an intentional behavioral defect fails through the real sandbox. Negative tests cover missing and spurious mappings, different implementations, stale evidence, partial receipts, attempted leakage and infrastructure problems. Diagnostic and reviewed counts are clearly separated. Record the number of historical and freshly exercised tasks, exceptions and residual trust assumptions. A small validated sample cannot establish difficulty, external review or population-wide accuracy.
