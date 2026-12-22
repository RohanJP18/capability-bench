# Design and execution record

## Assignment and scope

Build two original terminal repair tasks in different categories, with an independent validator, runnable packaged solutions, documented decisions, failure evidence and a reproducible pipeline. The long-horizon criterion is a design goal. A multi-file repair alone cannot establish that an agent will require many actions. The original screening protocol has a separate, empirical acceptance rule. This study is a local reproduction exercise.

Rohan requested the architecture and literature review first, then approved a V2 build using Spec Kit and Superpowers, with explicit RL and benchmark terminology. We kept implementation under a separate V2 namespace. Project storage remains SQLite with JSONL exports. The previous V1 code and paused research cohorts were outside scope.

## Authoring and prompts

The initial working question was whether a closed choice among four patches could model debugging a real service. The authoring process used Codex for design, implementation and review, Spec Kit for specification and task tracking, and Superpowers for planning, test-first development, independent work and review. The notes below reconstruct the design briefs. They are summaries of human direction and authoring instructions. No model generated a new completion for each proposal.

| Phase | Brief given to the implementer | Decision and check |
|---|---|---|
| Research | Design a scalable task generator whose difficulty and verifier integrity can be measured. | Use seeded, working applications, fault injection, independent implementations and a fixed confirmation boundary. See [research](specs/001-coding-rl-v2/research.md). |
| Systems | Create a realistic, stateful repair with transactions across components, delayed effects and more than one correct response. Demonstrate that each injected defect matters. | A gateway ledger accepts edits atomically. A rejected edit must give a valid overload witness. Exhaustive small replay checks the interval validator. |
| Data | Make invoice backfills require both reconciliation and a scalable range index. Exercise stale results, transfers, time windows and exact rounding. | Use independent implementations for interval overlays and endpoint differences, compare both with from-scratch and blocked replay. |
| Packaging | Keep tests and answers outside the environment. Compare a starter, a clean solution and a different repair with real Harbor. | Export Harbor 1.4. Use clean verifier containers, a shared pinned Python base and a local network-disabled Compose overlay. Fail if the CLI succeeds but the trial has no valid reward. |
| Review | Look for accepted partial repairs, rejected valid alternatives, contamination, non-reproducible evidence and invalid model receipts. | Fix exact request serialization, rebuild expected task contents, bind names to roles, normalize tool-call IDs and check reported model identity. |

The exact future solver prompts are `tasks/task-1/instruction.md` and `tasks/task-2/instruction.md`. No paid solver was run, so there is no live V2 chat log. `evidence/harbor/*/summary.json` records actual local commands and `receipts.json` records verifier stdout.

## From a seeded proposal to a release

1. Assign stable IDs by cycling systems and data, levels 3, 2, 1 and eight variants. Derive a seed from the first 60 bits of SHA-256 over a canonical pair of cohort and ID. Variant assignment fixes the split before outcomes. IDs 0 and 1 are development candidates.
2. Compile a working application, inject one to three localized defects and render the ticket and private fixtures. Program variants alter real algorithms. The system has eight combinations of expiration, load tracking and admission. Billing combines two time indexes with pricing and tie rules. Policies also vary by seed.
3. Generate tiny requests cheaply for every seed. Check the clean worker, independent alternative, small oracle and private validator. Exercise every residual mask and preserve the failed request indices. Force a unique witness for each singleton. Require a joint-only violation in systems or a non-additive interaction on one scalar in billing. Remove single-defect proposals from this release.
4. Deduplicate eligible proposals by domain, algorithm, concrete rules and defects. Also retain an identifier-normalized AST hash and a digest of the ticket and starter. This stage follows small-case replay because different seeds can expose different grader weaknesses. It precedes costly stress and Harbor controls. A greedy set cover chooses the request killing the most remaining masks, breaking ties by lowest index. This diagnostic subset never replaces the release tests.
5. Keep validation, confirmation and test configurations separate. Select one development candidate per family by highest defect count then smallest proposal ID. No model score participates. Full mutation review currently supports the default three-defect, variant-zero release pair. Other drafts require dedicated review. Freeze every file hash before execution.
6. Launch three local jobs per candidate. The reference overwrites app files from `/solution`. NOP edits nothing. A second task copy installs a different complete repair. Tests use the same input specification in every control. Conserve the original task directories for future qualification.

