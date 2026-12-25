# LG1 · executable work orders

Work under `experiments/full_application_rl/v13/local_generation` and `tests/full_application_rl/v13/local_generation`. Add `__init__.py`, `__main__.py` and the eight named modules in the plan. Each module has `test_<name>.py`, CLI integration in test_audit. Specs and append-only review here. Run data under `results/full-application-rl/v13/local-generation-v1/{run}`. No edits to older evidence.

| Stage | Failing test and required behavior | Evidence |
| --- | --- | --- |
| A | test_source_lock loads exact bytes of a reviewed Git tree. Reject foreign branch, changed digest, link, alias, incomplete ancestry. test_native_repeats compares two fresh passes and a missing package. Reject a duplicated attempt. | source IDs, native node outcomes and repeat nonces |
| B | test_trace_binding separates startup from active node, unrelated file and false call edge. test_reached_mutation rejects dead sites. test_history_restore reverses exact change. test_coupled_masks rejects the passing partial. test_stateful_reduction checks valid minimum. | typed traces, masks, linked changes, sequence reductions |
| C | test_independent_oracle detects shared author and boolean coercion. test_control_matrix covers reference, alternative, invalid, missing, duplicate and mismatched repeat. test_challenge requires full denominator and pre-retirement threshold. test_quota checks transitive leakage, effective count and tag shortfalls. | control-specific outcomes, unknowns, challenge retirement, duplicate and lookup counts |
| D | test_persistence refuses broken sequence and missing artifact. test_capacity refuses inadequate resources and checks bounded submission. test_replay checks clean run, altered proof, cold-start and unresolved attempts. | per-run SQLite database, immutable manifest and report |

```powershell
$py = ".venv/Scripts/python.exe"
$b = "tests/full_application_rl/v13/local_generation"
$a = "experiments/full_application_rl/v13/local_generation"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short $b
& .venv/Scripts/ruff.exe check --no-cache $a $b
& $py -B -m experiments.full_application_rl.v13.local_generation --help
```

Use individual `-k test_name` invocations before and after changes. For a studied run, `check --run <new>` must retain incomplete work. `verify --run <same> --lock <root>` must reconstruct the original scope without executing new repository code. No implicit promotion, even from a clean fixture. Use fresh isolated test directories. Feedback changes discovery only. Keep each prior implementation and evidence version available to its reviewers.

### R2 · executable matrix F8

The following are behavioral pytest node names. Run `& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short "$b/test_$module.py" -k $node` once before and again after each change. Run evidence goes to `local-generation-v1/tdd/<digest>.json` under the local results root with node IDs, code and fixture hashes, command, phase, exit and captured output. For a study the evidence locator is the matching job type in events and its input and result digests. No paid execution. Each row is independently binding.

| Row | Module and additional nodes | Exact check and job type |
| --- | --- | --- |
| 1 | sources · test_intake_order, test_issue_eligibility | Admit an unsigned open intake only for discovery. Reject shared 5,001st ancestor and failed duplicate. Two eligible fixes require different suite locks. No immutable timestamp means no history credit. Source job. |
| 2 | runtime · test_isolated_variant, test_observation_protocol | Cold marker absent on next run. A surviving process, spoofed stdout-only success, changed test, output byte 8 MiB+1, shared batch or unsupported proxy cannot earn credit. Native job. |
| 3 | generators · test_proposal_order, test_independent_origins | Two equal hash ranks resolve by bytes and give the same first 100 under reversal. Disable each other generator in turn. Unreached edit never becomes B. Candidate job. |
| 4 | tracing · test_flow_identity and generators · test_mask_endpoint | Disambiguate same-line equal scalars by invocation and exact expression flow, otherwise zero valid edges. Masks 0..6 fail at the same witness and 7 passes. A pass at 4 rejects the triple. Stateful and feature tests must retain exact replay and reverse identity. Intervention job. |
| 5 | oracle · test_custody, test_typed_boundary | Distinct pinned reviewers can agree. Duplicate key, changed actor label, replayed approval, altered case vector, non-equivalent alternate and int/bool collision each withhold. Oracle job. |
| 6 | verification · test_challenge_order | 143/150 succeeds only as a raw threshold with ≤143 survivors and no 150-seat release. Missing receipt and registration after inspection block the aggregate. Challenge job. |
| 7 | diversity · test_newcomer_order, test_mechanisms | A/B/C intake must use A/B even when C/A pass in slot order. Two groups of renamed copies count as two. An exactly uniform 20 passes effective floor, 19 fails. Mechanism job. |
| 8 | diversity · test_shortcut_queries, test_legacy_overlap | Planted rename and near-copy detected. Distinct unrelated control stays separate. 1/20 passes only pre-filter, 2/20 fails, missing outcome and sealed index entry block. Legacy overlap quarantined. Attack job. |
| 9 | audit · test_matched_schedule, test_disk_reservation | Compare 16 physical runs with equal semantic outputs. Reject unequal rows or one-worker underallocation. 32 discovery jobs pack into six groups. At exact cap admit, one extra byte refuse. Capacity job. |
| 10 | audit · test_atomic_release, test_protected_flow | Verify an untouched diagnostic offline and reject rewritten ledger plus new manifest under original digest. Crash after intent or before manifest gives 2. Changed evidence gives 1. Distinct test-only custodian yields aggregates only. Missing grant denies real evaluation. Release job. |

Cold walkthrough. A previously unseen public source enters UNASSIGNED. Two fresh test rosters match. A pre-fix issue supplies an independently locked specification. A two-site case with one private witness failing masks 0/1/2 and passing 3 plus unchanged preservation is structurally eligible. Correct alternate, all negative and challenge controls and role attestations are still mandatory. Missing any one yields HOLD. A colliding prior repair is quarantined before selection. Only an intact feasible 150-task solution may enter the final three-review request for release. Formative implementation audits of blocked snapshots must be identified as such. No model results or zero-signal conclusion can follow.

