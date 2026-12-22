# Mirror rack repair

The assignment is to repair a Python scheduling worker. Its interface is one JSON
request and one JSON answer per line. Each request has 1–5 slots and 0–6 jobs.
A job `[release, last, duration, home]` occupies one slot for 1–3 consecutive
ticks, entirely inside the inclusive interval from `release` to `last` (ticks
0–7). The job may use its home or the reflected slot `slots - 1 - home`.
Each slot can hold one job per tick. The worker returns integer `[start, slot]`
pairs in input order, `[]` for no jobs, or `null` for an impossible request.

For example, consider the request below.

```json
{"slots":3,"jobs":[[1,2,2,0],[1,1,1,0],[2,2,1,2]]}
```

The answer `[[1,0],[1,2],[2,2]]` keeps the first job in slot 0 for ticks 1
and 2. The other jobs can reuse slot 2 on consecutive ticks. Reflecting all
slots gives another accepted answer, `[[1,2],[1,0],[2,0]]`. Putting the third
job in slot 0 in the original schedule causes a collision at tick 2.

## What the agent sees

```text
generate(seed, level) ─┬─ public → instruction, worker, worked example, four edits
                       └─ private → requests, seed, level, lineage
edit mask → trusted template → solve each request → verify → one pass or fail
                                                   ├─ plan → tick-by-tick replay
                                                   └─ null → feasibility search
```

`instances.py` builds twelve requests using separate deterministic random
streams for examples, hidden requests and worker variants. Levels 1–3 change
the number of repairs needed. Holding the seed fixed preserves the request
suite. The lineage digest sorts cases and jobs and normalizes reflected home
aliases so these changes stay in one group. Common boundary controls recur
across suites. Lineage does not guarantee independent programming concepts.

`starter.py` varies identifiers, expression forms, fault directions and edit
order. Bit *i* selects replacement *i*. Four distinct assignments control
release, latest start, reflection and occupied interval length. Each assignment
has a correct and an incorrect version. A suggestion on a healthy line is a
decoy. A single exact-fit job catches either release shift and an overly tight
deadline. An overlong job catches a loose deadline. Simultaneous jobs at one
home expose an incorrect reflection or short reservation. Adjacent jobs in one
slot expose a long reservation. A flexible job followed by two tight ones
requires backtracking. Five larger randomized requests exercise combinations.

`trusted(task, mask)` checks the submitted starter and edits against an
immutable variant and compiles only the locally regenerated template.
The worker solves by depth-first backtracking with fresh occupied sets.
The host expects generator-owned requests and a four-bit action. Arbitrary
source belongs in the separate sandbox interface. The bounded caches retain
256 variants, 256 compiled functions and 2,048 deterministic search results.

## Correctness and costs

`grader.py` explores one job per breadth-first layer, tightest windows first.
A bit represents one slot at one tick. At the same depth, two schedules with
the same occupied bits have exactly the same remaining jobs and legal
extensions. Retaining one witness per occupancy preserves feasibility.
An empty layer proves impossibility. Concrete answers bypass this search.
The verifier checks types, bounds and reflection, then replays every occupied
tick in a set. This accepts alternate plans and rejects partial suites.

`checks.py` independently enumerates every combination of starts and slots for
six tiny requests. It uses distance from the rack center and pairwise interval
intersection. The audit compares each search result with this truth set,
checks other valid answers, replays the example and full reference, and tests
the repair, unchanged worker, missing answer and false impossibility claim.
`mutation_report()` first checks hand-labelled fixtures against the real grader.
It then compiles one change at a time to the local replay function in an
isolated namespace. A changed verdict on a fixture kills that mutation.

Let *C* count requests, *n* jobs per request, *W* slots, *H* ticks, *D* maximum
duration, *B* maximum candidate placements per job and *F* the widest search
layer. Bounds below assume ordinary hash-table costs and the current at-most
40-bit occupancy. Except for generation, costs are per request.

| Component | Time bound | Auxiliary space | Main constraint |
| --- | --- | --- | --- |
| Generate and normalize lineage | O(C n log n + C n log C) | O(C n) | Sorting and encoding |
| Worker backtracking | O(n D Bⁿ) for B ≥ 2 | O(n² D) | Branching and set copies |
| Feasibility search | O(n log n + n(W + H) + n² F B) | O(n F + B) | Witness copies and frontier width |
| Concrete replay | O(n D) | O(n D) | Occupied ticks |
| Tiny truth | O((W H)ⁿ n²) | O(W H + n V) for V valid plans | Cartesian product |

For zero or one candidate per job the worker follows at most one path,
with O(n² D) time. The search width can still grow exponentially. The
generator limits the largest tiny product to 729 candidate schedules.
Expanding the horizon or job count calls for profiling the search frontier
and keeping exhaustive checks on small cases.

## Local checks

Run from the repository root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/test_coding_rl_rack.py
.\.venv\Scripts\python.exe -B -c "from experiments.coding_rl import rack; print(rack.mutation_report())"
```

The local run passed 22 tests, including all 16 standalone worker variants on
one seed. Nine of nine replay mutations were killed. Their names were
`release`, `deadline`, `mirror`, `overlap`, `boolean_time`, `missing_job`,
`false_null`, `reject_impossible` and `oracle_only`.

An additional local sweep used development indices 0–99 at each level.
The 300 audits compared 1,800 tiny cases and accepted 2,395 alternative plans,
including repeated controls. Only the intended subset passed on each task
across 4,800 executions. A separate exhaustive check covered all 504 ordered
two-job requests with 1–3 slots, ticks 0–1 and durations 1–2. All 14,112
candidate schedules and 504 null verdicts agreed with the independent truth.

The development sweep on Windows, Intel Family 6 Model 198, Python 3.12.16,
timed each call with `perf_counter_ns`. Median build and audit times were
0.137 and 1.070 ms. Across masks 0–15 after each audit, median trusted execution
and verification times were 0.200 and 0.004 ms. Wrong answers often fail on
the first request and the sweep reuses caches. Memory, sandbox startup and live
model performance were unmeasured. These are bounded repair tasks. Repeated
templates and surface cues may let a policy learn simple rules, and edit
count alone provides no evidence of empirical difficulty.
