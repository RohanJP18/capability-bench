# M1 handoff — awaiting Rohan's acceptance

Owner approved M1 offline implementation and safeguards. No commit authorized. Clean M0 base 6d465ccfe5cb05cd571b82eab098c74109fe0bdc. Implementation remains dirty and untracked. See [actual file map](../architecture/file_map.md) and [progress](progress.md).

CLI loads strict YAML, generates the seeded [3,3] fixture with P1=B and validates an independent matching. Only the public projection goes to the scripted client. Direct verification accepts both solutions. SQLite stores private validation evidence and atomic terminal results. Analysis streams saved scores. No network or credential required. Git must be accessible for demo provenance.

## Reproduce from project root in PowerShell

Use the existing environment. Create results if absent. Use a fresh test directory for each run.

```powershell
$uv = "$HOME\.local\bin\uv.exe"
$tempPath = "results/pytest-" + [guid]::NewGuid().ToString("N")
& $uv run --offline --no-sync pytest -q --tb=short -p no:cacheprovider --basetemp $tempPath
& $uv run --offline --no-sync ruff check --no-cache .
& $uv run --offline --no-sync ruff format --no-cache --check .
$env:PYTHONPATH = (Resolve-Path .\src).Path
.\.venv\Scripts\python.exe -m capability_bench.cli demo --config configs/m1_mock.yaml --db results/m1.sqlite3
.\.venv\Scripts\python.exe -m capability_bench.cli analyze --db results/m1.sqlite3 --experiment m1-mock-v1
```

39 tests passed, lint and format passed. Demo twice and separate analysis exited 0. The second demo skipped both completed IDs. Database integrity returned ok and foreign key check returned no rows. Experiment m1-mock-v1, task 36bb31ebda6358223e6ca123a0b5d59538dfb2c0f6b17f24a40528c9c26322c2, derived seed 8727317201748682056. Verified 20 file hashes, fingerprint bb3120579dad036754d19974c85db09ade07e3749ce44913066d8a9bdbdb441b. Changed source or Git provenance can conflict with the saved experiment. Preserve the original database and use a distinct ignored database for a new provenance snapshot.

Rewards 1 and 0 from two scripted responses, no exclusions, $0. No capability result. Sparse construction uses O(n+E) work and space. Matching uses O(V+E sqrt(V)) time and O(V+E) space. Direct checks use expected linear work in graph and answer size. Durable per-job writes may limit throughput. No load profile, live access or automatic recovery. Interrupted jobs require review. No ADR changes. Await explicit acceptance and separate commit permission.

## Overnight M1 audit

overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. This supersedes the older uncommitted status above. Original source fingerprint confirmed. Baseline 38 passed, CLI replay blocked by Git access. Repaired suite 41 passed and Ruff clean. Use fresh databases. Original DB and sidecars unchanged. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M2

AC-03/04 passed. M2d 49 passed in 1.41 s, Ruff lint and format clean. Development manifest 8a9a9905 has 27 seeded instances across 15 structures. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M3

AC-05/06/07 offline gates passed. M3b 56 passed in 1.68 s, Ruff clean. quality.sqlite3 manifest 7167e0ed, quality.jsonl 27 accepted variants, 15 eligible. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M4

Offline AC-07–10 passed. M4c 74 passed in 2.84 s, lint and format exit 0. M4c.sqlite3 contains 30 mock results, replay skipped 30. No live transport enabled. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M5

Offline AC-11/12 passed. M5a 76 passed in 3.09 s, Ruff clean. M5a-report/report.md and summary.json, byte-identical summary on rerun. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M6

AC-13 passed. M6a 77 tests passed in 3.23 s, both Ruff checks and load matrix exit 0. 10k unique build and 20k mock rollouts across five ledgers. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M7

M7 offline preparation complete only. AC-14 live evidence unavailable. M7 suite 77 passed in 3.18 s, Ruff clean. M6 remains highest fully checked offline engineering milestone. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## M7-A | 2026-12-14

