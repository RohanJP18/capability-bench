# Research hypotheses — exploratory, pre-confirmation

All hypotheses are provisional until screening; no results exist. Freeze final hypothesis, effect-size target, contrasts, sample counts and protocol before confirmation. Failure to find evidence is not proof of no effect. Record effect sizes and uncertainty, including results contrary to expectations.

| ID | Hypothesis | Independent variable | Dependent variable | Controls / competing explanations |
|---|---|---|---|---|
| H1 | Greater constraint connectivity reduces exact solution success under matched allocation conditions. | connected-component topology (initially largest component size; see matched probes) | binary validity; constraint diagnostics | project/resource count, two choices each, eligibility edge count, fixed assignments, rendering, inference budget; solution count may change and is recorded, not ignored |
| H2a | Increasing distance from a commitment to a conflicting requirement decreases success or first-commitment feasibility. | position distance of mandatory resource demand | task success, first-commitment feasibility | same resource multiset, objectives, future visibility, action policy; ordering/salience may explain effect |
| H2b | Removal of reversibility reduces success, especially at longer consequence horizons. | reversible vs irreversible actions; horizon | final success, dead-end and recovery rate | same task and budget, equivalent observations; recovery opportunity is part of treatment, not pure planning |
| H3 | Increasing the fraction of updates referencing other mutable entities reduces final-state accuracy under matched numeric trajectories. | cross-entity update fraction | exact state accuracy | initial values, update count, operation semantics, concrete operands and outcome, entity count; prompt wording and reading burden may differ |

## Formal confirmation proposal
- For H1/H3 define paired risk difference as mean(success_control − success_intervention), equal weighting by pair. H2 define paired irreversible vs reversible difference and horizon contrasts; for factorial follow-up predeclare difference-in-differences on probability scale. Report raw per-condition rates and uncertainty. No claim of pure mechanism from a single contrast.
- A practical decline of 10 percentage points is a **proposed** minimum effect of interest, not an approved statistical threshold; decide after initial feasibility and before confirmation. H2 interaction may remain descriptive if underpowered.
- Evidence criterion: oracle-valid fresh tasks, positive predicted contrast with uncertainty and observed failure categories consistent with the operational claim. If inconclusive, report that, expand only within budget, or pivot. If effects reverse or vanish, narrow/revise the claim with a new experiment ID.
- Use exploratory comparisons for selection; no post-selection p-values presented as confirmatory. Confirmation protocol and manifests are immutable after freeze; amendments require a new version and untouched instances.
- Compare Sol with accessible comparison models on identical instances and protocol; a relative gap is conditional on exact model/harness/tool/budget. All-model failures are stress tests, not evidence of Sol-specific weakness.
