# H9 | Can we automatically generate ten difficult coding tasks?

**Spec Kit 013 · December 27, 2026 · V13 H · Development pilot**

**Status** **INCOMPLETE**. The [development run](results.md) produced 0 of 10 eligible starters. The agent trial did not start.

[Implementation plan](plan.md) · [Sprint backlog](tasks.md) · [Trial rules](contracts/protocol.md) · [Evidence and alternatives](research.md) · [Runbook](quickstart.md)

## Decision

Give the generator a roster of real Python repositories. It must find **ten different engineering problems from at least five independent projects**, build each task without a human writing any part of it, and show that a strong coding agent struggles with each one under fair conditions.

Use one real feature change as the unit of work. Start from the working version immediately before the change. Use the developer's request and examples of externally visible behavior to describe the task. Keep the changes that implemented it and the tests that grade it private. Present the complete request once. Test difficulty before spending time on large-scale generation.

The primary question is whether **all ten** meet the proposed difficulty rule. An interesting average across ten tasks answers a different question. A negative result is useful evidence and leaves this objective open.

## Why this experiment

[H7](../011-h-multistage/results.md) had 96 successful solves in 96 scorable attempts, with a median of 120.78 seconds. Chaining changes made some tasks longer. It did not demonstrate sufficient difficulty. [H8](../012-h-feature-discovery/results.md) verified four independent features in one development run. Its complete builder path required executable documentation examples. The latest six screened drafts all overlapped earlier work.

A read-only scan of 17 previously healthy development snapshots found 153 historical changes touching at least two production Python files and adding Python test lines. Of these, 42 had at least two newly named tests containing recognizable assertions. Even a rename can satisfy that filter. **None is a verified H9 task.** [The source audit](research.md) defines the counts and their limitations.

## What a good task looks like

A query library needs a filter expression. Users must be able to combine comparisons, handle escaped characters, reject invalid expressions and keep ordinary field access working. A parser-only solution might accept the expression but return the wrong records. A fix that works on simple strings might break escaped input when combined with a filter.

The generator must demonstrate these interactions with executable checks. It cannot earn credit by requiring a particular file layout or by telling the solver which internal functions to edit. This illustration comes from an inspected JMESPath change. Treat that change and its relatives as development examples outside the scored ten.

## User stories and independent tests

### US1 · Generate from repository history (P1)

As the operator, I provide repository pins and one campaign policy. I receive a reproducible list of feature candidates, their source evidence and all rejection reasons.

**Test** Run twice from empty output directories, then reverse enumeration order. The same inputs produce the same candidate identities and order. Changing one test name without changing its behavior cannot create a new feature. A failed repository remains visible.

### US2 · Solve a fair engineering problem (P1)

As the solver, I receive the actual pre-change workspace and a clear statement of behavior. I can solve the problem differently from the original author.

**Test** An independent implementation passes. The original starter fails for the intended reason. A plausible incomplete implementation passes simple cases and fails the integration case. No solution, hidden test, patch location, future code or grading data appears in the solver view.

### US3 · Know whether each task is difficult (P1)

As the benchmark owner, I can inspect the three separate outcomes for every task, the specific failed behavior, the time spent and the distinction between agent errors and system errors.

**Test** Two batches with the same total solves and median time can receive different decisions. A batch containing a task solved in all three attempts must fail the ten-task claim. A broken test, missing submission or infrastructure failure cannot increase measured difficulty.

### US4 · Decide whether to scale (P2)

As the operator, I can reproduce the decision from the evidence and see which step loses the most tasks.

**Test** Replay from the frozen manifest without issuing an agent call. Altering a task, receipt, clock or grade causes rejection. Report raw and unique counts at every step, including exclusions and cost.

## Functional requirements and sprint exits

