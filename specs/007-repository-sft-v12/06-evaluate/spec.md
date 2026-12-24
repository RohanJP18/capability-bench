# Feature Specification — V12.6 Measure public repair policies

**Owner** Rohan · **Created** 2026-12-22 · **Track** Local SFT discovery

## User Scenarios & Testing

### User Story 1 — Measure public repair policies (P1)

As a researcher I can compare two bounded repair policies on the same starting files and know which failures count.

**Independent test**  
If a worker times out, register an incomplete pair. A clean failed check on a submitted repair counts as a policy failure.

**Acceptance scenario**  
Given frozen discovery tasks, policy identity, tool budget, visible test and per-attempt event log, when this phase completes, the reviewer must be able to establish the following.

A matched report identifies eligibility, attempts, completions and verifier outcomes. Failed behaviors have a feedback record.

### Edge cases

Label scripted policies explicitly. Discard no infrastructure errors silently. Require full pair coverage before making comparisons. Do not infer frontier-model difficulty.

## Requirements

- **FR-601** Pair the no-change baseline with a public-test repair search.
- **FR-602** Choose edits from visible source only.
- **FR-603** Record observations and commands.
- **FR-604** Freeze task order before running.
- **FR-605** Aggregate paired outcomes per mechanism and report unresolved failures for future sampling.

## Success Criteria

A matched report identifies eligibility, attempts, completions and verifier outcomes. Failed behaviors have a feedback record.

## Assumptions

V12.5 evidence is available. This is an offline development run. Release rights, human review and model calibration require separate evidence.
