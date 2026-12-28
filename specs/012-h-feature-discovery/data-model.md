# H8 data model

[Spec](spec.md) · [Protocol](contracts/protocol.md)

## Scope

The authoritative record is a private SQLite database per campaign with immutable content-addressed binary artifacts. JSONL and Markdown are exports. Use the existing canonical encoder, typed keys and digest helper with the `h8/v1` namespace. Sort sets by encoded bytes. Preserve order where it changes meaning. Exclude volatile paths, job schedules, elapsed times and physical receipt IDs from logical task IDs. Keep raw measurements bound to the admitted control version.

## Records

| Entity | Identity inputs | Required additional data |
| --- | --- | --- |
| Campaign | Producer digest, protocol version, source and split manifests, seed, policy, budget and environment | Parent campaign, dirty-tree materialization, approved scopes, phase, frozen timestamps |
| Family | Canonical origin and ancestry group | Fork aliases, licensing evidence, previous exposures, one role and split |
| Snapshot | Family, commit, tree, suite command, environment digest | Registration result, inventory, skip set, two baseline IDs, failure reason |
| Trace | Snapshot, instrumentation version, normalized test ID, phase | Function and span postings, calls, truncation, baseline equivalence |
| Seed | Family, behavior anchor, canonical test group and normalized coverage footprint | All contributing snapshots, grouped parameters, aliases, rank and disposition |
| Candidate | Seed, exact tree, cut algorithm version and ordered patch | Starter, inversion proof, harmed checks, retained suite and rejection reason |
| Requirement | Normalized precondition, operation, output predicate, boundary and transition | Public clause, example, private positive and negative IDs, dependency witnesses |
| Lineage | Canonical representative of the frozen equivalence component | All alternate cuts, aliases, solution overlap, mechanism and exposures |
| Control | Candidate, contract, solution or mutation, role, stage, workload and policy | Expected evidence and fresh receipts, failure classifications and order |
| Task | Lineage, immutable starter, full contract, check and cost versions, authorized workspace | Public and private manifests, admissible presentations, score inputs, retained proof |
| Assignment | Campaign, split, primary position, task, presentation, ordered stage boundaries | Family and mechanism slot, frozen policy and solver identity |
| Draw | Assignment and ordinal 1 through 5, or explicit pilot namespace | Reservation, launch, solver time, termination, exposure, final outcome |
| Stage | Draw, ordinal, prior source digest, public request and remaining time | Exact submitted bytes, elapsed nanoseconds, visible events, regressions |
| Receipt | Full grade key, physical ordinal, unique executor nonce | Environment, grader, input inventory, submitted bytes, raw outcomes and sample times |
| Decision | Frozen campaign, split, report code and evidence root | All numerator and denominator values, gate verdicts, failure reasons, uncertainty |

Count a repeated behavior across snapshots only once toward the seed target. Collapse aliases before reporting checkpoint counts. Normalize test parameter values, local identifiers and fixture paths while preserving observable differences. Experiments may try more than one cut per seed. Keep all tried candidates even when the first successful candidate is selected. Boundaries are immutable once the pool closes. A later exposure match invalidates the affected split claim.

## State and recovery

- Source path flows from registered to qualified, traced, grouped and examined. Failed, unsupported, capped and unavailable paths end in distinct dispositions.
- Candidate path flows from proposed to isolated, specified, control-verified, deduplicated, eligible and assigned. Store the first terminal cause and any secondary diagnostics. An exclusion cannot disappear during retries.
- A logical operation has a unique key and an append-only attempt history. Commit a reservation before launching work. Write artifacts atomically, verify lengths and digests, then attach them and finalize in one transaction. Record unknown crash outcomes. Never count an orphan artifact as a successful run.
- A single writer serializes admission and exposure changes. Workers read immutable inputs, return typed evidence and have no authority to rewrite a prior decision. Require uniqueness of role, primary lineage, draw ordinal, grade key plus physical ordinal, and receipt nonce. Record reserved and consumed time and bytes.
- Compare canonical manifests, dispositions and decisions after replay. A fresh generation run creates fresh physical IDs. Replaying one recorded run must exactly reproduce its report without new calls. Rerunning a generator with a frozen blind-builder artifact is reconstruction only. Demonstrate automatic fresh construction separately on confirmation.

## Views

**Public.** Present only ordinary source, necessary allowed runtime assets, public APIs, task text, examples, action limits and applicable cost rules. Do not expose source metadata that reveals the answer. Every byte has an allowed role.

**Private.** Keep intact source and patches, future prompts, evidence, normalized test IDs, private inputs, control programs, reference timings, worker artifacts and transcripts under the ignored campaign root. Disallow secrets and hidden reasoning. No local database or backing store in the workspace.

**Audit.** Export one row for each assignment and a disposition row for every excluded logical unit. Include stable pseudonymous IDs, family, split, dominant mechanism, presentation, eligible count, solves, failure categories, time statistics, proof digests and gate reasons. Verify totals against the database. Never turn aliases, repetitions or presentations into independent tasks.
