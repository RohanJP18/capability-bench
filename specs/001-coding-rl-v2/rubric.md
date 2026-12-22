# Release review · 19 December 2026

Two coding tasks pass local engineering checks. **The pair remains ineligible for an OA-qualified claim.** Each gate is independent. A passing grader mutation score cannot compensate for missing solver trials.

| Gate | Verdict | Evidence and limits |
|---|---|---|
| Original, different domains, isolated build | Local pass | Two author-created application incidents, a standard-library worker, independent repair choices, a pinned image and no service dependency. Solver effort remains unmeasured. |
| Written specification and fairness | Local pass | Public examples replay, case-to-rule mapping, type checks and isolated single-response failures for each finalist. Independent human review remains advisable. |
| Reference correctness | Local pass | Alternative implementations pass. Direct small oracles and outside-suite challenge data agree. See `evidence/qc.json` and `evidence/challenge.json`. |
| Reward discrimination | Local pass | The clean mask passes, all seven nonempty residual masks fail, each defect has an isolating failure and interactions are observed. All 23 selected grader mutations were caught. This is bounded fault coverage. |
| Reproducibility and load | Local pass | 10,000 audit records, stable hashes across CPU counts, tested restart behavior, 78 additional balanced drafts, separate stress fixtures and six successful local controls. |
| Novelty and split integrity | Limited | Zero exact semantic keys cross splits. Ten of 20 billing algorithm and fault combinations repeat across splits when policy settings are ignored. Code and task formats overlap. |
| Hosted operational safety | Open | Docker controls are local. Cloud network and privilege policies, host resource contention and adversarial submissions need a separate deployment review. |
| Agent difficulty, economic viability and OA acceptance | Open | No V2 model episodes, no Modal control runs and no training. No estimate of actual policy reward, success cost, generalization or training gain. |

## Frozen qualification protocol

For each unchanged task, run independent reference and NOP controls on Modal. Then run exactly five fresh Codex attempts with `openai/gpt-6.1-sol`, high reasoning effort, zero automatic retries and unchanged ticket, tests, resources and time budgets. Use the unmodified task tree, without the local Docker overlay. Before any paid trial obtain valid authorization, a model route, an approved cost ceiling and a working provider-side spend stop. No paid launch occurs in the V2 CLI.

The intended future Harbor agent arguments are `--agent codex --model openai/gpt-6.1-sol --effort high --env modal -k 5 --max-retries 0`. Record the exact agent version and redacted resolved configuration with each group. Retain every physical request, including failed or excluded groups, under controlled access. Keep credentials and model reasoning out of the reviewed exports.

In the pinned Harbor environment, the `receipts` CLI command reads prior job folders in oracle, NOP and model order. It compares the native task checksum and requires valid rewards, observed identity, consistent trial counts, expected options, prices, trace fingerprints and no retries. Replayed actions that differ only by tool-call IDs trigger a duplicate flag. This conservative flag can also catch two genuinely independent identical solutions. Resolve any ambiguity through original provider provenance. A well-formed receipt is insufficient proof of origin. No software flag can replace independent cost, provenance and failure review. The adapter has local Harbor-control coverage and simulated model-receipt coverage. A genuine Modal Codex import has not been tested.

Only **1/5 or 2/5 successes per task** satisfies the specified numerical screen. Keep tasks outside that band as exclusions. A transport error, missing artifact, tool configuration failure or truncation is unscored and prevents accepting the group. Never replace just a failed draw. For each zero, reproduce the exact artifact, trace the first violated rule, demonstrate a minimal failing example, verify the ticket promised the behavior and check that a valid alternative passes. Audit single-case failures especially carefully.

For five independent attempts, illustrative 95% Wilson intervals are about 3.6–62.4% for 1/5 and 11.8–76.9% for 2/5. They assume a fixed task and policy and are conditional on no selection. The screen is a noisy selection rule. Neither result estimates average accuracy across generated tasks after filtering.

## RL metrics and training choices

For a complete group of G = 5 and c successes, estimate pass@k as `1 − C(G−c,k)/C(G,k)`, then average equally over tasks. Report group completion separately. The mixed-group fraction is the fraction of complete groups with `0 < c < G`. With sparse binary rewards, a group of equal outcomes has zero within-group reward variation. A 30% aggregate solve rate could still consist entirely of groups that are always solved or never solved.

An optional development-only sampler weights previously scored versions by `c(G−c)`, proportional to the observed Bernoulli variance at fixed G. For c = 1, 2, 3 or 4 its unnormalized weights are 4, 6, 6 and 4. Retain the complete distribution and a separate exploration stream in a future training experiment, since repeatedly sampling current mixed groups can discard useful easy tasks or newly solvable hard tasks. Validation, confirmation and test outcomes cannot enter this function. No sampler trained a policy in this release.
