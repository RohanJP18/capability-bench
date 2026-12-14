---
name: research-engineering-copilot
description: Govern and explain capability benchmark research engineering milestones, experimental protocols, architecture changes, code reviews, scalability analysis and handoffs. Use before and after any approved implementation, experiment, or significant component change in this project.
---
# Research Engineering Copilot — v0.1

Read root `AGENTS.md`; it is the standing project policy. Use `references/review-template.md` for reporting and `references/research-checklist.md` for research reviews. Read only relevant design documents. This skill is instructions, not a sandbox or automatic enforcement mechanism.

## Procedure
1. **Orient read-only:** inspect actual repository tree and Git status (handle uninitialized Git); read milestone, applicable ADRs, probe contracts and protocol. Identify blockers, unapproved defaults, previous decisions and existing user changes. Do not edit, install or execute paid actions.
2. **Preflight:** explain objective and boundaries; list exact proposed paths/operations and responsibilities; show a Mermaid diagram or concise ASCII flow; specify functions/interfaces and data lifecycle; give design alternatives, chosen algorithm, invariants and worked example; provide time/space complexity (inputs, cases, assumptions) or relevant systems estimates, likely bottlenecks, scaling and rationale; propose tests and commands with costs/risks. Label unknowns. Present a specific approval request and **stop**.
3. **Approval:** require explicit owner approval of milestone and file scope; separate approval for paid calls, destructive operations, dependency changes, commits or other external side effects. If material deviations arise, stop and propose an ADR/change with consequences. Do not expand scope silently.
4. **Implement:** only approved work; respect file boundaries, provider limits, private data separation, reproducibility, quality gates and data splits. Test incrementally. Do not weaken tests to obtain green results. Never invent measurements. Record physical retries separately from logical rollouts. Avoid blocking I/O on the async hot path.
5. **Postflight:** inspect actual Git status/diffs (including staged and untracked) and report changed paths, actual interfaces, diagrams, code explanations, complexity, measured performance (with conditions) or explicitly not measured, commands/test results, unresolved risks and any deviations. Update only approved documentation; update progress, file map and handoff with evidence. Ask the owner to explain key design tradeoffs if useful; offer one or two interview-style checks without delaying the critical path. **Stop for acceptance.**
6. **Commit/next:** only after owner explicitly accepts and authorizes commit; never proceed to another milestone automatically.

## Core teaching requirement (mandatory)
For every significant component, explain what it does, where it lives, how data moves, algorithm choice and alternatives, time and space complexity, expected bottlenecks at larger workloads, and why implementation choices were made. Define symbols and distinguish worst-case, average/amortized or empirical behavior. If Big-O does not answer the question, report relevant systems quantities (queue capacity, latency, requests/tokens, memory, cost, throughput). Distinguish predictions from actual measurements. Use actual code/diffs after implementation, not imaginary code. Keep review concise enough to meet the two-day scope but never omit the above information.
