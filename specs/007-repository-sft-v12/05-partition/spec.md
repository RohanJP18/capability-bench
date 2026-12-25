# Feature Specification — V12.5 Measure diversity and quarantine overlaps

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Measure diversity and quarantine overlaps (P1)

As an evaluator I can keep closely related examples together and report the difference between task count and distinct behaviors.

**Independent test**  
Two tasks with renamed IDs and the same edit stay in one split. An attempted duplicate in another partition is quarantined.

**Acceptance scenario**  
Given qualified task records, canonical syntax fingerprints and a frozen repository assignment, when this phase completes, the reviewer must be able to establish the following.

There are no shared repository identifiers or exact normalized change fingerprints between training and evaluation. Report concentration by origin and repository.

### Edge cases

Reject duplicate handles and cross-split contamination. Never rank difficulty from a structural measure alone. Keep evaluation repairs out of training files.

## Requirements

- **FR-501** Group by repository before any policy runs.
- **FR-502** Check canonical syntax overlap across splits, count unique mechanisms and report edited files, functions and origin by split.

## Success Criteria

There are no shared repository identifiers or exact normalized change fingerprints between training and evaluation. Report concentration by origin and repository.

## Assumptions

V12.4 evidence is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