Use the existing Python environment and src import path. Run python -m capability_bench.cli m7a dry-run screen-v1 after local freeze. The owner runbook, cleanup proposal and unverified pricing assumptions are in ignored results/m7a-v1/M7A_READINESS.md. The full screen is descriptive. Public graph templates and all S1 patterns are ineligible for structurally fresh confirmation. Do not force-add results. Review tracked history and the 24 inaccessible pytest entries. No paid authorization, remote changes or M8.

## M7-B.1 | 2026-12-14

Stop for owner acceptance. Use the M7B_POSTFLIGHT.md runbook under results/m7a-v1 for future supervision. The new source digest is 31f88a118bc82a01eca7f4449140b8ed4001e3f5c37602f49fc914d9d44d42ee. Preserve prior frozen inventories. Reserve smoke-b1 for the authorized owner freeze, with one campaign.sqlite3 for all stages. M7-B.2 requires verification of prices, framing and quotas before setup and separate authorization for two metadata GETs. M7-B.3 needs exact digest approval and repeats both GETs in the launch process before up to two inference POSTs. Smoke admission is capped at $0.25 within $8 and 162 campaign requests. These application limits cannot guarantee external billing. No screening approval.

## M7-C | 2026-12-14

Smoke and screening are closed in the shared campaign with 38 inference requests, $0.094700 accounted and no halt. Preserve both completed stages and frozen inventories. Keep the private results/m7a-v1/M7C_POSTFLIGHT.md local. Review its Section 5 before any follow-up. The existing CLI cannot launch another live design under the completed screening fingerprint. M7-D design, engineering and paid execution await approval. No confirmation or M8.

## M7-D.1 | Offline H3 preparation

Rohan accepted screening. The local followup-d1 H3 inventory is frozen for review. Use the M7D1_POSTFLIGHT.md runbook only after separate paid approval. Budget envelope $1.713910 for 32 requests with no retries. The shared ledger remains at 38 calls and $0.094700. Never initialize it again or rewrite smoke and screening fingerprints. Previous source snapshot and audit under results/m7a-v1/m7d1-v1. The historical inventories remain bound to the earlier source. No H1, H2, confirmation or M8 authorization.

## M7-D.2 | Stop before real campaign changes

Preserve results/m7a-v1/private/planning-pilot-d2-v1 and original m7d2-v1/selected. First read results/m7d2-readiness-v1/RECOVERY_VALIDATION.md and PILOT_READINESS.md. The only resolution writer is for disposable copies, with a simulation-specific decision. An owner-scoped transaction requires separate review and authorization. Never promote a rehearsal database. D.1 stays incomplete, never retry it. No live inference until separate approval. Any source edit invalidates restoration and requires a fresh version. The simulation ledger is mock data. No M8.


## M7-D.3 | Await separate registration and paid decisions
Supersedes the old D.2 operational handoff. Never reapply ADR-021 or reopen the pilot. The real ledger has no ADR-022 registration yet. Read results/m7d3-readiness-v1/CALIBRATION_READINESS.md. Preserve results/m7a-v1/private/planning-calibration-d3-v1 and results/m7d3-v1/proposal. Both the source and predecessor snapshot must match before registration. Stage planning_calibration_d3_v1 allows 12 calls, $0.571195 conditional application ceiling, zero retries. The only prior D.3 results are mock data, including the disposable mock-owner2 CLI rehearsal, which uses live-format records. Never promote a copy. No M8.


## M7-D.3 | Stop before production recovery
Supersedes the old fresh launch instructions. Never re-register D.3, rerun D.1, refreeze tasks or use ordinary resume for this incident. Preserve results/m7d3-recovery-v1/before and the original private inventory. Review OWNER_RECOVERY.md and CONTINUATION_READINESS.md there. First obtain owner authorization to acknowledge Q2b while retaining $0.0475925, then separately authorize up to eight remaining calls at $0.381825 conditional exposure. No paid permission yet. A second incident requires new review. Offline copies contain both historical and simulated observations. Never treat the rehearsals as live research. No M8.

## M7-D.4-B | Current handoff

