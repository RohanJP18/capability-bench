# Capability taxonomy and operationalization

Status: approved exploratory direction; no verified gap. Novelty is optional. Candidates are deliberately related, not assumed independent. Select after data.

```mermaid
flowchart TD
 A[Agentic reasoning] --> B[EXP-001: Constraint reasoning]
 A --> C[EXP-002: Non-myopic decisions]
 A --> D[EXP-003: Mutable state tracking]
 B --> B1[Composition, global feasibility, propagation, conditional constraints]
 C --> C1[Delayed effects, irreversible commitments, resource preservation, lookahead]
 D --> D1[Overwriting, conditional updates, cross-entity updates, stale observations]
```

| Construct | Operational behavior | Structural parameters | Primary metric | Secondary evidence |
|---|---|---|---|---|
| Interdependent constraint reasoning | Produce a globally valid assignment under all stated rules | variable count, domain size, connectivity, arity, tightness, solution count | exact correctness | satisfied constraints, local conflicts, global infeasibility |
| Non-myopic decisions | Select actions preserving feasible completion in sequential resource allocation | horizon, branching, scarcity, reversibility, recovery cost | complete task success | first commitment feasibility, first dead end, recovery |
| Mutable state tracking | Reconstruct state after dependent updates | entity count, transitions, coupling, overwrite rate, dependency distance, branching | exact final-state accuracy | attribute accuracy, first error when intermediate state is explicitly requested |

## Interpretation boundaries
Static no-tool probes measure unaided task behavior, not generalized agentic competence. Interactive variants with domain tools investigate how the weakness transfers to execution. Terminal/solver access is a different protocol. The same shared resource environment may support multiple families later, but only after evidence. A decline as several parameters increase is a difficulty sweep, not causal isolation. MFT/INV/DIR and matched conditions help reduce competing explanations. Report floor/ceiling effects and characterize difficulty for each model separately.

## Selection rubric (proposed)
Frontier weakness evidence 30%; objective verifiability 20%; implementation feasibility 20%; complexity control 15%; procedural scalability 10%; practical relevance 5%. Score each only after evidence, documenting uncertainty; novelty and optional student training are bonuses. No single numerical rubric overrides actual solvability, permitted access or deadline. Prefer one well-supported family to three weak ones.

## Methodological references
- CheckList (Ribeiro et al., 2020), https://aclanthology.org/2020.acl-main.442/ — minimum functionality, invariance and directional expectation tests.
- HELM, https://arxiv.org/abs/2211.09110 — evaluation conditions, metrics and coverage.
- Procgen, https://proceedings.mlr.press/v119/cobbe20a.html — procedural generation and generalization.
- Reasoning Gym, https://arxiv.org/abs/2505.24760 — parameterized generators and verification.
- ToolSandbox, https://arxiv.org/abs/2408.04682 — stateful tools and milestones.
- Abundant SWE-gen, https://github.com/abundant-ai/SWE-gen — automated environment construction and validation patterns.
- Prime Intellect Verifiers, https://github.com/PrimeIntellect-ai/verifiers — potential execution/training integration.
- PlanningBench, https://arxiv.org/abs/2605.20873 — candidate related work on planning synthesis; verify methods and current version before formal research claims.

These are design references, not dependencies or claims that Sol fails. Verify papers and licenses before reuse or publication. No published comparison results are asserted in this starter.
