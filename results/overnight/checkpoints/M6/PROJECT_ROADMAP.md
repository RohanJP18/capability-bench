# Master project roadmap — approved direction, v0.1

Owner: Rohan. Browser ChatGPT is research/design partner; Codex CLI implements and executes approved work. Git, Markdown and artifacts are the shared record; chat sessions do not automatically synchronize. Every major design choice must be explainable by the owner. Reuse established methods with attribution, not unexamined copying. The working goal is a two-day AI-assisted project, not a publication deadline. Do not let optional work delay a usable result.

```mermaid
flowchart TD
  A[Phase 1: Evaluation science — covered] --> B[Phase 2: Literature and taxonomy — covered]
  B --> C[Operationalization and preliminary probes — designed]
  C --> D[Exploratory architecture — approved]
  D --> E[Phase 2.5: Skill v0.1 and starter docs]
  E --> F[Milestones M0–M5: vertical slice and discovery engine]
  F --> G[Live screening and targeted follow-ups]
  F --> H[Mock stress tests M6, nonblocking]
  G --> I{Evidence supports gap?}
  I -->|No| C
  I -->|Yes| J[Freeze protocol, confirm on fresh instances]
  J --> K[Phase 3: Formal environment and benchmark design]
  K --> L[Phase 4: HLD, LLD, ADRs, file map]
  L --> M[Phase 5: Skill v1.0, AGENTS, Spec Kit]
  M --> N[Milestone implementation and reviews]
  N --> O[Phase 6: Quality gates, calibration, frozen multi-model benchmark]
  O --> P[Independent Sol failure confirmation]
  O --> Q[Research report and portfolio]
  O --> R[Optional student SFT / GRPO on disjoint data]
```

## Scientific discovery loop
Literature → capability taxonomy → latent construct → operationalization → falsifiable hypotheses → diagnostic probes (MFT, INV, DIR, minimal pairs) → oracle and verifier validation → paired multi-model screening → empirical difficulty curves → failure taxonomy and validity assessment → pivot or freeze → confirm on fresh instances. Use factorial designs when factors can be varied independently; ablation only for removing/modifying a component, not as a synonym for every controlled experiment. Holistic interactive tasks follow diagnostic isolation. Record uncertainty and alternative explanations.

## Research and engineering goals
- Investigate three candidates initially; target one to three related supported gaps, not forced findings. 5–10 complexity configurations as budget permits; start with three. Generate 100–500 validated tasks as a stretch; evaluate only budgeted samples. Up to four models. Primary deliverable: correct, reproducible environment with objective verification and defensible failures.
- Stretch: 10,000 generated tasks, 20,000 mock rollouts, fault injection, resource profiling. These measure infrastructure not model ability. Optional SFT/GRPO requires separate train/dev/test, measured student baseline and verified trajectories. No guarantee of improvement.
- Day 1 planning: smoke test authorized access early; build a minimal working slice; screen candidates; select and confirm a direction; formalize environment. Day 2 planning: implement selected environment, validate/calibrate, run comparative benchmark and targeted failure confirmation, document and package. If constrained, prioritize a single family and fewer live models, preserve the protocol and record deviations. This is a plan not a promise of completion.

## Development control loop
```mermaid
flowchart TD
  A[Owner + browser design] --> B[Approved requirements and ADRs]
  B --> C[Codex preflight: files, APIs, algorithms, complexity, tests]
  C --> D{Owner explicitly approves milestone?}
  D -->|No| C
  D -->|Yes| E[Implement approved scope and test]
  E --> F[Actual diff, file map, diagrams, measured performance]
  F --> G{Owner accepts?}
  G -->|No| C
  G -->|Yes| H[Owner-approved commit and handoff]
  H --> A
```

During discovery use lightweight Markdown contracts and skill v0.1, not full Spec Kit. Once a capability is selected, use the approved design to create Spec Kit constitution, spec, plan, tasks and consistency review; confirm actual installed command syntax before use. Review all artifacts before coding; skill v1.0 can extend these rules. Never authorize blanket architectural changes.

## Current position and resumption
Research education, targeted literature review, taxonomy, preliminary probes, exploratory architecture (including ADRs 001–020) are covered/approved at design level. No implementation or empirical result yet. Next: read starter docs and propose M0, with no file changes before approval. Then M1 early model access. In a new chat upload this file, the current `docs/development/handoff.md`, relevant ADRs and actual result/diff files. This roadmap supersedes the earlier course and phase-plan snapshots; use latest handoff for progress. Assessment rules, permitted endpoint, budget and required task format remain unknown; do not fetch any assessment or use its credentials as part of this project.
