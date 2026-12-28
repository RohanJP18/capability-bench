# Feature specification | H8 automatic discovery of difficult software tasks

**Spec Kit 012** · 2026-12-26 · V13 H development · Approved iteration · Development testing · [Measured results](results.md)

[Implementation plan](plan.md) · [Test-first backlog](tasks.md) · [Trial protocol](contracts/protocol.md) · [Data model](data-model.md) · [Runbook](quickstart.md) · [Research](research.md) · [Previous experiment](../011-h-multistage/results.md)

## Decision and definition of done

Start from a working project. Find a feature by watching its tests run. Remove just enough implementation to create a real engineering problem. Prove that the problem is clear, has more than one valid solution and resists shortcuts. Give it to real agents. Repeat on projects that played no part in designing the generator.

**The iteration succeeds only when every row below passes on the same version.** Shipping a command, collecting Git histories or finishing a study cannot close this iteration. These thresholds remain fixed. Development runs, diagnostic timings and builder attempts are excluded from the final sample.

| ID | Required outcome | Evidence required to pass |
| --- | --- | --- |
| SC-801 | Repeatable automatic production | A documented command consumes pinned inputs and produces at least 100 distinct, control-verified tasks. Zero per-task human choices of source spans, code, prompt, tests, milestones, alternatives, workloads or limits. A clean rerun reconstructs the same identities and order. |
| SC-802 | Real scale and cost | Process at least 10,000 distinct real test-group seeds in the same campaign. Measure cold and resumed cost, throughput, yield, peak memory, disk and review time at 100, 1,000 and 10,000 seeds. Complete a restart without missing or double-counting work. Show the actual resources per accepted task, at least one unique eligible task per 100 seeds across the campaign and compliance with the frozen resource limits. |
| SC-803 | Diversity of accepted work | Freeze 80 calibration and 20 confirmation tasks across at least 20 independent project families total. Require at least ten families per split. Cap a family at eight in calibration and two in confirmation. Cover ten distinct engineering mechanisms overall, at least eight in calibration and five in confirmation. Cap each mechanism at 20% within either split. Zero duplicated feature lineages or split leaks. |
| SC-804 | Genuine complexity and fair grading | All 100 pass every admission check twice in fresh isolated executions, including an alternative solution, broken partials, shortcuts and retained behavior. Each has an executable dependency or a measured algorithmic requirement. Every scored requirement is stated publicly. Zero unresolved contract, isolation or leakage defects. |
| SC-805 | Real agent difficulty | Five fresh primary attempts per task, 500 scheduled. **Separately in each split**, 20% to 40% solve rate and 8 to 15 minutes median active time on successful solves. At least 48 calibration tasks and 12 confirmation tasks must each have one or two solves in five scorable attempts. Meet the coverage and missing-data checks below. Demonstrate reproducible semantic and efficiency failures. |
| SC-806 | Transfer and replay | Apply the locked generator once to untouched project families. Confirm all split-specific gates without tuning or replacing tasks. Independently replay identities, decisions and metrics. Prove no reference, grader or future requirement reached the solver. |
| SC-807 | Operational handoff | Pass the changed tests, V13 regression suite and static checks. Publish a local inspection command, sanitized representative task previews, failure breakdown, resource report and explicit scope of supported claims. Record exact versions and any skips. No open evidence gap. |

**What this establishes.** A pass supports a generator that can repeatedly produce a diverse batch of 100 tasks meeting a measured difficulty distribution on the specified agent. Report the exact number individually meeting the difficulty band. A 10,000-task claim requires 10,000 distinct verified outputs and separate agent evidence from that population. Neither a 10,000-seed run nor a cost projection establishes it.

### The failure we are addressing

[H7](../011-h-multistage/results.md) rebuilt 10,376 candidates. Its 20 reviewed tasks covered 14 origins. The agent solved 96 of 96 scorable primary attempts in a median 120.78 seconds. Four attempts were interrupted. In 91 matched pairs, revealing work in stages added a median 48.35 seconds and yielded two additional solves. More stages alone did not demonstrate difficulty.

A later search found zero automatically retained sequences among 287 overlapping histories. Of those, 135 failed source continuity, 116 failed a reference, six changed test collection and 30 failed cumulative checks. Of the reference failures, 111 windows shared 13 initial endpoints with missing dependencies or test support. These observations motivate three design decisions.

