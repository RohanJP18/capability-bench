# Separate development diagnostic | Shared lock ownership

## Fixed question

Can a solver repair a multi-file lock lifecycle problem in the same time allowed for the [advanced tasks](tasks-preview.md)? This is an unscored discovery diagnostic. It cannot add a seat, confirm H6, authorize production, or serve as a new unexposed trial later.

Index 4419 was nominated in an independent source review outside the 34-candidate search. Four production files and 26 changed functions span task ownership, synchronous backend state and two different async implementations. The original reference passed 282 tests and the unmodified starter failed 24 tests. Selection used these properties before agent runs. Freeze one public ticket and five isolated attempts using the established local policy. Use 1,200 seconds per attempt. No web search, other agents or external API credentials are available to the solvers. Require coverage equal to the upstream reference for a success. Record failures and repeat their grades in fresh offline containers. An inconsistent result stays inconclusive.

## Public request

Two async wrappers can share a reader/writer lock. Closing one wrapper currently interferes with other users. Fix ownership and shutdown for both the SQLite and soft implementations, including AsyncReadWriteLock and AsyncSoftReadWriteLock. Preserve the public API, timeouts, context-manager behavior, cross-task exclusion and ordinary synchronous semantics.

Acquisitions through different wrappers by the same task may nest. Closing either wrapper should end all and only its own levels, regardless of which wrapper entered first. A competing writer must remain excluded until the last remaining reader or writer is done. Preserve holds through other wrappers and synchronous readers of the same singleton. Release through a wrapper with no level when the task holds via a different wrapper must raise RuntimeError containing "through this wrapper". Forced release through an unused wrapper must leave the others alone.

Respect a synchronous close or forced release of the shared backend. The next read after a forced release must actually reacquire. A stale release must raise RuntimeError containing "not held by this task". Repeated close and cleanup after the backend has ended should be safe.

Refuse new acquisitions as soon as close starts, even if close later fails. Closed SQLite locks must raise sqlite3.ProgrammingError containing "closed database" and closed soft locks must raise RuntimeError containing "has been closed". Keep another live wrapper usable during shutdown. Settle operations already in flight, including when cancellation arrives during close. Do not leak a hold, leave waiters stuck or hide backend errors. Keep these guarantees for owned locks and shared singletons where applicable.

Only `src/filelock/_async.py`, `src/filelock/_async_read_write.py`, `src/filelock/_read_write.py` and `src/filelock/_soft_rw/_async.py` are editable. Solvers receive the package sources alone. Tests and reference implementations stay in the separate offline grader. This diagnostic uses native upstream tests. Independent challenges, an alternate implementation and every other admission gate still apply to future pilot proposals.