Supersedes the D.3 pending incident instructions. D.3 is sealed with an exclusion. Do not resume it. Preserve both historical liabilities and the D.4-B before archive. The existing 93-call campaign remains unmodified. No external checks or live authorizations during this milestone.

Review results/m7d4b-v1/M7D4B_POSTFLIGHT.md and M7D4B_READINESS.md. The frozen state-interference-d4-v1 proposal permits eight calls at most with zero retries and $0.430110 application reservation under existing limits. First accept the offline milestone, then authorize registration and paid execution separately. Never register a rehearsal database. If evidence drifts or an attempt becomes uncertain, stop and investigate. Keep 24 requests for confirmation. The current integration tests require the preserved pre-registration baseline. No commit or M8 authorization.


## Current handoff, M7-D.5 supersedes the D.4 launch instructions above

Main c816255 with pre-existing local changes. Offline full-inventory experiment discovery-d5-v1, stage discovery_d5_v1, source e00a51ef6a70691f2cdd849a8e8de0c35f0c856426f92cd66d967e3142629a24. Review results/m7d5-v1/M7D5_POSTFLIGHT.md, M7D5_READINESS.md and private inventory/manifest.json. Keep all ignored artifacts local. The unused D.4 registration remains in the original ledger. Never launch it alongside D.5. Original exposure $0.6606375, 93 calls. No D.5 owner transaction has occurred. Review ADR-025, conditional coverage and prior pricing before the distinct registration and paid gates. Stay within $50 inclusive, reserve 24 calls and $1.337280 for confirmation. No retries or automated uncertainty recovery. No confirmation access, commits or M8. Preserve this implementation and all evidence for further owner review.


## Current handoff | M7-D.5-R, pending separate gates

Main c816255 with earlier uncommitted changes. Preserve both the evaluated v1 tree and ADR-026 source bytes. Read results/m7d5-recovery-v1/M7D5_RECOVERY_READINESS.md and M7D5_RECOVERY_POSTFLIGHT.md. Local pre-recovery audit.py and run_tests.py full1 produced the candidate grant and 257 passing tests. Use a new label for another test run. No confirmation access.

Live campaign still halted uncertain at 97 calls, 744630000 nanodollars. Gate A only after explicit approval verifies backups, records the incomplete v1 resolution and registers discovery_d5_v2. Review the resulting 97-call receipt independently before requesting separate Gate B approval. Never relaunch v1 or replay an uncertain request. Use the independent watcher while active. Stop it before quiescent inspection. Only an independently reviewed, fully reconciled prefix may use resume-v2. Keep the original 631 tasks, report protocols separately and preserve the conditional funding stop. No recovery, metadata checks, paid continuation, commits or M8 performed for this offline milestone.

## S1 | Independent offline exercise, separate from M7-D.5-R

At c816255 on main, original uncommitted M7 work retained. The S1 seed is 4619 and the development manifest SHA-256 is d643e1d280d0580b9f1dd9a1c1a0b0521aa02484a199b7ace0426e95c051d232. See docs/research/swarm_recovery.md for replay and fresh-run commands. Preserve results/swarm-s1/run and use a new output directory for reruns. Results are scripted. No provider, assessment or confirmation inputs. No runtime dependencies added. Package and checks are under results/swarm-s1. No changes to the campaign, recovery authorizations, source hashes or model budgets. No commit or live follow-up authorized by this exercise.

## Coding RL release 1 | independent study

Local feature/coding-rl-v1 based on c816255. Preserve unrelated dirty work and the separate halted M7 study. Rohan cancelled Git delivery. No commit or push. Self-email sent with the release ZIP and PowerPoint. The portable archive and slides are in results/coding-rl-delivery. The release report is docs/research/coding_rl.md. No third-party runtime dependencies were added. Use Python 3.12.16 and run `python -B -m experiments.verify_coding_rl` from the extracted root. Optional `--full --docker` regenerates all tasks, reproduces training decisions and executes 24 archived submissions using the pinned image. Docker Desktop on Windows uses the native Linux pipe. The sandbox README describes its controls.

