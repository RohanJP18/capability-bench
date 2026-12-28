# Method decisions

- [FeatureBench, ICLR 2026](https://proceedings.iclr.cc/paper_files/paper/2026/file/25203d1cc8c58381eab578f4fcf9c4f8-Paper-Conference.pdf) motivates test-linked extraction of an entire feature. Prefer small proven connected histories over arbitrary large diffs.
- [SWE-Milestone, ICML 2026](https://proceedings.mlr.press/v306/deng26d.html) motivates retaining an agent's own prior implementation. Compare a single full ticket to cumulative prompts and keep effort comparable.
- [SWE-fficiency, ICML 2026](https://proceedings.mlr.press/v306/ma26l.html) motivates starting from a measured workload and evaluating semantics alongside speed. Functional starter success is permissible for optimization.
- [H6 evidence](../010-h-difficulty/results.md) motivates separating historical depth from solver difficulty. [Filelock](../010-h-difficulty/native-results.md) illustrates why an undisclosed promise and unstable startup cannot serve as a qualification.

No reported literature score is used as our expected solve rate. The proposed thresholds are H7 study choices.

## Longer chains after the original freeze

The [Multi-step SWE preprint](https://arxiv.org/abs/2611.07166) studies dependent engineering requests on a persistent codebase. This H7 follow-up uses the pre-existing carry-forward executor and stage-specific cumulative graders. We test a local hypothesis about grouping requirements. No result from the paper supplies a target or a measurement in this study.

Measure an edge from requirement i to later requirement j when the final omission of i fails the independent interaction check for j in both verified control passes. Count nodes on the longest path. This measures sensitivity of the witnesses to an omission. A check may reassert a past result directly, so an edge alone cannot establish reasoning complexity. In particular, a passing early-stage check cannot prove that a shortcut fails later.

Use the existing five-milestone attrs feature for a prospective matched comparison. Coalesce only consecutive requests, retaining all their text, the same starter and the same final grading suite. A boundary uses the existing control-verified grader for its last original requirement. Contract edges across groups and drop internal links. Freeze one four-stage grouping of measured depth three and one of depth four. Choose the lexicographically first eligible sequence of cut points at each depth, independent of outcomes. Use one fresh C trial for each, under the original 1,800 second total budget. Neither transcript may initialize the other. Exclude from calibration, pairing with earlier draws, family counts and held-out statements. The intervention varies information timing, so a difference cannot uniquely identify a causal effect of depth. Report exact group boundaries, first failed stage, later recovery, regressions and elapsed time. A new reference-checkpoint treatment would require separate fresh draws. No such result is inferred from offline omission controls.
