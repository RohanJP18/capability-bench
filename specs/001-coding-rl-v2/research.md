# Research decisions, 19 December 2026

Version 1 produced 10,000 assignments but every action lay in a set of 16 patches. Only 8/59 complete GPT-4.1 mini groups mixed successes and failures. That is a warning about action-space and policy dependence. The previous experiment cannot calibrate a terminal agent on different software.

| Prior work | Decision for this study | Failure to watch |
|---|---|---|
| [SWE-smith](https://arxiv.org/abs/2504.21798) | Reuse a pinned Python base and generate original fault-bearing applications from clean implementations. Sample related defects and preserve a reference. | Identical edits hidden behind renamings |
| [SWE-Flow](https://arxiv.org/abs/2506.09003) | Measure cross-module dependency coverage and trace application calls on a trusted public example. Prefer coupled components. | A call edge alone does not prove causality |
| [R2E-Gym](https://arxiv.org/abs/2504.07164) | Keep passing regressions along with failing witnesses. Stand up complete tasks under the harness. | Scoring one intended patch rather than behavior |
| [EvalPlus](https://arxiv.org/abs/2305.01210) and [UTBoost](https://arxiv.org/abs/2506.09289) | Construct the defect-by-case matrix, greedily select cheap tests covering known residual defects, retain the full independent suite for release. Reject invalid boundary witnesses. | Optimizing only for the mutants known to the generator |
| [SPARQ](https://arxiv.org/abs/2506.06499) | Sample quality-diversity cells across policies, algorithm variants and fault families. Report occupied cells, structural duplicates and novelty explicitly. | Counting seeds as problem types |
| [ExeDec](https://arxiv.org/abs/2307.13883) | Split on held-out compositions. Reserve variant families before scores and test new configurations separately. | Equivalent structures spanning splits |
| [DAPO](https://arxiv.org/abs/2503.14476) | Measure mixed groups and use them for training selection only. Preserve unfiltered evaluation. | A 30% aggregate pass rate can still have no useful within-group variation |
| [Performance benchmarks](https://arxiv.org/abs/2607.07619) | Test small and scaling inputs independently. Track elapsed time on identical requests, flag resource failures, avoid inferring asymptotic behavior from a single timeout. | Hardware variance and accidental difficulty |

Spec Kit 1.5.1 from [github/spec-kit](https://github.com/github/spec-kit/tree/v1.5.1), commit 76b80b5f439b7413978c2b28c752a09f92918b3e. Scaffolded with the Codex skills integration, Python scripts and no Git extension in an isolated results folder. Used the feature, plan, task and checklist templates and reviewed traceability separately. No CLI changes to the existing project root.
