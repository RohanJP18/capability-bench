# V8 implementation plan

## Reviewed data flow

```text
private domain model → independent expected outputs → private functional + regression workloads
           └→ modular Python worker → seeded interacting faults → public issue + starter
frozen local policy ⇄ bounded action interpreter ⇄ disposable network-off Docker runtime
                              ↓ submit
                   immutable file map + hash → separate final verifier → binary reward
                              ↓
                     SQLite WAL writer → sanitized JSONL → grouped analysis + audit
```

Use the existing Harbor 0.28 installation and pinned Python base. Separate public experimentation from submission. Model decisions run in a resident local process. Never run generated student Python on the host. All editable file names are bounded regular Python files. Treat hash mismatch, stale results, missing containers and unsupported artifact types as infrastructure failures. Baseline replay alone cannot measure recovery or tool use. Network access inside the application, API keys and bind mounts into the project are unnecessary.

## Stages

1. Pure episode state, tools and deterministic transitions. Confirm malformed actions leave files unchanged and consume budget. Validate versioned edits, unchanged resets, public observations and bounded command output.
2. Connect a Docker executor, detached artifact grading and Harbor. Exercise both original tickets with deliberate positive and negative controls before model runs. Freeze inference configuration and verify local checkpoint hashes.
3. Build the domain catalog using test-first independent domain modules. Test controls and interaction witnesses before admitting variants. Use process workers only for measured CPU-bound jobs. SQLite is single-writer and results never assume identical variants are independent problems.
4. Freeze grouped splits. Produce disjoint training and evaluation exports. Audit outcomes, compare at matched budgets and aggregate by application. Exclude the two original tickets and avoid training on any development pilot or evaluation outcome.
5. Verify from fresh extraction, inspect source diffs, append living docs and deliver. See the protocol and rubric for the actual acceptance rules.

## Constraints and review

Prefer a constrained terminal with editable files and public tests to unrestricted access to a host shell. Public operations cost at most a scan of bounded file bytes per action. Verification costs grow as 2^d fault combinations for d binary defects, capped at four. With C case events the reference may deliberately take quadratic time for clarity while the worker maintains indexes. Benchmark both on the actual admitted corpus. Bound active work by queue capacity and worker count. GPU prompt processing and autoregressive generation, Docker startup and workload construction are measured separately. The baseline local device is an RTX 5060 with 8 GB. No multi-host claim.

The control team uses the same harness as the student for program behavior. Competitor or OA claims require a separate matched protocol and authorization.
