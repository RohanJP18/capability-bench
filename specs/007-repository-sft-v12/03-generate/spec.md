# Feature Specification — V12.3 Construct three kinds of repair task

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Construct three kinds of repair task (P1)

As a task author I can distinguish an observed historical defect from a controlled fault or a compound regression.

**Independent test**  
A split with zero allowed splits must preserve one level of nesting. Changing only the outer list is observable for iterator inputs.

**Acceptance scenario**  
Given locked source tree, function contracts, reproducible fault sites and a public reproducer, when this phase completes, the reviewer must be able to establish the following.

All three origins are traceable. Every compound candidate retains its parent identifiers. Count attempts and distinct artifacts separately.

### Edge cases

Reject a missing anchor, syntax error, repeated change, cross-repository composition or non-reproducible seed. Never put reference edits into the public prompt.

## Requirements

- **FR-301** Use the parent revision and linked fix for historical examples.
- **FR-302** Change expressions at scoped sites for procedural tasks.
- **FR-303** Combine only demonstrated single faults with complementary failing checks in the same repository for execution-guided examples.

## Success Criteria

All three origins are traceable. Every compound candidate retains its parent identifiers. Count attempts and distinct artifacts separately.

## Assumptions

V12.2 evidence is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
