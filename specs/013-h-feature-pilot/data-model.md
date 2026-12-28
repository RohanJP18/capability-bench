# H9 evidence model

[Plan](plan.md) · [Trial rules](contracts/protocol.md)

Private SQLite is authoritative. Reuse the H8 store's immutable job and blob mechanisms behind an H9 adapter. Keep this experiment in a separate database. The records below are logical interfaces. Inspect existing storage before adding physical tables. Exports are derived views. Never import an export as authoritative evidence.

## Identity

Use the project's canonical JSON representation for strict typed fields. Require unique keys, ordered arrays, finite integers for times and counts, no binary floats and no hidden defaults. Reject unknown fields. Preserve raw bytes in content-addressed blobs. For a typed record hash the UTF-8 domain `h9/v1/<kind>` and the canonical payload with SHA-256, prefixing each part with its eight-byte unsigned big-endian byte length. Record the encoder version. Separate stable content IDs from run IDs and from fresh physical execution receipts.

| Record | Required identity and evidence |
|---|---|
| Policy | Seed, algorithms, source and runtime digests, builder and solver profiles, guests, caps, budgets, exclusions, category predicates, grade rules and version. |
| Edition | Policy ID, ordered source manifest, pre-run exposure ledger digest, unique edition nonce. Rerunning with new storage retains content IDs. |
| Origin | Family and ancestry proof, registered repository, pinned object, production roots, dependency recipe, license record, role and health. |
| Change | Origin, parent, child, production and test deltas, public intent provenance, stream, normalized operations and spans, candidate order. Include rejection reasons. |
| Clause | Public promise, source evidence, canonical observation, linked private cases and preservation targets. Multiple values alone share a clause ID. |
| Task | Change, policy, starter tree, ticket, public view, private suite, reference, clauses, permitted edit set and runtime. The solver receives only whitelisted public bytes under an opaque task handle. |
| Control | Full task ID, control purpose, affected clauses, edit groups, implementation digest, expected failure or success set, suite and guest. Bind both baseline inventories and reference, blind, omission and shortcut evidence. |
| Eligibility | Task ID, control and audit records, prior exposure graph, lineage component, primary and secondary category evidence, exclusions and ranking. |
| Freeze | Edition, ordered eligibility snapshot, selected ten, ledger root, public and private task digests, ordered 30 assignments, deadline and grading policy. Persist atomically before dispatch. |
| Draw | Freeze ID, task ID, round 1 to 3, assignment ordinal, profile and prompt digest. Add unique physical session and request IDs, monotonic start, seal and stop, terminal reason, submission and observable transcript digests. |
| Grade key | Edition, phase, mode, task, view, purpose, rule, control or draw ID, submitted bytes, suite, runtime and grader policy. Control grades cannot satisfy trial grades. |
| Receipt | Grade key, physical round, unique execution ID, fresh workspace, image, timestamps, collection, skips, observed results and raw log digest. Two rounds can agree on content but cannot reuse a physical execution. |
| Audit and decision | Immutable reviewer identity and role, evidence root, verdict and reasons. Decision binds the ordered ledger root, draw classifications, exclusions, counts, budgets, elapsed time and gate outcomes. |

## State and recovery

- Candidate path is discovered, reconstructed, controlled, eligible, selected. Rejection or quarantine retains its prior events and reason. Unselected candidates retain their evidence. A later exposure supersedes eligibility without erasing history.
- Edition path is registered, constructing, frozen, measuring, sealed, replayed. An unsuccessful stage can close the edition with a reason. No backdating. Only the unfrozen generation queue can continue to the next candidate.
- Use one writer and atomic compare-and-set transitions. Write and verify blobs before recording references. Refuse missing or mismatched bytes. Persist dispatch intent before an external launch. Recover only from a verified terminal record or proof that dispatch never happened. An uncertain launch becomes U. Never reuse a session or grant an extra attempt.
- Record uncertainty about technical faults separately from solver grades. Rebuild decisions from the event history without modifying the authority. Compare regenerated and observed digests. Quarantine mismatches.
- Retain private blobs, raw observable transcripts, per-check verdicts, approvals and performance receipts under the ignored study root. Keep secrets and private reasoning out of evidence. Publish aggregate counts and sanitized summaries only. Retain tasks privately for replay. Prior episodes, blind builders and graders cannot access the current solver workspace.
