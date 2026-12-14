# Review templates

## Preflight (no edits)
- Milestone ID / objective / explicit non-goals / applicable FRs and ADRs.
- Repository state and unresolved assumptions. Note whether this is a plan or measured observation.
- File plan table: path | create/modify/delete | responsibility | public interfaces | reason. No wildcard scope for unrelated files.
- Mermaid or ASCII diagram of intended data flow and component dependencies.
- Component analysis table: component | algorithm/data structure | inputs and time/space complexity (cases) | likely bottleneck at 10/1k/10k scale | rationale and alternatives. If not algorithmic, include request/token budget, latency, memory and throughput assumptions.
- Worked example for the central algorithm, correctness invariants and failure modes.
- Test plan: exact acceptance conditions, commands and expected outcomes, mocked vs live, costs, security constraints, stop conditions.
- Approval request: "Approve Mx with the listed file scope and commands?" Stop.

## Postflight
- Scope delivered, not delivered, deviations (include reason and approval record; if unapproved stop).
- Actual `git status --short`, diff stat, relevant diff excerpts and untracked inventory; inspect full diff and staged diff if applicable. Do not imply untracked files appear in `git diff`.
- Updated file tree (only relevant source/docs), per-file responsibilities, actual functions/classes, calls and input/output; diagram of actual architecture; walkthrough of an example.
- Component complexity and bottleneck table (as above), measured profile with workload, hardware, versions, elapsed time and peak memory if tested; otherwise state not measured. Compare with prior baseline only if equivalent workload. Include limits and alternatives.
- Tests: command, exit status, passed/failed/skipped counts, relevant evidence. No claims from unrun tests. Include raw experiment artifact paths if applicable.
- Risks, technical debt, research validity and reproducibility effects. Update approved docs.
- Owner acceptance request; separate commit authorization; next milestone proposal only after acceptance.

## Handoff mini-template
Current milestone and Git commit/status; files touched; approved decisions; test commands/results; experiment IDs and artifact paths; costs/usage and failures; unresolved questions; next action and approval state. Redact secrets. Link rather than copying entire trajectories.