Keep the primary, temperature, source and revised-source evidence separate and preserve the single interrupted primary attempt as unknown. No retry. The original local key file is excluded from the bundle. No more spending or model requests are needed for replay. The selected local checkpoint gives mixed rewards, while the main API policy often saturates. This is a single-host research release. Multi-host recovery, hostile tenant isolation, stronger target-model calibration and template transfer remain open.

## Coding RL V2 · Local closeout, 19 December 2026

On branch feature/coding-rl-v1 at c8162552. The V2 preflight was approved. Git delivery remains canceled. This milestone added `.specify/memory/constitution.md`, `specs/001-coding-rl-v2/`, `experiments/coding_rl_v2/` and `tests/coding_rl_v2/` alongside the existing uncommitted work. Only the V2 sections were appended to this file, progress and file map. No staged changes. Leave the unrelated campaign, source and working tree untouched.

The portable bundle is `results/coding-rl-v2/Specific-Labs-Coding-RL-V2.zip`, SHA-256 `e1a9afa8b4bf57e12b56ebe1494a2839f65111a497346a890a0877428001c3aa`. It contains exactly `tasks` and `workspace`. The latter includes a 24-slide PPTX and PDF, code, tests, local launcher and evidence. `results/coding-rl-v2/jobs.sqlite` is authoritative for cohort 271828. Raw local Harbor jobs remain under `harbor-tools/runs/20261219T191942689192Z` and `harbor-tools/runs/20261219T192040496288Z` relative to that results directory. The ZIP includes summaries, control commands, hashes and verifier output. It omits machine profiles and credential-bearing configs.

- Reproduce from `release/workspace/README.md`. The module `python -B -m experiments.coding_rl_v2.cli` exposes generate, freeze, validate, review, challenge, bench, memory, sample, receipts and bundle. The native launcher used real Docker Desktop and Harbor 0.28.0. Source, staged and alternative task identities stay separate.
- `python -B -m pytest -p no:cacheprovider -q tests/coding_rl_v2` passed 94/94. Extracting the bundle into a fresh directory, repeating the entire generation with four workers and checking both task trees reproduced the same manifest and then passed 94/94 again. All 113 payload checksums passed. Both task trees and all archived file contents matched the release directory. Verified the exact input bytes of all four batches against the replay hashes.
- `python -B -m pytest -p no:cacheprovider -q --deselect=tests/test_design.py::test_split --deselect=tests/test_readiness.py::test_manifest_integrity` passed 520 with two protected legacy constructors deselected in 249.32 s. Each run used its own `--basetemp`, plugin autoload disabled and Docker-enabled V1 tests against the pinned image. See `results/coding-rl-v2/regression-final.txt`. The first collection exposed a duplicate test filename. Namespacing the new tests fixed it. `ruff check --no-cache` and `ruff format --check --no-cache` passed for the V2 source and tests, 46 Python files.
- The review corrected misleading audit-count labels, canonical request key ordering for QC replay, duplicate-name and task drift validation and metadata-only trajectory differences. Full local controls and stress checks apply to the two frozen tasks. Other drafts require independent review. Billing has only 39 additional eligible development configurations. Current coverage cannot establish solver difficulty or transfer to new software.
- V2 paid spend was $0. No live V2 attempts, training, publish, Git write, submission or email. Before a future paid run, review the independent protocol and budget in `specs/001-coding-rl-v2/rubric.md`. T09 remains open and is outside local approval. Do not reuse V1 authorizations or assessment credentials.

## 2026-12-19 · V2.1–V7 postflight

Work remained on `feature/coding-rl-v1` at `c8162552` with previous unrelated modifications preserved. No Git writes. The authorized work added `experiments/capability_training/`, `tests/capability_training/` and `specs/002-capability-training/`, and appended the file map, progress and this handoff. Local results, adapters, slides and the private ZIP are under `results/capability-training/`. Read `report.md`, `evidence/failures.md` and the [manual](../../experiments/capability_training/README.md). Keep held-out labels separate from training.

