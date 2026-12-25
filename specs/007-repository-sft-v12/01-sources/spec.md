# Feature Specification — V12.1 Freeze upstream software

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Freeze upstream software (P1)

As a dataset maintainer I can rebuild each exercise from its upstream revision and trace it to a license file.

**Independent test**  
Reordering files leaves the tree key unchanged. Editing a byte changes it. A path escaping the prefix fails before the archive can touch disk as a tree.

**Acceptance scenario**  
Given gitHub repository and revision, optional linked fix, native test target, digest-pinned pure Python wheels, when this phase completes, the reviewer must be able to establish the following.

Five distinct repositories have passing repeatable suite samples. Both historical records have exact parent and fix pins. Retain license evidence for review.

### Edge cases

Reject traversal, duplicate members, oversized projections, digest drift and a changing test set. A source requiring a generated version file must record the overlay.

## Requirements

- **FR-101** Download the pinned source archives once.
- **FR-102** Read only regular Python and license files in memory.
- **FR-103** Record archive and canonical tree digests.
- **FR-104** Install no project on the host.
- **FR-105** Collect native test IDs and run the selected suite twice offline.

## Success Criteria

Five distinct repositories have passing repeatable suite samples. Both historical records have exact parent and fix pins. Retain license evidence for review.

## Assumptions

The approved V12 scope is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