| Sprint | Required behavior | Definition of done |
|---|---|---|
| 1. Discover changes | **FR-901** Pin development sources and record exposures. **FR-902** Mine single changes, prioritize evidence of new user behavior, and reject mechanical edits. | Reproduce or reconcile the 17-project census. Find at least ten distinct plausible changes spanning five families and enough capacity under the two-per-family cap. Each has a named public behavior, candidate source delta and linked test evidence. No solver calls. |
| 2. Reconstruct tasks | **FR-903** Establish a working parent, a valid post-change reference and fixed private checks. **FR-904** Generate a safe ticket and complete public workspace automatically. | First reproduce one real case end to end. Then generate at least ten independently eligible starters across five families. Each has two stable original baselines, two reproducible target failures and two passing reference executions. At least one accepted starter must lack an executable docstring example for the feature. |
| 3. Prove interaction and fairness | **FR-905** Test independent solutions, requirement-specific partial fixes, shortcuts and interactions. **FR-906** Close duplicates across earlier work, enforce diversity, repeat construction from clean inputs and freeze the ten. | Produce ten distinct fully verified tasks meeting [the selection rules](contracts/protocol.md#selection). Two physical rounds pass for every required control. Public/private isolation checks, a blind contract audit and replay all pass. The solver list is fixed before outcomes. |
| 4. Measure immediately | **FR-907** Run three independent, isolated attempts on each frozen task. **FR-908** Grade each submitted workspace twice and classify failures. | Reconcile all 30 assigned draws and up to 60 grades, including missing evidence. Publish the ten-row result matrix, time distribution and failure examples. A complete measurement requires 30 scorable draws. A finished experiment can still fail the quality target. |
| 5. Decide on scale | **FR-909** Independently recompute the pilot outcome and report capacity, costs, failure causes and exposure. | Report every gate below and the first failed condition. Replaying a completed campaign must launch zero jobs. Only a full pass supports planning a larger separate study. |

Every sprint uses a failing test or a recorded real failure first. [Tasks](tasks.md) maps each exit to implementation and verification work. A candidate rejected during discovery stays in the loss counts. After freezing the roster, no failure permits a replacement.

## Success criteria for the whole pilot

All conditions apply to **one frozen edition**. The following per-task and diversity rules are proposed design choices to fix before any pilot runs.

| ID | Pass condition |
|---|---|
| SC-901 · Automatic generation | Ten reproducible tasks. No manual choice of change, patch, test, prompt, example, difficulty tag, individual time limit or solution. Retain inputs and all selection decisions. |
| SC-902 · Diversity | Ten distinct feature lineages across at least five independent project families, at most two per family. At least four demonstrated kinds of engineering challenge, at most three tasks per kind. No prior feature exposure. |
| SC-903 · Fairness | Each task has at least three independent user-visible requirements, an interaction demonstrated by partial fixes, a passing upstream implementation and a distinct blind solution. Each passes the full control and disclosure protocol twice. No unresolved defect. |
| SC-904 · Individual difficulty | Each of the ten has three scorable attempts. At least two fail on a stated behavior, **or** one fails and both successful attempts take at least eight active minutes each. A task with zero solves also needs the additional solvability audit in the protocol. |
| SC-905 · Batch difficulty | Exactly 30 fresh scorable attempts. Between 6 and 12 solves inclusive. Median successful active time between 8 and 15 minutes inclusive. Each attempt has a 30-minute active limit. |
| SC-906 · Evidence | All evidence is linked to the exact run and task. Independent replay agrees on every score, time, exclusion and aggregate. Report measured costs and technical limits. |

The result is descriptive for one agent configuration. Three attempts cannot precisely estimate a task's true probability of success. Report how many individual tasks meet the rule, even if the overall pilot fails. No extrapolation to 10,000 judged tasks.

## Edge cases and scope

- A large rename, library-wide formatting change, moved test, parameter expansion or generated file is not evidence of new behavior. Multiple adjacent commits cannot be assembled into one example.
- A feature that adds a new import can legitimately fail on the parent. Require the specific missing public capability during a test call and protect all other collection. Reject failed collection, absent dependencies and incompatible test infrastructure.
- A task with no public evidence for a hidden requirement is rejected. A human may flag or quarantine a case but cannot repair it into eligibility.
- Freeze the last successful policy and retain failed editions. Any adjustment after solver exposure uses a new version and fresh lineages.
- H9 is a separate development experiment. It does not unlock H8's matched pilot, protected families, calibration, confirmation, production promotion, CI rollout or training. No change to production time limits or LG3 approval rules.
