# Feature Specification — V12.7 Curate observable supervised examples

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Curate observable supervised examples (P1)

As an SFT data owner I can reproduce each exported action, identify its author and audit selection.

**Independent test**  
A tool reply is conditioning context with loss weight zero. A successful edit is an assistant target with weight one.

**Acceptance scenario**  
Given verified observable trajectories, split labels, tool outputs, policy identity and reward, when this phase completes, the reviewer must be able to establish the following.

Round trips preserve every selected row and its mask. Record all exclusion counts and report independent expert yield separately. No training is performed.

### Edge cases

Quarantine suspected secrets, missing observations, invalid sequences, failed repairs and held-out data. Keep scripted repair examples separate from independent expert evidence.

## Requirements

- **FR-701** Filter by terminal success, protocol, complete observable steps, unique content and per-mechanism quotas.
- **FR-702** Preserve role boundaries.
- **FR-703** Derive message-level assistant loss masks.
- **FR-704** Store canonical records in SQLite and emit JSONL and Parquet with digests.

## Success Criteria

Round trips preserve every selected row and its mask. Record all exclusion counts and report independent expert yield separately. No training is performed.

## Assumptions

V12.6 evidence is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