1. Verify a working snapshot and its environment once before spending effort on features from it.
2. Treat runtime behavior as the discovery unit. Keep history for provenance, compatibility and verified before/after performance pairs.
3. Test difficulty early on development projects. A weak pilot changes the discovery rule before a large agent campaign.

## User scenarios and testing

### US1 · Generate from a project without writing a task by hand (P1)

Given a pinned, licensed, healthy Python project with tests, when an operator runs discovery, the output must explain which tests exercise each feature, which code was removed and which behavior must remain. A new eligible project must work without modifying the generator. Project configuration may specify a project-wide suite and dependency recipe. It cannot select tests, files or features for a task. A failed project produces a durable reason.

**Independent test.** Hide task names, change project paths and reorder the same tests. The same relevant behavior must be found. Break a dependency at the snapshot level. The scanner should reject the environment once and mark the affected seeds blocked without fabricating feature failures.

### US2 · Solve a clear, realistic problem (P1)

Given a generated workspace, a solver sees the allowed project source, normal public interfaces, requirements, examples and declared resource targets. It must locate and implement the behavior. The agent has no access to the historical patch, answer paths, hidden tests, execution traces or grader. Another solution using a different internal design should pass.

**Independent test.** Execute the reference, an independently obtained alternative, a no-op, a plausible incomplete change and a shortcut. Verify that only legitimate solutions pass. Probe every workspace boundary, including neighboring scratch files and local history.

### US3 · Require reasoning across components or workloads (P1)

Given a feature with interacting requirements, generate a single request and, where justified, a sequence with three to five milestones. Carry the solver's own code forward. For a measured performance problem require the disclosed behavior and speed together.

**Independent test.** Keep two component checks green while breaking their interaction. A corresponding integration check must fail. A fast incorrect implementation and a correct slow one must both fail a timed task for the expected reasons.

### US4 · Generate in volume and measure generalization (P1)

Given a frozen source list, policies and budgets, another operator must be able to generate, resume, inspect and audit the campaign. Report every stage from raw tests through unique solved and failed tasks, including losses by family and cause.

**Independent test.** Kill a worker after writing a receipt, change worker counts, then resume. Compare with uninterrupted processing. A repeated fork, reworded ticket, extra draw or regenerated snapshot of the same behavior must add zero diversity credit.

## System design

```text
pinned projects and exposure ledger
  -> isolated baseline runs -> eligible suites and stable test inventories
  -> test traces -> groups of related behaviors -> candidate implementations
  -> reversible removal or measured slow historical version
  -> public requirements + private tests and controls
  -> dependency checks -> whole feature / staged / performance / combined
  -> two independent validation rounds -> duplicate and diversity filters
  -> frozen task manifests -> real agents -> independent regrading
  -> per-task ledger -> calibration and unseen-project decisions
```

The generator has two outputs. The **public workspace** is everything the solver may see. The **private record** contains sources, extraction choices, tests, reference and alternative implementations, traces, timing samples, controls and rejection reasons. Public export is an explicit allowlist. Every result is reconstructible from the private record.

### Worked example · An HTTP server changing protocols

This is an illustration based on an exposed [H7 example](../../experiments/full_application_rl/v13/local_generation_v3/h7_protocol.py). It earns no H8 credit.

1. Tests cover a request arriving in pieces, a proposed protocol switch and bytes already received for the next protocol. Separate tests cover ordinary requests.
2. A trace finds that switching the protocol and reading the next message share a buffer. Ordinary requests use the same low-level reader. Protect the shared reader. Identify the code specific to pausing and resuming.
3. Generate a starter where ordinary requests still work. Verify a failure when the server accepts a switch and loses buffered bytes. Also check that a rejected switch resumes ordinary parsing.
4. State those guarantees explicitly. Give the agent the normal source tree. Keep the exact chunks, checks and reference private.
5. Try a shortcut that always pauses. It may satisfy the acceptance path. It must fail the rejection path. A second shortcut that discards buffered bytes must fail independently.
6. Build stages only if these dependencies can be demonstrated. If every sensible extraction breaks normal traffic, reject this feature. Never invent additional requirements to make it look harder.

## Functional requirements and sprint definitions of done

Implement in order with failing end-to-end examples first. Each sprint keeps the earlier gates green. Every sprint has a concrete exit test and a recovery path. [The backlog](tasks.md) maps every requirement to its tests.

