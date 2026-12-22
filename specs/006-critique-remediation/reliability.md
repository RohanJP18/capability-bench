# V11 local journal resilience

## Protocol

F35, F39 and F42 ask how deadlines, interrupted work and load affect reliability. This development test runs on one Windows host. It exercises real SQLite WAL transactions with synchronous FULL and spawned Python processes. Service work is synthetic. There is no Docker execution, GPU inference, model training, paid call or network request. Earlier runs and their journal implementation remain untouched.

Use a fresh directory for each invocation. Run 6,750 synthetic jobs per width in order 1, 2, 4. For job index i starting at zero, the service requests 40 ms sleep on multiples of 50, 6 ms on other multiples of 10 and 1 ms otherwise. Each width sees 135 long jobs, 540 intermediate jobs and 6,075 short jobs. Seed labels 17, 29 and 43 cycle independently of this pattern. Each appears 2,250 times per width. They are labels for accounting checks only. Clock readings, process scheduling and completion order will vary.

Local smoke objectives are zero lost or duplicate commits, p99 under 100 ms for commit and under 1 s from admission through commit in each sweep. A nonresponding worker gets 100 ms to reply plus up to 4 s for teardown. No child may survive. These diagnostic thresholds detect stalls and integrity errors. They carry no service-level guarantee. The process exits unsuccessfully on any missed objective. A partial run without a report is incomplete.

## Components and limits

```text
lazy deterministic jobs → queue in SQLite → ready deque (2W)
                                                ↓
single writer → take, start → up to W local service futures
     ↑                                          ↓
     └──────── completed replies, no worker DB writes
     ↓
grade → commit → export times → reopen → audit every row and receipt
```

In `experiments/full_application_rl/v11/loadcheck.py`, `measure(out, workers, count)` takes a fresh destination per width. It admits a job only when there is room. Backpressure counts refill cycles that hit the ready cap while more jobs remained. The writer stops dispatching at W outstanding futures, including completed replies waiting to be persisted. That cap keeps a slow writer from accumulating unbounded responses. The active limit measures outstanding work, which can exceed the number of threads running at an instant. Neither active nor ready jobs can silently drop from the census. All load jobs get exactly one attempt.

With W workers and N small fixed-size jobs, active work uses O(W) memory. The journal and timing export grow with N. Exact nearest-rank percentiles retain six O(N) series and require O(N log N) comparisons, acceptable here with N capped at 20,000 per width. An unbounded service would need a histogram or streaming quantile estimator. Each job requires five SQLite transactions for enqueue, lease, start, grade and commit. The serialized WAL writer, syncs, checkpoints and service tails limit throughput. Adding workers helps only while there is idle time to fill. A second writer would still serialize on SQLite's write lock. The post-run audit performs indexed identity and receipt checks for every job plus integrity and foreign key checks.

`FencedJournal` is an opt-in subclass for new local work. In the frozen `Journal`, `fail` deliberately bypasses the lease-liveness test, so an expired worker could report an error before reaping. The override checks liveness under the writer lock. `recover(name, cfg, limit=1)` checks canonical config, limit, count, attempt digests, failure history and the current attempt. It finalizes valid graded work, leaves live work alone and marks an expired lease failed within one transaction. It never takes a new lease. For example, after a disconnect between grade and commit, recovery verifies the stored seal, commits the original attempt and returns `committed`. Repeating the call returns that same state. With no seal and an expired active attempt, the default one-attempt limit yields `dead` and no result.

Recovery targets a single known job. There is no index on `attempts.name` in the frozen schema, so that lookup can scan A attempts despite at most three valid rows per job. Repeating it across J jobs can cost O(JA). The load audit avoids this by using primary-key lookups. A future bulk recovery should use a grouped scan or reviewed index. Receipts detect accidental drift. They do not authenticate a malicious writer. There is no change to the frozen calibration runner or authorization for retrying its draws.

## Incident runbook

1. **Contain.** On a failed integrity check, mismatched digest, duplicate current attempt or surviving child, stop admissions. Preserve the run directory and note timestamps, versions and affected job IDs. Do not remove a WAL or edit a state by hand. Use a consistent backup of the quiescent database for investigation. Treat infrastructure errors as missing outcomes.
2. **Classify.** For an EOF or timeout, record the attempt and verify the child is gone. For an unavailable database or full disk, halt writes and restore capacity before opening the backup. Never repeat a remote action on the assumption that loss of a reply canceled work. If the local writer stalls, inspect p99 grade, commit and writer-wait time and the ready cap before adding workers.
3. **Reconcile.** Compare the manifest, versions, job counts and attempt IDs. Check SQLite integrity and foreign keys. Quarantine disagreement. In an approved new local run, leave a live lease alone, fence expired workers and finalize a verified grade. A dead job stays dead. Only the synthetic fault rehearsal allows a second lease on selected retryable jobs. After the page-limit error the original payload remains available in memory, so only its storage operation repeats.
4. **Validate.** Recheck every receipt, reconcile issued and terminal counts, preserve missingness by seed and verify that retries do not inflate the logical count. Repeat smoke checks in a new directory. A test failure, missing report or surviving worker blocks a successful disposition. Keep incident evidence separate from evaluation and respect the original study's recovery policy.

