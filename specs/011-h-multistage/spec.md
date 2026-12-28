# Feature specification | H7 historical features, milestones and performance

**Feature** 011-h-multistage · **Created** 2026-12-26 · **Branch** `feature/coding-rl-v1` · **Baseline** `fccf4c99`

**Owner request** Build the five-step H7 proposal using test-driven development. Define done separately for every sprint, the generator, live calibration and the existing production pipeline. Archive evidence before reporting a release.

[Implementation plan](plan.md) · [Sprint backlog](tasks.md) · [Data model](data-model.md) · [Protocol](contracts/protocol.md) · [Runbook](quickstart.md) · [Research](research.md) · [Results](results.md)

**Execution status** All frozen calibration and comparison positions have a recorded disposition. The development sample met the diversity requirement and failed SC-704. See the [decision and measured results](results.md#decision-on-the-frozen-study). No production claim has been made.

## Purpose and boundaries

Can a coding agent discover a feature's implementation, plan across multiple changes, retain earlier guarantees and meet a real speed requirement? A selected task must have a concrete user need and an executable counterexample. Making a ticket vague or hiding a required interface is a defect. Renaming a function or changing constants creates no new skill credit.

H6 used one local Codex configuration. It solved 30/30 core and 20/20 advanced attempts. The latter had a median of 75.7 seconds within 1,200 seconds. Earlier pilots, excluded tasks, confirmation status, authority and historical credentials stay unchanged. This study is for development. Its results never retrospectively change H6 or LG3. Spec 009 FR-003 separates linked history from legacy single-parent admission.

The starting index contains 10,849 positions on 51 pinned repositories, including 473 rejections and 10,376 rebuilt candidates. A source, candidate, feature, task, physical grade, independent draw and accepted representative are different counting units. The decision under test is whether the methods increase useful reasoning under a comparable solve budget. A longer wait or an environment failure cannot count as useful work.

## User Scenarios & Testing

### User story 1 | Find viable histories (P1, sprint 1)

As a curator I want to know exactly which real histories are eligible for each method and why a candidate is missing, so repeated runs do not silently change the denominator.

**Independent test** Feed the two archived H5 profile stores into the same planner, then alter one position, replay a duplicate and remove a mirror. Compare ordered content and coverage.

1. Given a registered pool, when the scan finishes, every index position has exactly one outcome. Failed registrations appear separately.
2. Given an absent history, when a candidate is proposed, it remains an unverified lead. Missing objects cannot earn executable credit.
3. Given duplicate or shuffled storage rows, canonical order is restored from immutable position. Missing and conflicting positions invalidate the stream.
4. Given a correct but slow candidate, successful functional tests keep it eligible for performance discovery.

### User story 2 | Reconstruct one complete feature (P1, sprint 2A)

As a benchmark author I want changes from the same historical objective grouped together, with private proof that the resulting task is solvable and unrelated behavior survives.

**Independent test** Use a real parent and successive revisions. Show an earlier version failing the specified behavior, a complete upstream revision and an alternative passing, and a plausible incomplete implementation failing. Inject a disconnected change and a divergent parent.

1. Given shared files alone, unrelated changes receive no verified link. A common issue, symbol or actual data flow can nominate a link. Executed tests must support admission.
2. Given successive changes to a feature, the initial workspace comes from before the feature. The last revision supplies expected behavior. Future tests, patches, commit messages and solution file lists are private.
3. Given unrelated edits between endpoints, prove their exclusion or record an exclusion. Never silently label a synthetic bundle historical.
4. Given an independent implementation that uses another safe source module, accept it if it meets the disclosed contract and preserves all previous behaviors.

### User story 3 | Make design decisions persist (P1, sprint 2B)

As a solver I want precise, successive requirements and a fair opportunity to improve my own work. As a grader I want to see which earlier promise was broken.

**Independent test** Have a first stage edit a source file, a second stage use it, and a final stage break the first requirement. Check that the original workspace is never restored and the last state cannot earn whole-feature success.

1. A single-ticket comparison sees all requirements together. A staged comparison sees the same requirements in order. Earlier answers carry over byte for byte, including imperfect edits.
2. Only previous and current requirements are visible in staged mode. No hidden tests or future requirements enter feedback.
3. A solver that repairs an earlier error later can earn final success if every retained check then passes. Preserve earlier observations. Distinguish uninterrupted success from recovery.
4. A missing stage, substituted workspace, clock reset or reused receipt invalidates the corresponding evidence. Stop at the total deadline.

### User story 4 | Optimize a real workload (P1, sprint 3)

As a developer I want a ticket whose existing implementation can be correct yet unacceptably slow. The solver must maintain semantics across input distributions while improving the expensive operation.

**Independent test** Compare the starter, historical optimized code, another efficient implementation and a functionally correct slow implementation. Introduce a fast wrong answer and unstable timings.

1. The workload runs against project code and has a checkable output. A trivial fast answer fails before timing credit.
2. At least two sizes and a variant exercise relevant branches. Account for setup, iterations, repetitions, host variation and ratios. Hidden cases stay inside the disclosed workload family.
3. Reject a workload if repeated controls cannot reliably separate good from slow solutions. Freeze the limit before solver dispatch. Record raw measurements privately.
4. Apply an efficiency criterion to a feature only when it exercises that exact feature and the combined controls pass. A speedup in a different project cannot supply a missing joint arm.

### User story 5 | Extend diversity without changing the original roster (P2, sprint 4)

As a curator I want additional repositories chosen for specific gaps and a ledger of everything attempted.

**Independent test** Pin supplemental origins and licenses before outcomes. Attempt an isolated replay, an inaccessible project, a duplicate and a revision with a missing dependency.

1. New origins stay in a separate research registry. Record selection reasons, revision, license, source roots, test recipes and exclusions.
2. Verify authentic before/after behavior in an offline sandbox. Parse and installation errors remain infrastructure or setup failures.
3. Do not add snapshots to family counts. Report source concentration, distinct starters, observed mechanisms, features and capabilities separately.
4. A new language, unsupported binary dependency or unavailable runner stays visible in the report. Avoid running untrusted setup scripts on the host.

### User story 6 | Measure the five methods fairly (P1, sprint 5)

As a researcher I want real agent attempts, controlled comparisons, uncertainty, and a decision I can reproduce from evidence.

**Independent test** Schedule a frozen panel, interrupt it after dispatch, resume it and compare it to a full replay. Inject a duplicate event, a changed receipt, a missing comparison arm and an unscored setup error.

1. Only actual fresh attempts from frozen, validated tasks count. A mock fixture or an old H6 result never fills a slot.
2. Match B and C on the exact task, starter, grading contract and budget. Match C and E only on a real performance-linked feature. Record the corresponding functional and efficiency outcomes separately.
3. Every missing or invalid attempt has a reason. No refill, outcome-dependent editing, deadline manipulation or silent removal.
4. A report includes attempted and valid denominators, censored time, successes, regressions, semantic failures, efficiency failures, timeouts, invalid results, per-project coverage, intervals and outstanding criteria.
5. A completion message may be sent only after the agreed completion evidence exists. A successful implementation test cannot serve as a successful difficulty experiment.

### Edge cases

- A merge across divergent ancestry, repeated revert, repeated issue number on another origin, noisy package initializer and broad test file are weak or ambiguous evidence. Reject unverifiable joins.
- A renamed, deleted, newly added or generated helper may require a complete historical snapshot. Do not hallucinate replacement bytes. Reject missing objects and unsafe paths.
- A historical fix can be wrong. If independent required cases reject it, quarantine the history. Retain the valid alternative for diagnosis.
- A timing improvement that caches one public input, drops a result, modifies a test, changes the clock or relies on external services earns no speed credit.
- A transcript may include secrets or private reasoning. Keep raw tool artifacts local, restrict permissions and export only necessary counts, hashes and sanitized public contracts.
- A partial or invalid run is evidence about the process. It is never a new independent attempt on restart.

## Requirements

### Functional requirements

| ID | Required behavior | Verification |
| --- | --- | --- |
| FR-701 | Read the authenticated profile database in read-only mode. Verify row checksums, positions, project pins, stream identity and failed registrations. | Two archived stores agree and a modified record fails. |
| FR-702 | Track all attempted positions, unique starters, shapes, project distributions, signals and availability. Preserve the historical identity even for an ineligible task. | Counts reconcile on prefixes 100, 500, 1,000, 10,000 and full. |
| FR-703 | Report repository feasibility separately from executable admission. Use isolated versioned test recipes, bounded history retrieval, exact inventories and no network in graders. | A changed inventory, missing runner or collection failure earns no behavior credit. |
| FR-704 | Nominate issue, symbol, call or test-supported relationships inside one project and lineage. Preserve the supporting relation and ordered endpoints. Bound traversal and record truncation. | Reject cross-project, divergent and circular links. |
| FR-705 | Reconstruct a whole feature from real commits with a shared user objective, source boundaries, evidence for intermediate behavior and a terminal revision. | Rebuild target bytes and run private golden checks at each applicable endpoint. |
| FR-706 | Require the original failure or measured speed deficit, an upstream solution, a valid distinct alternative, designated omissions and shortcut controls. Preserve previously valid behavior. | Record each executed control and the reason for every exclusion. |
| FR-707 | Give the agent a public snapshot and behavioral ticket. Remove fix-derived file restrictions and private metadata. Freeze a source-level edit boundary independent of historical solution paths. | Test path traversal, links, unexpected files, private markers and a valid alternative. |
| FR-708 | Present two to five coherent milestones in exploration, three to five for the advanced target. Maintain a hash chain of solver states. No reference reset in the continuous condition. | A second stage consumes the exact first output. A corrupted chain fails replay. |
| FR-709 | Re-evaluate prior requirements after each stage. Preserve original, recovered and newly broken checks. Compare identical final requirements across single and staged presentations. | A final regression prevents solve credit. |
| FR-710 | Enforce an overall monotonic solving allowance. Sum active solver time across stages. Exclude queue and grader time. Keep earlier clocks unchanged. | Mock time at, below and beyond deadline. |
| FR-711 | Route potential optimizations independently of ordinary functional failure. Confirm a reproducible expert speedup on a relevant real workload. | Correct slow starters are retained, irrelevant changes rejected. |
| FR-712 | Calibrate using repeated, bounded workloads and correctness assertions. Record units, sizes, inputs, distribution, environment and competing solutions. Freeze scoring before trials. | Slow correct, wrong fast and unstable cases cannot qualify as fast correct. |
| FR-713 | Exclude unsupported functionality from joint evaluation. A combined task must share source identity and use a workload that exercises the same historical objective. | Cross-source or invented combinations fail. |
| FR-714 | Pin additional projects selected by missing capability. Preserve exclusions, ancestry and license review. Isolate this registry from production placement. | Repeat with same fixtures and show identical identities. |
| FR-715 | Count distinct behavior with evidence. Report exact-source and normalized-edit counts separately. Group descendants and variants by shared family before partitioning. | Relabeling constants cannot inflate mechanism count. |
| FR-716 | Commit to a task manifest, protocol, arms, draws, model, prompts, permissions, workload limits and scoring before exposure. | Changing a frozen input yields a new edition or a rejected resume. |
| FR-717 | Launch fresh isolated solver processes. Persist observable events, status, hashes, active time, submission and two separate grades. | A nonzero agent exit, duplicate draw or grading mismatch has a named disposition. |
| FR-718 | Compare A through E under the contrasts in the protocol. Publish missing cells explicitly. Separate pilot, exploratory, confirmation and release populations. | No empty group can earn a pass, no changed denominator or missing mate gives a paired estimate. |
| FR-719 | Store authoritative local execution state in SQLite with durable reservations and immutable identities. Support restart without presenting a cached attempt as fresh. | Interrupt between reservation and result. Replay does not repeat an exposed draw. |
| FR-720 | Retain all earlier editions. Write summaries with aggregate counts and safe examples only. No automatic production approval. | Inspect diffs, replay from disk, run inherited tests and verify outstanding gates are visible. |

### Key entities

Source registration, candidate position, ancestry edge, feature lineage, milestone, public task, hidden check, workload, control, trial manifest, attempt, stage observation, grade receipt and release decision. [Data model](data-model.md) specifies trust boundaries and joins.

## Success criteria

### Measurable outcomes and sprint definitions of done

Each sprint requires tests written before the corresponding implementation, a recorded red/green cycle, a runnable command, source-linked observations, replay and clean changed-file checks. Fixture runs alone cannot satisfy real-world criteria. Mark partial results against individual requirements. Independent work can continue when one gate is open.

| Sprint | Required evidence before marking done |
| --- | --- |
| S1 · Source readiness | Both scans reconcile all 10,849 positions, 51 registered projects and five excluded registrations. Produce reproducible prefixes, availability and opportunity counts. Record every attempted environment's disposition. |
| S2A · FeatureBench adaptation | Produce at least one verified real multi-commit feature, its ordered lineage, behavioral evidence, independent alternative, retained checks, omission and shortcut failures. Reject unrelated joins. Demonstrate rebuild and public/private separation. |
| S2B · SWE-Milestone adaptation | Run the same real feature once as one ticket and once as accumulating requirements. Confirm prior source continuity and regression detection with controlled tests. Record active time and all stage grades. |
| S3 · SWE-fficiency adaptation | Prove at least one historical optimization on multiple workload sizes and a second input shape. Both valid implementations pass, a correct slow control fails the speed rule and a fast wrong control fails functionality. Run at least one actual solver and grade twice. |
| S4 · Supplemental diversity | Freeze at least three additional independent origins with complementary motivations, retain all intake failures, execute at least one actual additional before/after regression and demonstrate deterministic replay. Report coverage by capability and source. |
| S5 · Agent comparison | Produce fresh valid A, B, C, D and E observations with matched B/C and C/E where required. Verify original controls, immutable trial records, uncertainty and replay. No unsupported arm receives credit. Complete the expanded panel before making the difficulty claim. |

### Definition of done for the task generation pipeline

1. **Engineering acceptance (SC-701).** All sprint engineering checks pass, both real historical streams run end to end, all five presentations are exercised with real tasks, the public projection contains no hidden evidence, interruption tests pass, and a fresh operator can reproduce the work from the runbook. Retain the starting scale and report actual execution coverage.
2. **Validity (SC-702).** Each admitted task has test-linked history, passing reference and distinct alternative, a failing starter or a measured optimization deficit, failing designated partial or shortcut controls, retained behaviors and two fresh consistent verification passes. No flaky, under-specified or invalid task enters difficulty estimates.
3. **Diversity (SC-703).** At least 20 independently validated advanced tasks spanning at least ten independent project families and five observed mechanisms. No more than two advanced representatives per family in the primary 20. Count a joint task once. Publish duplicate and exclusion counts. Shared-lineage variants stay together.
4. **Difficulty and length (SC-704).** For a prospectively frozen advanced cohort target 20% to 40% success across the primary condition, median active solve time of 8 to 15 minutes, three to five stages on staged advanced tasks and reproducible examples of both a real semantic and a real efficiency error. Report uncertainty, full time distribution, timeout rate and attempts on separate configurations. Do not count timeout, broken test, artificial delay, intentionally poor solution or ambiguous interface as evidence of genuine difficulty. Keep H6 SC-005 visible and unchanged.
5. **Reproducibility (SC-705).** Recompute the report from local records. Confirm fresh physical receipts for scored outcomes, stable task and protocol IDs, exact raw counts and matching public summaries. Keep raw grading material private. Run focused tests, V13 regression tests, Ruff and whitespace checks. Record missing coverage.
6. **Delivery (SC-706).** Review all changes, record operating limitations and the verified revision in the handoff. Send the owner the final repository link and material blockers only after the full requested H7 work passes. No completion notice on a partial result.

### Existing production obligations

The broader [LG3 qualification](../008-production-repair/local-generation-v3/spec.md) remains separate. Production also requires 500 or more distinct starters, 150 admitted representatives split 45 H, 45 B and 60 D, ten eligible families including three new, 30 stateful and 15 feature tags, at least 30 mechanisms, effective count at least 20, five novel mechanisms on the newcomer pair and ten executed capabilities. Retain challenge rejection, no surviving shortcuts, reuse screening, exact grade keys, independent external review and signed evidence. H7 supplies no automatic seats, B/D changes or authority. No production claim without those separate requirements.

## Assumptions

This edition adapts the three research methods. It makes no claim of exact paper replication. Prefer reversible development tooling with existing dependencies and frozen V12 guests. No private assessment material, training, CI deployment, new paid provider or authority provisioning is within scope. Use the existing authenticated local route for development and mark any requested but unverified model identity honestly. Treat the 30-minute advanced budget as a prospective H7-only setting, subject to the matched protocol. V13 production retains its existing time limits.