### Sprint 1 · Prove automatic extraction end to end

**FR-801 · Source and split registration.** Import pinned licensed mirrors through the existing safe reader. Record revision, tree, ancestry, licensing, test command, dependency lock, image, size and prior exposure. Collapse forks and related histories before assigning whole families. Reserve confirmation sources before pilot selection. Never use H7-exposed families for confirmation. Keep an ordered reserve of unexposed families for a new version after a failed confirmation.

**FR-802 · Environment qualification.** Build or reuse an offline test image keyed by the runtime and dependency inputs. Run the declared suite twice on the intact tree. Require the same test identities and outcomes. Record skips and eligibility upfront. Disallow a new skip, missing collection, load failure or flaky witness. Group failures by exact environment and snapshot. Queue different healthy projects while blocked ones remain recorded.

**FR-803 · First usable task.** Implement a narrow vertical slice through tracing, removal, public prompt construction, restoration, behavioral checks, independent alternative and export before building a bulk scanner. No per-repository feature names in production logic. Reproduce one H7 environment failure and one continuity failure as development diagnostics. A healthy snapshot may bypass history continuity, never a failed baseline.

**Sprint DoD.** From at least three development families obtain one fully automatic verified feature apiece. A fourth input deliberately fails environment qualification. A second operator can inspect a public starter and replay its private decision. Stop expansion if this takes hand-editing. Fix the first failing generic operation and rerun the same fixtures.

### Sprint 2 · Discover and remove whole features

**FR-804 · Runtime tracing.** Run tests in the guest. Record project-local function calls, executed line ranges, test attribution and lifecycle. Separate collection, fixtures, setup, test body and teardown. Map locations to the pinned source tree. Keep a static syntax index for missed branches and decorators. Tracing alone never proves a dependency. Run controls without instrumentation.

**FR-805 · Identify features.** Form test groups around public behaviors and assertions, collapsing parameter values and aliases. Use an inverted function-to-test index to find related tests. Shared fixtures and common utilities alone cannot connect a group. Use preserved tests that exercise adjacent code as negative evidence. Sort ties by stable IDs. Store the graph, caps and all reasons for pruning.

**FR-806 · Reversible removal.** Start with complete implementation bodies exclusively used by target tests. Protect public signatures, imports, shared functions, fixtures and surrounding code. Expand to bounded branch-level edits only when independently validated. Produce a reversible patch, then rerun the suite. Target behavior must fail by assertion or a deliberate unimplemented operation exercised during the test. Reject missing imports, collection failures, syntax errors and unrelated regressions. Keep the original tree for exact restoration.

**Sprint DoD.** Run the same command over at least 100 real seeds from at least five healthy development families. Recover ten distinct verified features across at least five families. Test a shared helper, branch inside a shared function, parameterized test, fixture-only overlap, dynamic dispatch and an unsupported runtime. Report yield by stage. If low, improve grouping or source coverage and preserve the prior results.

### Sprint 3 · Generate the task and prove it is fair

**FR-807 · Requirement generation.** Extract public behavior from documentation, typed interfaces, examples and observable assertions. Represent inputs, outputs, transitions, failure behavior and invariants in a structured contract. Render readable issue text from the contract. Each requirement must link to a positive and a discriminating negative case. Verify printed examples. Private tests may vary values and combinations within these requirements. Reject unverifiable prose, leaked solutions and tests tied to a private implementation choice.

**FR-808 · Independent validation.** Require an original solution, a distinct valid alternative and plausible negative controls. Acquire alternatives automatically through independently implemented compatible source paths or a separately isolated blind builder. Any builder needs a separately admitted configuration, no access to hidden materials and no feedback from the evaluated agent. Missing alternatives reject the task. Count construction costs and selection bias. Never admit a cosmetic rewrite as an independent solution.

**FR-809 · Interactions and shortcuts.** Generate omission, partial restoration, constant-return, example-only and state-reset controls where applicable. Require one material negative control per requirement and at least one joint behavior distinguishing a plausible local fix from a full solution for feature tasks. Verify two fresh isolated rounds. A human may audit or quarantine a candidate. Human repairs cannot earn automatic credit.

**Sprint DoD.** At least ten tasks from five development families pass the full controls. Blind audit their public prompts against the private contracts. Reject a deliberately ambiguous prompt, leaked answer, equivalent mutation, copied alternative, changed test count and solution that hard-codes the examples. Every omission has an observed failure reason. Any systematic defect returns to the generator.

