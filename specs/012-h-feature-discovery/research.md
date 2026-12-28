# Method decisions | H8

[Spec](spec.md) · [Plan](plan.md) · [H7 evidence](../011-h-multistage/results.md)

## Why start with behavior

The earlier [history scanner](../../experiments/full_application_rl/v13/local_generation_v3/h7_interactions.py) filtered short chains by source relationships, overlapping test paths and possible calls. The [series producer](../../experiments/full_application_rl/v13/local_generation_v3/h7_series.py) encoded individual historical selections. The [panel command](../../tools/lg3_h7_panel.py) assembled known case producers. H8 removes the need to add a producer for each new feature. A new family should require only source registration and a reproducible environment.

1. [FeatureBench, ICLR 2026, section 3 and appendix](https://proceedings.iclr.cc/paper_files/paper/2026/file/25203d1cc8c58381eab578f4fcf9c4f8-Paper-Conference.pdf) uses runtime tracing and test dependencies to extract feature code while protecting behavior that should continue working. H8 starts here. It substitutes deterministic supported assertion forms and conservative cut rules for open-ended classification. It measures the loss from unsupported cases. The key test is whether a fresh project yields a validated task without adding a case to source code.
2. [SWE-Milestone, ICML 2026](https://proceedings.mlr.press/v306/deng26d.html) reconstructs dependencies between functional development goals. H8 retains the agent's source and cumulative tests. It adds omission experiments when forming edges. A runtime call or historical ordering alone cannot prove that a later task relies on earlier work. This is an adaptation of the idea, with no claim to reproduce the entire DeepCommit system.
3. [SWE-fficiency, ICML 2026](https://proceedings.mlr.press/v306/ma26l.html) pairs real slow workloads with relevant tests and developer optimizations. H8 requires a measured reference speedup on the same workload and reports the fraction attained by correct submissions. The local 90% target, minimum speedup, repetition strategy and stability margins are study choices.

## Hypotheses and competing explanations

- **Extraction.** Stable working snapshots should avoid failures from interleaved commits. Shared code, limited traces or weak assertions may prevent removal. Compare losses by stage and project. A zero-yield source is still part of the report.
- **Difficulty.** Witnessed interactions and measurable efficiency targets should make local fixes less successful. Test against matched ordinary cases. A long prompt, large patch or many failed tests can coexist with a one-line solution. Record such solutions as successes.
- **Generalization.** A locked generator should work on families excluded from design. This fails if it relies on custom task code, exposure, hand-tuned prompts, handpicked examples, or repeated revisions of one feature.
- **Alternative selection.** Requiring a second correct solution can favor easy problems. Report how many candidates fail this gate by mechanism, source and score. Separate the builder from the evaluated agent. Never use evaluated draws to establish pre-trial validity.
- **Resource feasibility.** Offline dependencies, trace volume and independent proofs may dominate scale. Report costs separately from model difficulty. Any forecast for a larger population must state observed yield, variance, fixed setup and the number of eligible families still available.

## Scope of inference

The [H7 protocol](../011-h-multistage/contracts/protocol.md) provides the development budget and state continuity precedent. H8 changes the source, task construction, cohort size and analysis. Treat comparisons to H7 as historical context. Use only fresh within-version matched pilot evidence for ranking. Literature scores do not set expected solve rates. Keep the [production study](../008-production-repair/local-generation-v3/spec.md) independent.
