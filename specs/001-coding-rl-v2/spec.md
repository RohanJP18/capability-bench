# Feature specification 001 | Generate and verify software repair environments

Approved scope from Rohan, 2026-12-19. Using GitHub Spec Kit 1.5.1. The primary user is an evaluation engineer preparing self-contained enterprise repair tasks.

## User scenarios and testing

**P1 · Developer.** Generate a realistic systems or billing incident. The coding agent gets the ticket and an editable Python application. It can inspect, test and change arbitrary application files. Acceptance requires the full application to obey the documented JSON Lines protocol on unseen workloads.

**P2 · Reviewer.** For a given task version, reconstruct every reference check, mutation, quality gate and rejection reason. Accept alternative implementations by behavior. Reject an overly easy, impossible, ambiguous, contaminated or flaky candidate.

**P3 · Researcher.** Compare paired configurations without leakage. Run Harbor locally before spending money. Archive a paid evaluation only if separately authorized. Show group-level reward variation as a diagnostic and preserve a representative split independent of the difficulty filter.

## Requirements and measurable outcomes

- FR1 Generate multiple algorithms and dependent, interacting defects per domain. A change of identifier alone cannot qualify as a new program. Record semantic lineage and canonical structural identity.
- FR2 Provide readable golden and independent small-case implementations, an alternative repair and explicit public examples. Reject unsupported input combinations.
- FR3 Verify oracle agreements, essential defects, mutants, single-failure fairness, malformed results, counterexamples and stress behavior. Match each assertion to written requirements. Bound timeout and I/O and diagnose infrastructure independently.
- FR4 Compile two standalone Harbor 1.4 tasks with separate verification and no hidden material in Docker build contexts. Oracle and NOP must give 1 and 0 respectively under local Harbor. Keep deterministic grading independent of Harbor orchestration.
- FR5 Measure a 10,000-descriptor stress run and execution costs separately. Bound outstanding work, test resumability, compare the same jobs under 1/2/4/8 workers, stratify candidates and audit at least five genuine rejections.
- FR6 Maintain raw versioned observations and costs. For qualification require separate Modal checks and five fresh Codex trials with openai/gpt-6.1-sol at high effort per candidate. Preserve all rejected groups. No silent fallback to another model or backend.
- FR7 Provide exactly two candidate task directories plus workspace, evidence, commands, release decision and presentation. Block publication as qualified until the requirements above are satisfied.

## Edge cases and assumptions

No assessment tokens or provider budgets are assumed. A solver limit, missing trial, broken transport or corrupted manifest is unscored. Missing agent output within a healthy, observed trial fails per ticket. No live results from V1 count. Use original self-contained code with no data downloads. Readable standard-library Python 3.12 is sufficient.
