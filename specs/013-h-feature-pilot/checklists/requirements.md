# H9 review checklist

[Spec](../spec.md) · [Tasks](../tasks.md) · [Protocol](../contracts/protocol.md)

## Design coverage

- [x] The [five sprints](../spec.md#functional-requirements-and-sprint-exits) specify outputs, acceptance criteria and failure responses.
- [x] Every requirement FR-901 to FR-909 maps to test-first work, and every SC-901 to SC-906 has an evidence source.
- [x] The [screen](../research.md) distinguishes leads, working tasks and measured difficulty.
- [x] The [interaction table](../contracts/protocol.md#proof-of-interaction) requires a shared observable effect and protected regressions.
- [x] Automatic selection has a defined seed, quotas, search cap, lineage closure and no outcome-driven refill.
- [x] The decision rules distinguish an invalid edition, incomplete trial, measured miss and full pass.
- [x] The same solve count can pass or miss depending on individual outcomes. Boundary cases are included.
- [x] The pilot is separate from H8, protected sources, release criteria and production limits.

## Evidence required before claiming success

- [ ] SC-901. Two clean builds agree. Retain manifests, all exclusions and a zero manual-edit audit.
- [ ] SC-902. Verify ten distinct lineages, at least five families, challenge coverage and exposure closure.
- [ ] SC-903. Verify all public obligations, passing controls, interaction tests, blind solutions and fairness audits.
- [ ] SC-904. Show three scorable draws per task and ten individual passes, including reviews for zero-solve tasks.
- [ ] SC-905. Verify 6 to 12 solves, median 480 to 900 seconds and all clocks on the locked 30 draws.
- [ ] SC-906. Rebuild the decision from retained records without new dispatch. Reconcile all costs, tests and exclusions.

Keep these six evidence boxes open until actual trial records support them.
