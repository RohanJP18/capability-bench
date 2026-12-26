# Historical repair follow-up | December 26, 2026

[Runtime and commands](native-runtime.md) | [Original diagnostic ticket](wrapper-diagnostic.md) | [Aggregate evidence](native-results.json) | [H6 trial](results.md)

**The new Filelock task took a median of 8 minutes 47 seconds. All five submissions fixed the 24 consistent failures in the starter. Each introduced a regression when a write request and a cancelled close overlapped.** These five fresh attempts have a separate diagnostic denominator. They cannot enter the original 50 attempts.

## What the agent saw

Four source files implement ownership of reader and writer locks. Several wrappers can share one backend. Closing a wrapper must release only the levels held through it while other wrappers can continue accessing their locks. The task combines task ownership, cancellation, closing, error propagation and simultaneous synchronous access. It came from a real historical Filelock repair. The [public request](wrapper-diagnostic.md) specifies both implementations, allowed paths and the 20-minute budget.

| Attempt | Time | Upstream checks passed | Failures on a second grade |
| --- | ---: | ---: | ---: |
| 1 | 7m 36s | 281 / 282 | 1 |
| 2 | 10m 24s | 280 / 282 | 2 |
| 3 | 8m 47s | 281 / 282 | 1 |
| 4 | 8m 09s | 281 / 282 | 1 |
| 5 | 9m 27s | 281 / 282 | 1 |

Both independent runs of the known fix passed all 282 checks. The original broken tree failed 24 and 25 tests. A race on the soft backend accounts for the difference. Two fresh grades of each submission produced the same failure sets. The common regression was different from the unstable starter test. One agent also failed to surface an acquire error during cancellation.

The measured solve count is **0/5**. The prior H6 pilot had 5/5 on each advanced task. These measurements have different tasks and conditions. They establish neither a confirmed improvement nor success on the target of one or two solves in five for each advanced task.

## What the original ticket left unclear

The ticket required pending operations to settle. It left open whether a previously accepted write could be refused. The native test requires successful completion for that operation. The first request already waited on another writer, the user closed the wrapper, then cancelled the close. When the writer let go, each submission raised a closed-database error on the earlier request. The unmodified starter already handled that scenario.

### Clarification for review only

> A write request that is already waiting in the backend when closing begins must be allowed to finish. If closing is cancelled, finish that request, release its hold as part of shutdown, and then deliver cancellation to the caller of close. A new request arriving after closing begins must still be refused. A separate writer must be able to acquire the lock afterwards.

This wording was written after inspecting submissions. It has no measured scores. The historical result is unchanged. Do not treat these five failures as evidence of calibrated difficulty. This task also lacks a stable starter failure set and requires independent checks and an alternate solution before any new admission. The reporting code compares successful and failing tests across both controls, identifies common regressions and flags them for review without changing grades.

## Recovery work

The previous investigation found missing build metadata and plugins. A wheel on the import path alone was insufficient because V12 disables automatic plugin loading. In one HTTPcore case eight synchronous tests passed while eight async cases were skipped. With its registered plugins the suite ran all 24 parameterized tests. Two hyper-h2 fixes passed 406 and 407 checks respectively. Filelock's older test runner could not provide a required exception group API. The new discovery runner pins a compatible version. No project build script or historical solver submission runs on the host.

| Separate discovery screens | Changes | Reference passed | Starter reproduced a defect | Recorded runs | Full interaction proof |
| --- | ---: | ---: | ---: | ---: | ---: |
| Three registered projects | 34 | 23 | 18 | 110 | 0 |
| Paired modules, whole files and exact functions | 11 | 8 | 8 | 52 | 0 |

The 34 cases include 27 from Filelock, five from HTTPcore and two from hyper-h2. Running the queue with three workers took 1,147 seconds and used 3,305,472 bytes for its SQLite database. The single-worker replay reused the 34 saved records. Both screens reproduced all decisions in index order. Some incomplete repairs passed, others introduced unrelated failures, and several could not execute. In the six-file HTTPcore example one incomplete combination passed the tests. That evidence cannot support a claim that all three pairs are necessary.

A separate exploratory check tried five HTTPcore collections that needed compiled test dependencies. The temporary workspace could not load native extensions. A separate Linux ARM64 fixture image used the V12 base, verified wheels and the same offline restrictions. Index 1511 recovered 16 checks and two isolated effects. At 1552 both endpoints passed. The reference failed at 1470. The other two lacked further proxy test dependencies. The [data](native-results.json) record this extra diagnostic independently of the original 45 observations. This image did not grade solver attempts.

## Independent discovery checks

Separate code reviews nominated 15 changes. Thirteen reproduced identical native pass and failure sets on two fresh pairs across eight projects. Eight of those changes overlap the 11-case interaction search. Filelock 4419 had the additional failure described above. Build 1397 could not collect its suite. Do not add these counts to the previous screens or interpret the 13 as qualified benchmark tasks.

The two passes covered problems such as one-shot set operands, calendar transitions, cyclic dependency groups and streaming cleanup. The public evidence contains counts and identities. Test bodies, failure names, submitted code and raw event logs remain in the local study directory. The combined evidence check reconciled 237 distinct physical test executions. This includes 110 and 52 from the two screens, 52 from the 13 repeatable pairs, nine from the extra fixture study and 14 from the Filelock controls and grades. The 14 include two runs of each control and ten grades for five separate agent attempts.

## Verification

The full V13 run while the discovery containers were active recorded 1,743 passes, 47 skips, five disk admission failures and three setup errors from an inconclusive cache timing comparison. The two affected sets were rerun without changing thresholds. All five capacity-dependent tests passed with two GiB of temporary scratch in a separate offline guest containing the repository's fixture files. All 36 timing and follow-up tests passed in isolation. Some overlap the full run. There is no single all-green suite count for this pass. Earlier guest setup attempts omitted Git or the fixture specifications and were discarded as incomplete test environments.

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13/local_generation_v3/test_h6_{efficiency,native}.py
git diff --cached --check
git diff --cached --name-only -- '*.py' | xargs .venv/bin/ruff check
git diff --cached --name-only -- '*.py' | xargs .venv/bin/ruff format --check
```

SC-005 remains open. The generator has demonstrated longer work on a real project. This discovery case does not establish the required solve rate across four independently verified repairs. There is still no confirmed solver efficiency failure. No registered seats were replaced, no official time limit or workload was changed, and no production decision was issued.
