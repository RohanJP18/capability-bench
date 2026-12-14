# M6 provisional postflight
research-engineering-copilot v0.1 • owner overnight authorization, provisional acceptance only. overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. Git commands denied, use allowlisted snapshots, SHA-256 manifests and unified diffs. No dependency change, deletion, network, inference or commit. Update docs/development/progress.md, docs/development/handoff.md and docs/architecture/file_map.md. Source paths relative to src/capability_bench. Stop on material deviation. Run .venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider --basetemp results/overnight/<run>-tmp and .venv/Scripts/ruff.exe check --no-cache src tests plus format --no-cache --check src tests. Use fresh paths, no installs or live calls. Stop on unresolved failures. Format new files with Ruff. Logs include argv and exit code.

AC-13 passed. M6a 77 tests passed in 3.23 s, both Ruff checks and load matrix exit 0. 10k unique build and 20k mock rollouts across five ledgers.

performance/__init__.py and load_test.py main → catalog → generation.build → exercise → scheduler.evaluate → persisted checks. measure wraps the full async run. Delayed is a local Mock only. tests/test_load.py checks a five-job replay.

## Workload
M6-command.json and M6-run.log record real invocation. load/system.json records Windows 11, 10 logical CPUs, AMD64 Python build 3.12.16, SQLite 3.55.0, Pydantic 2.14.4, source hash. CPU model and total RSS not measured. Nested S1 seed prefixes, 2 registers, 5 operations, one reference. Results are instrumented with tracemalloc. Startup and final reconciliation included in wall time. SQL audit and file size scan afterward. No optimization applied.
## Generation
Unique | Rejected unchanged | Wall s | Unique/s | Peak traced bytes | DB bytes
---|---|---|---|---|---
100 | 0 | .398 | 251 | 241569 | 335872
1000 | 4 | 2.481 | 403 | 196766 | 3014656
10000 | 42 | 25.302 | 395 | 195137 | 29904896

Only the first run includes cProfile. load/profile.txt shows 0.253 s cumulative in quality of 0.398 total with 2300 verifier calls. Nested JSON parsing and validation dominate over oracle solve (10k cumulative oracle 0.848 s). Streaming bounded working set, disk roughly linear at fixed payload. Rejected attempts recorded, no invalid accepted labels observed.
## Rollout measurements
Run (tasks-workers-repeats) | wall s | new/s | peak traced B | DB B | artifacts B | pending | writer | active client | p50/p95 ms
---|---|---|---|---|---|---|---|---|---
run-tasks-1000-1-3 | 49.755 | 60.3 | 1609327 | 4239360 | 2492175 | 32 | 1 | 1 | 12.00/13.27
run-tasks-1000-10-3 | 14.721 | 203.8 | 690007 | 4247552 | 2492908 | 32 | 10 | 1 | 28.84/32.84
run-tasks-1000-5-1-replay | 3.243 | 0.0 | 1201615 | 1445888 | 831008 | 1 | 5 | 0 | 9.04/10.66
run-tasks-1000-5-1 | 6.472 | 154.5 | 543476 | 1445888 | 831008 | 32 | 5 | 1 | 9.04/10.66
run-tasks-1000-5-3 | 15.308 | 196.0 | 1465482 | 4259840 | 2492809 | 32 | 5 | 1 | 9.47/11.55
run-tasks-10000-5-1 | 68.035 | 147.0 | 3271997 | 14139392 | 8308926 | 32 | 5 | 1 | 9.88/12.05

Replay latency fields refer to original records. Full JSON under load/. 3 × 3000 + 1000 + 10000 new jobs. All expected malformed zeros, no exclusions. Every DB integrity ok and no foreign key violation. Replay skipped all 1000. See mock-ledgers.log including 90 earlier demo jobs. Tests exercise injected auth, timeout, rollback, cancellation, partial restart and conservative uncertainty separately from throughput trials.
## Interpretation
Requested sleep .002 s. Actual mean client latency 9.83 ms W1 vs .153 and .156 ms W5/W10. M6-clock.log independently found GetTickCount64 resolution 15.625 ms. Median sleep with another ready coroutine .0062 ms versus 15.52 ms idle. Scheduling is confounded with realized delay. No causal speedup or network inference. W5 to W10 adds little throughput while increasing writer contention. 10k cumulative writer wait 207.94 worker-seconds overlaps 68.03 elapsed seconds. Serialized durable operations, catalog replay and per-file overhead remain candidates for profiling. Queue capacity 32 held, writer peak ≤10. No evidence of high simultaneous provider load from this matrix (peak 1). Measured memory increased 0.54 → 3.27 MB at W5, despite bounded descriptors. Rate window retains per-request entries up to quota, and allocator/caches contribute. Exact breakdown unmeasured. Job and evidence disk O(J), recovery O(total bytes), quota O(min(request cap,RPM)). Review question — why doesn't doubling workers double throughput here?

## Actual diff inventory
+++ b/docs/architecture/file_map.md
+++ b/docs/development/handoff.md
+++ b/docs/development/progress.md
+++ b/src/capability_bench/performance/load_test.py
+++ b/tests/test_load.py

See M6.diff and checkpoints/M6/manifest.json. No staged diff available. No owner acceptance implied.