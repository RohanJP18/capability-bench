# Capacity invoice repair

The fictional incident concerns regional service reservations. A late supplier
correction changes the historical projection of capacity. Posted invoices must be
reproducible as of the original receipt time. The worker prices many independent
windows against overlapping, frequently revised reservations.

The exercise tests how an engineer maintains historical visibility, correctly
reverses a replacement and avoids rescanning a busy pool. The generator works
without a network, training data, model client or assessment access. Keep this
directory private to the evaluator. The solver receives the ticket and starter.

## Reproduce

From the checkout root on Windows with the existing Python 3.12 environment,
run the family tests or inspect one generated description.

~~~
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/coding_rl_v2/test_data.py -s --basetemp ("results/coding-rl-v2/testdata-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -B -c "from experiments.coding_rl_v2 import data; print(data.audit(751563553879043609,3,0)); print(data.mutation_report())"
~~~

## Source and data flow

~~~
(seed, level, variant) -> make
    +-- ticket.py ---------------------------------> instruction
    +-- programs.py + prefix.py -> worker sources -> starter, reference, alternative
    +-- verification.py + workload.py -------------> private judge source

Each input line -> worker.solve -> fresh account calendars
    booking rows -> intake.transitions -> posting.adjustments -> usage.Usage.post
    quote rows   -> sorted receipt cutoffs ------------------> usage.Usage.quote
    ordered answers -> JSON Lines -> judge.check -> pass or AssertionError
~~~

The descriptor is plain JSON. The generator in **__init__.py** validates integer
inputs, emits standalone sources and binds the private case seed. Only the grader
uses the private seed for sampling. Its random generator starts fresh on each
call. Generated workers use standard-library modules and no intermediate files.

* Level 1 changes the winner selection in **intake.py**. The low seed bit selects
  a supplier collision or a late low-revision overwrite.
* Level 2 adds an incorrect debit in **posting.py**. Seed bit 1 selects a debit
  using the new quantity or a failure to reverse the original pool on transfer.
* Level 3 introduces a stale cache in **usage.py**. One strategy indexes net
  changes by timestamp and checks only the key count. The other indexes
  intervals and clears saved quotes only when a new span appears. Both miss
  edits to existing keys and rescan too much data on large workloads.
* Variant bit 2 chooses the interval-overlay or endpoint-difference repair and
  the corresponding legacy read path. Bit 1 chooses peak debit or floor rebate.
  Bit 0 chooses the earliest or latest longest episode. For all three bits the
  first choice corresponds to zero. Alternative workers use the other fast
  index and a different event plan.

This bounded design yields 8 policy and algorithm combinations, with 2, 4 and
4 fault configurations per combination at increasing levels. Seeds within a
configuration vary private inputs. Treat the resulting repeated programs as
related instances. Even across held-out combinations, code and domain rules
overlap. These data cannot establish transfer to unrelated software.

## How a quote works

At cutoff 2, a supplier has reserved four units in each of [0,8) and [9,17).
For a burst quote [0,17) against target 3, the area is 64 capacity-minutes.
The peak of four lasts 16 minutes in two runs. Earlier-start tie breaking picks
[0,8). Each run uses one 15-minute block after rounding, so the invoice is two
cents. The result is **[64,4,16,0,8,2]**. A lower revision received at cutoff 3
cannot move that earlier reservation, even if it names a new pool.

The reference sorts bookings by receipt time, preserving file order on ties.
It retains the largest revision per supplier and booking, accepting equal
revisions as later receipts or file positions. A zero-quantity winner remains
in the table. Before answering a quote it drains every visible change, removing
all of a displaced booking from its prior pool and adding its successor. All
same-time edits finish before the first quote at that cutoff. It stores replies
at their original indices.

The alternative first groups booking histories, taking the running maximum by
revision, receipt and position. It materializes both sides of each transition,
then sweeps one pool at a time. All signed changes sort before same-time queries.
The order among those changes is immaterial because addition commutes.

Both repairs collect service boundaries including quote endpoints. They never
allocate one slot per service minute. Negating usage for a floor rebate allows
a maximum query to represent a minimum. The integral and watermark are converted
back to their original signs before reporting.

### Interval overlay

Each node summarizes a contiguous service interval relative to its ancestors.
Its additive offset covers the whole interval, so it shifts the peak and the
integral without changing the shape of the maximizing runs. A partial query
combines the selected children and applies the ancestor offset once. Merging
keeps the larger peak, or joins tied summaries. Tied touching runs use the sum
of their lengths to price one rounded charge in place of two. Storing prefix,
suffix and best runs also catches the longest plateau spanning the split.

### Endpoint differences

A posting adds opposite changes at the two endpoints. Each node stores the net
change and a relative profile assuming zero load on entry. Concatenation adds
the left net change to the right watermark and accounts for its contribution
to area. A range query uses the cumulative change strictly before its left
edge as its baseline. Combining in chronological order matters. At a common
peak, two abutting runs save one block precisely when their unused minutes
total at least 15. The endpoint implementation uses this identity to correct
rounding independently of the overlay code.

## Cost and alternatives

Let B and Q count booking and quote rows, N = B + Q, and M count distinct
pool/time boundaries. M is at most 2N. Let m be the boundary count for a single
pool. The bounds assume average constant-time map operations and bounded-cost
integer arithmetic at the specified input sizes.

| Component | Time | Extra storage and pressure |
|---|---|---|
| Generator | Linear in source bytes plus seed length | Source maps only. Stress cases are generated later. |
| Receipt and calendar planning | O(N log N) worst-case sorting | O(N) records, with more signed events in the alternate plan |
| Either fast index | O(M) build after sorting, O(log m) per posting or quote | O(M) nodes. Python object allocation and repeated merges dominate busy pools. |
| Legacy read paths | Up to O(Q B log B) on repeated invalidation | O(N) on one request. Scanning all current entries is costly even if the peak stays the same. |
| Small independent replay | O(Q (B + 1)²) worst case | O(B + Q). Recomputes each winner set, then checks all contributing intervals per elementary span. |
| Tiled verifier | O(N log N) sorting, O(√m) per posting, O(√m + r) per quote | O(N). The quote can touch r = O(m) peak runs on a heavily fragmented calendar. |
| Descriptor audit | Up to eight residual programs times 21 small requests, including a direct pricing check per answer | Stores all answers and mask failures. Compiled trusted worker functions have a 128-entry bound. |

Widths are true minute differences. Values above 2^53 must retain integer
precision. A minute-by-minute ledger is infeasible at a horizon of 10^12.
An ordinary running sum alone loses the maximal episodes needed for charges.
The tiled grader instead stores explicit optimal runs per block. Whole blocks
carry offsets, and boundary blocks are recomputed directly. This favors an
independent and inspectable check over a third highly optimized tree.

## Acceptance evidence

**Functional checks.** The private batch includes 14 constructed histories and
seven seeded histories. At most 160 combined rows select direct replay. Larger
cases use tiled replay. The audit also compares tiled replay and the alternate
worker against direct replay on every small history. The CLI harness checks
JSON framing and I/O separately. The private checker requires exactly six
integer fields per quote, including the correct run witness and cents. A boolean
or float never substitutes for an integer.

**Attribution.** A mask bit leaves one defect in place. Mask zero must pass,
and every nonzero mask must fail. Each singleton must fail on a case where all
other singletons pass. The interaction check requires that all singletons
and the joint starter deviate on one scalar of the same quote, and that the
joint delta differs from the sum of the individual deltas. For seed
751563553879043609, level 3, variant 0, zero-based cases 3, 4 and 5 isolate
the supplier collision, missed transfer reversal and stale endpoint cache.
Case 6, quote 1 gives 448 capacity-minutes when clean, 0, 496 and 48 with the
individual faults, and 48 together. The cache masks the earlier mistakes.
The tests rerun all eight program combinations using ordinary worker imports.

**Grader mutations.** The 13 source mutations weaken field checks and shape
checks or corrupt receipt visibility, revision priority, supplier identity,
tie choice, per-run rounding or the large-case reversal. The suite checks each
mutant on correct and incorrect replies. The untouched verifier must agree
with the fixtures first. All 13 were detected for this seed.

**Stress.** The first request contains 39,999 bookings and 26,666 quotes with
wide windows and skewed pool traffic. The second combines 4,096 disjoint runs
with 900 full-coverage revisions and 900 quotes. Together they took 3,483,429
bytes of compact ASCII input and 2,595,613 bytes of output with LF line endings.
For the seed above, one local test on Windows 11 with CPython 3.12.16 and an
Intel Core Ultra 5 225F measured 3.711 seconds for the reference and 3.996
seconds for the alternative. These are elapsed single-process worker times
including startup and pipes, excluding input construction and checking.
Both outputs matched and passed tiled verification. The 28 family tests took
22.23 seconds. A separate in-process run of 64 consecutive level-3 descriptors,
cycling all eight variants, averaged 20 ms per audit. Peak memory was unmeasured.
Local timings are sensitive to machine load. They do not establish container
timings, solver difficulty or live qualification.