- The SFT freeze supersedes a draft after review corrected control identity checks, cache accounting and CPU timeout classification. Pre-evaluation locks also bind the GRPO runner, all adapters, decoding schedule and evaluation code. Verified all six paired SFT token budgets and 12 adapter reloads. Training and test evidence checks reconstructed student token streams, selection histories and score provenance. All 2,600 held-out draws are accounted for. No test-based model selection.
- The experiment passed its synthetic SFT versus Django comparison. Adaptive sampling produced four additional mixed groups but no measured pass@1 gain over SFT. User-facing conclusions and caveats are in the report. No matched external commercial comparison. Earlier V2 external qualification remains open.
- Local Python 3.12, pytest plugin autoload off, unique `--basetemp` under local results, pinned Docker image and `CODING_RL_TEST_DOCKER=1`. The broader run `python -B -m pytest -q -p no:cacheprovider --tb=short --deselect=tests/test_design.py::test_split --deselect=tests/test_readiness.py::test_manifest_integrity` passed 633 with 2 deselected in 306.06 s. The two tests construct protected legacy data. Final focused `python -B -m pytest -q -p no:cacheprovider tests/capability_training` passed 120 tests after offline and packaging additions. Ruff lint and format checks passed on 54 Python files. Logs are `regression.txt` and `checks.txt`.
- Ten separately authorized diagnostic requests reserved $5. Eight returned usage costing an estimated $0.413897. Two timeouts retain $1 reserved. No further provider calls or retries. No public release, private assessment credentials, external transmission or cloud GPU. Provider responses were excluded from training. Preserve the archive for internal review. The frozen manifest, sibling overlap and small cluster count limit further inference.

## V8 handoff · 19 December 2026

Working tree `feature/coding-rl-v1` at `c8162552`. Preserved prior tracked and untracked work. New source, tests and the `003-full-application-rl` specifications are uncommitted. Living docs have append-only V8 sections. No Git write, private assessment, new package install, upload or paid service used.

**Decision and evidence.** The benchmark has an executable local environment, a controlled variant generator and a separate verification pipeline. It is suitable for local research. The current policies exhausted the turn budget on 160/160 attempts and never reached submission. All 384 batch-round checkpoints replayed. Logged actions total 1,920. No inference from two held-out families to independent production codebases. The owner expressed interest in three time limits. The proposed 5/10/20-minute study, optional 30-minute frontier and a separate intervention for the binding action horizon remain prospective. No V8 weights were fitted. The training plan is a dry run. New fitting needs a separate explicit training decision under `AGENTS.md`.

**Checks run from the repository root**

- `python -B -m pytest -p no:cacheprovider --tb=short -q --deselect=tests/test_design.py::test_split --deselect=tests/test_readiness.py::test_manifest_integrity` with Docker enabled and a unique V8 base temp directory passed 782 tests, two protected data tests deselected, in 301.47 seconds. An earlier broad run passed 775 before review additions.
- `python -B -m pytest -p no:cacheprovider --tb=short -q tests/full_application_rl/` with a V8 base temp directory passed 145 in 17.05 seconds, including three post hoc diagnostics tests added after the broad run. `ruff check --no-cache` and `ruff format --check --no-cache` on the V8 source and tests passed across 66 Python files.
- `python -B -m experiments.full_application_rl.evidence --local` under the existing ML interpreter checked both locks, all model and adapter identities, original Harbor artifacts, Qwen tokenization and 3,206 record seals. The reconstructed ledger digest is `a331a6bba2e3d54505d16094a4fc58f1f2a8417fb8a14227b7d6ea3a21596268`. `python -B -m experiments.full_application_rl.example` reproduced twelve scripted checks and the misleading partial repair. The dry-run recipe is `evidence/training-plan-v2.json`.
- Use `results/full-application-rl/Application-Repair-V8.zip` for private review. From a short fresh extraction root run `python -B -S -m experiments.full_application_rl.release`. Preserve the active run directory. The official manifest is `catalog/release/manifest.json`, the analysis is `analysis.json`, and the current failure index is `evidence/failure-modes.jsonl`. The prior single-line-only diagnostic draft and initial training plan are excluded from the archive.