The 10,000 proposals yielded 3,903 different public combinations and 132 algorithm plus fault compositions. A gateway policy constant creates a distinct public task but often leaves the algorithm unchanged. There were 3,823 gateway and 80 invoice public combinations. After eligibility and deduplication there were 2,768 gateway and 64 invoice configurations. Of those, 1,064 are held out, 1,766 remain in development reserve and two advanced to release. The development reserve has 1,727 gateway and 39 invoice versions. The balanced sampler exported 39 of each without replacement. These 78 are additional drafts.

## Scaling observations

Machine for the recorded run was an Intel Core Ultra 5 225F, Windows, 10 logical CPUs, CPython 3.12.16. The single-host run used eight spawned workers, no model and no external queue. Only the parent commits jobs. Bounded futures cap concurrent submissions at 16. Each row is durable and content-checked on resume. Changing the generator fingerprint or run identity closes the resume path. File hashes detect accidental drift. They do not attest who produced a file.

| Processes | Median audits/s | Speedup over 1 process |
|---|---:|---:|
| 1 | 61.67 | 1.00× |
| 2 | 112.79 | 1.83× |
| 4 | 193.01 | 3.13× |
| 8 | 279.42 | 4.53× |

Each cell uses the same first 144 descriptors in three trials. The worker order rotates. Measurements include process startup, interprocess communication and digest checks, exclude SQLite, and match every result to the authoritative run. With a larger batch, process startup matters less. The separate 10,000-descriptor run took 24.620 s in the evaluation loop with writes, about 406.18 audits/s. From initialization through selection and JSONL export the wall time was 25.069 s. Individual worker computation had a median of 18.13 ms and a p95 of 31.82 ms. These are small-case audit rates. Six local container controls alone took 144.407 CLI seconds in aggregate.

| Component | Time and memory bounds | Scaling limit |
|---|---|---|
| Candidate enumeration | O(N) fixed-size descriptors, O(1) iterator state, O(N) persistent rows for N proposals | SQLite synchronization and disk throughput |
| Application and AST | Approximately O(S) for S source bytes at bounded syntax depth, O(S) temporary memory per worker | Source parsing and process serialization |
| Residual checks | For d defects and F cases, O(2^d F) program and check invocations plus tiny oracle work, O(2^d F) error indicators and case outputs | d is capped at 3. More independent changes would require sampling or covering arrays |
| Greedy screening | With M residual programs and L failure incidences, at most M passes over L entries, O(L) memory | No minimum-cardinality guarantee |
| Archive | Selection sorts N rows in O(N log N), materializes O(N) audit records. Digest maps take expected O(1) lookup | Streaming workers bound active evaluations. Selection and JSON export still materialize records |
| Review | Systems reference and validator take O(G + T + E log E) amortized for G gateways, T transactions and E edits. Invoice reference takes O(N log N) for N bookings plus quotes. See family notes for space, alternative costs and assumptions | Billing verifier enumeration of tied peak runs can become linear per query. Local stress check took 9.20 s on reference output. |

SQLite occupied 11,898,880 bytes. A separate tracemalloc run peaked at 4,617,979 bytes for one serial process handling 48 proposals and 57,724,449 bytes for selection on 10,000 rows. Python allocator peaks exclude container memory, native allocations, kernel cache and other processes. Peak RSS was not measured. See `evidence/memory.json`.

## What I would improve next

First, add billing mechanisms such as versioned rate schedules that alter the state transitions, derive independent oracles for them, then measure growth in distinct accepted compositions. Second, use indexed, paginated SQLite selection when full-cohort materialization becomes a bottleneck. Third, profile the tiled invoice verifier under fragmented windows before increasing cloud concurrency. Finally, pin a remote runtime, test its isolation and cost accounting, and run fresh comparisons. Repeated billing logic across splits and solver exposure to related templates limit what the current holdout can establish.
