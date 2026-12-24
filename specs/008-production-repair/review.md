# Independent design review record · PR13

## Scope and baseline

22 December 2026. Owner Rohan. The design-only preflight covered six additions under `specs/008-production-repair/`. The owner approved proceeding. No code, dependency change, runtime ADR, model request, training, commit or publication was part of this milestone. The additional instruction requires an independent full review, resubmission after every substantive change and a fresh final review before code. No automatic progression from design to implementation.

The baseline is `cd36b5e7` on `feature/coding-rl-v1`. Prior modified README, architecture decisions, file map, progress and handoff, and the untracked V12 code, tests and specification were already present. Prior results stay immutable. See [starting evidence](spec.md#starting-evidence-and-regression-obligations). The postflight for this work concerns the documents and read-only audit only.

## Freeze and reproducibility

The [rubric](checklist.md) was saved first. Its raw SHA-256 is `bb642593f54c6e01dc9503c226ddede0ecec38accbd83e872f0c9f6ba214e045`. Use ten binary criteria independently on C01 through C12 and I. A missing point blocks the candidate. Require two consecutive clean assessments of the same bundle, the last by a new reviewer. No design score can certify a runtime result.

Exact bundle computation from the repository root in PowerShell follows. Line endings in input files matter. This append-only record is excluded to avoid a circular hash.

```powershell
@'
from pathlib import Path
import hashlib
root = Path('specs/008-production-repair')
names = ['spec.md','contracts.md','plan.md','tasks.md','checklist.md']
hashes = {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in names}
for name, value in hashes.items():
    print(name, value)
data = ''.join(f'{p} {v}\n' for p,v in hashes.items()).encode('ascii')
print('bundle', hashlib.sha256(data).hexdigest())
'@ | .venv/Scripts/python.exe -B -
```

## Candidate 1 · submitted for cold review

```text
spec.md       8f31574ac1a313f0b897b9da7702e0f08dcc7376b09b3dbe9d80a19c1e338a25
contracts.md  e8690c21be0d4a64aae755fd8e8c1a8e75377e3c7b4869e8e78aed43b8bcc614
plan.md       061d82a02311f108326aac3285767d9d5c4e7a5ae065ed85f2ec5d3300861e2e
tasks.md      8de455acb60a8b25ca49b98933ba2d5115402f6230a1f220dabb556fc07c97c4
checklist.md  bb642593f54c6e01dc9503c226ddede0ecec38accbd83e872f0c9f6ba214e045
bundle        6a407e604286b43658ca1f15c502ed53f399104b1581a5935bbc4a6e9c155268
```

Reviewer `pr13r1` received the five complete files, original V12 review, earlier critique register and the independent builder-check prompt. The reviewer is read-only. The design author owns remediation unless explicitly assigned elsewhere.

### Independent inputs to T05–07

Author's read-only rerun using `.venv/Scripts/python.exe -B -`, immutable SQLite and the release directory under `results/full-application-rl/v12/completion`. The check asserted exact equality of exported JSONL with the 52 rows in `training/<release>`. For each `protocol/paired/prompts` entry parse the JSON after its first newline. Extract calls in `reports` only, join to `response` by task prefix, then to `paired_grade` on the full key. Match declared locations to the extracted set and the calibration.CAUSES map to declared diagnoses, requiring the corresponding grader flags. The corrected read-only check exited 0. It found 10 prompt matches, five functions, six distinct expressions, 60 distinct provider response IDs, 60 diagnosis matches, 30 rewards of one per model and zero eligible recoveries. No fresh provider call.

For each row parse `messages[0]` after the first newline to obtain the source excerpts and `messages[1]` as the ordered answer. The A3 frequency test gives the following hashes over the matching task ID arrays encoded as compact JSON. Two tie policies yield 21 hits on *different* rows. The 52 rows contain 97 operations, 55 distinct, 28 entirely reused, 38 exact upstream restorations, zero tool messages and 52 identical quality scores.

| Tie rule | Exact matches | SHA-256 of ordered IDs |
| --- | --- | --- |
| Longest old substring, then first | 21 | `6c826baa328bb7d4f044deadcad200bef57910541b2fc13ce009c0fb0c6f9cae` |
| First | 24 | `7c702ae83ce2517fe3a6dd8843d4486aff08fd86d01f22bc52c3e9490a7c58a1` |
| Last | 21 | `454aa34e5f814ea6a5946c87b5d7bdd974efb36fdd662cc7b7d76ed3341886a1` |
| Shortest old substring, then first | 25 | `4bd3682ea73d8f20d370c3850febd65a4997de9bc9da427b6458542b31e6512a` |

The expression check raised ValueError for the original −1 count and returned [] for a clamp. Full package isolation, private regrading and the proposed T01–13 suite remain unrun. These version-specific measurements serve as regression inputs, never PR13 performance.

### Round 1 · HOLD · independent cold build

Verified bundle `6a407e60…`. Reviewer `pr13r1` independently reproduced the A3 counts and inspected the legacy revision exception. The builder's ranked questions concerned authentic test outcomes, noncircular receipts, dispatch authority across budget arms, bounded historical changes, separate role maps and the exact origin of training tokens. An incorrect answer could respectively reward a fake result, create an impossible first run, spend twice, exceed review capacity, contaminate a holdout or train the wrong objective.

| Subject | Score | Missing D criteria | Evidence in candidate 1 |
| --- | --- | --- | --- |
| C01 | 6/10 | 2,3,4,10 | contracts 19–25, T01, T12 |
| C02 | 8/10 | 2,10 | 29–35, 173–175, T02 |
| C03 | 7/10 | 2,3,10 | 39–49, 175, T03 |
| C04 | 7/10 | 2,5,10 | 53–63, 179–181, T04 |
| C05 | 4/10 | 2,3,5,7,9,10 | 67–79, 177, T05 |
| C06 | 7/10 | 3,5,10 | 83–89, 183–185, T06 |
| C07 | 7/10 | 2,3,10 | 93–105, T07 |
| C08 | 6/10 | 3,5,6,10 | 109–115, 179, T08 |
| C09 | 6/10 | 2,3,5,10 | 119–127, 187, T09 |
| C10 | 7/10 | 2,3,10 | 131–143, T10 |
| C11 | 8/10 | 2,10 | 147–155, T11 |
| C12 | 7/10 | 3,4,10 | 159–167, P2/P5, T12 |
| I | 3/10 | 2,3,4,5,7,9,10 | plan 77–126, T13 |

All findings below are blocking, open on candidate 1 and owned by the design author. References use C number followed by missing D numbers.

| ID and severity | Impact | Evidence and required change |
| --- | --- | --- |
| R1-01 Critical | C01 2/3/4/10, C07 2/10, I 2/4/10 | Six budget arms collide. An expired sender can spend. Specify arm key, atomic dispatch check and abandoned reservation handling. |
| R1-02 Major | C02 2/10, C03 2/3/10 | One record per family cannot yield 45 historical fixes. Define index cardinality, issue timeline, proposal operators, ticket construction and order. |
| R1-03 Critical | C04 2/5/10, C05 2/5/9/10, C08 5/10, I 5/10 | A candidate can print a plausible green test report. Authenticate public and native results independently, reject unobservable adapters. |
| R1-04 Major | C03 3/10, C05 3/7/10, I 3/7 | Twelve files permit 4,096 masks. Define intervention units, limits and full control cost. |
| R1-05 Major | C05 2/3/10, C03 10, I 2/3/10 | Qualification and release require future receipts. Define an acyclic provisional-to-release sequence and independent rejection. |
| R1-06 Major | C06 3/5/10, I 3/5 | A component can fill two cells and a third path masks hints. Require global assignment and distractor checks. |
| R1-07 Major | C07 3/10, C10 2/3/10, I 2/3/10 | The single role map cannot accept successor or replication cohorts. Separate profiles and collision scopes. |
| R1-08 Major | C08 3/5/6/10, I 5 | A retained comment and unchanged failure can simulate recovery. Require a relevant changed outcome and substantive retained intervention. |
| R1-09 Major | C09 2/3/5/10, C10 2/10, C11 2/10, I 2/5/10 | Reserialization adds tokens. Identical commands may have different effects. Attest bytes and project both masks. |
| R1-10 Major | C10 3/10 | Two zero LoRA factors yield dead gradients. Pin initialization and validate the first update. |
| R1-11 Major | C12 3/4/10, I 4/7/10 | Heartbeats can hide indefinite waits. P2 requires future P5/P6 cut points. Specify watchdogs, capacity workload and phased proofs. |
| R1-12 Major | I 9/10 | Public assertion IDs are legitimate in observations. Separate a sealed canary from a valid public ID. |

The cents trace produced the four intended outcomes. It stalled on provisional grade identity, trusted public evidence and edit-only reconstruction. Negative-count rejection, unknown liability after intent, missing-pair suppression and rejection of pooled deterministic groups were coherent. Pre-intent recovery and replication routing were undefined. The reviewer confirmed the main episode and policy-time bounds and disputed the historical mask bound.

## Candidate 2 · submitted for full retest

```text
spec.md       8f31574ac1a313f0b897b9da7702e0f08dcc7376b09b3dbe9d80a19c1e338a25
contracts.md  db23f55e5b662bbed29d52a1be4883deab0ffda4dbec95567647cf3e98a6a318
plan.md       dde4577cb507fb019f7afb6c232ad86f14604e4f438e68dc12f7122a4bf0ae6e
tasks.md      72881ec8ab9a8296f6e32d176a159ed5700aabd3c4aaeb71aa70fa2e95aa93b9
checklist.md  bb642593f54c6e01dc9503c226ddede0ecec38accbd83e872f0c9f6ba214e045
bundle        5b31164d014e01c8e0caabd50868d044c992a3aeb909946d3ac9ed18bd316bd9
```

### Author resolutions awaiting reviewer verification

| ID | Revised requirement | Retest |
| --- | --- | --- |
| R1-01 | Dispatch authority binds arm, epoch, grant, outbound mutex, UNSENT and UNKNOWN. | T01 reserve_send_cut and T07 arm_and_profile_keys |
| R1-02 | Sources and interventions retain all eligible changes and bound observed transformations and public projections. | T02 many_sources_one_family and T03 units_and_order |
| R1-03 | Isolated native controller and supervisor public probes compare results outside candidate control. | T04 public_proof and T05 native_controller |
| R1-04 | Up to three atomic units. Four- and twelve-file historical proposals rejected. Recalculated mask and guest-hour ceilings. | T03 units_and_order |
| R1-05 | Separate ControlLock, Qualified, cohort, verified stage, T13 and publication. | T13 receipt_dag |
| R1-06 | Global component assignment and target coverage in the presence of distractors. | T06 global_assignment |
| R1-07 | Explicit dev-only successor and all-sealed replication maps. | T07 arm_and_profile_keys, T13 receipt_dag |
| R1-08 | Changed failed outcome, retained executed span, independent public probe and single-reversion proof. | T08 authentic_recovery |
| R1-09 | Preserve raw model ranges. Verify and export primary and edit-only masks. | T09 action_provenance, T11 two_loss_views |
| R1-10 | Seeded nonzero A, zero B, explicit scaling and likelihood parity. | T10 lora_first_step |
| R1-11 | Monotone watchdogs, two-slot admission and staged host, data and trainer proof. | T12 watchdog_phases |
| R1-12 | Distinct sealed canary and legitimate public ID. | T13 fail_closed_lineage and receipt_dag |

All named retests here and below are reviews of proposed assertions. They do not imply that any PR13 executable test exists.

### Round 2 · HOLD · pr13r1

Verified candidate 2 and frozen criteria. All R1-01 through R1-12 retests closed on candidate 2 under the resolutions above. The cold walkthrough verified the substantive partial repair and single-edit reversion, both masks, stage before access, failure on a private challenge, pre-intent release, UNKNOWN hold, sealed replication and zero-signal exclusion. It exposed a public-only failure that could escape terminal grading.

| Subject | Score | Missing D criteria | Candidate 2 evidence |
| --- | --- | --- | --- |
| C01 | 10/10 | None | 19–25, 193–199, T01 |
| C02 | 9/10 | 10 | 29–35, 203, T02 |
| C03 | 9/10 | 10 | 39–49, 205–207, T02/T03 |
| C04 | 10/10 | None | 53–63, 211–215, 251, T04 |
| C05 | 6/10 | 3,5,9,10 | 71–77, 177, 215, T05 |
| C06 | 10/10 | None | 83–89, 183–185, 236–241, T06 |
| C07 | 7/10 | 3,5,10 | 97–101, 179, 205, 215, T07 |
| C08 | 10/10 | None | 109–115, 215–217, T08 |
| C09 | 8/10 | 3,10 | 123, 125, 187, 245, T09 |
| C10 | 9/10 | 10 | 135–141, 241, 247, T10 |
| C11 | 10/10 | None | 147–155, 233–245, T11 |
| C12 | 10/10 | None | 159–167, 213, 251–253, T12 |
| I | 6/10 | 3,5,9,10 | plan 99–126, T13 |

| ID and severity | Impact | Evidence and mandatory change |
| --- | --- | --- |
| R2-01 Critical | C05 3/5/9/10, C07 10, C10 10, I 3/5/9/10 | A repair can fail only the reported example. Rerun mandatory public cases in every admissible grade, bound their cost and test each consumer. |
| R2-02 Major | C07 3/5, C09 3/10, I 5/10 | A constant predictor can copy fail/pass from the ticket. Remove diagnostic credit and test copying explicitly. |
| R2-03 Minor | C02 10, C03 10, I 10 | T02 relies on a future generator. Split the seven-change assertion at the P2/P3 boundary. |

## Candidate 3 · submitted for full retest

```text
spec.md       8f31574ac1a313f0b897b9da7702e0f08dcc7376b09b3dbe9d80a19c1e338a25
contracts.md  7ac94baef7437ed32a93b7df626568fe06242a7e4758912291ec8f9dfd910f3a
plan.md       db5ea99c3efd0bf9ab46dc02ed55c45f10d80f3e24f5d115cedf5ff50e0d955f
tasks.md      58495f7234125fbaf6b63a9d71d64f42cdfd6480dceb0561b00cdc4746ca7a31
checklist.md  bb642593f54c6e01dc9503c226ddede0ecec38accbd83e872f0c9f6ba214e045
bundle        0e8b930b590fdc425533b28d57dc497be5305452f2b592dfa35bfa1a74f09daa
```

Design author resolutions pending verification. R2-01 adds an independently authenticated 60 s public panel to each repeat and revises control costs in the plan. T05 public_only_failure and T13 all_consumers_require_public check both supervised and evaluation paths. R2-02 removes the prediction field and measures actual public test use. T07 observable_workflow and T09 ticket_copy_scores_zero distinguish actions from repeated labels. R2-03 requires seven source records at P2 and seven proposals at P3 with the same fixture. The policy clock calculation was also tightened to exactly 409.5 maximum hours for the scheduled cells before grading and retries.

### Round 3 · first clean review · pr13r1

Verified the entire candidate 3 bundle and original checklist. No consequential builder questions remained for this reviewer.

| Subject | Score | Missing | Evidence in candidate 3 |
| --- | --- | --- | --- |
| C01 | 10/10 | None | 19–25, 193–199, T01 |
| C02 | 10/10 | None | 29–35, 203, T02 |
| C03 | 10/10 | None | 39–49, 175, 205–207, T03 |
| C04 | 10/10 | None | 53–63, 179–181, 211–215, 253, T04 |
| C05 | 10/10 | None | 67–79, 177, 211–217, T05 |
| C06 | 10/10 | None | 83–89, 183–185, 238–243, T06 |
| C07 | 10/10 | None | 93–105, 179, 193, 242, T07 |
| C08 | 10/10 | None | 109–115, 215–219, T08 |
| C09 | 10/10 | None | 119–127, 187, 247, T09 |
| C10 | 10/10 | None | 131–143, 243, 249, T10 |
| C11 | 10/10 | None | 147–155, 233–235, 247, T11 |
| C12 | 10/10 | None | 159–167, 213, 253–255, T12 |
| I | 10/10 | None | 223–243, plan 77–127, T13 |

Closed R2-01 on contracts 77, 177, 215–217 and T05/T13. Closed R2-02 on 97, 123, 179 and T07/T09. Closed R2-03 on tasks 131–132. All earlier retests remained closed. The independent walkthrough distinguished natural recovery from pre-edit compliance, confirmed the submission and no-submit public-only failure rule, ordered both masks before release, and held unknown charges, missing comparisons and deterministic reward groups. Reconciled 45/45/60, the 2,448 and 750 episode bounds and 409.5 policy-clock hours. Qualification control upper limit of 24,000 guest-hours excludes overhead. No implementation or runtime evidence conferred. Submitted the unchanged five-file bundle to `pr13fresh` with no prior review history or scores.

### Round 4 · fresh assessment · HOLD · pr13fresh

The new reviewer independently verified candidate 3 before reading any earlier scores. Four findings reset the clean-review count. No changes to the rubric.

| Subject | Score | Missing D criteria | Evidence on candidate 3 |
| --- | --- | --- | --- |
| C01 | 10/10 | None | 17–25, 193–199, T01 |
| C02 | 10/10 | None | 27–35, 175, 203, 211, T02 |
| C03 | 10/10 | None | 37–49, 175, 205–207, T03 |
| C04 | 10/10 | None | 51–63, 179–181, 213–215, 253, T04 |
| C05 | 7/10 | 3,4,10 | 65–79, 177, 211–217, T05 |
| C06 | 10/10 | None | 81–89, 183–185, 238–243, T06 |
| C07 | 7/10 | 3,6,10 | 91–105, 215, T07 |
| C08 | 10/10 | None | 107–115, 179–181, 215–219, T08 |
| C09 | 8/10 | 3,10 | 117–127, 187, 247, T09 |
| C10 | 8/10 | 3,10 | 129–143, 249, T10 |
| C11 | 10/10 | None | 145–155, 234–236, 247, T11 |
| C12 | 10/10 | None | 157–167, 193–199, 251–255, T12 |
| I | 8/10 | 3,10 | plan 77–127, contracts 221–243, T13 |

The cold walkthrough traced the four cents masks, role lock, public recovery and projection. It rejected an invalid clamp, held an ambiguous outbound send, blocked an incomplete comparison and excluded deterministic reward groups. The following decisions were still ambiguous. All four findings are major and affect integration D3/D10. Each named component owner is the design author.

| ID | Subject and criteria | Evidence and required change |
| --- | --- | --- |
| F1 | C05 3/4/10 | Patch-caused missing import can also cause inventory loss. Establish pre-collection attribution, control health and precedence. |
| F2 | C07 3/6/10 | A passing final probe can lack a pre-edit call. Specify which evidence dispatches expert collection. |
| F3 | C09 3/10 | A diagnostic baseline failure could mask a useful original action. Define the precise cutoff and both bit vectors. |
| F4 | C10 3/10 | Family effects rounded before bootstrap can change sign at zero. Pin resampling and exact decisions. |

## Candidate 4 · submitted for full retest

```text
spec.md       8f31574ac1a313f0b897b9da7702e0f08dcc7376b09b3dbe9d80a19c1e338a25
contracts.md  a9ed411d8884400ff6aad25c1b53590248302915c362f00d1a53b504f5a0a5bf
plan.md       db5ea99c3efd0bf9ab46dc02ed55c45f10d80f3e24f5d115cedf5ff50e0d955f
tasks.md      f04c2a67d169506fb09b4a8d6a9f970b2cb77d327c235a22f32ec8aa71c57ca1
checklist.md  bb642593f54c6e01dc9503c226ddede0ecec38accbd83e872f0c9f6ba214e045
bundle        399a8bde72d1fd855eb119981750c18c07673265a17139ef1b0ed015d77b50d1
```

F1 now checks a fresh same-image reference and requires two matching, independently attributable failures before bypassing collection (T05 import_attribution). F2 requires a policy-invoked passing final probe on a successful teacher draw, with pre-edit compliance separate (T07 test_backed_teacher). F3 retains the successful diagnostic action on the original starter with no tool-text targets and masks a later failed repair prefix (T09/T11 baseline_probe_masks). F4 fixes the family order, exact numerators and index stream (T10 claim_golden_stream). T13 decision_boundaries covers all four joins.

The author's independent read-only CPython 3.12.16 arithmetic check drew 100,000 indices using a local Random(13) stream. Its byte digest is `ede05ae91c1a50a864a8921da0629fc16ac600608f2a33cd511624a384d914d9`. The counterexample gives 249 negative and 20 zero resampled numerators, quantiles 0/1,800 and 535/1,800. Its mean passes the effect floor but its lower bound fails. Ten 9s pass. Ten 8s fail. These are deterministic fixtures and convey no measured model gain.

### Round 5 · HOLD · pr13fresh

Verified the complete candidate 4 bundle. F1 passed on qualified policy submissions. F2 closed with dispatch outcomes deny, allow, allow, deny. F3 closed with distinct byte-aligned baseline and revision masks. F4 closed with an exact lower endpoint of zero. The walkthrough reconfirmed the cents controls, invalid clamp, lease and spend handling, holdout and missing-pair rules and rejection of zero-signal groups. It uncovered an initial dependency introduced while addressing F1.

| Subject | Score | Missing D criteria | Evidence in candidate 4 |
| --- | --- | --- | --- |
| C01 | 10/10 | None | 17–25, 199–205, T01 |
| C02 | 10/10 | None | 27–35, 181, 209, T02 |
| C03 | 10/10 | None | 37–49, 181, 211–213, T03 |
| C04 | 10/10 | None | 51–63, 185–187, 219–221, 259, T04 |
| C05 | 7/10 | 2,3,10 | 67–81, 183, 217–223, 229–237, T05 |
| C06 | 10/10 | None | 83–91, 189–191, 244–249, T06 |
| C07 | 10/10 | None | 93–107, 221, T07 |
| C08 | 10/10 | None | 109–117, 185–187, 221–225, T08 |
| C09 | 10/10 | None | 119–131, 193, 253, T09 |
| C10 | 10/10 | None | 133–149, 255, T10 |
| C11 | 10/10 | None | 151–161, 240–242, 253, T11 |
| C12 | 10/10 | None | 163–173, 199–205, 259–261, T12 |
| I | 7/10 | 2,3,10 | plan 77–127, contracts 229–249, T13 |

**F5 · Major · C05 and I D2/3/10 · grading design owner.** Candidate 4 line 79 requires a successful qualification for the first positive control, conflicting with 229–237. Explicitly authorize those checks under provisional inputs and prevent a missing import from satisfying a behavioral negative. Retest from empty storage, including failed alternative, dependency drift and missing startup evidence.

## Candidate 5 · submitted for full retest

```text
spec.md       8f31574ac1a313f0b897b9da7702e0f08dcc7376b09b3dbe9d80a19c1e338a25
contracts.md  cce9909010e1988d845871622ff678a91c2f4a59d4f7a64869eeeccf0c175b2e
plan.md       db5ea99c3efd0bf9ab46dc02ed55c45f10d80f3e24f5d115cedf5ff50e0d955f
tasks.md      4b2ff8c46e4400339273607c52bee5e1cdebc4b2a0fae1364eafbfb33c1dfae3
checklist.md  bb642593f54c6e01dc9503c226ddede0ecec38accbd83e872f0c9f6ba214e045
bundle        77f4effe95e45409dd4fbbd42e1380f4f98df1945b26ba43af9f679f3ec907d6
```

Author resolution for F5. C05 cold qualification starts with the C02 baseline and signed ControlLock. Run two reference and two alternate grades before the remaining controls. A successful Qualified record is required only downstream. T05 and T13 qualification_from_empty_store cover the positive path and each missing prerequisite. Scope violations, pre-collection failures and behavioral negatives have separate dispositions.

### Round 6 · first clean review of candidate 5 · pr13fresh

Reviewer verified the complete candidate 5 digest and original rubric. All F1–F5 resolved for this reviewer. The walkthrough reached a valid internal release from empty storage, vetoed a bad clamp under a preserve-errors contract, kept unknown spending encumbered, withheld the claim at the zero endpoint and refused pooled deterministic rewards. The reviewer confirmed no open design findings and no runtime signoff.

| Subject | Score | Missing | Evidence in candidate 5 |
| --- | --- | --- | --- |
| C01 | 10/10 | None | 17–25, 199–207, T01 |
| C02 | 10/10 | None | 27–35, 183, 211, T02 |
| C03 | 10/10 | None | 37–49, 183, 213–215, T03 |
| C04 | 10/10 | None | 51–63, 187–189, 221–223, 261, T04 |
| C05 | 10/10 | None | 65–83, 185, 219–225, T05 |
| C06 | 10/10 | None | 85–93, 191–193, 246–251, T06 |
| C07 | 10/10 | None | 95–109, 201, 223, T07 |
| C08 | 10/10 | None | 111–119, 187–189, 223–227, T08 |
| C09 | 10/10 | None | 121–133, 195, 255, T09 |
| C10 | 10/10 | None | 135–151, 257, T10 |
| C11 | 10/10 | None | 153–163, 242–244, 255, T11 |
| C12 | 10/10 | None | 165–175, 221, 259–263, T12 |
| I | 10/10 | None | plan 77–127, contracts 229–251, T13 |

Dispatched the identical five files to `pr13final` for fresh independent assessment without access to this review record or earlier scores.

### Round 7 · fresh final review · PASS · pr13final

The final reviewer read the entire candidate 5 design and execution plan, original project rules, goals, ADRs, V12 evidence and critique register without seeing earlier PR13 assessments. The ordered digest matched both before and after assessment. Every entry below earned each of D1–D10. No open substantive finding, missing point or unresolved consequential builder question.

| Subject | D1–D10 | Score | Independent evidence and counterexample |
| --- | --- | --- | --- |
| C01 | 1111111111 | 10/10 | 17–25, 199–207, T01. Unknown charge freezes the grant, stale worker cannot retry. |
| C02 | 1111111111 | 10/10 | 27–35, 183, 211, T02. Fork, initial issue revision, wheel drift and seven independent sources. |
| C03 | 1111111111 | 10/10 | 37–49, 183, 213–215, T03. Unrelated defects, compensating subsets and literal variants. |
| C04 | 1111111111 | 10/10 | 51–63, 187–189, 219–225, 261, T04. Stale epoch, protected files, links, missing teardown and fixture-only replay. |
| C05 | 1111111111 | 10/10 | 65–83, 185, 219–225, 238–240, T05. Clamp, alternate, false native report, public-only error and missing import. |
| C06 | 1111111111 | 10/10 | 85–93, 191–193, 246–251, T06. Distractor, transitive clone and scarce cell matching. |
| C07 | 1111111111 | 10/10 | 95–109, 187, 201, 250, T07. Saturation, pooled deterministic tasks and grader-only teacher proof. |
| C08 | 1111111111 | 10/10 | 111–119, 187–189, 223–227, T08. Comment-only partial edit, false pass and resumed attempt. |
| C09 | 1111111111 | 10/10 | 121–133, 191–195, 255, T09. Lookup variants, changed paths, overwritten edits, forced bytes and diagnostic masks. |
| C10 | 1111111111 | 10/10 | 135–151, 257, T10. Stale likelihood, zero signal, KL rollback and exact claim threshold. |
| C11 | 1111111111 | 10/10 | 153–163, 241–244, 255, T11. Revoked rights, wrong totals, missing parent or swapped mask. |
| C12 | 1111111111 | 10/10 | 165–175, 221, 261–263, T12. Slot pairs, watchdogs, stale backup, interrupted publication and cost denominator. |
| I | 1111111111 | 10/10 | 229–251, plan 94–143, T13. Cold qualification and release order, separate profile boundaries. |

**Cold walkthrough.** The reviewer carried the signed amount task from baseline through four masks, two positives twice, remaining controls, global assignment, student 3/8 and tested teacher 2/3, expert correction, reversion, loss masks, staging and readable registry pointer. Unsupported obligations were quarantined. Import-only negatives could not satisfy a behavior check. The reviewer distinguished policy zero from missing dependency null, a verified unsent reservation from an unknown send, and one bounded local replay from an extra policy draw. Missing pairs suppressed comparisons. A descriptive pilot never became a claim. Uniform groups produced no eligible prompt or optimizer movement.

**Arithmetic retest.** The fresh reviewer independently reproduced the first bootstrap row [4,4,2,3,2,3,2,2,1,8], the endpoint numerators 0 and 535, cohort totals, 2,448 and 750 episode bounds, 24,000 maximum hosted turns, 409.5 policy-clock hours and 24,000 guest-hours for the bounded control set before overhead. The zero endpoint correctly withheld the claim.

## Final disposition and postflight

**Design PASS · candidate 5 · 22 December 2026.** Two consecutive clean assessments on `77f4effe95e45409dd4fbbd42e1380f4f98df1945b26ba43af9f679f3ec907d6`. All 20 findings have recorded resolutions and retests. Earlier scores remain visible. The rubric is unchanged. The 10/10 decisions describe conformance to this project's frozen design criteria only.

- The six untracked additions are [spec](spec.md), [contracts](contracts.md), [architecture and plan](plan.md), [work orders](tasks.md), [rubric](checklist.md) and this record. No prior work was overwritten. No application, dependency, ADR, living project document, data or frozen result was edited for this milestone.
- Read-only checks from the repository root used `git status --short`, `git diff --stat -- specs/008-production-repair`, its cached counterpart and `git ls-files --others --exclude-standard -- specs/008-production-repair`. The six additions appear only in the untracked listing. The separate V12 work and pre-existing tracked changes remain outside this scope.
- Inline `.venv/Scripts/python.exe -B -` checks examined saved UTF-8 documents, local file links, Markdown fence balance, section numbering, test names, conflict markers, common secret patterns and the bundle digest. The specification contains 55 distinct named future tests. The read-only V12 and arithmetic checks above succeeded. No PR13 executable test suite exists yet.
- **Runtime HOLD.** No source onboarding or native proxy coverage measured. No guest, throughput, cost, recovery-yield, optimizer or transfer claims. Required inputs include verified source and output rights, independent human reviewers, an approved Linux KVM runtime and image locks, host capacity, real campaign grants and model snapshots. The solver cap, historical yield, admissible alternatives, mixed rewards and sufficient recoveries may all stop the pilot. A failure to meet a gate must remain visible.
- The first proposed build step is P1 with a temporary local, no-spend vertical slice. It remains separate from this handoff. No implementation, installation, paid call, training, commit or external release is authorized by this record.