Public exploration retains the old supervisor. The transfer protocol lock binds the revised final grading runtime, including its deadline correction. Raw Harbor jobs and credentials stay out of the archive. Model attempts are unsuitable as independent positive training examples. The grade records store case flags and hashes without raw candidate stdout. See the technical report and operator guide for measured throughput, reproduction scope and research limits.

## 2026-12-19 · V9 interactive repair postflight

**Scope** Rohan approved V9 and local training. The work is on `feature/coding-rl-v1` at `c8162552` with pre-existing changes retained. The 24 new files in `experiments/full_application_rl/v9/`, `tests/full_application_rl/v9/` and `specs/004-interactive-training/` remain untracked. V9 appended the progress log, architecture file map and this handoff. Results are ignored and local. No commit, push, paid service, installation, external delivery or separate training run occurred.

**Decision** Use SFT 17, 29 and 43 only as research checkpoints. Each solved 0/8 transfer issues, as did the base policy. The base submitted one broken patch. Each trained policy edited seven issues but submitted none on transfer. The single training win was one command away from seven demonstrations. The two-mixed-group threshold prevented all RL updates. Five seed-43 groups hit the clock. Preserve those original attempts. Prioritize recovery after public test errors and no-change edits in a future controlled study, with a new task split and a separate runtime profile before scaling. No follow-on experiment has started.

**Commands and verification** The existing ML interpreter ran `python -B -u -m experiments.full_application_rl.v9.STAGE` in the order `prepare`, `train`, `evaluate`, `regrade`, `audit --local` and `bundle --build`. All stages exited 0. The approved 24-hour budget covered 6,507.9 elapsed seconds from training lock to the evaluation seal. All 53 submission grades matched Docker re-execution of 33 distinct keys. The local audit re-tokenized prompts and actions, verified adapters and reconstructed 1,072 records. The ledger digest is `dcebdc45c2e5229f8a3ca425ccdcbb26cb6e41f54d93ed752ecd29ed9dd71bb1`.

- Ruff lint and format checks passed on the 22 V9 Python files. With Docker enabled, `python -B -m pytest -p no:cacheprovider --tb=short -q tests/full_application_rl/v9` passed 109 tests in 18.97 s in the ML environment with CUDA hidden. The broader repository run passed 843 tests in 320.55 s using the same flags without a path and with `--deselect=tests/test_design.py::test_split --deselect=tests/test_readiness.py::test_manifest_integrity`. Its interpreter skipped the grammar module because PyTorch was unavailable there. The ML suite passed the grammar tests. Both used fresh V9 base temp directories. The first collection attempt hit a Python test module collision. Adding a V9 test package fixed it.
- The private release is `results/full-application-rl/v9/Interactive-Repair-V9.zip`, 21,170,016 bytes. Its SHA-256 is `b263da230a0e25d6055db1b7991c549bc6373a556e2da386c81cf9977318aca8`. A fresh extraction passed CRC, 107 file checksums and `python -E -B -S -m experiments.full_application_rl.v9.bundle --verify` in 5.75 seconds for the verifier. It reproduced the ledger and 169 evaluations without ML packages. The 28-slide PowerPoint and PDF are in `deck/output/`. See `report.md` and the operator guide for sources, hardware limits, the trace replay example and caveats. The package excludes the base model, environments, QA folders and build files.
- Automatic approval review rejected removal of eight temporary `qa-bundle-*` fixture directories with the reason “blocked by policy.” They remain under the ignored V9 results directory, outside the package. No destructive retry.

## V10 · Recovery study handoff · 2026-12-19

**State.** Rohan approved the V10 scope and the six local supervised fits and paired evaluation. Work stayed on `feature/coding-rl-v1` at `c8162552` in isolated V10 directories because earlier dependencies already existed as untracked files. No installs, paid requests, external distribution, index edits or commits. Existing data and related work are preserved. Scope covers training, evaluation, release and handoff only.

**Review order.** Start with `results/full-application-rl/v10/report.md`. `specs/005-recovery-training/README.md` contains the architecture, public/private boundary, complexity and operator guide. `protocol.md` in that folder is the frozen protocol. Use the archive verifier in a clean extraction for review. Preserve sealed claims and avoid rerunning sampling. A private archive includes working repairs and expected outputs. Never feed it to evaluated agents.

