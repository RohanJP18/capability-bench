# Frozen design rubric · PR13 R1

Freeze this file before drafting the specification. Record its SHA-256 over the saved bytes in review.md. Any change to this rubric invalidates signoff and requires a new separately approved design review. No weighting, partial points, averages, waived findings or conditional passes. This is an internal design standard, not an industry certification.

## Subjects

Grade each of these rows separately. Component numbers, contracts and test IDs must agree across documents.

| ID | Subject | Required attack or counterexample |
| --- | --- | --- |
| C01 | Study control, durable ledger and spending | Crash between provider execution and receipt. Duplicate submit after lease expiry. |
| C02 | Mining, source rights and reproducible provisioning | Forked work, drifted wheel, issue containing its fix or mutable revision. |
| C03 | Independent generation and real coupling | Two unrelated faults look multi-file. Parameter changes look novel. |
| C04 | Persistent agent sandbox and clean grade | Reset leakage, writable test, link escape, lost worker, restricted replay mistaken for live policy. |
| C05 | Independent oracles, verifiers and controls | A false positive on negative count, a valid alternative rejected by implementation-specific tests. |
| C06 | Split assignment, leakage and adversarial shortcuts | Names alone solve V12. A transitive clone or earlier corpus leaks the answer. |
| C07 | Calibration, difficulty and regeneration | All-success samples, mixed pooled outcomes from individually deterministic tasks, ambiguous failures. |
| C08 | Expert trajectories, tools and recovery | Revision raises, stale reads, repeated failed prefix rewarded, fabricated observation. |
| C09 | Clustering, balancing and target masks | Lookup solves V12. Near-identical edits with changed paths. Loss on tool or reverted tokens. |
| C10 | SFT, RL readiness and transfer | Teacher-forcing improves without task lift. Zero-variance groups, stale or incorrect log probabilities. |
| C11 | Evidence, export and reproducibility | A card disagrees with SQLite, a license changes, a dangling or privileged label reaches the learner. |
| C12 | Reliability, capacity and operating cost | Dependency failure, backpressure, interrupted write, hidden single-host limit or misleading cost denominator. |
| I | Whole pipeline integration | Cold start, mismatched identities, interrupted failure and recovery, contradictory thresholds, incomplete handoff. |

## Ten mandatory points on every row, including I

| Point | Award one only if the reviewer can cite the following |
| --- | --- |
| D1 Scope | Specific user outcome, failure it addresses, boundary and explicit non-goal. Trace to V12, earlier critique or primary evidence. |
| D2 Interface | Exact producer and consumer, typed required fields or shared schema, identities, preconditions and terminal states. A cold builder can connect both ends. |
| D3 Procedure | Ordered algorithm, tie and edge rules, and a worked input with expected outputs. No unexplained human or model judgment. |
| D4 Failure | Detection, classification and safe disposition of malformed, missing, interrupted and duplicate work. Explain replay or terminal quarantine. |
| D5 Trust | State what data and authority cross the boundary. Exercise the listed counterexample with an expected negative result or distinguishing control. |
| D6 Acceptance | Numeric pass and fail rules, units, denominator, incomplete evidence rule and reason for the values. Mark proposed operating targets separately from measured facts. |
| D7 Scale | Define workload, runtime and storage or systems limits, bottleneck, cost driver and bounded scaling or overload response. |
| D8 Tradeoff | A viable alternative, a decision and its consequence, with source or project-specific rationale. |
| D9 Verification | Named failing test, unambiguous expected assertions, proposed Windows command and machine-checkable evidence path. Cover a positive and adversarial case. |
| D10 Integration | Matching upstream and downstream state, owner or execution phase, version and lineage propagation, testable end-to-end invariant. No consequential implementation choice remains. |

For I read the same ten points across component boundaries. In particular trace a valid task from raw input to a releasable row, an invalid task to quarantine, a stale or unknown outcome to recovery or a safe halt, a holdout through final reporting, and a zero-signal sample through the training gate. Check resource arithmetic, stage ordering and whether every stop condition has a legal next state.

## Review protocol

1. Pin the complete design version by hashing spec.md, contracts.md, plan.md, tasks.md and this file separately and as an ordered bundle. review.md is the append-only record of decisions and scores, excluded from the digest to avoid self-reference.
2. A reviewer who did not author the documents reads the entire bundle and the original gates. The first review includes the Superpowers builder check. Score each row independently. Record cited section or test IDs, every missing D point and a concrete cold walkthrough. Do not award unearned points for intent.
3. Each finding records ID, severity, component and D points, evidence, counterexample, mandatory change, owner, resolution, retest and version. Critical means unsafe execution, spending or invalid ground truth. Major means an incompatible contract or invalid scientific inference. Minor means any other substantive ambiguity. All are blocking. Stylistic suggestions carry no score.
4. On any failure revise and submit all documents for independent review again. Never relax a criterion. Preserve earlier scores. A new reviewer with no authoring or prior review role performs the final assessment on the exact unchanged candidate. A new finding restarts this loop. Two clean passes on the same bundle are required, the second by the fresh reviewer.
5. Only 13 individual 10/10 rows, zero unresolved findings and verified digests establish design signoff. A blocked, absent or partial review is a hold. Runtime targets remain unverified until measured on new evidence. No design score authorizes implementation, a paid request, training, shipment or a commit.