## Measurements

The [local report](../../results/full-application-rl/v11/load/run-3a0iikrw/report.json) covers a single sweep on a shared Windows 11 AMD64 host with 10 logical CPUs, Python 3.12.16 and SQLite 3.55.0. The 79.65 s run includes fault checks and audits. All five local objectives passed. Peak traced Python allocations during the load sweeps and audits reached 1,452,008 bytes. That excludes native SQLite allocations, the OS cache, other processes and worker process memory. Tracing adds overhead. Paid calls were zero.

| Workers | Committed / attempts | Wall s | CPU s | Jobs/s | Peak ready | Capped refills | DB bytes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 6,750 / 6,750 | 35.20 | 10.78 | 191.75 | 2 | 6,748 | 4,661,248 |
| 2 | 6,750 / 6,750 | 21.44 | 11.02 | 314.81 | 4 | 6,721 | 5,079,040 |
| 4 | 6,750 / 6,750 | 18.82 | 11.41 | 358.68 | 8 | 3,590 | 4,661,248 |

Each cell below gives p50 / p95 / p99 in ms. Throughput covers admission, dispatch, simulated service, SQLite work and buffered timing writes. It excludes final file closure, the reopened database audit and summary computation. Commit measures the complete `Journal.commit` call, including seal validation, transaction and state change. Grade stores the synthetic reply in a separate durable transaction. Total starts just before queue insertion and ends on return from commit. It excludes time before admission. Writer wait includes reply digest construction and handoff after the sleep ends.

| Workers | Service | Writer wait | SQLite commit | Total |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 1.24 / 6.35 / 40.31 | 0.13 / 0.21 / 0.40 | 0.427 / 0.609 / 0.929 | 7.90 / 15.45 / 47.74 |
| 2 | 1.32 / 6.40 / 40.39 | 1.06 / 2.10 / 5.02 | 0.447 / 0.657 / 0.934 | 14.63 / 21.68 / 51.82 |
| 4 | 1.35 / 6.41 / 40.41 | 4.07 / 7.58 / 10.60 | 0.455 / 0.665 / 0.872 | 26.12 / 34.43 / 64.18 |

Going from two to four workers yielded 14% more throughput while p99 writer wait more than doubled. The larger ready cap also increased residence time. A single fixed-order run cannot isolate these effects or establish an optimal width. Every width committed exactly 2,250 jobs for each seed label with no missing or duplicate jobs. These sweeps reuse the same 6,750 job identities in three isolated databases and measure no model attempts.

## Findings and limits

| Finding | Evidence | Still open |
| --- | --- | --- |
| F35 | A disconnected child returned EOF in 3.55 ms. A hung child hit its 100 ms watchdog and returned in 107.83 ms including cleanup. Neither child survived. Both jobs ended dead with null results. See [historical analysis](history.md) for actual missingness by seed. | The watchdog bounds waiting for a small reply in these cases. Process startup, a blocked pipe send, a partial receive or OS scheduling can exceed the requested budget. These data cannot demonstrate a hard wall-clock limit or correct historical censoring. |
| F39 | A spawned worker stopped with nine jobs at different boundaries. Four interrupted active jobs expired at the injected reaper clock. One explicit failure also retried. One queued job ran, one exhausted job stayed dead, and two sealed results survived without re-execution. An open partial transaction rolled back. A separate four-way claim race yielded one winner. Repeating commit had no effect on result identity. | Evidence covers local process loss and fences only. Simulated reaper time is independent of the real retry clock. The record is unsuitable for measuring lease duration. No power loss, distributed consensus, network partition, multi-host failover or exactly-once external execution was tested. |
| F42 | The sweeps and runbook exercise bounded load, long tails and service failures. A temporary SQLite page cap triggered a real `SQLITE_FULL` during a 128 KiB result write. Reopening and persisting the retained payload reused the same live attempt. Across all fault cases 13 logical jobs produced 18 attempts, 10 commits and 3 intentional dead jobs. | No host disk exhaustion, production incident drill, multi-node load, GPU capacity or Docker service throughput follows from this experiment. |

## Reproduction

From the repository root on Windows, use the existing virtual environment. Each command below completed successfully. The focused suite passed 11 tests. The load command prints its fresh output directory.

```powershell
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/full_application_rl/v11/test_loadcheck.py --basetemp=results/full-application-rl/v11/load/qa-$([guid]::NewGuid().ToString("N").Substring(0,6))
.venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v11/loadcheck.py tests/full_application_rl/v11/test_loadcheck.py
.venv/Scripts/ruff.exe format --check --no-cache experiments/full_application_rl/v11/loadcheck.py tests/full_application_rl/v11/test_loadcheck.py
.venv/Scripts/python.exe -B -m experiments.full_application_rl.v11.loadcheck
```

SQLite files in the report directory are authoritative. Each `w*.jsonl` row binds its timing sample to an attempt ID and configuration. A separate read-only check reconciled all 20,250 exported rows with the committed records, recomputed all six percentile series per width and verified all nine SHA-256 entries. The report includes source hashes for the harness and journal. These local artifacts are ignored by Git and must accompany the report to reproduce the audit.