**Run record.** The existing ML interpreter ran `python -B -u -m experiments.full_application_rl.v10.curriculum`, `python -B -u -c "from experiments.full_application_rl.v10 import quality; quality.run()"`, then `python -B -u -m experiments.full_application_rl.v10.fit profile` and `train`. The V10 top-level module ran `evaluate`, `regrade` and `audit --local`. Each stage completed successfully. The equivalent stage CLI is in the operator guide. The 24-hour cap covered 7,824.7 s from training lock to evaluation seal on the local RTX 5060. No deadline or total token limit was reached. The local audit checked the real tokenizer, action receipts, training inputs, six adapters and both SQLite ledgers. The 2,095 study records give ledger digest `7029e8d3aacfe6615923fa99d5ccdb745c256cbf12a894a7fdbd6ded4b095dce`.

**Verification.** `ruff check --no-cache` and `ruff format --no-cache --check` passed on both V10 Python directories, 26 files. Docker was enabled with the pinned test image. Commands used `python -B -m pytest -p no:cacheprovider --tb=short -q` and fresh V10 base temp paths. With CUDA hidden the ML environment passed 152 tests under `tests/full_application_rl/v10` in 41.68 s and 51 in `tests/full_application_rl/v9/test_grammar.py` in 16.06 s. The repository interpreter ran the broad suite with `--deselect=tests/test_design.py::test_split --deselect=tests/test_readiness.py::test_manifest_integrity` to avoid protected data. It passed 995 in 337.24 s and skipped the grammar module due to missing Torch there. All commands exited 0. Counts overlap. Raw logs are `checks.txt` and `regression.txt` in the V10 result directory.

**Research limits.** Fresh pass@1 tied at 0/72 per arm. Restoring the injected error occurred in 7/72 clean and 6/72 recovery attempts. The 79 fresh Docker regrades all matched. Shell and application processes remain inside the local Docker boundary, which shares a kernel. A parcel encoding ambiguity remains around strict JSON numeric types. The report documents an exploratory line-location analysis and a proposed single-fault diagnostic. It does not alter the score. No next milestone, distribution or commit is authorized by this record.

**Delivery.** `python -B -u -m experiments.full_application_rl.v10 bundle --build` created `results/full-application-rl/v10/Recovery-Training-V10.zip` (42,317,178 bytes) with SHA-256 `c80df38e925a65a3e786442c98ce646232416cda86d1befa43b4ce0439b6bc2f`. The 30-slide `deck/output/Learning-from-Failed-Edits.pptx` and searchable PDF passed package, layout and rendered-page checks. Desktop PowerPoint was not tested. After a fresh extraction, CRC checks and `python -E -B -S -m experiments.full_application_rl.v10.bundle --verify` succeeded. All 132 file checksums matched and reconstruction took 9.17 s. The post hoc query from `RESULTS.md` also reproduced all 144 fresh attempts. The separate `receipt.txt` carries the archive digest and command. Neither the cached base model nor the Docker image is bundled.

## V11 · Local critique remediation · 2026-12-20

The owner requested autonomous local work on the complete V9 review. Work is isolated to V11 with additive documentation. The existing branch and earlier immutable studies remain in place. No commit, publication, new Qwen training or metered inference. The synthetic trainer test updates CPU test tensors only.

Start with [the V11 guide](../../specs/006-critique-remediation/README.md), [findings](../../specs/006-critique-remediation/findings.md) and [postflight](../../specs/006-critique-remediation/postflight.md). Private output is `results/full-application-rl/v11/Repair-Evidence-V11.zip`. Use the adjacent receipt, extract privately and run `python -E -B -S -m experiments.full_application_rl.v11.bundle --verify`. The current local interface is `gateway`, version `repair.v2.1`. Original grader promotion is vetoed. The revised control matrix passes, while the two-mechanism calibration gate fails. Keep the structural and family reserves out of development. Do not resume training with these exploratory draws or deploy to untrusted tenants.
