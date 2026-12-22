# Preregistered analysis of held-out line repairs

19 December 2026. This analysis was specified and tested on fabricated tables before
the analyst inspected any evaluation outcomes. Freeze this file and `paired.py` with
the study protocol before test inference. Keep development, V2.1 diagnostics and
held-out evaluation separate.

## Question and estimand

Does supervised fine-tuning on validated synthetic repairs increase single-draw
resolution on unseen implementations relative to equal-budget fine-tuning on
public Django edits? The primary contrast is **ours minus public in pass@1**.
Positive values favor synthetic training. Report the direction, magnitude,
uncertainty and exclusions even if the estimate is negative or inconclusive.

The five descriptive pass@1 contrasts are ours minus base, public minus base,
uniform minus ours, adaptive minus uniform and adaptive minus base. The fourth
asks whether adaptive task selection helps relative to uniform selection.
No additional hypothesis tests or best-seed selection. Report pass@5 by arm as
a secondary measure of success with five attempts.

## Input and checks

```text
frozen manifest + SQLite results -> verified single-split rows -> paired.report(rows)
    -> complete task blocks -> repository means -> paired differences and uncertainty
    -> all recorded draws  -> coverage rates and missing-outcome bounds
```

The caller must match the full task and repository inventory, seeds, policy
checkpoints and decoding configuration to the frozen manifest. Verify physical
generation against provenance and retain exclusion reasons in the ledger. An
entirely absent task or a cached answer given a fresh trace ID cannot be detected
from the rows alone.

Each row has a nonempty string task `id`, `repo`, `arm` and unique physical
`trace_id`, integer `seed` and `draw`, and explicit `reward`. Use 1 for resolution,
0 for a scored failure including a malformed completed edit, and null for
infrastructure failure or truncation. One task belongs to exactly one repository.
Require draws 0 through 4 for each task and checkpoint. The fixed base has seed 0.
Public, ours, uniform and adaptive each use the same three training seeds.
The resulting 65 slots per task must each appear exactly once. Reject incomplete
or duplicate grids before estimation. Never fill in an absent row with a failure.

## Aggregation and missingness

For point estimates, a task qualifies only if **all 65 rewards** are observed.
This gives all comparisons the same paired tasks. Show attempted, valid and
invalid counts and rates by arm on the original grid, plus complete task counts
by repository. A repository with no complete task contributes only to coverage
and bounds. If no complete task remains, point estimates and inference are null.

1. For each task and checkpoint, pass@1 is successes divided by five. Pass@5
   is one if any of the five attempts succeeds, zero otherwise.
2. Average over training seeds, then tasks within a repository, then repositories
   with equal weight. Use the base checkpoint once. Each seed-specific contrast
   matches the two training seeds by ID or compares with that same fixed base.
3. Subtract within repository, then average differences. Report fractions in JSON.
   Multiply a difference by 100 for percentage points.

For example, suppose two tasks in one repository have pass@1 differences 0 and
1, and the sole task in another has difference 0.2. The first repository's mean
is 0.5, so the paired estimate is (0.5 + 0.2) / 2 = 0.35, or 35 percentage points.
This example uses fabricated inputs.

Compute separate worst-case pass@1 bounds over **all** repositories and tasks.
Keep every observed reward fixed, including draws on excluded tasks. Replace
only null rewards by zero for each lower bound and one for each upper bound.
For X minus Y report [lower(X) − upper(Y), upper(X) − lower(Y)]. These bounds
describe missing-data sensitivity on the original population. The complete-task
estimate can lie outside them because exclusion changes which tasks contribute.
Differential truncation can bias the complete-task estimate.

## Primary uncertainty and interpretation

Use the vector of complete-repository differences in sorted repository order.
For at least two repositories, sample that many whole repositories with
replacement 10,000 times using Python 3.12 `Random(20261219).choices`. Report
the 250th and 9,750th ordered replicate means as the 95% percentile interval.
For 1 through 16 repositories enumerate all sign assignments to paired repository
differences. The two-sided p-value is the fraction with absolute mean at least
as large as observed, counting ties exactly. Outside that range report null.

The sign-flip reference assumes independent, sign-exchangeable repository
differences under the null. Its enumeration is exact conditional on that assumption.
Training policies share data and checkpoints, and these synthetic repositories
were selected by design. The test cannot establish those assumptions. Eight
repositories allow just 256 sign assignments, and percentile intervals may
undercover. Treat uncertainty as conditional on the trained models, sampled
draws and task design. The training seeds and repeated draws supply no extra
independent repositories. Findings are limited to localized line repairs under
the frozen protocol. They do not establish transfer to unrestricted software work.

## Computational cost

For N rows, R repositories and B = 10,000 replicates, indexing and aggregation
take expected O(N + R log R) time with hash tables and sorted repository names.
Bootstrap time is O(BR + B log B). Enumeration adds O(R 2^R) only through
16 repositories. Auxiliary space is O(N + B + R). This assumes bounded identifier
and integer widths. Exact rational arithmetic avoids floating-point tie errors.
At larger scales the full trace index grows with N and enumeration grows fastest
near its cap. Resampling whole repository differences preserves the pairing
without copying the raw attempts into every replicate.