### R3 · additional behavioral checks

Use the same per-node commands. `test_ticket_order` in oracle accepts a later false at 3 with a precommitted inclusive bound and true at 2, rejects changed expected bytes. `test_transfer_projection` in diversity permits an independently authorized training hunk and rejects missing training entries, sealed references and unfiltered query lineage. `test_global_concentration` in diversity distinguishes 22,500/810 from 22,500/1,170 and checks quarantine of a three-row transitive bridge. `test_cold_manifest` in audit runs from an empty output directory with pinned input, rejects a changed profile and a wrong digest with exit 1, and refuses absent grants with 2 and zero jobs. `test_atomic_release` verifies the reported lock with no Docker calls. Use the R3 complete check invocation, superseding the earlier abbreviation.

### R4 · custody and global graph regressions

`test_phase_succession` in audit starts with no prior evidence and separate test actors. Walk 0–8, final assembly, aggregate-only output and offline verification under test schema. Missing, replayed, reordered, forged or changed parents and crashed claim refuse dependent work. `test_private_bridge` in diversity verifies 20 original queries, stale open hit plus one independent solve, 1/20 after global recomputation, whole bridge quarantine and no private ID. An absent replacement run withholds the score. Retain earlier attempts and test separate vote files outside the freeze.

### R5 · executable custody tests

`test_private_regrade` uses a reviewed diagnostic open starter, private E bridge, independent replacement and separate test-only roles. Execute the replacement under Docker, compare with locked native and typed outcomes. Require only aggregate output, no open plan, no evaluation ID. Missing export grant, edited panel or stale receipt blocks. `test_selected_index` checks nearest and frequency reversals on removal, unchanged index with fresh physical IDs and rejection of cached outcomes. A solve freezes HOLD, original rate unchanged.

### R6 · projection completeness and substage checks

`test_reference_ticket` swaps only approved training tickets to reverse a nearest winner, then mutates a ticket without its lock and requires refusal. `test_phase_succession` covers distinct 7a and 7b roots with zero second-sweep work on missing signature, stale or repeated 7a, or changed assignment. Verify identical global graph across the two and linkage through phase 8.

### R7 · exact adapter regressions

`test_frequency_tie` requires two equally frequent and long edits in both orders and both sweeps. Higher ID alone solves via last, forcing selected HOLD. `test_affected_projection` checks an untouched common top-level helper contributes no edge, an affected copied helper does, a transitive legacy bridge quarantines the full component and selected-index filtering leaves graph IDs unchanged.

### R8 · regression matrix

`test_prior_placement` checks same-family prior open train and unexposed unrelated train, prior exact and transitive copies, incompatible ancestry and missing proof. `test_static_ancestry` checks 2 and 4 repaired to 3 under distinct witnesses and panel IDs, an unrelated site, one seat and both sweeps. Repeat both tests at phase 6 → 7a → 7b. No prior entry is a query, reference or assignable row.

### R9 · causal operand test

`test_causal_operand` in tracing requires an observed producer returning x if x≤3 else 4 and a consumer testing v≤3, both flipped to strict. At 3 expect F,F,F,T and at 2 all T. Reject a changed proof, broken middle hop, altered operand or a producer returning [x≤3,x] feeding [p[0],p[1]≤3] despite passing the mask pattern. Recheck at stage 6 and offline.

### R10 · endpoint and lane regressions

`test_causal_operand` rejects eager (g(f(x)) OR x==3) AND (f(x)≤3) AND g(x) with x=len(s) under all four matching masks, plus wrong terminal ordinal with equal return. Direct return g(f(x)) passes given full proof. `test_phase_succession` exercises two disjoint stores, forbidden cross-reads, no pre-6 transfer, missing coverage, replayed permit, crash after open commit, missing second child, no dependent execution, exact signed join reconstruction and aggregate-only release.

### R11 · independent numbering

`test_phase_succession` signs actual canonical test-authority entry bytes with 3 vs 6 open approvals and varying private attrition. Verify ordinal 1 in each lane independent of the other. Only opaque commitments may vary in open-visible requests when private counts change. Test stale parent, swapped local ordinals, replay across lanes, separate control domains, missing import, interrupted claim and offline replay.

### R12 · pre-join budget

`test_graph_budget` in diversity compares an admitted graph with complete parent output including prior data, independently enumerates piece products and sizes, rejects two disjoint wrappers of 1,024 nested functions before extraction, and checks inclusive limits and one unit above each. Verify no sweep or assignment on failure, identical counters and replay. Resource failures withhold even when deterministic estimates fit.

### R13 · roster and comparison test

`test_phase_succession` freezes two behaviors for one intake. Exercise missing or replaced complete trios, explicit exclusion and EMPTY, prior catalogue hash tamper and successful offline reconstruction. `test_comparison_mode` uses two linked train edits and a distinct third record. Expect a secondary-only solution, separate fresh grading and rates, 7a removal and 7b HOLD on a selected solve, incomplete or cross-mode substitution refusal.

### R14 · records

`test_typed_boundary`, `test_ticket_order` and `test_replay` exercise a nested list containing a record ordered z,a vs a,z, stale approvals, changed observation, duplicate fields, wrong type tags, exact order on round-trip and unchanged protocol IDs under metadata reordering.

### R15 · behavior tie

`test_proposal_order` and `test_phase_succession` match two signed requirements sharing an exact mutation tuple, starter and public witness. Reverse catalogue input before registration. Require identical parent chain, winner and duplicate accounting. Failure on the chosen witness never admits the suppressed alternative, even on replay.
