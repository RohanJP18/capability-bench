# Capability Bench | Discovery starter v0.1

**Design handoff only · 2026-12-13 · Owner: Rohan**

Build an independent, reusable benchmark and RL environment for capability-targeted reasoning. The portfolio project is the primary goal; a separately confirmed Sol failure subset may be useful for an assessment only if its rules allow reuse and AI assistance. Novel methodology is not required. The approved scope targets two days, with core correctness and empirical evidence before stretch features.

## Start here
1. Read [CODEX_START.md](CODEX_START.md) for Windows setup and the first prompt.
2. Read [PROJECT_ROADMAP.md](PROJECT_ROADMAP.md) for the full lifecycle.
3. Codex must follow [AGENTS.md](AGENTS.md) and the project-local `research-engineering-copilot` skill. Read the skill manually if not discovered.
4. Review [architecture decisions](docs/architecture/architecture_decisions.md), [milestones](docs/development/implementation_milestones.md) and the [protocol](docs/research/experiment_protocol.md).

## Document precedence
- Explicit owner-approved changes and current `AGENTS.md` governance; then effective ADRs and protocol/probe specifications; then HLD, LLD, contracts and file map; then milestone instructions. If documents conflict, stop and propose a resolution, not a silent interpretation.
- ADR-017 supersedes the JSONL-only storage decision in ADR-007. JSONL remains an export format. The discovery runner is custom; Prime Intellect is a later adapter decision (not an immediate dependency).
- All twenty ADRs have owner approval in principle. Detailed numeric defaults and edge-case refinements supplied in this package are proposed operational choices; confirm them at the appropriate preflight before coding or paid execution.

## Contents and status
This archive contains Markdown specifications and the skill only. No benchmark code, data, runtime dependencies, credentials, paid requests or measured results exist in this package. No model capability gap has been established. The package has not been tested in a live Codex session or on the owner's machine.

## Scope
The first implementation is a small vertical slice. Later load tests target 10,000 generated tasks and 20,000 mock rollouts. Target 100–500 validated real benchmark instances and up to four models subject to availability, cost and time. Do not equate mock throughput with live-model throughput. Keep the independent project separate from any assessment-specific endpoints, funds, files or restrictions.
