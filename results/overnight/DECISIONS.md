Use SHA-256 snapshots instead of commits. Preserve M1 SQLite and sidecars. Fresh pytest paths only.

M1 fallback uses verified source hashes, real local revision and conservative dirty=true when git_status unavailable. No Git writes.

M2 uses distinct v2 development DB. Count 15 structures, retain 12 INV-like variants. Per-cell fixed topology does not produce three independent structures.

M3 verifies all rows before yielding any and rejects prior catalog versions. Reader transaction owned by caller.

M4 uses mock transport only. All runs labeled mock, one local coordinator, full reservations on ambiguous failures.

M5 reports mock rates descriptively only. IID pass@k and Wilson opt-in functions, no intervals for scripts.

M6 uses S1 only for load, fixed master and nested size prefixes. These sizes are engineering tests, not independent evidence. No optimization from the initial profile.

M6 reported request latency differs from configured sleep. M6-clock.log measured 15.625 ms monotonic resolution. Interpret worker sweep as end-to-end under this event loop, never a fixed-service-time speedup. Do not rerun the 20k matrix.

M7 second master 20261214 is a diagnostic candidate only. The nominal split fails lineage isolation. No final benchmark selection, inference, M8, commit or upload.