### Sprint 4 · Find work that actually requires multiple decisions

**FR-810 · Rank complexity.** Compute seven bounded signals before running the evaluated agent. Measure witnessed dependency depth, interacting modules, state transitions, distinct requirements, boundary classes, measured algorithmic cost and protected regression coverage. Log the values and a reproducible score. A large diff, slow tests, word count or number of milestones alone earns no credit. [The ranking rule](plan.md#ranking) defines exactly how to compute and test the score.

**FR-811 · Milestone discovery.** Build a directed graph of requirement dependencies. Test each proposed edge by withholding an earlier change and observing whether a later integration case fails for the intended reason. Merge cycles and transient historical states. Accept three to five coherent, executable milestones only when earlier behavior survives. Otherwise retain a supported whole-feature task or reject. Keep one lineage credit across presentations.

**FR-812 · Performance discovery.** Mine historical optimization changes with a real, repeatable workload. Reproduce correct but slow and correct fast versions under identical conditions. Collect multiple sizes and input shapes, validate outputs and set a public target relative to measured expert performance. Reject noisy or artificial gains. A combined task requires both kinds of evidence on the same feature.

**Sprint DoD.** Demonstrate all four presentations, including two independently verified performance lineages from distinct families, a genuine three-step dependency and one joint case. Compare ten high-ranked and ten matched ordinary development tasks using fresh agents before scaling. Record conditional difficulty, actual effort, shortcut diagnoses and scoring errors. Apply the pilot decision rule in [the protocol](contracts/protocol.md#development-pilot).

### Sprint 5 · Scale production with fixed diversity and resource limits

**FR-813 · Remove duplicates.** Use ancestry to identify project families. Within and across those families, group repeated behavior, equivalent normalized edits, mirrored code and overlapping extractions into task lineages. Keep all variations in one split. Match near duplicates against earlier exposures, including H7. One feature in four presentations counts once. Preserve the raw and deduplicated counts.

**FR-814 · Balance the task pool.** Freeze the generator, taxonomy, scoring, workload suite, seeds, candidate order, requirements and selection algorithm after the pilot. Select 80 calibration tasks and seal a separate list of sources for 20 confirmation tasks. Apply the same algorithm and thresholds to both. Require at least 12 measured performance tasks overall, including at least four joint tasks. Require at least 20 staged tasks overall. Exact composition is fixed in [the protocol](contracts/protocol.md#assignment). A capacity shortfall is recorded. Do not borrow from another split.

**FR-815 · Bound execution.** Stream the source inventory, trace once per healthy snapshot and process bounded groups. Queue expensive validation only after cheap rejection. Log every cap, resource estimate and actual usage. Resume after interruption using immutable inputs and an authoritative SQLite ledger. Keep timing workers isolated from concurrent heavy work. Run through at least 10,000 unique seeds in one frozen campaign with cumulative checkpoints.

**Sprint DoD.** Demonstrate counts, reproducibility, costs, restart and diversity for the 80 calibration tasks. Exercise the confirmation path on disposable development data and lock the unseen source list. Only the final confirmation pass may use that list. The 100-output and 10,000-seed requirements close in sprint 6. Compute yield as distinct control-verified, high-ranked lineages eligible before quota selection divided by all unique seeds examined across the locked campaign. Preserve rejected groups in the denominator. A low yield requires additional eligible development sources or a revised extractor version with new measurements.

### Sprint 6 · Prove real difficulty and transfer

**FR-816 · Freeze before solving.** Bind source and task identities, splits, primary assignments, exact model and effort, runner, versions, permissions, time limits, control policies, failure taxonomy, denominators and analysis code. Prepare the full cost and storage estimate before launch. Each advanced draw receives one total 1,800-second active solver budget across its stages. Preserve the H7 development runner controls. No edits to production time limits.

**FR-817 · Evaluate.** Dispatch five independent draws per task with clean workspaces. In staged work carry only the solver's prior source and disclosed requirements. Verify every returned stage twice against all applicable checks. Preserve public evidence and private trajectories separately. Record the first failed requirement, recovery, regressions, attempts, submissions, time, tokens, grading time and failure cause.

**FR-818 · Decide without retuning.** Run 400 calibration attempts first. Proceed to the isolated 100 confirmation attempts only if calibration qualifies. Do not view confirmation tasks while tuning. Apply the same frozen generator to the reserved source manifest, then freeze actual task IDs and their assignments before dispatch. After exposure those families cannot serve as fresh confirmation again. Inspect every apparent failure for validity independently of the desired result.

**FR-819 · Reproduce and deliver.** Rebuild on a clean working directory from pins, compare canonical manifests and replay all score decisions without new solver calls. Export a sanitized report with links to example prompts and aggregate losses, never private answers. A second operator follows the runbook on a clean workspace with only the documented inputs. Record work remaining if any gate fails.

**Sprint DoD.** SC-801 through SC-807 all pass together. Include the 100-row task ledger, 500 primary draw dispositions, complete grade evidence, per-family results and uncertainty, two independent split verdicts and resource measurements. Code completion or a failed experiment cannot be recorded as successful task generation.

## Difficulty and diversity rules

Use [one fixed scoring protocol](contracts/protocol.md). For both the 80 and the 20, independently require all of the following.

- At least four scorable attempts per task and 98% scorable primary attempts per split. A genuine submitted failure counts. Infrastructure, invalid tasks, inconsistent grades and timeouts cannot supply difficulty credit. Treat missing observations as both failures and successes for the rate bounds. Both bounds must remain within 20% to 40%.
- At least 60% of tasks have **one or two solves from five scorable attempts**. This means at least 48 of 80 and 12 of 20. At most 20% of tasks per split have zero solves. This prevents averaging trivial and impossible problems into an apparently good score.
- Median active time across successful complete draws is 480 through 900 seconds. Also report the median over all scorable draws, percentiles, stage times, timeouts and per-task medians. No sleep, infrastructure stalls, grading, tool startup outside the solver clock or replays count as productive work.
- Observe a reproduced functional error and a reproduced efficiency error on different lineages in each split. Both must survive independent regrading. An efficiency error requires correct outputs and a stable runtime miss.
- Report family-balanced results, uncertainty and the complete distribution of solves per task. Do not claim each task is hard, all models behave alike or all projects will generalize. This is an acceptance test on two defined samples.

## Edge cases and recovery

| Event | Required response |
| --- | --- |
| Only one healthy repository or repeated forks | Keep the evidence. Expand the registered source pool under the same admission rules during development. Never manufacture family credit. |
| Shared code breaks unrelated tests | Reduce the cut to a verified branch. If behavior cannot be isolated, reject and record affected tests. |
| Competing historical semantics | Use one internally consistent working tree. Exclude stages that require reversing previous public promises. |
| Too few verified alternatives or stable workloads | Identify this loss separately and improve the generic alternative or measurement method. No exemptions. |
| Agent succeeds by a short valid solution | Count the success. Learn from the shortcut during development. Do not retrospectively forbid it. |
| Agent fails an unstated condition | Quarantine the task, keep its slot and evidence, fix the contract generator and start a new version. |
| Calibration is easy, impossible or too quick | Keep unseen sources closed. Inspect the dominant miss, change a documented rule, retest on fresh development lineages and refreeze. |
| Confirmation misses any gate | Publish the negative result. Reserve new independent families for a later version. Never retune on the same confirmation set. |
| Budget, storage or external access is unavailable | Report what can be measured locally, the exact shortfall and the remaining run count. Never silently substitute a cheaper policy or mark a mock as live. |

## Key entities, scope and assumptions

A **seed** is one deduplicated test group tied to a feature hypothesis. A **candidate** is a proposed starter. A **verified task** has a complete public contract and two successful private control rounds. A **lineage** unifies alternate versions of a behavior. A **draw** is one fresh attempt, possibly spanning multiple stages. A **receipt** records one physical verification. [Identity and data rules](data-model.md) specify each boundary.

Start with Python and pytest projects compatible with the existing offline sandbox. This is a separate H development study. The earlier H7 results, V13 production selection, B and D generator families, ten reserved seats, independent review requirements, approved budget rules and release criteria remain intact. The letters B through E in this study refer to experimental presentations only. CI, training and production promotion are outside this iteration.

The current request covers this design and definition of done. No new paid usage, external uploads, dependency installation, publication or solver run is implied by this document. The [implementation plan](plan.md) records the proposed paths, experiment and execution boundaries.
