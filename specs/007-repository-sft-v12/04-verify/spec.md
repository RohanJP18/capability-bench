# Feature Specification — V12.4 Qualify executable labels

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Qualify executable labels (P1)

As a verifier reviewer I can examine why a repair earns a one and why credible wrong repairs earn zero.

**Independent test**  
A no-op that passes every check indicates an invalid candidate. A patch that fixes one output and breaks an existing output still scores zero.

**Acceptance scenario**  
Given a candidate, independent expected outputs, clean implementation, alternative repair, negative controls and native regressions, when this phase completes, the reviewer must be able to establish the following.

Each qualified candidate has supporting evidence for the reference, alternate, no-op and negative controls. A submitted solution must also pass the native regression sample.

### Edge cases

Reject flaky results, vacuous regressions, failing positive controls or a surviving required negative. A worker crash never supplies a useful negative label.

## Requirements

- **FR-401** Keep expected values on the host.
- **FR-402** Run behavior probes in an isolated process.
- **FR-403** Check both fail-to-pass and pass-to-pass sets.
- **FR-404** Re-run controls and exercise alternative implementations.
- **FR-405** Test each partial repair of a compound task.

## Success Criteria

Each qualified candidate has supporting evidence for the reference, alternate, no-op and negative controls. A submitted solution must also pass the native regression sample.

## Assumptions

V12.3 evidence is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
