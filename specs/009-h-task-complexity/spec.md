# Feature specification | V13 historical task complexity (H V5)

**Feature branch** `feature/coding-rl-v1` | **Created** 2026-12-26

**Status** Implemented for development. [Measured outcomes](results.md) determine acceptance.

**Input** Generate challenging, varied repairs from real projects at scale. Prove that correct alternatives pass, shortcuts fail, and agents encounter meaningful difficulty.

## Problem and scope

A large repair can be formatting. A small repair can require a different algorithm. The [V4 study](../008-production-repair/local-generation-v3/source-grounded-tasks/plan.md) produced 737 records from ten projects. Only one project supplied a runnable advanced repair. Across [51 projects](https://github.com/RohanJP18/capability-bench/actions/runs/51910699222), 10,849 attempts yielded 10,376 reconstructions. Of these, 7,058 touched one production file. Just 36 passed the size screen, including a formatting change. All ten preview problems eventually had a successful local agent submission. These are diagnostic observations on selected problems.

The earlier assessment showed that a plausible solution can be too slow on a published workload. Keep coding time and program speed separate. Do not import assessment materials. Preserve V4, its unfilled seats, and the [LG3 production rules](../008-production-repair/local-generation-v3/spec.md). V5 is a separate development study of historical repairs. A later production study still needs independent ratings, approvals, signed evidence and untouched families.

## User Scenarios & Testing

### User Story 1 - Generate a fair repair (P1)

A task author wants to reproduce a real regression and give the solver the information a project user would have. Without a verified defect the result cannot measure repair skill.

**Independent test** Rebuild one historical task from a pinned project. Compare the solver package with the private answer and run both trees.

1. **Given** a change title naming the solution, **when** the task is published, **then** the request describes the observed problem, expected behavior, examples and constraints without naming the patch.
2. **Given** a broken import or a starter that already passes, **when** the author screens it, **then** the reason appears and the candidate cannot enter the study.

### User Story 2 - Verify the difficulty (P1)

An evaluator needs evidence that the agent must reason through an interaction, a boundary or a cost tradeoff. The grader must distinguish a real fix from a shortcut.

**Independent test** Try a complete repair, a different valid implementation and deliberately incomplete ones on the same examples.

1. **Given** a cache with tied frequencies, **when** reads, deletes and insertions change the tie order, **then** the grader checks the selected victim and the surviving contents after each relevant operation.
2. **Given** code that returns correct small answers by scanning the entire input each time, **when** the task promises a performance bound, **then** the large workload distinguishes the slow program from both efficient controls. Unstable timing prevents a decision.
3. **Given** an unrelated change or an unnecessary component, **when** a partial repair passes all checks, **then** the task loses its claim that all components are required.

### User Story 3 - Select and calibrate a diverse set (P2)

A researcher needs comparable trials and an honest count of how many tasks qualify.

**Independent test** Replay a frozen selection with duplicate starters, related repositories, an unavailable grader and a missing advanced project.

1. **Given** two renamed versions of one repair, **when** diversity is measured, **then** the report separates exact edits, change patterns and distinct kinds of failure.
2. **Given** an agent service interruption, **when** results are summarized, **then** that draw remains visible, earns no score and cannot be replaced to complete the original group.
3. **Given** only three eligible advanced projects, **when** the set is frozen, **then** the report records the missing fourth seat and prevents a success claim.

### User Story 4 - Reproduce a large run (P2)

An operator needs a stable index and a reason for every rejection, even if a run is interrupted.

**Independent test** Compare serial, parallel and resumed generation from identical inputs. Counts, ordering, and task identities must agree.

1. **Given** a request for 10,000 attempts with 400 rejections, **when** the operator opens the report, **then** it shows 9,600 reconstructions at most and lists all 400 rejections.
2. **Given** a changed source or test rule, **when** a run resumes, **then** it refuses incompatible evidence and requires a fresh version.

### Edge Cases

- A task with no safe statement, independent check, or reproducible test environment remains excluded. Test collection failures never count as reproduced defects.
- Equivalent outcomes are accepted where the public contract permits alternatives. Timing ties and unstable outputs are inconclusive.
- One project with two snapshots or many successful fixes occupies at most one pilot seat. A missing seat is never filled from a different split.
- A larger workload that changes the promised behavior creates a new proposal. It cannot silently strengthen a previously exposed task.

## Requirements

### Functional Requirements

#### Step 1 - Measure the work

- **FR-001** Each reconstruction MUST record provenance, edit size, changed test counts, affected functions, evidence of dependencies, state changes, boundaries and potential cost growth. Distinguish unknown, inferred and demonstrated properties.
- **FR-002** Size MUST remain a comparison measure. Advanced admission requires demonstrated behavior under the inherited complexity rules. Missing evidence cannot be converted to a positive label.

#### Step 2 - Recover realistic historical repairs

- **FR-003** H MUST preserve the actual defect, prove exact restoration and retain the original order, exclusions and identity. Link related changes only with shared problem evidence and continuous ancestry. Keep multi-commit suggestions outside single-parent admission.
- **FR-004** Solver instructions MUST specify symptoms, allowed changes, expected behavior and measurable limits. Exclude solution hints, answer references and grader-only cases. Reject ambiguous requests.

#### Step 3 - Generate demanding workloads

- **FR-005** Produce small examples, adjacent boundaries, combined constraints and separate unseen cases from supported project behavior. For stateful tasks record valid operation sequences and intermediate expectations. For dependencies establish that changed values reach a user-visible outcome.
- **FR-006** Performance tasks MUST publish the workload range, units, measurement rules and pass threshold before solving. Calibrate on reproducible small through stress inputs using two efficient solutions and a correct slow control. Keep a separate agent clock.
- **FR-007** Generated tests may exercise a historical defect. Introducing a new defect changes the task origin. Preserve separate records for historical (H), behavior-generated (B) and dependency-generated (D) work.

#### Step 4 - Validate independently

- **FR-008** Require passing reference and independent alternative, failing unchanged starter, preserved prior behavior, unchanged tests, matching collection and fresh independent challenges. The author of expected outcomes must work from the behavioral contract without seeing the target patch.
- **FR-009** For claims of two or three necessary repair units, check all four or eight combinations respectively. Every incomplete repair must fail a promised behavior. Each unit must have an isolating example. Reject a coupled claim without a common failing endpoint. Reject shortcuts, tampering and lost coverage.

#### Step 5 - Control diversity

- **FR-010** Report source, starter, edit, mechanism and outcome diversity separately. Group related history and variants before splitting. A mechanism identifies the rule violated, causal operation and observable failure. Wording and renamed identifiers alone earn no novelty.
- **FR-011** Freeze a separate ten-family development pilot, one task per independent family, six core and four advanced, spanning at least three advanced mechanisms. Keep the original roster intact. Select deterministically before model results. Retain shortages and failures.

#### Step 6 - Integrate and replay

- **FR-012** Bind each task edition to its source, public package, private checks, resources, scoring rules and tier before exposure. The exact same inputs MUST reproduce the same decisions. Reject altered, incomplete or cross-task evidence.
- **FR-013** Keep untrusted execution isolated and offline. Preserve separate public, diagnostic and protected evidence. A local diagnostic cannot grant reviewed or production status.

#### Step 7 - Calibrate with agents

- **FR-014** A complete pilot uses five fresh, independent attempts per unchanged task. Freeze one model, tool access, effort and limits. Allow 600 seconds for core and 1,200 for advanced. Record actual elapsed time and the reason for every terminal result. Never extend budgets after seeing outcomes.
- **FR-015** Score only valid attempts. Separate incorrect behavior, inefficient programs, exhausted agent budgets and infrastructure failures. Require reproducible evidence for a failure claim. Retain the full population and a separate fresh confirmation group for any selected difficulty claim.

#### Step 8 - Test scale

- **FR-016** Report the first 100, 500, 1,000 and 10,000 attempts plus the full available population. Report attempts, reconstructions, eligible profiles, independently verified tasks, admitted seats and actual agent runs separately. Record runtime, storage, resource limits and stage-specific rejection reasons. Never extrapolate validation from a sample.

### Key Entities

| Record | What it establishes |
| --- | --- |
| Candidate | Source family, exact revision, repair ancestry, restored starter and exclusion history |
| Complexity profile | Observed work, proposed mechanisms, missing evidence and supporting examples |
| Task edition | Immutable problem, workspace, workloads, grade contract and deadlines |
| Control result | Exact variant, examples, expected and observed behavior, duration and disposition |
| Pilot manifest | Frozen eligible population, split, selection order, occupied and empty seats |
| Attempt | Unique run, submitted tree, environment, time, test outcomes and failure classification |

## Success Criteria

### Measurable Outcomes

| ID | Acceptance condition | Requirements |
| --- | --- | --- |
| SC-001 | Every indexed attempt is accounted for. All admitted problems reconstruct exactly and expose zero known answer hints or private cases. | FR-001, 003, 004 |
| SC-002 | Every advanced admission has a reproducible behavior proof. Every reference and valid alternative passes. Starters, designated partial repairs and known invalid shortcuts all fail for the intended reason. | FR-002, 005 through 009 |
| SC-003 | Ten independent families yield six core and four advanced tasks covering at least three advanced mechanisms. At least one advanced case tests efficiency and at least one tests interacting behavior independent of speed. No replacement or duplicate credit. | FR-010, 011 |
| SC-004 | Two fresh replays agree on task identities, decisions and controls. No altered or mismatched evidence is accepted. | FR-012, 013 |
| SC-005 | Report 50 valid first-group attempts across the ten tasks. The target for each advanced task is one or two successes out of five. Confirm each target with a separate five-attempt group. Require at least one reproducible semantic error and one reproducible efficiency error across advanced trials. | FR-014, 015 |
| SC-006 | Reconstruct and profile at least 10,000 distinct starters across the full research pool, report all four prefixes even when short, and reproduce counts and order on replay. State actual verification coverage. | FR-016 |

**Decision rule.** Report each criterion separately. A successful build or a runnable preview alone leaves the study open. A five-attempt result is a screening observation, with substantial uncertainty. Do not use selected tasks to estimate general agent success.

## Assumptions

- The 51-project public research catalog is a discovery pool. New episodes draw only on verified, licensed inputs. Previously exposed families are development-only.
- H comes first. B and D retain their existing contracts. No changes to sealed data, training, reviewer authority, production quotas or CI are included.
- Workload generators require independently documented behavior. Unsupported projects remain counted. Additional supported behaviors require new versioned evidence.
- The ten-task pilot and its confirmation are distinct from full LG3 qualification. Any paid experiment needs its own approved model route and spending ceiling. See the [implementation plan](plan.md) and [requirements review](checklists/requirements.md).
