# Gateway lease broker

This family generates a repair ticket and a standalone Python application. During
a rolling deployment the broker must admit a batch of lease changes as a unit,
account for old resources draining in the background, and keep enough capacity
to recover from any one zone failure. A rejected change must include a real
overload witness. Different gateways and outage scenarios can be equally valid.

## What ships

```text
(seed, level, variant)
       |
       +-- make --> ticket + starter -----------------> editable application
       |               |
       |               +-- clean reference + alternative --> offline controls
       |               +-- workloads + validator --------> private judge.py
       |
       +-- audit --> exhaustive replay vs generated workers and judge
                  -> failed case indices for every residual defect mask
```

Only the ticket and starter belong in front of an agent. The host-side audit
loads trusted generated sources in isolated module dictionaries. It must never
be used to execute agent submissions.

[Generation](__init__.py) reads the app sources on demand. The seed selects
a CPU takeover rate from 100% through 200%, whether same-primary refreshes drain,
one fault per selected stage, and the private workload. Changing level retains
the same policy, clean code and cases. A single generation site must match each
transformation. The three variant bits select actual algorithms.

| Bit | Zero | One | Tradeoff |
|---|---|---|---|
| 1 | [Deadline heap](app/timers.py) | [Bisect into observed ticks](app/buckets.py) | The heap works online. The buckets exploit a complete log and avoid repeated pops. |
| 2 | [Lazy maxima](app/heap.py) | [Sparse tournaments](app/tree.py) | Heaps retain stale entries. Tournaments spend more memory on paths but support predictable point updates. |
| 4 | [Net undo journal](app/journal.py) | [Destination groups](app/grouped.py) | The journal applies a whole patch. Sorted groups can stop writing at the first conflict and restore prior values. |

These eight combinations share components. Distinct seeds and held-out
combinations alone do not establish generalization to unrelated software.

## Accounting and correctness

[worker.py](app/worker.py) expires prior drains first. [routing.py](app/routing.py)
combines the changes to each ledger row before checking any gateway.
[drain.py](app/drain.py) decides when each old primary can release its resources.
A new drain enters the release queue only after admission.

For each destination and resource, store direct usage and one reserve sum per
source zone. Direct usage includes active primaries and drains. Each reserve
contains every lease that would activate on that destination in that outage.
Round standby CPU up per lease before summing. Since outages are mutually
exclusive, compare direct load plus the largest reserve to the inclusive cap.
CPU and RAM can have different worst zones. Every unmodified destination was
safe before the patch, and expirations can only decrease direct load. This
justifies checking only touched gateways.

For example, with a six-unit RAM limit, two leases needing four and three
units of standby RAM exceed capacity if they share a source zone. Moving
one primary to a different zone cuts the peak to four. If two RAM units
are still draining on that spare, it exactly fits.

[The alternative](app/alternative.py) keeps tentative changes outside the
ledger. It tests amended rows directly and finds the largest unaffected
row by temporarily removing amended rows from each relevant heap. It
commits only on acceptance. This handles rejection without undoing
speculative writes.

[The judge](validator.py) replays the claimed history. Rejection requires
an actual surviving gateway, a legal scenario, integer coordinates and a
strictly exceeded cap on the tentative state. Acceptance records a direct
load snapshot at each changed destination. For every interval during which
a backup sum stays constant, a range maximum tree checks the highest direct
usage in each dimension. Between snapshots, expirations only decrease usage.
An incorrect first acceptance violates a direct limit or an interval check.
An incorrect first rejection has no truthful witness. This lets the grader
verify all decisions without requiring one particular answer sequence.

## Auditing the faults

[The small oracle](oracle.py) copies live leases, tries the whole patch and
enumerates all surviving gateways in every outage plus normal operation.
It yields the complete set of allowed proofs per decision. [The audit](checks.py)
compares the reference, alternative and every partially repaired worker
with that oracle and cross-checks the private judge. Mask bit `j` means
defect `j` remains. A singleton witness must fail its own singleton mask and
pass every other singleton mask. A coupled witness fails the full mask and
passes **all** proper subsets on the very same input. Case indices start at
zero. Level one has no interaction by definition.

For development seed `172106467968617484`, level 3, variant 0, the takeover
rate is 138% and same-primary refreshes release immediately.

| Component | Defect | Isolated case |
|---|---|---|
| Routing | A move retains old standby demand when the spare stays the same. | 1 |
| Retirement | A replacement uses the new lease's lag for the old drain. | 4 |
| Admission | Undo leaves primary changes on gateways other than the one reporting the conflict. | 8 |

In [case 3](workloads.py) a final two-unit probe should fit gateway 0's
four-unit RAM budget. Each defect contributes one stale unit to this
same outage scenario. Any pair still fits. Together the three defects
cause a false rejection. The same construction at depth two omits the
failed write and uses a smaller limit.

`mutation_report(seed=...)` recompiles altered grader source. Fixtures
include malformed answers, false acceptances, alternative valid proofs
and incorrect proofs. The reported boolean for each mutation means that
a fixture actually changed classification. At the selected seed all ten
mutations were detected. A particular policy may make a mutation equivalent,
for instance rounding down when the multiplier is exactly one.

## Cost and evidence

Let G be gateways, T transactions, E total edits, B the largest edit batch,
Z the number of distinct zones, U one plus the largest zone label and K
distinct destination-zone rows touched. The following bounds assume expected
constant-time dictionary operations and bounded integer arithmetic.
Storage includes the input and output. Logarithms use a minimum argument of two.

| Component | Total time per request | Space |
|---|---|---|
| Heap worker and alternative | O(G + T + E log E) amortized | O(G + T + E) |
| Optional variants | Add O(E log T) for buckets, O(E log U) for tournaments and O(E log B) for grouping | Add O(K log U) for tournaments |
| Independent judge | O(G + T + E log E) | O(G + T + E) |
| Small oracle | O(E + T G (Z + 1) (E + 1)) upper bound | O(G + E + T G (Z + 1)) including witness sets |

Each stale heap entry is discarded at most once. Masking a current row
in the alternative costs at most one reinsertion per changed row per
query, even when historical entries have the same value. The audit repeats
fast checks for each of at most eight masks. Exhaustive replay is confined
to small cases. [Stress requests](workloads.py) emphasize high fan-in and
mixed multi-edit transactions. The practical bottlenecks are heap churn,
sparse tree allocation and JSON transport.

On one local Windows 11 Python 3.12.16 run of the selected seed, the two
stress requests contained 109,500 transactions and 165,541 edits in
4,391,154 bytes of compact JSON Lines. Both implementations accepted
64,246 transactions. In-memory solve and check took 0.927 s and 0.663 s
for the reference, 0.734 s and 0.522 s for the alternative. Outputs took
721,042 and 744,656 compact bytes respectively. These single-run timings
exclude worker launch, serialization and container overhead. Peak memory
was unmeasured. The implementations also disagreed on witness choice for
eight of seventeen small requests, with both answers verified. These
controls measure functional agreement and resource use. They establish
no empirical model difficulty.

Run [the family tests](../../../tests/coding_rl_v2/test_systems.py) with
the repository's Python 3.12 environment. Set `--basetemp` to a fresh,
unused subdirectory under `results/coding-rl-v2`.
