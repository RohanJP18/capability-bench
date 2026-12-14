# M4 provisional postflight
research-engineering-copilot v0.1 • owner overnight authorization, provisional acceptance only. overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. Git commands denied, use allowlisted snapshots, SHA-256 manifests and unified diffs. No dependency change, deletion, network, inference or commit. Update docs/development/progress.md, docs/development/handoff.md and docs/architecture/file_map.md. Source paths relative to src/capability_bench. Stop on material deviation. Run .venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider --basetemp results/overnight/<run>-tmp and .venv/Scripts/ruff.exe check --no-cache src tests plus format --no-cache --check src tests. Use fresh paths, no installs or live calls. Stop on unresolved failures. Format new files with Ruff. Logs include argv and exit code.

Offline AC-07–10 passed. M4c 74 passed in 2.84 s, lint and format exit 0. M4c.sqlite3 contains 30 mock results, replay skipped 30. No live transport enabled.

cli.evaluate command → evaluation/scheduler.evaluate → stream (validated reader transaction) → Engine.run_one/request → rate_limiter.Window → adapters.Mock or Responses with injected async POST → Writer → ledger.Ledger. tests/test_ledger.py and tests/test_scheduler.py exercise failure boundaries.

## Engineering review
M4a showed two unused imports. M4b 71 tests passed, lint rejected five ambiguous test variables. M4c-*.log includes corrections and partial replay, truncation and malformed usage tests. Mock-only demo 0.1463 s to scheduler snapshot incl catalog revalidation, excluding final audit and close. Peak pending 16, writer requests 5, simultaneous clients 1. Repeat 0.0597 s. Windows x64, M1 toolchain. No provider throughput conclusion.
* reader thread yields one admitted task at a time. Static or interactive action loop, immutable per-job state, full final replay and direct checks. Descriptor hashes protocol, task, base prompt, model, attempt and lineage. Exact prompts preserved in artifact. A malformed interactive answer consumes an invalid allocation. Max 3n+2 turns, per-call timeout, fixed output bound. Max input 64k including 1024-byte allowance. Separate static and interactive protocol identities. Truncation is a labeled zero for mock development only.
* Queue Q, W workers and semaphore C bound active work. Executor credits bound writer backlog to min(Q,W) normal worker calls. Every write awaited. Scheduler O(J) descriptor iterations plus hashing, active O(Q+W) descriptors, O(W × trajectory size) event storage. One provider pool. Reader validation and durable fsync likely bottlenecks. Conservative restart recharges recent attempts to quota for a full minute. Window deque amortized O(1) per attempt, space O(RPM) bounded by request cap. No guaranteed idle rate. Jitter only for explicit safe_retry, even 429 defaults uncertain.
* Ledger uses local exclusive lease, FULL WAL, logical ID PK and physical (job,turn,index) PK. Before dispatch serialized BEGIN via single writer reserves request and integer nanodollars. Example simulated 11×2+7×3=43 units, 5 calls =215, zero real spend. Timeout or cancellation keeps full reservation, halts batch. A pre-dispatch interruption without attempts is ready. After admission prefer manual review even if response arrived. Artifact flushed before replace and atomic terminal DB transaction. Recovery scans hashes O(total artifact bytes), leaves orphans, quarantines corruption. One database per immutable run. No exactly-once remote guarantee.
* Tests cover fake quota clock, single-flight auth stop, uncertain no retry, concurrent admission, 25 interactive calls across five jobs, stale reservations, crash rollback, corruption and skipped replay. Static mocked HTTP only. Responses contract, exact access, pricing, returned identity and input allowance are unverified for live use. No real transport wired, CLI restricted to scripted offline clients. Deployment requires separate live gates. Technical debt includes conservative quota waits, no multiple provider pools and operator review after ambiguous interruption. Diagnostic question — what happens if the machine stops after os.replace and before COMMIT?

## Actual diff inventory
+++ b/docs/architecture/file_map.md
+++ b/docs/development/handoff.md
+++ b/docs/development/progress.md
+++ b/src/capability_bench/cli.py
+++ b/src/capability_bench/evaluation/adapters.py
+++ b/src/capability_bench/evaluation/rate_limiter.py
+++ b/src/capability_bench/evaluation/ledger.py
+++ b/src/capability_bench/evaluation/scheduler.py
+++ b/tests/test_ledger.py
+++ b/tests/test_scheduler.py

See M4.diff and checkpoints/M4/manifest.json. No staged diff available. No owner acceptance implied.