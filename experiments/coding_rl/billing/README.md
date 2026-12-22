# Historical service credits

This family asks a programmer to repair a Python reconciler. The ledger has two
time axes. A revision's logging tick determines when a query can see it. Its
service dates determine how much credit belongs in the requested window.
The worker accepts one JSON request per line and emits one JSON array of
integer cent totals per line.

## Worked example

Suppose a plan includes the snapshot tick, excludes both upper day bounds,
and gives leftover cents to the earliest days. A credit logged at tick 4
covers days 10 through 12 and is worth 8 cents. Its daily shares are 3, 3, 2.
A query for days 10 and 11 at tick 5 returns 6 cents.

At tick 6 the service team changes the same credit to 5 cents on days 12
and 13. Repeating the query at tick 6 returns **0**. Filtering records to the
window before choosing the latest revision would resurrect the old 6 cents.
The tick 5 answer remains 6. A later zero-cent revision cancels the whole credit.

## Generation and verification

```text
(seed, level) -> design -> public instruction, example, starter and four edits
              -> private policies and histories
four-bit mask -> regenerate fixed worker -> daily allocation -> candidate answers
private histories -> revision index and overlap arithmetic -> expected answers
candidate + expected -> exact ordered comparison -> pass or fail
```

* `generate(seed, level)` in `__init__.py` draws six independent policy bits.
  The bits govern snapshot inclusivity, same-tick sequence order, whether
  service is part of a credit's key, both upper day bounds, and which days
  receive leftover pennies. The instruction states all six choices. Four sites
  are sampled and shuffled. Exactly `level` of them are inverted in the starter,
  for levels 1, 2 and 3. Applying an edit at a correct site introduces a defect.
* `trusted(task, mask)` in `program.py` renders the program again from a fixed
  grammar. Bit zero selects the first edit. Only regenerated code and literal
  snippets are compiled. A changed starter or edit list is rejected. The seed
  selects symbols from closed sets and is never inserted as code. This runner
  provides no isolation for arbitrary source. Submitted source belongs in the
  environment's separate sandbox.
* `verify(task, outputs)` in `grading.py` checks the entire decoded batch.
  It rejects missing, extra or out-of-order answers, floats, booleans and
  strings. For each query the oracle retains one winning revision per account
  credit, then computes overlap by subtracting prefix totals. The independent
  `alternative` discards each row dominated by another visible row and builds
  explicit daily shares. The worker sorts the ledger once and overwrites earlier
  versions before iterating the covered days.
* `audit(task)` checks generation consistency, the public example, every private
  answer against the second implementation, and all 16 masks. One private
  request contains six account-specific queries. Each isolates one policy bit.
  For instance, a one-cent credit spanning four or five days queried only near
  its start distinguishes early and late allocation under either upper bound.
  Other requests cover shuffled revisions, moved intervals, cancellation,
  values above 2**53, repeated queries, empty inputs and mixed histories.
  Treat generated inputs as read-only. Within one batch the empty-query request
  reuses one credit dictionary from the correction history. The worker and
  grader leave inputs unchanged. Serializing each request as JSON also separates
  the objects.
* `mutation_report()` mutates isolated copies of the actual local grader
  functions. A hand-calculated acceptance corpus must pass the original grader
  first. Each reported boolean records whether that corpus detects the altered
  grader. This check requires the local Python source files.

## Costs and limits

Let R be the number of ledger rows, Q the number of queries, K the maximum
number of selected credits for any query, and D the maximum days per credit.
Times assume bounded integer widths and expected constant-time dictionary
access. Space excludes the input and includes returned answers.

| Component | Time per request | Extra space |
| --- | --- | --- |
| Generated worker | O(R log R + Q(R + KD)) | O(R + Q) |
| Oracle and successful verification | O(Q(R + K)) | O(K + Q) |
| Independent reference | O(Q(R² + KD)) worst case | O(R + D + Q) |

Generation takes linear time and space in the generated data plus the cost of
the public example. Each audit evaluates one independent reference and 16 worker
programs with their checks. This exhaustive search is practical with four binary
actions and scales exponentially with more actions. The private suites cap
histories at 19 rows, windows at seven queries per request and service spans at
eight days. At much larger sizes the reference's pairwise comparisons and the
worker's daily loops dominate. Prefix arithmetic avoids that dependence on
duration in the grader.

On Windows 11 with CPython 3.12.16 and an Intel Family 6 Model 198 CPU,
300 sequential seeds from 0 through 299 at level `seed % 3 + 1` covered all
64 policy combinations and all 14 possible nonempty, non-full repair masks.
The following local timings use `perf_counter_ns` around each call, with one
correct mask for the separate worker and verification timings. They exclude
process startup, model inference, persistence and sandbox overhead. Peak memory
was not measured.

| Operation | Mean ms | 95th percentile ms |
| --- | ---: | ---: |
| Generate | 0.136 | 0.200 |
| Audit all masks | 4.153 | 5.355 |
| Execute trusted mask | 0.235 | 0.353 |
| Verify correct batch | 0.049 | 0.065 |

Lineage hashes the versioned family and seed. Reusing a seed across levels
keeps the policy, example, ledger and lineage fixed. Different seeds may use
the same policy or repair pattern. Held-out histories therefore test transfer
within this grammar. A rule-matching strategy can succeed without general
program synthesis. Levels count required edits and make no claim about measured
model difficulty. Finite suites can miss faults outside their coverage.

From the repository root, run
`./.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q tests/test_coding_rl_billing.py`.
