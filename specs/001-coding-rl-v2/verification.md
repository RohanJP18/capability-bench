# Evidence guide

## Observed control results

Harbor 0.28.0 with Docker 29.10.2 and Compose 5.8.1 ran each control in a fresh local environment with a separate verifier. No retry, exception or missing reward occurred in these six runs. CLI time includes provisioning. The three versions of each task use identical tickets, starters and grading logic. The alternative changes only the installed solution.

| Task | Reference | Unchanged starter | Alternative |
|---|---:|---:|---:|
| Gateway | 1 in 20.219 s | 0 in 16.766 s | 1 in 19.203 s |
| Capacity invoice | 1 in 30.641 s | 0 in 17.672 s | 1 in 39.906 s |

Source task hashes are in `evidence/frozen.json`. The local launcher staged a network-disabled Compose overlay, which changes Harbor's native checksum. Both source and staged file digests are present in `evidence/harbor/*/summary.json`. The launcher's initial synthetic smoke tests were engineering probes. A malformed synthetic response once caused an unrelated toy grader to raise a type error, producing no valid reward despite a successful CLI exit. The final launcher checks the actual job error state and the reward. The two shipped graders assert response structure before using values.

## What the assertions test

| Public rule | Test method | Example |
|---|---|---|
| Transaction order, simultaneous edits, rollback | Replay tentative edits, retain prior state on rejection, commit only accepted transitions and check later state | Systems case 3 and all eight residual masks |
| Release timing and lag ownership | Expire retained drains before each tick, with independent release policy and old quantities | Systems case 4 plus same-tick and replacement fixtures |
| Surviving gateways, surge rounding, CPU and RAM | Enumerate the complete set of small valid proof pairs, then check stress acceptance against replayed load intervals | Cases 1 and 8 isolate reserve and rollback. Both valid workers differ on 8 of 17 small answers |
| Winner per supplier, latest corrections, tombstones and pool transfers | Snapshot replay ranks each row at every quote cutoff and recalculates the active set | Billing cases 3, 4 and 7 plus seeded histories |
| Capacity-minutes, peak, ties, episode boundaries, rounding, cancellations | Validate six integer fields per quote. Reconstruct independent blocks for load and compare small histories with exact direct replay | Billing cases 5–6, large integers, 1/15/16/29-minute boundaries |
| Protocol and runtime | Strict JSON decoder, line count, integer types, output cap, process exit and elapsed deadline | Both applications use fresh process state for the full functional batch and a second stress batch |

**One-bad-response check.** For systems, replace only the answer to request index 3 with the starter's output, keeping 16 correct answers. The final edit at tick 4 should be accepted. The starter claims `[0,0]` because three stale RAM entries inflate demand from two to five against a limit of four. The check rejects that single false proof. For billing, replace request index 6 only, keeping 20 correct answers. The second quote reports 48 capacity-minutes and zero cents. The correct quote has 448 capacity-minutes and a 48-cent charge. The harness gives zero in both isolated tests. The local NOP fails earlier in each full batch.

**Independent challenge.** The `challenge` command uses seed 990413 outside the packaged cases. For 128 gateway logs it checks 1,280 transactions. It substitutes acceptance plus every pair of four destinations and four scenarios into an otherwise correct history. All 2,630 valid substitutions passed and all 19,130 invalid ones failed. For 128 additional billing histories it explicitly expands each service minute for 1,536 quotes. Both workers, direct replay and tiled replay matched. These finite samples cannot establish universal correctness.

**Stress.** The gateway test contains 109,500 transactions in two requests. One spare covers 19,000 primary zones. The invoice test contains 44,995 booking rows and 27,566 quotes. Windows Python subprocess reference times including launch and I/O were 1.200 s and 3.049 s respectively. Separate checks took 0.557 s and 9.205 s. The alternative times were 0.943 s and 4.057 s, with 0.614 s and 9.256 s of checking. These are single runs on this machine, without a guarantee for another host.

**Regression.** The scoped V2 suite passed 94 tests under Python 3.12.16. Ruff 0.17.7 checked formatting and lint. The V2 directory is a separate test package to avoid a filename collision with legacy tests. Two unrelated legacy tests that construct protected confirmation cohorts were intentionally omitted from repository-wide regression runs. The commands and final counts are in the repository handoff.
