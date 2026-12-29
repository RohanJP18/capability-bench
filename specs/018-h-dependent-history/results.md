# H14 verification | 2026-12-28

This page records the first history-mining experiment. The [PC handoff](HANDOFF.md) records the two later qualified workflow tasks and the interrupted agent comparison.

H14 implements five dependent requests, a matched whole-request arm, and a private reviewed score. The evaluation has not reached the real-task pilot or the variance target.

## Tests that ran

- A five-stage fixture passed the actual Docker grader. All five reference checkpoints passed. Each of the four predecessor omissions broke a newly introduced check and its own prior requirement. Replay reproduced the evidence without dispatch.
- The real H12 cron task served as a negative control. Reversing only the Sunday alias caused three old failures and zero range-step failures in both receipts. The H14 dependency rule rejected the pair.
- An offline campaign test used two matched draws per arm. It checked exact parent trees, future-request exclusion, equivalent time and call budgets, alternating arm order, paired evidence and replay. Additional tests reject replay with a different parent and test a six-attempt denominator, the 0.25 maximum and the aggregate 0.20 threshold.
- The stricter H13 replay of the H12 cron and corrected Click groups produced six wins per group and variance 0 for both. Those are historical comparisons.
- The final H11 through H14 focused run passed 495 tests with the Docker and local evidence checks enabled. Ruff lint, formatting, Git diff checks and Spec Kit prerequisites passed.

## Real-source discovery

The ranked scan considered 2,419 historical pair links from 15 pinned projects. The bounded miner produced 2,405 five-stage paths. Under ranking that spreads candidates across different starting commits, 406 paths were reconstructed or rejected and none qualified for physical checking. A separate compact-history search attempted 209 paths and reconstructed five Packaging candidates. A preliminary ranking reconstructed five other Packaging candidates. These scans overlap and the counts do not measure benchmark-wide supply.

Ten distinct candidates entered Docker preparation. The compact group also received a second pass after correcting the grader. Across the three runs the local append-only records retain 36 physical grades. None of the ten candidates qualified. Candidate preparation failed on test collection, failure attribution or an unsuccessful reference. No candidate reached the operator's blind review.

Two genuine grader issues surfaced while testing. The H14 sandbox now loads the checked-out Packaging package before collection rather than accepting a copy from its dependencies. The test bundle now includes support modules such as test strategies imported by the selected tests. The fix uses a distinct runtime identity, so old H11 and H13 records still replay with their original grader. One previously uncollectable Packaging reference now passes 6,633 cases with one skip in both receipts. Its preceding checkpoint still cannot collect. That leaves the candidate unscored. Collection failures from both grader versions were retained.

## Decision

The tests show that the runner carries the agent's own code forward and that the controls distinguish a real dependency from an unrelated historical follow-up. This mining pass did not produce a viable five-stage cohort. Of the ten evaluated candidates, zero passed all entry checks. H14 has zero agent rollouts, zero binary scores and no empirical mean variance. The 0.25 and 0.20 checks used constructed outcomes to verify the arithmetic. Neither test count nor edit footprint establishes difficulty.

The confirmed remaining spend in the shared ledger is $3.241358. No additional model calls were made. The implementation can replay a qualifying cohort once one is frozen. The next sourcing constraint is finding candidates whose historical checkpoints can run applicable, cumulative tests and whose predecessor changes can be isolated. Broad history links and five edits in one file did not reliably supply these properties.

## Reproduction

```sh
export PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
T=tests/full_application_rl/v13/local_generation_v3
H13_LOCAL=1 H11_LOCAL=1 H11_DOCKER=1 H14_DOCKER=1 \
  .venv/bin/python -m pytest -q -p no:cacheprovider -W error "$T"/test_h1{1,2,3,4}*.py
python -m tools.lg3_h14 scan --limit 60
python -m tools.lg3_h14 scan --compact --limit 28
```

Private receipts and candidate trees are under the ignored H14 results directory. The [operator guide](quickstart.md) covers per-stage isolation, evidence review and the roster workflow.
