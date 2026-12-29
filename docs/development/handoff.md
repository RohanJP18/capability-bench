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

## Repository split · 2026-12-22

Use [Swarm Recovery](https://github.com/RohanJP18/swarm-recovery) for the independent cooperative timeout experiment. Its standalone command is `python reproduce.py`. The V11 gateway remains in this repository. The [root guide](../../README.md) identifies the two examples that work with a public checkout. The private archive verifier still requires the original package.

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

## 2026-12-22 · V12 local discovery handoff

Base `cd36b5e7` on `feature/coding-rl-v1`. Local V12 implementation and tests, seven phase specifications and living documentation are present for review. V11 source and study records remain untouched. See [reproduction, evidence and release limits](../../specs/007-repository-sft-v12/review.md).

The frozen discovery protocol is `7662286f3f25a14859c2d32d27e1c8b7fc8e2a39de8f58185e56cc75b50c4bb3`. The SQLite store at `results/full-application-rl/v12/discovery.sqlite3` is authoritative. Recheck without new rollouts using `results/capability-training/v/Scripts/python.exe -B -m experiments.full_application_rl.v12.audit`. The two-worker run used public sources and no paid calls. The project Python test environment lacks PyTorch, so the four V11 modules requiring it skipped.

**Release remains on hold.** The separate interactive shell did not start in Docker Desktop. The batch worker is limited to trusted discovery jobs. The 48 training rows are public-example search scripts. Independent teacher data and target-policy calibration are absent. No private assessment material, external upload, model training or Git delivery was involved.

## 2026-12-22 · Local V12 expert data supersedes the pilot status above

Base `cd36b5e7`, branch `feature/coding-rl-v1`. The V12 source, tests, specifications and documentation remain local and uncommitted. The [engineering review](../../specs/007-repository-sft-v12/review.md) documents activation of the approved expert and calibration scope. Recheck from the checkout with `results/capability-training/v/Scripts/python.exe -B -m experiments.full_application_rl.v12.release`. The original protocol and discovery ledger remain unchanged.

Use `results/full-application-rl/v12/completion/evidence.sqlite3` and release `3704940fd3df739e6104b92f576b9c0fcf8f66c6906c74e67c4f3d250c1424db`. The export contains 52 one-step examples and 359 task metadata rows. There are 21 distinct final file sets. SQLite and local frozen packets are required to audit the release. Preserve the ignored results directory. Never call `initial()` to recheck completed receipts.

The approved comparison finished, with 30/30 successes per model on the same ten development tasks. Rerunning the paid protocol is outside this handoff. The two earlier grader setup errors and interactive startup timeout carry no policy reward. All 281 V11 and V12 tests passed with the ML environment. The base environment passed 221 with four modules skipped for missing PyTorch. The original consistency audit reproduced all 290 rewards. Ruff formatting and lint checks passed. The local release is unsuitable for unrestricted agent execution or redistribution without further isolation and rights review. No commit, push or training occurred.

## 2026-12-22 · V13 generation v1

Use the [review ledger](../../specs/008-production-repair/generation-v1/review.md) for exact locks, checks, review findings and the spending proposal. [Architecture and entry points](../architecture/file_map.md) describe the five local packages. Eligibility and admission remain blocked. `check` writes only a new named discovery run. `verify` rechecks the immutable snapshot and, for a completed discovery, recomputes CPU transforms and observation-based claims. It needs the pinned Git and V12 inputs. A successful command verifies discovery integrity. `execute` refuses live operations. Preserve the local `results/full-application-rl/v13/generation-v1` directory including inputs, raw observations, interruption tests and both review archives.

The approved full-package lane requires a dedicated Linux x86-64 KVM host with disposable Firecracker guests, pinned build inputs, isolated native comparison, worker authentication, independent rights and oracle decisions, and 300 clean reset pairs. With two guests reserve ≥4 logical CPUs, ≥9 GiB available memory after any inference reservation, ≥12 GiB free temporary space. Windows Docker Desktop reported 10 CPUs and 2,057,805,824 bytes. No Docker setting change is necessary for the tested sequential projections. To allow memory headroom for larger trusted local Docker tests on Hyper-V, set Resources → Advanced → Memory to 10 GiB, retain ≥4 CPUs and apply and restart. This setting cannot supply the separate C04 guest boundary. No live host was installed.

Before any paid work, recheck pricing, revision support and liability caps, then obtain a separate grant. Do not reuse an old V12 grant. Hold delivery until the ten acceptance criteria are substantiated and three fresh independent reviewers each give the same frozen release 10/10. The conditional delivery consists of the reviewed commit, verified remote head and a private completion email. No unresolved gate can be waived by a successful local test.

## Verification snapshot · validation-1

The directory `results/full-application-rl/v13/generation-v1/validation-1` includes the local SQLite ledger, report, manifest and frozen source archive. The [round log](../../specs/008-production-repair/generation-v1/review.md) identifies all manifests, the `crash-d` experiment and the limits on checked code. Run from the project root.

```powershell
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run validation-1 --lock 289817506062e242366dba46c8783206fe6c190621de6c4465ec8f21a01cc664
```

Use the corresponding frozen input bytes. Replay refuses changed source. The result can be checked without executing acquired project code or contacting any service. The other two prerequisites are the pinned bare archives and the original V12 completion evidence. The registered trial remains in discovery. The cohort cannot be promoted from local evidence alone.

The supplementary inventory identifies four possible no-cost replacement sources. This does not revise roles. Requests, pyparsing and python-semver have symlinks that preclude the unchanged full archives under C02. Admission needs a new pre-outcome source index. If a dedicated worker becomes available, check KVM, host resources, fresh root images, guest network isolation, signing and reset teardown before any untrusted execution. Never use this host's BuildKit for arbitrary submissions.

## V13 generation amendment · validation-4

The latest [evidence and independent reviews](../../specs/008-production-repair/generation-v1/review.md) supersede the analysis from validation-1 through validation-3. Preserve the original releases. Use the existing bare inputs, frozen V12 completions and matching code bytes in the original workspace. From the project root run the following.

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
& $py -B -m experiments.full_application_rl.v13 verify --run validation-4 --lock 295a2dd2fe848a8434ea4b6014d1cbcbfee4559005fb56ef1ce1a12350d04fa0
& $py -B -m experiments.full_application_rl.v13 verify --run reject-g --lock 63e5d556232aaa001d604ef4c42e2f11bd9fedd448f143fbd741db42cfe2af67
& $py -B -m pytest -p no:cacheprovider -q tests/full_application_rl/v13
```

The first replay confirms local evidence and prints HOLD. The second must exit 2 for incomplete work. A changed implementation needs a fresh study name and the full three-review process. Prior releases have a `frozen-inputs.zip` containing only the exact code, tests and specifications. The Git archives, SQLite receipts, manifests and V12 inputs stay separate on the workstation. An archive by itself is insufficient for replay. No provider credentials are needed for these checks.

**Source constraint.** The supplemental ancestry audit compares all 29,464 reachable IDs at the original ten revisions and four additional revisions. No overlapping IDs or reported forks. Three original full trees remain incompatible with C02. The 26 current linked leads contribute up to 12 of 31 nonsealed historical seats through the one-change route. Keep original roles unchanged. A separate intake registration must bind an eligible source index with linked initial issue versions, enough independent history by family and verified rights before allocating another production roster.

**Execution constraint.** No change is needed for the tested sequential BuildKit discovery. For a larger trusted Docker-only workload on Hyper-V, Docker Desktop → Settings → Resources → Advanced → Memory 10 GiB, at least four CPUs, at least 12 GiB free temporary storage, then Apply & restart. This suggestion assumes the host can spare the memory. It has not been measured. Docker resources cannot satisfy C04. The registered two-worker admission formula needs a dedicated Linux x86-64 KVM/Firecracker host, at least four logical CPUs, 9 GiB available RAM after inference reservations, and 12 GiB free temporary disk. See [parent phases P1 and P2](../../specs/008-production-repair/plan.md). The controller, signed evidence, dependency locks, native sandbox, 300 reset pairs and production-scale campaigns have separate requirements. No runtime install, cloud rental, rights adjudication, paid run, weight update or release has occurred.

**Decision order.** Resolve intake and source-by-purpose clearance first. Confirm the controller and isolated guest boundary with an inert fixture before any live repository execution. Require duplicate builds and resets before independent qualification. Require the quota and shortcut gates before requesting money. The separate itemized estimate in the ledger does not authorize spend.

### Validation-5 · corrected localization and outcome typing

Use the commands above with `validation-5` and `f35fa84c0547f7be163708ad2c720d1f204958779bffadb41540a8f54634892f` for the successful discovery replay, and `reject-h` and `5c20b60b30fc8c26d01bf9341533fff3de7f3a930eab5a9739564fab5a14ae44` for the rejected 256 MiB case. The previous commands require the corresponding older bytes. All validation-5 hashes and the `crash-h` and `ancestry-check-3` diagnostics are recorded in the [review ledger](../../specs/008-production-repair/generation-v1/review.md). The original 693 starter identities and both Docker hit lists matched validation-4 exactly. All 693 edit coordinates agree with the first changed byte. The whole-file control now includes expression continuation lines. Its denominator changed. No inference should be drawn from the difference between versions.

```mermaid
flowchart TD
    I["14 disjoint public histories checked"] --> R["10 locked discovery families"]
    R --> S["2 sealed inventories only"]
    R --> A["8 inspected families"]
    A --> H["1,600 changes → 244 leads → 71 reconstructions"]
    H --> F["54 feature leads → 0 isolated closures"]
    A --> B["693 parseable edits → 34 reviewed Docker variants"]
    B --> E["18 behavior differences with preservation → 9 tentative groups"]
    A --> D["Click dependency test · 0 of 2 pairs passed all masks"]
    A --> Q["Requests state test · 16 of 120 mutant failures"]
    E --> L["18 lookup queries · 4 with proposals · executable grades missing"]
    F --> X["0 qualified tasks · no release"]
    D --> X
    L --> X
    Q --> X
    X -. "Needs signed controls and isolated native builds" .-> Y["Calibration and expert collection remain blocked"]
```

The Python location screen and the Docker probes are distinct observations. Click executes a separate coupling check. The Requests stateful test uses multiple histories for one example. Neither contributes extra mutation hits. All positive controls in the calibration and selection unit tests are test fixtures.

### Validation-6 · conservative call edges and measured allocations

Latest replay commands from the project root follow. Use the matching `frozen-inputs.zip`, original Git archives and V12 evidence. The diagram above still describes the observed counts. The updated call graph has 5,298 static edges.

```powershell
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run validation-6 --lock 3270b657ebd0bc140a449c857bbaddee10a0669c869acfe13e3858a8ce55d300
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run reject-i --lock b250e93b3e942fcf3ca336bfb719c6ed68541153682b28abc696abf53c5cf03a
```

Exit 0 on the first confirms discovery integrity. Exit 2 on the second verifies incomplete execution after low-memory refusal. Actual production execution is disabled. New controls require authenticated stage timelines, content identities, a locked development order and a protected comparison index. The projection supports the duplicate-starter rejection path only. Do not treat later exclusions as valid from reason labels alone. No authority, cost or model outputs can be inferred from the controlled tests.

### Validation-7 · trusted membership and exact records

The generation result remains a local diagnostic. The diagram under validation-5 shows the same counts. The validation-7 lock includes raw blob identifiers. Older runs require their corresponding frozen bytes, including the earlier numeric encoding. The repository does not include production credentials, native builds, a signed registry or a live C04 worker. The following two commands verify the latest discovery replay and the deliberate low-resource rejection.

```powershell
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run validation-7 --lock 55633b2da28e235e60bbcf86789c97e4ef60b13cfb05154d810e57c4fe516530
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run reject-j --lock f83d82fc1712acb07c6c6ef64c2b4465135e758ee726a544773e7eda4766c7ee
```

The expected exits are 0 for the discovery snapshot and 2 for the incomplete workload. The [review record](../../specs/008-production-repair/generation-v1/review.md) contains the journal and ancestry proof identifiers. Deny paid execution and release. Nothing is staged. Production work requires the separate parent controller and host scope, blind source and oracle review, a versioned intake that can satisfy the family cells, and subsequent model authorization.

### Validation-8 · package-only inventory

Current snapshot, `validation-8`. The [review ledger](../../specs/008-production-repair/generation-v1/review.md) lists the four evidence identities, frozen code and retest details. For the diagram under validation-5 replace 244 history leads with 243. Restricted variant and lookup totals remain as drawn. Seventeen ancillary edits were removed and replaced under the original order and caps. The logged 693 structural candidates are still unqualified.

```powershell
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run validation-8 --lock b9e8baa0621a8a0efb7634b1ac6beecf13a185d5629470fefaf6b29fef2247b9
& .venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 verify --run reject-k --lock 249ac05b6473b228610206cd8b77c3effb32e172877343e74562d3fde9cb2466
```

Expect 0 (integrity of discovery) and 2 (incomplete workload). The local archive contains 47 code, specification and test inputs, without Git repositories or study data. Both it and the adjacent original SQLite database are local artifacts, separate from the tracked tree. Treat all acquired source and observations as restricted to discovery. Full builds, protected signing and execution, new source admission, blind independent oracle panels, actual difficulty, expert selection and the production worker throughput study are unresolved.

### Validation-9 · discovery snapshot

The [ledger](../../specs/008-production-repair/generation-v1/review.md) records each frozen input bundle and review, including unresolved items. This snapshot contains 47 inputs. Production status HOLD. The existing discovery CLI has no live transport. `check` creates an immutable discovery run and `verify` replays it against exact source and code hashes. No changes to the prior V12 release, parent contracts, family roles, test data or quotas.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -B -m experiments.full_application_rl.v13 verify --run validation-9 --lock 3ad82243ba89b5f3056d85a81e4a3fb10c1c70dc383b7869008c513d660de693
& $py -B -m experiments.full_application_rl.v13 verify --run reject-l --lock 901c744308f296c57802ab2aeffa39dc11ab90c8c0c5dc9dea069a1b7b3d97fd
```

Expect 0 for the completed discovery workload and 2 for the refused 256 MiB workload. The discovery graph below shows local observations. Blocked branches cannot supply labels, rewards or supervised examples.

```text
10 pinned families ── 2 inventory only, excluded from development
      │
      └─ 8 static scans ── 7,747 definitions ── 5,293 static call edges
              ├─ 1,600 commits → 243 leads → 26 with one closing reference
              │      └─ at most 12/31 ordinary historical seats after family limits
              ├─ 693 parseable changes → 34 projected variants → 18 behavior hits
              │      └─ 9 provisional groups → 18 transfer queries → 4 ungraded proposals
              ├─ 1 observed reference call → 2 Click pairs → 0 complete matrices
              └─ 1 hand-written Requests model → 120 sequences → 1 reduced example

Independent issue, build, isolation and test evidence missing → zero admitted tasks
      └─ no calibrated policy attempts, verified recoveries, exports or training
```

An example of rejection is the second Click pair. With only one repair, the output already equaled the full repair, `["-q, --verbose", false]`. A benchmark that accepted this pair would overstate the need for multi-file changes. The Requests discovery probe first wrote `accept`, then `Accept`, then listed keys. The mutant kept the original spelling. The replayable discrepancy concerns a restricted snippet. Promoting it requires independent full-project evidence.

One local CPU worker is the default. `--workers 2 --memory-mib 512 --pairs 4 --docker` repeats the measured schedule under a **fresh** name. Docker Desktop reported 10 CPUs and 2,057,805,824 bytes. No additional Docker resources are required for this test. The unmeasured live requirement for two workers in C12 is ≥4 logical CPUs, ≥9 GiB available after inference reservation and ≥12 GiB free temporary storage, on an isolated x86-64 Linux host with KVM and the C04 runtime. Increasing Docker Desktop memory cannot establish those conditions.

The parent [plan](../../specs/008-production-repair/plan.md) requires separate scopes for control, live execution and approved intake. Do not change the fixed roles, reuse sealed results, run paid calibration or promote this discovery proof. The source roster includes three unresolved full-archive symlink cases. All source rights and signed operational and oracle controls require independent review. Per the budget in the ledger the current authorization is USD 0.

### Separate decision required · parent P1 preflight

The current generation scope ends at local discovery and validation of supplied evidence. [Parent plan](../../specs/008-production-repair/plan.md) and [work orders](../../specs/008-production-repair/tasks.md) require an independent code scope for a coordinator. This is a proposal only. It would let the owner test receipt semantics and failure recovery at zero provider cost while a live host is unavailable. It cannot confer production acceptance.

| Proposed operation | Responsibility and interface |
| --- | --- |
| Add `experiments/full_application_rl/v13/ledger.py` and `tests/full_application_rl/v13/test_ledger.py` | T01 `freeze`, `claim`, `settle`, SQLite fixture schema, authorization, liability and leases |
| Add `experiments/full_application_rl/v13/operations.py` and `tests/full_application_rl/v13/test_operations.py` | T12 admission logic and bounded scheduling over existing resource checks |
| Add `experiments/full_application_rl/v13/sessions.py` and `tests/full_application_rl/v13/test_sessions.py` | T04 simulated transport with public observation, legal action transitions and reset |
| Add `experiments/full_application_rl/v13/grading.py` and `tests/full_application_rl/v13/test_grading.py` | T05 typed fixture comparisons for separate submission and final-workspace grades |
| Add `experiments/full_application_rl/v13/pipeline.py`, extend `tests/full_application_rl/v13/test_pipeline.py` | T13 synthetic episode through reset, failed test, correction, submit, receipt and replay |
| Modify `experiments/full_application_rl/v13/__main__.py` and `experiments/full_application_rl/v13/records.py` | Register explicit fixture-only component commands and parent receipt types alongside existing discovery commands |
| Add proof reports T01, T04, T05, T12 and T13 under `results/full-application-rl/v13/fixture/proof/` | Local isolated fixture outputs and immutable report revisions. No live digests. |
| Append `docs/development/progress.md`, `docs/development/handoff.md` and `docs/architecture/file_map.md` | Commands, results, risks, file responsibilities and retests |

No removals, installs, shared database migration, VM execution, downloads, API calls, training, publication or new paid authorization. Snapshot the development inputs first. Preserve existing evidence. Once reviewed inputs change, restart verification and independent review under fresh identities.

```text
Fixture lock → single SQLite writer → reservation and lease → bounded queue
                       ↑                                          ↓
              idempotent receipt ← typed private grader ← simulated session
                       ↓
             replay and reconciliation → explicit fixture verdict
```

Use indexed logical and physical IDs with a unique receipt constraint. Transactional claims check capacity and owner epoch. A crash after intent leaves the entire reservation pending. With 100 total units, 40 spent and 50 pending, reject a request for 11. A late valid receipt releases the reservation exactly once. JSONL alone cannot atomically fence competing workers. SQLite indexes take O(log n) per lookup for n attempts. WAL synchronization and the one writer limit throughput. Replay scans O(n + b) for b observation bytes plus index costs. Keep ≤2W queued jobs and ≤100 writer events for W admitted slots. Measure real latency and memory in the fixture. Copy-on-reset trades additional bytes for clear isolation of fixture state. Large native builds remain out of scope.

Use the [T01 through T13 test definitions](../../specs/008-production-repair/tasks.md). Start each component red, run directed tests and then the combined suite with warnings as errors. Require one winner under competing claims, no redelivery on an unknown send, exactly one late settlement, rejection of stale leases, no state between resets, correct distinction between no submission and a valid workspace, and no promotion of malformed, mixed-role or missing evidence. Abort on unauthorized effects, fixture escape, non-reproducible grade or lost reservation.

```powershell
$py = ".venv/Scripts/python.exe"
$tests = "tests/full_application_rl/v13"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
& $py -B -m pytest -p no:cacheprovider "$tests/test_ledger.py" -k test_unknown_after_send -x -q
foreach ($stem in "ledger","operations","sessions","grading","pipeline") {
    & $py -B -m pytest -p no:cacheprovider "$tests/test_$stem.py" -q -W error
}
& $py -B -m pytest -p no:cacheprovider $tests -q -W error
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v13 $tests
foreach ($id in "T01","T12","T04","T05","T13") {
    & $py -B -m experiments.full_application_rl.v13 check $id --study fixture
}
```

These proposed commands do not run on the generation snapshot. P2 still requires a runtime decision, separate host admission, an independent source index and review authority. No Docker configuration can stand in for that stage.

### Validation-10 · marker resistance

Recheck [the frozen report](../../results/full-application-rl/v13/generation-v1/validation-10/report.json) with the exact code, acquired Git objects and SQLite evidence. Local proof is ignored by Git. See [the ledger](../../specs/008-production-repair/generation-v1/review.md) for the four locks, commands and separate independent decisions. The source and controller requirements above are unchanged.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -B -m experiments.full_application_rl.v13 verify --run validation-10 --lock 42218235bd576c3688d283de8195407f18e42991286509e8122aa3dbf1c40711
& $py -B -m experiments.full_application_rl.v13 verify --run reject-m --lock d3cd1dce64e39467029b17000f160a65f193975412a44129d85315c7c96d59a7
```

Expected exits 0 and 2 respectively. All active code remains local. Follow this revision's funnel rather than relying on older proposal counts.

```text
10 inventories → 8 analyzed and 2 sealed
   ├─ 1,600 changes → 243 leads → ≤12/31 training and dev history seats
   ├─ 640 proposals → 639 parseable → 0 unique Boolean marker hits
   │     └─ 22 restricted variants → 13 differential witnesses → 7 provisional groups
   │                └─ 13 transfer queries → 4 proposals → execution grades missing
   ├─ 2 Click pairs → 0 passing repair matrices
   └─ 120 Requests sequences → 16 mutant failures, 0 reference failures

Independent native qualification still required → 0 accepted tasks
```

The proposal sample changed with the operators. The 13/22 and earlier 18/34 ratios do not support a paired efficacy claim. One compound guard edit in pyparsing lost required grouping, failed the parser and is retained as invalid. Other examples may be inapplicable due to typing, unreachable sites or absent witnesses. Exclude every unverified item. The full closure of the controller, isolation, source rights, solvability, blind oracle controls, real paired evaluation and rollout requirements is still outstanding. The calibration grant remains USD 0.

### Validation-11 · local discovery and unresolved admission

[Report](../../results/full-application-rl/v13/generation-v1/validation-11/report.json) · [exact local input archive](../../results/full-application-rl/v13/generation-v1/validation-11/frozen-inputs.zip) · [ledger](../../specs/008-production-repair/generation-v1/review.md). The archive contains 47 code, test and spec inputs. It excludes the acquired bare Git archives, prior V12 evidence, local binaries and the run database. Reproduction uses the original machine or matching provisioned prerequisites.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -B -m experiments.full_application_rl.v13 verify --run validation-11 --lock a434c951e2d09b796d1f7fba879f4893efd882c9517cde5ddad58a229715f67e
& $py -B -m experiments.full_application_rl.v13 verify --run reject-n --lock 254467bb03a7c88846e1a9bb1a26913ef40ee2a5056d8ed79bb7de0bff324a6d
```

Expected 0 for discovery integrity and 2 for the incomplete prefix. Live operation always returns 2 in this scope.

```text
Pinned sources ── 10 family records ── 2 sealed, inventory only
                       │
                       └─ 8 analyzed
                          ├─ Git → 1,600 changes → 26 one-link leads → ≤12/31 H seats
                          ├─ AST → 634 starters → source-only markers 0/634
                          │      └─ Docker → 20 variants → 11 differential hits
                          │              └─ 7 provisional groups → 4 transfer proposals
                          ├─ Click → 1 observed edge → neither pair proved coupling
                          └─ Requests → 1 reduced sequence from 120 tested histories
All observed writes → one local SQLite writer → hashed manifest and replay
Independent oracles + native grades + live worker missing → 0 tasks admitted
```

Diversity here measures locations and operator types only. A real demonstration must have a qualified task and two successful fresh public-action replays. No model runs, labels or training are implied. No charge is authorized. Recheck the new host and source governance gates, including the parent P1 preflight above, before considering a calibration grant. Keep the ten-family assignment and all 45 H, 45 B, 60 D cells fixed. The current search has capacity for at most 9 of 25 training and 3 of 6 development history seats. This ceiling applies only to this search. A different source study needs a separate lock before work.

### Validation-12 · reproducible discovery

[Discovery results](../../results/full-application-rl/v13/generation-v1/validation-12/report.json) · [frozen code, tests and contracts](../../results/full-application-rl/v13/generation-v1/validation-12/frozen-inputs.zip) · [review ledger](../../specs/008-production-repair/generation-v1/review.md). Recheck on this machine with the original evidence and pinned inputs. The architecture and discovery counts in the validation-11 diagram apply here. All 634 starter identities agree and both Docker observations have the same hash. This snapshot additionally checks public hint handling for ambiguous slash operands, constants-only modules and PEP 695 type parameter scopes.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -B -m experiments.full_application_rl.v13 verify --run validation-12 --lock ec9a4907f2cf7cfa7fadb383811f90a8a551f7548fbd1365c3100c90cb6437a8
& $py -B -m experiments.full_application_rl.v13 verify --run reject-o --lock 1c09d81725dc21d2719b7ad6dd5e17ff2719cbe40b3dac6a3c2e6fd3a8506063
```

Expect 0 for discovery integrity and 2 for incomplete workload. The production gate remains closed. 337 argument swaps are structural hypotheses. None of the 11 differing restricted variants used a swap. The exercise excludes full application and policy claims. The limits of both automatic detection and the recorded source windows matter when choosing a future study.

The Windows Docker configuration is adequate for the reviewed projections. No configuration or account change was made. On this hardware do not dispatch general agent code through BuildKit. For a compliant C04 trial use a dedicated x86-64 Linux KVM host, fresh disposable Firecracker guests and at least four logical CPUs, nine GiB available RAM measured after inference reservation and twelve GiB free temporary storage. Execute the parent qualification protocol before any model study. The independent [P1 preflight](#separate-decision-required--parent-p1-preflight) has no paid, dependency, VM or upload operations. Current authorized spend USD 0.

### Parent P1 · local controller and reconstruction

Rohan approved the controller preflight above on December 23. The approved local scope covers T01, T12, T04, T05 and the P1 integration slice of T13. The machine has a Windows development environment. This implementation never executes repository code, calls a provider or trains a model. The full production rubric remains in force.

#### Frozen round P1.1

| Identity | SHA-256 |
| --- | --- |
| Producer over 56 code, test and Spec Kit inputs | `b2c19a534aea29c105dfd5060f7589bf82fd9cac3fb26f7ac5bf14424819492b` |
| T01 ledger | `b39669fd4f8f8627de1e7383f18385ed051b161e2f1a497b5eb007beb07ecd7a` |
| T12 admission | `79f384c84d9e9f4854b904fb74d0bb497ff84b6c534aeb056bc7ea6808c4e8c0` |
| T04 session | `64b96d17b634c9c39d5baa0b7b3082af8ffc29d9137479a2dfa3f7aca722a4e9` |
| T05 grade | `baf3ac61ff46739869d9616575913afa65c900eb71d0421ee22c7fe5b4b90c99` |
| T13 root over all prerequisites | `b317208b6c7401a9133e4f6315b5daf0f519704ff2c0130b928be749315e86c7` |
| Reconstructed trial identity | `bb44e647f157f4d65b5ae4a4edd59b86eb608fffd57188262914126929b067c8` |
| Archive delta and five test histories | [458fed0b…](../../results/full-application-rl/v13/fixture/proof/objects/458fed0bd907f3b1b0fe97349d4962c1ccb942d26fe792484507b2fb233b1457.json) |

The bundle binds SHA-256 of validation-12's original `frozen-inputs.zip`. For each of the 56 input paths, decode its exact replacement from `patch_b64` where present and otherwise read from the archive. Compare every byte hash with the root's environment map. All 56 reconstructed files and five history objects were checked. The 12 replacements are nine additions and three modifications. Earlier locks must be checked using their own original files in a separate directory. The new producer intentionally cannot pass validation-12 as the old producer.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$py = ".venv/Scripts/python.exe"
$p = "experiments.full_application_rl.v13"
$b = "tests/full_application_rl/v13"
$proof = "results/full-application-rl/v13/fixture/proof"
$lock = "b317208b6c7401a9133e4f6315b5daf0f519704ff2c0130b928be749315e86c7"
& $py -B -m $p verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short "--basetemp=$proof/pytest-$([guid]::NewGuid().ToString('N'))" $b
& results/capability-training/v/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error --tb=short "--basetemp=$proof/pytest-$([guid]::NewGuid().ToString('N'))" tests/full_application_rl/v12 $b
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v13 $b
```

Run verification first. `check` in the earlier preflight creates new reports with new boot IDs and timings. Supply the corresponding new printed lock for each new pointer. For a retained historical object with matching source, use `pipeline.verify("T13", historical_lock)` directly. A missing object returns CLI exit 2, contradictory bytes return 1, and 0 applies only to the fixture scope. The CLI writes an immutable verification receipt without executing the episode again. An unapproved `execute` returned 2. In the first dry run all five locks verified, with earlier T13 root `2d4cbeb51ef0afc87bf4d5393946dd447ea5cd19cefb1cec54db8b8836dee814`. Host measurements, stronger input checks and an interruption regression required the subsequent new lock.

#### Cost planning under a zero-dollar grant

The [Spec Kit protocol](../../specs/008-production-repair/contracts.md) fixes policy roles and counts. These scenarios use only the archived V12 rate assumptions from [calibration.py](../../experiments/full_application_rl/v12/calibration.py), in USD per million input, long-write and output tokens. Astra used 8, 20 and 40. Sol used 2, 5 and 10. These figures are historical. Confirm actual model snapshots, availability, tariffs, supported options, billing of hidden output, remote data permissions and enforceable server caps before proposing any spend.

Eight turns per hosted episode, 4,000 billed input and 400 output tokens per turn with no cache discount give the planning case below. This is an explicit assumption, with no empirical V13 token sample. The earlier one-action V12 run used 32,805 input tokens per 30 attempts per hosted model and 2,649 Astra or 2,831 Sol output tokens. Its 60/60 successes are a poor forecast for the new task distribution.

| Block | Policy | Episodes | Planning input / output tokens | Scenario USD |
| --- | --- | ---: | ---: | ---: |
| Paired development | Astra 6.2 | 150 | 4,800,000 / 480,000 | 57.60 |
| Paired development | Sol 6.2 | 150 | 4,800,000 / 480,000 | 14.40 |
| Paired development | Local Qwen3-1.7B | 150 | Same action and context limits | 0 provider |
| Training-role census | Astra 6.2 | 270 | 8,640,000 / 864,000 | 103.68 |
| Training-role census | Local Qwen3-1.7B | 720 | 8 draws per task | 0 provider |
| Conditional replication and budget diagnostic | Local Qwen3-1.7B | ≤828 | ≤720 replication and 108 diagnostic episodes | 0 provider |
| Eligible fresh experts | Astra 6.2 | ≤90 | 2,880,000 / 288,000 | ≤34.56 at assumed usage |
| Eligible fresh experts | Sol 6.2 | ≤90 | 2,880,000 / 288,000 | ≤8.64 at assumed usage |

The planning case gives $72 for the paired development block and $218.88 across all hosted blocks at the largest episode counts. At most 750 hosted episodes, 24,000 requests and 1,698 local episodes precede training. As a stress calculation under those historical rates, reserve 32 × 16,384 input tokens per episode at input plus long-write rates and 8,192 output tokens, assuming these include all billed output. That yields $2,813.952 for development and $8,554.41408 overall. This intentionally conservative calculation double-counts mutually exclusive input charges and cannot guarantee a provider ceiling. With no enforceable bound or signed grant, stop before dispatch. Hard limit now and amount spent during this work are both $0. Local electricity, host rental if any, independent reviewer time, training, pilot and replication studies have no allocation. This document requests no funds.

#### Independent implementation review P1.1 · withheld

All three reviewers received the identical T13 root and producer above, plus validation-12 with its original archive and the unchanged ten-point [implementation checklist](../../specs/008-production-repair/generation-v1/checklist.md). No previous assessments were supplied. Reviews are outside the producer digest. Counts in this review describe that snapshot only.

| Reviewer | Gates 1 through 10 in order | Decision and verification |
| --- | --- | --- |
| pr13p1_r1a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Verified 56 current inputs, four parents, 47 discovery archive entries, SQLite integrity, 12 chained events and 104 attempts. Ran the five affected modules with warnings as errors, 61 passed in 31.16 s. Reported A1–A8 below. |
| pr13p1_r1b | No report | Automated safety review stopped the review task for possible cybersecurity risk. No score, no vote, no replacement within this round. |
| pr13p1_r1c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Independently verified the same anchors, 47 archive entries, database, 12 events and 104 attempts. Ran ledger, sessions, operations, grading, selection and four integration cases, 44 passed in 16.31 s. Reported C1–C9 below. |

Both completed reviews used the no-cache, no-bytecode pytest harness above and temporary Python checks of `pipeline.verify`, discovery records, hashes, and fault cases. Both observed three matching semantic results and 14 local receipts per trial. The first candidate measured 304,424,300 ns and 31,576,064 peak process bytes. Measured serial SQLite commit calls totaled 51,250,500 ns. Both reviewers found the raw five component objects insufficient on their own to establish historical RED/GREEN runs. The separately preserved test-history bundle is part of the next handoff.

| Gate | A and C evidence behind each zero |
| --- | --- |
| 1 | Ten preliminary families, eight analyzed, two inventory only. Neither reviewer found ten rights and baseline locks, compliant isolation or three demonstrated generic onboardings. |
| 2 | 5,293 static edges, one confirmed projected edge, ten projected functions in four repositories. Neither found test-to-operation evidence for ten capabilities. |
| 3 | 634 distinct starters, 243 historical leads, zero linked restorations and zero valid matrices in two attempts. No independently qualified representatives or filled cells. |
| 4 | One reduced stateful projection. C counted 16 mutant failures in 120 histories. No qualified stateful cohort or feature closure from 54 leads. |
| 5 | 22 fixture control runs. No independent production oracle, native proxy or pre-retirement held-out mutant denominator. |
| 6 | Seven projected components and 11 ungraded transfer queries. A reproduced the 10/10 name and 21/52 retrieval baselines and 634 abstentions. Neither found a complete mechanism, leakage and shortcut audit. |
| 7 | Structural localization only. No fresh matched policy measurements or equal-budget generation comparison. |
| 8 | Deterministic 50/60 tie result in 101 search states, exhaustive check confirmed by C. No verified expert demonstration or natural recovery denominator. |
| 9 | Eight CPU batches, two Docker projections, 60 local process cuts and 110 simulated queue faults. Live capacity, restore, yield and unit cost remain unverified. |
| 10 | Both evidence chains inspectable, production gate closed. No admitted end-to-end role-protected release. Local contradictions also prevent acceptance. |

| Finding and severity | Evidence on that revision | Required correction and regression |
| --- | --- | --- |
| A1 critical, C1 high · ledger.py 466–490 | Intent at 35,000 ms then handoff with 1 ms remaining. Clock reversal left intent outstanding and allowed new work. | Check the 10 s margin again, commit UNKNOWN on ambiguity, hold funds and block new sends. Test exact boundary, late response and time reversal. |
| C2 high · ledger.py 523–540 | Deleting a parent object still permitted a child grade. | Resolve all ancestor bytes before committing a child. Test missing and corrupt immediate and indirect parents. |
| A2, C3 high · operations.py 220–225, 289–301, 336–342 | A clock regression or quota recovery masked a stale backup. | Latch simultaneous signals before errors on dispatch and resume. Retry with each partial resolution. |
| A3, C4 high · ledger.py 351–424 and pipeline.py 48 | A same-draw grade at 600 s expired with the policy. | Give grading its own 180 s clock, keep interactive actions expired and test heartbeat and post-timeout workspace grade. |
| C5 high · sessions.py 219–290 | A fresh controller with identical files, owner and seed accepted an old submit handle. | Bind authority to the issuing controller. Preserve same-controller duplicate replay. |
| A4, C6 high · sessions.py 453–466 | Invalid headers and unreachable trailing returns received public success. An empty producer raised an indexing error. | Validate complete fixture grammar, withhold unsupported proofs and retest all four masks. |
| A5 high · grading.py 185–296 | Two-item lists in place of typed native assertion pairs became a policy zero. | Enforce nested types with null precedence. Retest equivalent valid observations. |
| A6, C8 important · sessions.py 155–162 | Depth-520 and depth-550 JSON arrays raised before charging the turn. | Bound nesting before recursive copies and test replay and the next action. |
| A7 important, C7 high · grading.py 142–302 and pipeline.py 84–90 | Identical invocation IDs for submitted and unsubmitted jobs. C produced conflicting scores under reused simulation IDs. | Bind behavior, submission and execution. Reconstruct distinct raw IDs while keeping a separate semantic identity. |
| A8, C9 important · pipeline.py 416–487 | A newly addressed report with one nanosecond wall time or one byte peak verified. A also backdated the root to 2001. The pinned original was intact. | Bind metrics to the receipt. Check parent time order, timer and memory samples and serial commit lower bound. Label unauthenticated counters. |

No original review was upgraded. One missing vote alone prevents acceptance. The next complete review requires three new identities.

#### Parent P1.2 · correction and offline replay

The T13 root for this round is `9aedd302d96b92d70234c2d52b3c183c869aeeb94a89d5484e0504ac22c8046c`. Its producer digest is `aa779930f5630525191778b0b056d287d3ffd23ba70701864e2d3af3bb13f76c`. The [frozen delta and histories](../../results/full-application-rl/v13/fixture/proof/objects/811e351769d7bc5e49be40e2d344cfc50510b23fc95d31390f75a837598620c3.json) cover 56 inputs, five main test histories and three component correction histories. The T01 and T13 main histories already include their corrections. The bundle is separate from the raw trial evidence. Source snapshots cover the freeze, while early test records include recorded digests and diagnostics only. Some diagnostics are truncated. The original work orders require every new node to have a matching earlier independent failure. There are additional regression checks that first ran as a group or after code already existed. No retrospective failure is inferred.

```powershell
$py = ".venv/Scripts/python.exe"
$lock = "9aedd302d96b92d70234c2d52b3c183c869aeeb94a89d5484e0504ac22c8046c"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
```

| Component | Immutable object under `fixture/proof/objects/` | Local observations |
| --- | --- | --- |
| T01 | `614fe35d089b7a7574eb7087ab4b6b47eb2c08df717d56f7b46854df0e0caab0` | 60 real child-process exits against the local simulated broker in 5.917 s. The six cuts each have ten separate boots. |
| T12 | `ee5d6f92e4a374a4e187cdf8d1b8ff66f90f99259bca45a92c973b486f11b565` | 110 simulated incident cases. Configured queue overflow refused. |
| T04 | `d21754c366698e9e16765721838bc83b64a5ce986a4c9b65ec85912d41bd5b5d` | Owner checks, rollback, truncation, registered probes, clean reset and exhaustion checked in memory. |
| T05 | `c7586a2950e0ae08481d36cb8406e7af0cb6ee702f77ef6e8b0b983c303fa82d` | 11 fixed controls checked twice. Reference and alternative start first. The control identities stay fixed across replays. |
| T13 | [9aedd302…](../../results/full-application-rl/v13/fixture/proof/objects/9aedd302d96b92d70234c2d52b3c183c869aeeb94a89d5484e0504ac22c8046c.json) | One scripted episode plus two fresh local replays took 411.680 ms together. Peak controller working set was 31,928,320 bytes. All 30 physical policy-grade observations have distinct invocation and startup IDs. |

**What changed after review**

- A1/C1, A3/C4 and C2. Tests `test_recheck_handoff`, `test_grade_independent_deadline`, `test_grade_after_exhaustion` and `test_descendants_refused` passed. Handoff checks the remaining window after the intent commit. Ambiguity durably blocks new sends. A grade has an independent time limit, including for an exhausted episode. Parent verification walks only the reachable receipts. This adds O(A log J + B) indexed work for A ancestors and B bytes in a ledger of J jobs. Repeated checks along a chain have quadratic cumulative ancestor visits. An ambiguous historical draw lookup now requires a logical job ID.
- A2/C3. Scheduler observations retain simultaneous integrity, clock and quota signals on dispatch and recovery. Ten scheduler tests passed. A lost backup stays blocked even when a fresh sample appears healthy.
- A4/C6, A6/C8 and C5. A physical handle must have been issued by that controller, and an unsupported billing program gets no proof. Deep malformed requests charge one turn and idempotent delivery repeats no effect. The six-path localization counterexample is rejected. Ten session tests passed.
- A5 and A7/C7. The grader rejects untyped nested assertion rows, binds immutable fixture behavior and distinguishes physical execution from semantic comparison. Fourteen grader tests passed. `test_grade_job_ids_and_semantic_replay` checks 30 invocations and rejects a substituted result. `project_grade` reconstructs a job's observation IDs from a caller-verified semantic vector using O(B) time and space for B bytes.
- A8/C9. `test_reject_readdressed_metrics` passed. The receipt binds both the raw payload and process counters. Replay checks timer differences, peak sample consistency, stage order and the lower bound from serial commits. Local counters are self-reported and have no host attestation.

In the T13 trial, 171 actual SQLite commit calls had median 0.3822 ms, p95 0.6394 ms and maximum 3.0816 ms. These are nearest-rank statistics on calls inside this workload. Queue wait, VM startup, provider latency, native grading and guest reset were never timed. The first observation of 234 cents was collected by the controller. It earns no policy compliance credit. The first policy test observed 235 after a partial edit. The correction reached −235. The held-out fixture case returned 123, 124, −123, −124 cents for masks 0–3. All four preserved 200. Grades were (0,0), (0,0), (0,0), (1,1) and (0,1) for the unsubmitted final diagnostic. The three boot chains agreed on semantic SHA-256 `ff1748159898ffe8e67159ee901ba6303c842524a099a4f4b3b2e286c4aff711`. These are scripted observations, with no empirical difficulty or training yield.

**Production boundary**

During the five checks the controller detected 10 logical CPUs, 7,196–7,319 MiB available RAM and ample disk. The projection admitted one local fixture worker and zero production slots. Windows Docker Desktop reported Linux containers, 10 CPUs and 2,057,805,824 bytes of engine memory. Keep the current settings for this controller. Increasing the memory slider cannot provide the mandated dedicated x86-64 Linux machine with KVM, Firecracker and a reviewed host supervisor. C04/C12 require at least 4 logical CPUs, 9,216 MiB available RAM after inference reservation and 12,288 MiB free temporary storage just for a two-slot qualification attempt. No guest host was connected. No dependency was installed.

Next authority boundary under the parent plan is P2. It needs the runtime ADR and independent approval for the host, environment lock and offline provisioning. A clean repository manifest, current rights review, independent pre-collection evidence, two repeatable clean inventories per family, 300 reset pairs and two 242-workflow capacity campaigns remain prerequisites. Original permission to acquire free public repositories does not resolve the new study lock or independent rights and oracle reviews. The original frozen ten-family search has too few linked history candidates. A new source study must preserve roles and all quotas.

#### Independent implementation review P1.2 · withheld

All reviewers received exactly the T13 and archive addresses in P1.2. Each independently verified the producer, parent graph, discovery evidence, history objects and reconstruction of the frozen inputs. All reported one eight-action script, three trials, five grade cases, 30 distinct graded invocations and correct cent values. None approved production. The same ten conjunctive rows apply as in the P1.1 table. The missing population and external evidence were unchanged.

| Reviewer | Gates 1 through 10 in order | Assessment |
| --- | --- | --- |
| pr13p1_r2a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 85 P1 module tests in 40.51 s, 11 selection and capability tests in 0.10 s. Confirmed archived bytes and original 104 attempts. Found quota, host loss, typed control substitution, clock recovery and long-delta failures. |
| pr13p1_r2b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 85 module tests in 40.99 s. Four proposals in eleven transfer queries remained ungraded. Reproduced host loss, quota, revocation, deep malformed response and oversized patch failures. Noted grouped red checks in the older T01 and T13 logs. |
| pr13p1_r2c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 85 module tests in 41.50 s plus 113 selection, capability and verification tests in 2.50 s. Reproduced revocation, expiry during flush, host loss, failed reclamation, noncanonical output and repeated public proof identities. |

The commands were the Python and pytest harness above on the named modules and isolated Python cases using temporary directories. Each reviewer distinguished a verified simulated path from a qualified live cohort. No prior votes were carried forward.

| Finding and severity | Frozen observation | Correction required for retest |
| --- | --- | --- |
| A/B high · T01 ledger.py 451–505 | Intent at 0, handoff at 1,000 or 34,000 ms, another allowed at 60,001 ms. | Anchor the rate window to handoff, retain liability for ambiguity and test the full 60 s boundary and interruption across restart. |
| A important, B/C high · T01 283–317 and 445–449 | An earlier clock sample suppressed a revocation. The original reservation sent after the time recovered. | Revoke at the durable watermark. Keep clock reversals on hold across restart and require an independent disposition. |
| B important · T01 643–660 | A 1,050-level extra response field raised instead of holding the grant. | Require exactly five flat typed fields before serialization. Retest all bad fields and signed late disposition. |
| C high · T01 630–634 | An expiration during flush rolled back the fence. Both local and remote work could subsequently settle. | Persist the observed time and UNSENT or UNKNOWN state independently. Recheck across boot. |
| A/B/C high · T12 operations.py 263–270 and 380–387 | Clock error masked host loss or a failed reclamation. Stale completion or retry succeeded. | Cordon current work before clock validation and test multiple active jobs, bad timestamps and stale handles. |
| A high · T05 grading.py 209–245 and 296–309 | Starter frames copied onto boundary, error and shape negatives still qualified with refreshed nonces. | Require independently specified discriminating typed behavior per negative class. Repeat the substitution through both control and policy grade. |
| A/B important · T04 sessions.py 109–142 | A legal one-line edit in a line-dense source emitted a patch above the 589,824-byte decoder limit. | Produce compact exact hunks, enforce round-trip limits for accepted changes and verify restoration. |
| C medium · T04 362–372 | Noncanonical runner text raised before charging an action. | Record one bounded failure, rollback, test duplicate delivery. |
| C evidence limit · T04/T13 | The first nine receipt identities and public nonces repeated across trials with identical public actions. | Give each trial a physical identity, preserve its actual observations and compare normalized replay evidence separately. |

The P1.2 snapshot was retained. The scoped follow-up uses consecutive directed red and green checks where possible. It cannot alter the sequencing of historical checks.

#### Parent P1.3 · replay with distinct physical observations

```powershell
$py = ".venv/Scripts/python.exe"
$lock = "3c30b6323c8c0888e1a49ce8de36fce2f7d9c00c9d8abdeff9506316d7c5a9ab"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
```

[Input delta, original tests and corrections](../../results/full-application-rl/v13/fixture/proof/objects/d9ea5c2072872807f67dc4f8ea8a1b37eb446829f16e1065af0f54fd466259af.json) · [T13 root and trial records](../../results/full-application-rl/v13/fixture/proof/objects/3c30b6323c8c0888e1a49ce8de36fce2f7d9c00c9d8abdeff9506316d7c5a9ab.json). Producer `dcecdb75ca5c50d94c0566c8c9c418086ea02ceefc3dbdaa7cdf4e4fab478426`. All 47 original validation-12 inputs and its SQLite digest still match. The same 12 changed paths reconstruct the 56 inputs for this round. The bundle references 13 separately checked history records via `history`, `corrections` and `additional`. The original failures are retained. The five component reports occupy 507,111 bytes in aggregate, excluding the separate proof bundle, pointers and test logs.

| Frozen gate | Immutable proof object | Local outcome |
| --- | --- | --- |
| T01 | [ced99b70…](../../results/full-application-rl/v13/fixture/proof/objects/ced99b700b2cecdc5ed3822c820a873d7522d5bd86367e4869c3364d6efd9c5d.json) | 6.031 s. Twenty unsent attempts, 30 fully held unknowns and ten already settled. Ten process exits per interruption point. |
| T12 | [140476b4…](../../results/full-application-rl/v13/fixture/proof/objects/140476b4ba47b01d8edd6bb8eff415526d3e67507b0742596d312cb4fac3e666.json) | 110 simulated supervisor incidents. Measurements still project zero native slots. |
| T04 | [ecb2549d…](../../results/full-application-rl/v13/fixture/proof/objects/ecb2549de82432f2ab8792de3711b5aaebab0a2f906f412f31e6745fc3983d93.json) | Exact fixture edits and deterministic public observations with independent physical identities in T13. |
| T05 | [49b4abe0…](../../results/full-application-rl/v13/fixture/proof/objects/49b4abe090a7cc5fdc0522a7625618525b6132403fabb502f7884b634551f84f.json) | Three positive programs and eight distinct negative behaviors. Two checks apiece, with a fixed hand-calculated expectation for every case. |
| T13 | Root above | Three trials in 455.919 ms. Peak 31,834,112 controller bytes. 171 individual SQLite commit calls total 57.9598 ms with median 0.3651 ms, p95 0.6324 ms and max 2.8232 ms. |

Across these trials there were 42 distinct receipt IDs, 24 distinct public requests and actions, six distinct public probe nonces and 30 distinct private grade invocations. The one semantic identity was `5935e798bd268eeb4208a8dc8ec960838b1d5531c486b663de99071b57426359`. Each trial remains a deterministic replay of the same script. None constitutes an independent policy draw. The held-out signed amount and preserved positive amount retained the expected values.

**P1.2 finding dispositions**

- T01 rate windows now extend to the actual handoff, or to disposition where the handoff has no timestamp. `test_window_tracks_observed_handoff` covers delays of 1 s and 34 s and checks both request and token caps separately. `test_cold_clock_and_unconfirmed_window` exercises a restart, signed clock reconciliation and an uncertain send.
- Revocation commits against the last durable clock. A clock anomaly fences active work and suspends inference until an explicit simulated signed reconciliation. `test_revoke_uses_durable_watermark`, `test_clock_hold_survives_recovery`, `test_flush_expiry_persists` and `test_malformed_provider_holds_all` check rollback, reboot, resubmission, missing usage and all unexpected or nested response fields.
- T12 immediately fences active leases on authoritative host loss or failed reclamation even with invalid timestamps. The scheduler suite exercised multiple active leases and outstanding responses. The retried current job cannot be completed on a cordoned host.
- T04 rejects noncanonical command output with atomic rollback and one charged event. It removes a common prefix and suffix when constructing patches, then checks exact replay before checkpoint publication. The linear single-hunk encoding can still reject distant edits when the combined span exceeds the patch budget. T13 replays each observation with the study and boot identity. `test_physical_public_projection` rejects a substituted event.
- T05 verifies distinct typed behavior for all eight negatives at qualification and comparison. Substituting starter responses now returns an integrity failure and null scores. The checker also tests a changed witness mapping. Simulated author labels remain unauthenticated.

No grant or production claim follows from these results. Operational fault testing outside the simulator, a dedicated execution boundary, independent human review and a new source study remain prerequisites.

#### Independent implementation review P1.3 · withheld

Every reviewer received the T13 root and 13-history bundle recorded for P1.3 and the original validation-12 archive. All verified the supplied T13 producer. This was a fresh review of all ten frozen generation criteria with a separate check of P1 correctness.

| Reviewer | Scores on gates 1–10 in order | Independent assessment |
| --- | --- | --- |
| pr13p1_r3a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 904 passed in 88.88 s. Ruff passed. Reconstructed all 56 inputs and 13 test histories, checked T13 and archived discovery. Exposed response and flush overrun, a local claim under clock hold and admission failure when the clock starts at 700,000 ms. Two supplemental tests had only a grouped passing record. |
| pr13p1_r3b | No final score | 112 P1 module tests passed before automated safety review stopped the agent for possible cybersecurity risk. The partial report reproduced the clock hold violation across a same-job retry at fence 2. No vote was inferred or substituted. |
| pr13p1_r3c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 904 passed in 90.52 s. Ruff passed. Verified T13, histories and discovery graph. Reproduced audit and persistence failure, local work during clock hold and inconsistent deadline equality. C described 13 source replacements. The bundle actually has 12 file overlays and 13 history records. |

A and C both independently recorded the ten unmet requirements from P1.1. The observed ten inventories and 5,293 edges did not establish qualified onboardings or ten grounded capabilities. Neither found 150 admissions, feature or stateful floors, production mutant controls, complete leakage checks, paired difficulty evidence, verified expert trajectories or live capacity campaigns. Both confirmed correct cent values, no-submit mapping and local trace reconstruction. Both withheld the final integration point. Tests used the warnings-as-errors harness, offline verification and temporary ledgers.

| Finding | Frozen reproduction and severity | Correction check |
| --- | --- | --- |
| A/B/C · T01 | Important. A local tool could be claimed and completed while a clock hold blocked inference. | Require explicit clock reconciliation for all new claim types, including a reissued job and after restart. Keep the distinct UNKNOWN rule for unrelated local validation. |
| A · T01 | Important. Repeated heartbeats extended the response past 180 s. A 30,001 ms flush settled. | Cap each operation independently of heartbeats, recheck before accepting an artifact and keep the full ambiguous liability. |
| A · T12/T13 | Moderate. An absolute deadline of 600,000 ms rejected a new session starting at 700,000 ms, leaving a claim outstanding. | Carry the actual job limit into dispatch and release a refused unstarted claim. |
| C · T01 | High. After detected object corruption or a failed fsync, a further handoff succeeded. | Revoke the affected fixture study when integrity or durable storage fails. Fence outstanding work and retain its liability. |
| C · T04 | Important. At the exact 60 s tool or 600 s episode cutoff, the session could accept an action already fenced by the scheduler. | Use an exclusive deadline at both boundaries, including submission. Check just-before and exact-limit behavior. |

#### Parent P1.4 · deadline and integrity corrections

[Reconstruction bundle](../../results/full-application-rl/v13/fixture/proof/objects/b64adab2a66ea9df8223f1a512dc1b4160183b0dbef4c4c108f393bd819f2b96.json) · [integration evidence](../../results/full-application-rl/v13/fixture/proof/objects/f8a9296c45a33831d4a3436d7ab1d6f4941a6ccb40baf0a4a31a402499685c36.json). Producer `e062b702bebab6502bb0f5663c00241d120fb5066325848f4b841e8853d4cb00`. The bundle reproduces 56 input digests and resolves 15 historical and regression logs. Keys are `history`, `corrections`, `additional` and `fourth`. T13 integration checks also exercise the session and scheduler changes. Early evidence limitations are preserved.

```powershell
$py = ".venv/Scripts/python.exe"
$lock = "f8a9296c45a33831d4a3436d7ab1d6f4941a6ccb40baf0a4a31a402499685c36"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
```

| Component | Immutable object ID | Directed checks |
| --- | --- | --- |
| T01 | `aad0ed704192aa94bb87505963afb5bff408322f80df5ee236cf666156c6eb3f` | `test_no_claim_during_clock_hold`, `test_operation_deadlines`, `test_durable_integrity_stop`. The clock hold protects all jobs. Failed persistence or detected corruption revokes the affected study. A subsequent new study needs fresh authority. |
| T12 | `23bfcfbaed3da4a3a83498450e94785897b9d838da6f8b6c90d9a814abdea491` | `test_offset_clock_and_refused_admission`. Carry the absolute cutoff from the lease. Synchronous rejection removes the fixture ticket and records UNSENT. The independent parallel scheduler is still bounded. |
| T04 | `221617a9df379e9d7da68b3a88c0146fea19595618c768418ab30358a403dca1` | `test_exclusive_action_deadlines`. A 59,999 ms action is eligible. At 60,000 ms the runner receives no call. At the episode cutoff the controller records TIME_CAP. |
| T05 | `a2480d88b2812d2c427ddaa15d7b0e479437827c37dce3e22056b2eebd768de1` | All fixture control values are unchanged. No example gained qualification by changing these limits. |
| T13 | Root above | `test_received_dispatch_cannot_repeat`. A duplicate delivery to a second queue is refused. The first execution retains its valid lease. |

The 14 jobs in each trial now each have one durable admission event, increasing the event count from 30 to 44 and the number of SQLite commit calls from 57 to 85. Three trials required 486.057 ms in aggregate with a measured controller process peak of 32,460,800 bytes. Across the 255 commit calls the median was 0.3329 ms, nearest-rank p95 was 0.5565 ms and maximum was 1.5958 ms. The test suite ran concurrently, so these standalone observations do not measure a speedup. T01's subprocess checks took 6.141 s. The trials agreed on semantic identity `2f404bf312c18222c2b5c9bb99559cc31085d9353fb0470071cc72533be492e3`. One independent desktop host sample per component gave 7,106 to 7,399 MiB available memory. The projected number of production slots remained zero.

#### Independent implementation review P1.4 · withheld

The three fresh reviewers received the same P1.4 producer `e062b702bebab6502bb0f5663c00241d120fb5066325848f4b841e8853d4cb00`, T13 `f8a9296c45a33831d4a3436d7ab1d6f4941a6ccb40baf0a4a31a402499685c36`, overlay bundle `b64adab2a66ea9df8223f1a512dc1b4160183b0dbef4c4c108f393bd819f2b96` and discovery lock `ec9a4907f2cf7cfa7fadb383811f90a8a551f7548fbd1365c3100c90cb6437a8`. Each separately examined immutable local inputs, reconstructed the three trials and checked archived discovery evidence. All reported expected no-submit and submitted grades and no production authorization.

| Independent reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r4a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Hold production and correct P1. Ran all 921 V13 tests in 91.41 s. Checked 12 overlays and 15 histories, archived discovery replay and the 24 action executions, 42 receipts and six public proof nonces. Independent dispute probes reproduced A below. |
| pr13p1_r4b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Hold production and publication. Ran all 921 in 91.28 s. Checked 56 files, 15 histories, 12 events, 104 attempts, T13 receipt `a26ab4522f2511bd777514bdd15975059d310fbfc977a438c2209f19f311fc69` and separate dispatch probes B1 and B2. |
| pr13p1_r4c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Hold production and P1. Ran all five affected test files with 129 passing in 46.06 s. Checked 47 archived files and overlays, 15 histories, discovery chain and the 486.06 ms trial set with 32,460,800 peak bytes. Reproduced C. |

The P1.1 ten-row evidence table still applies to all three verdicts. Each found the live isolation and capability evidence missing, 634 parseable starters but zero independent admissions, no qualifying stateful or feature cohorts, and no qualifying mutant or mechanism denominators. No paired model study, recovery cohort, native performance campaign or production lineage existed. B called out the 22 fixture controls, eight CPU trials and two Docker projections. C observed 634 abstentions. All three distinguished the tie case from real expert selection. Reviewers ran the `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error` harness, local Python verification and temporary probes only.

| Finding | Reproduction on P1.4 | P1.5 correction and retest |
| --- | --- | --- |
| A · high | `ledger.py` 760–763 rejected a second answer but rolled back the incident. After restart a child could use the disputed (1,1) grade after (0,0). With a hold of 50, answers 20 and 35 allowed a further 80. | `test_quarantine_disputed_receipts`, `test_conflicting_late_receipt`. Preserve the proposal, remove both versions and descendants from consumption, revoke the study and report all 50 units as unresolved. Exact replays retain idempotence. Recheck signed disputes on replay. |
| B1 · high | `ledger.py` 322–346 and 507–516, `pipeline.py` 39–44 and `operations.py` 277–301. Reopening at 1 ms let two schedulers use the sole slot. | `test_no_orphaned_admission` and `test_early_restart_verifies_recovery`. Persist pending reclamation at interruption. Require signed fixture evidence, intact bytes and a different worker. Exercise 1 ms and 45 s restarts, wrong proof, expired watchdog, damage and scheduler retry refusal. |
| B2 · important | `ledger.py` 542–557 and 772–787 accepted a dispatch at 44,999 ms and finish at 50,000 ms for an expiry of 45,000 ms with ledger time 0. | `test_shared_admission_clock`. Reject a future dispatch, missing, late or future completion. Bind the original handle to the issuing queue. Check the separate completion event in ledger and trial replay. |
| C · important | `ledger.py` 281–320 and 884–895 lost the cold integrity stop in a failed open transaction. Restoring bytes allowed simulated sending. | `test_cold_integrity_stop_survives_byte_restoration`. Persist an independent stop before returning the error. A later valid open durably revokes the study. An unrelated configuration mismatch does not poison the correct study. |

### Parent P1.5 · interrupted work and disputed grades

The 56-input producer is `fe3ce62eae971ebb7497b64a96e6c1826a4c671fab22461d875fd3473854351f`. Use the earlier archive plus bundle `3449071688704b1ee7af0df817620dd4ccbc0741fc0b4d10508d1b4d4a580ab1` in `results/full-application-rl/v13/fixture/proof/objects/`. Resolve all 17 history objects under `history`, `corrections`, `additional`, `fourth` and `fifth`. The last two additions are `b6ff25acd9815b5bd617b0d0ea83ede8a4a486ea58ea2dd1b92ae9f805fd5c57` for T01 and `6a25af824fe1aaa559aa609546434f3cb930241edc048e7cf8587159f45ee9d2` for T13. They retain intermediate failures including a test timing correction and a misspelled SQLite column in an early fix. The stage and test file hashes in directed runs identify the two named files at that moment. Cross-component changes are identified by the producer at freeze. Test outputs can be truncated. All reviewed material remains local.

| Stage | Immutable fixture root | Observed elapsed time |
| --- | --- | ---: |
| T01 | `114bd647a1c40df3f5d133fab28e56d5615403fe3fc0dbaa93c6af3cfcc0f916` | 6,033.420 ms |
| T12 | `5ac58bb302a5555d8f09893a67fa0815ce2887cab9a27224cba38d0c5b3d8866` | 2.374 ms |
| T04 | `ab69adf1d11f94187194e429fc6b9e778c7113a09c352f97bc201a6a6c9cad3f` | 5.223 ms |
| T05 | `34ad4244cacc5eefbf9e9ecdcbcc47bfc2e1877740900669c2c74b291920c9fc` | 64.169 ms |
| T13 | `2765084fa6357814d1bfdb72282d9b57d82847ceea982424d0e0b37a9960a43a` | 479.148 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$lock = "2765084fa6357814d1bfdb72282d9b57d82847ceea982424d0e0b37a9960a43a"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
```

All five stages passed both creation and verification with distinct hash seeds. The execution attempt returned exit 2. T01's 60 child-process exits produced 20 UNSENT, 30 UNKNOWN with held liabilities and 10 SETTLED. T13 recorded 58 events and 14 receipts per trial. The 24 public actions had unique execution and request IDs across three sessions. All three agreed on semantic ID `d11e4745cbb189ee5022b3e9bce1425e7f4c8e8019fa4d793f724b33a59fe1bc`. Invalid starting code and each single repair scored (0,0). Submitting both repairs scored (1,1). Keeping both fixes without submitting scored (0,1). Each pair is (terminal reward, workspace diagnostic). There were no sampled model actions.

Over 255 local SQLite commit calls, median 0.3007 ms, nearest-rank p95 0.5165 ms and maximum 1.6137 ms. The T13 process peak was 32,321,536 bytes. Concurrent tests can influence these observations. Free memory samples ranged from 7,093 to 7,147 MiB during component checks. The local projection still yields zero production slots. No wall-time observation establishes guest throughput, qualification rate or policy difficulty.

An admitted attempt interrupted before settlement now consumes capacity through a persistent stop on new work. A simulated adjudicator attests the original physical ID, boot, incident hash and deadline. No grant follows an expired deadline. The separate cleanup transaction also replays committed bytes. This conservative single-host rule stalls unrelated work during unresolved cleanup. A real supervisor must observe teardown independently in P2. A fixture signature carries no authority outside this test. Disputed results and their descendants cannot serve as evidence. The unmodified historical charges remain in the audit trail while the reported balance shows conservative exposure. A revoked study has no automatic restart or reuse.

#### Independent implementation review P1.5 · withheld

All three independent reviewers checked the same P1.5 code and bundle above, T13 receipt `d14d44936158d758acbc61680c745cd72e36777ab9e0e486d98a405011ab6f4e`, 17 test logs, 47-file archive, 12 overlays and the archived discovery lock `ec9a4907f2cf7cfa7fadb383811f90a8a551f7548fbd1365c3100c90cb6437a8`. All three observed the expected control results and three scripted runs. All kept the production decision on hold. The same ten unmet evidence requirements described in the P1.1 table apply. Each reported ten discovery inventories, eight scans, one projected edge, zero admissions from 634 starters, no successful coupling matrices, one unqualified sequence, zero feature closures, missing independent challenge and shortcut denominators, zero fresh model draws, no verified expert trajectories, no qualifying host campaigns and no production selection lineage.

| Reviewer | Gates 1–10 | Additional evidence and checks |
| --- | --- | --- |
| pr13p1_r5a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 933 passed in 91.13 s. Discovery CPU medians 14.067 and 8.548 s for one and two workers. Legacy name attack 10/10 and lookup union 25/52. All five falsifications rejected, covering controls, mixed roles, grade reuse, sealed marker and forged success. First archived replay timed out with Windows stdin multiprocessing. Fresh `-B -c` launcher succeeded. Reported A1–A3. |
| pr13p1_r5b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 933 passed in 90.74 s. Verified all five stages. Tested two separate SQLite scenarios. Replay used the archived Docker observations only. Reported A1 and B2. |
| pr13p1_r5c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 141 and 792 tests passed in disjoint batches. Checked zero spend, two SQLite scenarios, the 101-state tie result and 11 ungraded queries. Reported A1 and C1. |

Used the same offline pytest harness under `.venv/Scripts/python.exe -B`, `pipeline.verify`, local temporary-store checks and archived `verify --run validation-12 --lock` with frozen source. The following tests address the reported behavior without changing any production threshold.

| Finding | Evidence on P1.5 | P1.6 retest |
| --- | --- | --- |
| A1 · A high, B and C important | `ledger.py` 625–645 and `operations.py` 222–235. With A running, B was refused before enqueue, then B entered pending cleanup at 45 s. No worker occupied a slot. | `test_busy_queue_is_not_an_orphan` and `test_ambiguous_single_handoff`. Use the specific ticket state. A known refusal returns UNSENT. After dispatch, losing the acknowledgement still requires reclamation. |
| A2 · medium | `pipeline.py` 57, 131 and 175–250. 42 accepted results shared only 14 physical IDs across three isolated stores. | `test_disjoint_replay_receipts`. Allocate disjoint five-draw blocks by scripted replay ordinal. Recompute and check 42 unique logical attempt keys and physical IDs. Reversing trial order fails. Semantic vectors remain equal. |
| A3 · medium | `sessions.py` 514 rejected two intervals in the same path. `calibration.py` 1684–1705 scored them. | `test_locate_distinct_intervals_match_scorer`. Preserve rank, deduplicate the exact (path, first, last) tuple per C07 and keep the five-interval limit. The test with lines 3 and 1 has precision and recall 1, whole-file precision 2/3. The older test now rejects repeated identical intervals. |
| B2 · important | `ledger.py` 529–540 charged 29 seconds of boot to the episode, violating C04. | `test_clock_starts_at_first_observation`. Boot at 0, first observation at 29 s. Reopen the store, admit through 628,999 ms, reject at 629,000 ms. Keep the boot and grade watchdogs separate. |
| C1 · high | `operations.py` 222–235, 320–342. An existing hold masked a second incident. Clearing the first restored dispatch despite a stale backup. | `test_single_collects_incidents`. Observe each sample before synchronous refusal. Check both orders, a second recoverable incident, partial clearance rejection and permanent stale backup hold. |

### Parent P1.6 · per-ticket admission, episode timing and replay

The local producer is `0781a543d294f15d8ed4e8f0028e3d2c733fcaf3331b6866461302ab2e0340bc`. Rebuild the 56-file environment using the archived discovery sources with the 12 overlays in `results/full-application-rl/v13/fixture/proof/objects/af8b40a1889c28c57f70736e789dbb323f09041ef31f220f9baea3dfdb535da1.json`. Each entry in the environment file map was checked against the reconstructed bytes. Verified all 20 test history references, including new group `sixth` with T01 `5e06ec666b4defa69b86ba1bd501df0962a5f20845d406a06a6d7102943d1121`, T04 `cab0643b80ac04cfece40226b4900467b4fb575cb81e8979c1a8da772d502aeb` and T13 `73ab61589ae3c6c4095f2f03f3a78b9a9b02a9f7e92af3af2b80dc6404c27c6c`. The final ambiguous-handoff check supplements the reproduced busy-ticket regression.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `0ee9b2ab9f2a80787bb7d2aefc52b5f98281d8b13ec28c162eea0a7b707d11f6` | 6,354.455 ms |
| T12 | `2209023a15252ab463acd75ba6dd4d5900b65f3e28424182cb84fb7185af635d` | 2.218 ms |
| T04 | `edf4f28fa3a46fed97af77bc91189f939e79bb828ceaef4101599c1929a35fac` | 4.230 ms |
| T05 | `c20a31d8a56f773fa695f3e404c5bde0f92c3efb06a518f3854e0c7038bf2bcf` | 75.197 ms |
| T13 | `86d6ce9c5d738040e0a1d7a30f1875b27e25d97aa404d430ae5293ce220cc883` | 477.000 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$lock = "86d6ce9c5d738040e0a1d7a30f1875b27e25d97aa404d430ae5293ce220cc883"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
```

The three scripted repetitions use fixture draws 0–4, 5–9 and 10–14. The source task and every expected grade remain identical. The trial ordinal and stage positions determine the expected IDs. All 42 physical IDs, 42 logical attempt keys and 42 receipt digests were unique within this report. The shared semantic digest is `34e47fb605e29f365fcef5b31ee13e6054ef492bcf6e1c0d3237d32eed4f2aec`. A separate execution of the same fixture is a reproduction under a separate report root. Never pool it as fresh policy data. The 60 subprocess results, five reference hashes, 24 action identities, six public proof nonces, three incomplete grades and two complete-workspace verdicts retained the earlier expectations. T13 took 32,108,544 peak process bytes. For 255 local SQLite commits the median was 0.3088 ms, nearest-rank p95 was 0.5237 ms and maximum was 0.8087 ms. The concurrently running tests limit timing comparisons.

A separate re-tabulation of `validation-12/report.json` gives four ten-item CPU batches at each width. The median batch times were 14.067345 s for one worker and 8.548171 s for two, with a single shared output hash across all eight trials. The 1.65× ratio is a CPU discovery result. These batches do not measure valid-task yield or native guest throughput. This Windows 11 host exposed Docker Desktop 29.10.2 with 10 logical CPUs and 2,057,805,824 bytes of engine memory. All five new fixture measurements recorded 7,161–7,226 MiB free system memory. Projected production admission is zero. Leave Docker settings unchanged for these tests. The next live requirement remains the dedicated Linux/KVM host and independently reviewed runtime and source locks described above.

#### Independent implementation review P1.6 · withheld

The three reviewers received the exact P1.6 evidence above with T13 receipt `69a1ea11cffb16da0e408c4f7864c71871d9580b0e29edaf6db07c73f7ccc958`. Each independently checked the archive-plus-overlay hashes, all 20 history objects, stage verification and the immutable discovery replay. They used the no-bytecode and no-cache V13 pytest harness with warnings treated as errors. All three reached 0/10 against the ten production points. The per-row evidence gaps listed in P1.1 still apply. The three reviewers observed ten inventories, fewer than ten eligible baselines, one projected edge, 634 starters, zero reviewed admissions and no qualifying control panel, role audit, matched calibration, verified expert dataset, live capacity run or production lineage.

| Reviewer | Gates 1–10 | Evidence and findings |
| --- | --- | --- |
| pr13p1_r6a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 941 passed in 97.04 s after switching a failed multiprocessing stdin wrapper to module invocation. Fresh T13 in temporary storage reproduced the semantic result. Five tamper cases including a removed grade and a duplicated replay were rejected. Found no blocker inside the narrow fixture. |
| pr13p1_r6b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 941 passed in 95.56 s. Replayed the archived discovery lock and checked the median CPU times of 14.067 and 8.548 s. Reproduced the B1 issue with a zero-cost simulated handoff and 50 held units. |
| pr13p1_r6c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 941 passed in 97.41 s. Checked all 42 receipts, four ungraded transfer proposals in 11 queries and local failure counts. Used a `-B -c` worker after the first stdin launch failed. Reproduced C1–C3. |

| Finding | Evidence on P1.6 | Correction and test |
| --- | --- | --- |
| B1 · high | `operations.py` 325–347, `ledger.py` 475–488 and 629–669. A stale backup blocked one queue only. The ledger still simulated a 50-unit handoff. Reopening with another queue allowed the refused job to commit. | `test_host_stop_survives_new_queue` checks six signals, an existing reservation, fresh work and a reopen. A scheduler reports holds to the writer before returning. Ledger and queue share a boot identity. Neither a new boot nor another queue may clear the stop. Stale backup and host cordon are permanent for this grant. |
| C1 · high | `pipeline.py` 62–108 and 207–234. Each submission shared the draw and seed of its starter grade. The passing grade had a different seed. | `test_submission_grade_same_attempt` and `test_cross_trial_grade_swap`. Reconstruct the patch from the locked initial tree. Bind the same episode, seed, submission receipt and final tree to the grade. Give the four controls their own study, inputs and ledger. Reject a swap even when both final trees are equal. |
| C2 · important | `pipeline.py` 73–84 and `sessions.py` 311. A probe was invoked before an ultimately rejected boot. | `test_denied_boot_runs_no_probe`. Construct the controller and run the public baseline within the admitted boot operation. The rejection probe received zero calls. |
| C3 · important | `ledger.py` 943–962, 1233. A direct accounting-only tool claim accepted an arbitrary dictionary with no scheduler event. | `test_integrated_requires_scheduled_receipt`. Separate accounting and integrated fixture identities. Require scheduling and completion for integrated boot, tool and grade receipts, including during replay. Reject unscheduled records. The stand-alone accounting mode remains an inert transition harness. |

P1.6 historical scores remain recorded as observed on that version. Its reward-to-draw assignments cannot support trajectory labels. The corrected controller generates a different fixture proof, preserving the earlier objects.

### Parent P1.7 · grade provenance and durable host stops

Use the exact frozen producer `f39b066ad5e7aba2c275afea7d5be293f33e89133490c1fe22a25b6a8e7c0b64` and receipt `7cb1a8cc392376ea36250336fa724e39df9eca7f62c3f14bdf653dc33f6fcd1c`. The bundle at `results/full-application-rl/v13/fixture/proof/objects/f4258b7c78ee5e8be8c37cba06d4ebe5911037040e594a9310dde80b1457fcf8.json` binds the unchanged archive and 12 source or test overlays. All 56 reconstructed input hashes and 21 history references matched. Group `seventh` points to the new T13 integration test history `5694ca8189187b331751f649568ce06a69a8d0c0b97b9f35f891066cc9e3df16`. It records the failing stale-backup path, denied-boot probe, unscheduled receipts, incorrect grade and an intermediate verifier error before the passing checks. The integration test hashes identify the workflow and its test module. The producer identifies all components in the final local run.

```text
Admitted boot → baseline → eight tool actions → submission receipt → grade
  episode study         same task, draw and seed throughout          ↑
                                           starter + checked delta ┘

Control study → four independent synthetic submissions → four control grades
                      Separate ledger and study identity
                             ↓
T13 verifies both streams and compares semantic values across three replays
```

The submitted action receipt covers the event, submission metadata and patch. The episode grade has exactly this receipt as its immediate parent. The grade input checks the starter hash and patch bytes before applying the delta, checks the reconstructed tree and then invokes the typed fixture comparator. Synthetic inputs cover zero changes, either one of the two site changes and a correct unsubmitted workspace. The separate control ledger has no policy receipt as parent. Controls cannot determine the episode's billing or seed. A comparison of the two ledgers is required for the fixture report. Only the action path supplies an episode reward.

| Stage | Verification lock | Elapsed |
| --- | --- | ---: |
| T01 | `27a1c5e5c271fde427d3571ae1132ad01d6199902cab862b59b208b963d9764d` | 6,417.984 ms |
| T12 | `15977b435b7ced5aef595c711f6c240f4aebbf8637b6f9f06fc5e019fc886d68` | 2.704 ms |
| T04 | `a895652ecae6f4a06da5ff171cb1514f0e9df75865728373f339166dfd9bdfba` | 4.617 ms |
| T05 | `a186038c3dc30851989ab74ce132a2f252b9896e5e6ca89ca5ad557f26a32436` | 64.965 ms |
| T13 | `7b0997dc6d7807b059131fd17a08f8e3d91a9326f7f279f99f9274eca0015026` | 485.500 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$lock = "7b0997dc6d7807b059131fd17a08f8e3d91a9326f7f279f99f9274eca0015026"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
```

A second direct read of the immutable T13 object checked task, boot, seed, draw, study, parent ID, final tree and the actual grade artifact bytes. Hashes abbreviated in this example.

| Fixture draw | Seed | Immediate submission parent | Final tree | Terminal, workspace |
| ---: | --- | --- | --- | --- |
| 0 | `9968af910472` | `35399126d500` | `8a37039cfab8` | 1, 1 |
| 5 | `10a80183ad99` | `5f196981a764` | `8a37039cfab8` | 1, 1 |
| 10 | `2e5fe0fb07f5` | `c0ff5f0c13ca` | `8a37039cfab8` | 1, 1 |

The starter digest begins `ab12f947b02c`. Control outcomes were (0,0) three times and (0,1) once per repetition. All three runs shared semantic digest `75bd900b576c2b074881d663d0e3462b1d0dc943ff4c85b1183538be5b5e2488`. Each produced 10 episode receipts and four control receipts. Across three runs there were 42 distinct receipts, 24 public action executions and 258 local SQLite commits across both stores. Median commit latency was 0.30715 ms, nearest-rank p95 was 0.4822 ms and maximum was 0.9377 ms. T13 process peak was 32,485,376 bytes. These timings include concurrent test activity. Free memory ranged from 6,805 to 6,964 MiB across five component observations. T01 preserved the 20/30/10 UNSENT, UNKNOWN and SETTLED distribution in 60 subprocess exits.

All this behavior is fixture-scoped. Each sample is a scripted repetition of one hand-authored example. The comparator recognizes four program forms. Neither a generated real-task reward, independent expert demonstration nor empirical pass rate follows. SQLite and the recorded samples are local. The simulation trusts supervisor identity in process. No separately authenticated host, second recovery volume, model endpoint or training process was used.

#### Independent implementation review P1.7 · withheld

The reviewers independently used the same P1.7 producer, T13 root, receipt and index documented above. All checked the four parents, 21 histories, 47-file discovery archive and 12 overlays yielding 56 current inputs. Each replayed the validation-12 archive under its frozen lock. The pytest command was `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` with third-party plugin autoload disabled.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r7a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 953 tests passed in 97.33 s. The narrow nominal example worked. The four parent receipts, 42 distinct results, 30 grade-run identities and local resource observations verified. Reported A1 and A2. |
| pr13p1_r7b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 953 passed in 97.26 s. No blocking defect found in the exercised fixture path. Verified 12 archived events, 104 attempts, eight public actions per replay, 120 projected histories and legacy name and lookup union baselines. Empty-store qualification was tested in T05. Full T13 promotion and decision boundaries remain outside P1. |
| pr13p1_r7c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 953 passed in 98.15 s. Verified T13 with 30 grade runs and zero model draws. Independently reproduced A1 with three capped sessions. Requested both wrong-workspace and infrastructure controls. |

All three withheld production on each row of the P1.1 evidence table. Ten discovery inventories, 5,293 static edges and 634 starters did not establish eligibility, ten executed capabilities or 150 qualified tasks. Neither a stateful nor a feature quota was met. Missing controlled invalids, leakage clearance, equal-cost calibration, real expert trajectories, capacity/restore measurements and downstream production lineage preclude all remaining points.

| Severity | Reproduction on P1.7 | Retest |
| --- | --- | --- |
| A1 and C · high | `sessions.py` 470–476 emits three actual cap reasons. `pipeline.py` 66–82 recognized only a submitted action and the synthetic NO_SUBMIT case. A corrected workspace at any budget limit produced a grading exception. | `test_grade_after_exhaustion_cap_receipt_and_replay` exercises all three reasons on both corrected and incomplete trees. Keep the exact original terminal reason, event, patch, study, task, seed and draw. Commit a grade under the independent 180 s deadline and cold-replay it. `test_inconclusive_grade_not_a_policy_failure` checks that simulated infrastructure ambiguity yields two null scores. Such a grade cannot become an accepted result. |
| A2 · medium | A scheduled grade could accept an empty dictionary or nested live label linked across draws to a boot. `ledger.py` 998–1021 checked scheduling but did not prove submission ancestry. | `test_reject_unbound_episode_payload`, `test_reject_orphaned_pregrade_event` and the six full cap cases. Verify the integrated payload before storing and during replay. Check rank, ordered transitions and the immediate parent with the exact final patch and expected grade. Reject an already scheduled grade with missing or wrong ancestry, foreign scope or inconclusive outcome. |

### Parent P1.8 · budget limits and trusted grade receipts

P1.8 producer `994459fafce63f0cd1c819e13d25c3f68a5c12e04199d64a4a500bca28732ce0`. Root receipt `f3c5716eb7a8f528158370fe8079faadbf743e33676b0203c9eb4f2fa91f9fa2`. The source overlay bundle is `results/full-application-rl/v13/fixture/proof/objects/99bd646ba294ccd0aeb1a2b31018fc040c93853e38aba3df7ba33702dba6e356.json`. It references 22 preserved history objects including new T13 history `272be77b545e149dd4059acfe864b8eeba7e5191dc1afc2e6c29acdf10891603` under `eighth`. All 56 fingerprints reproduced. Directed history shows an old test that supplied a detached tool action to seed a grade. That test now explicitly expects rejection. Its old timing and score checks are covered by the stronger full-chain exhaustion cases.

| Stage | Fixture lock | Elapsed |
| --- | --- | ---: |
| T01 | `18a705b318754417e3b905639fffecf2034a4ba0fe5bb2a4613cba4a2ba8a7e7` | 7,387.694 ms |
| T12 | `4fd1ec3faf77a16d478d21c63e99c0346d106cccb5cf558d05a6c96c2ba3e1f5` | 2.209 ms |
| T04 | `8f112c60b6949fe2c7bf0c7e4377729c5cbe2fa6a0bdcd8a0a9d6ab7108c9d11` | 4.627 ms |
| T05 | `22e91776c5d8b5d1e78074dcced111a6d17e8efb3411f693006442ce844d56f4` | 67.197 ms |
| T13 | `ec9cacb43b58f4f554b74a65977a289429a7b977230d8ad98de1bf80423b2dc2` | 636.572 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "ec9cacb43b58f4f554b74a65977a289429a7b977230d8ad98de1bf80423b2dc2"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider tests/full_application_rl/v13/test_pipeline.py -q -W error -k "grade_after_exhaustion or inconclusive_grade or unbound_episode or orphaned_pregrade"
```

The three scheduled trials still produce 42 receipts and 24 visible actions. Draws 0, 5 and 10 each join the submission receipt to grade (1,1). The direct audit confirmed parent ID prefixes `5c533cbd5ee0`, `c322ee54ab43` and `eb4fe5f2f27c`. Semantic digest `beff2edc57e50437f6043922cf3fcfc6892badcda550c6bad5ef4f4cc11ef53f`. The six additional closure cases are separate local regressions using a simulated action budget and a separate ledger clock. All three caps closed a valid tree with (0,1) and a partial tree with (0,0). No model attempts are included.

Across both stores, 258 commits had median 0.3017 ms, nearest-rank p95 0.5543 ms and maximum 1.425 ms. T13 process peak was 33,304,576 bytes. Free system RAM observations were 6,935 to 6,959 MiB. Tests ran concurrently. The 60 process cuts yielded 20 UNSENT, 30 UNKNOWN and 10 SETTLED. Replaying session transitions during the audit uses a separate table of four observable fixture outcomes and the same public state machine. This is a local consistency check. It shares controller logic and cannot substitute for a blind reference or an independently executed guest.

#### Independent implementation review P1.8 · withheld

All reviewers received producer `994459fa…`, T13 `ec9cacb4…`, receipt `f3c5716e…`, overlay bundle `99bd646b…` and discovery lock `ec9a4907…` with the exact full IDs above. All separately replayed local evidence. Each reported no qualifying family panel, ten-capability execution record, origin or role quotas, stateful or feature cohort, independently reviewed invalid controls, graded transfer rate, policy calibration, approved demonstrations, live performance runs or production lineage. The P1.1 table still gives the per-row production evidence. All three identified the same two local defects with their own temporary probes.

| Reviewer | Gates 1–10 | Verification and findings |
| --- | --- | --- |
| pr13p1_r8a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 961 tests in 106.07 s. Verified T13, archive, fingerprint and 104 attempts. Recomputed the report from 12 events. Called the first defect high and the second important. Reported 23 history objects. This count differs by one from the direct tally. The index itself names 22 test-history objects across eight groups. |
| pr13p1_r8b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 961 tests in 106.81 s. Verified archive, all 22 indexed logs and CLI replay. Both defects high. Used draws 0 and 1, a missing tool and a submit with an unexpected field. |
| pr13p1_r8c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 961 tests in 106.79 s. Verified archive, 22 logs, full current fingerprint, SQLite chain and summary. Both defects important. Used draws 0 and 5 and a list call with an extra field. No independent reproduction of the historical test chronology or Docker work. |

The common command was `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` with plugin autoload disabled. Additional probes used temporary stores, the local verifier and archived discovery replay only.

| Finding | Evidence on P1.8 | P1.9 retest |
| --- | --- | --- |
| Same-boot evidence reuse | `pipeline.py` 45–46, 140, 297 and `grading.py` 845 derived the public ID from only study and boot. Two distinct draws could share both public proofs, all events and submission. Twenty LOCAL receipts referenced eleven objects. Three separate boots in the frozen demonstration masked the problem. | `test_public_draw_cannot_reuse_neighbor` rejects reuse under one running controller. Two legitimate chains produce 20 different objects and four distinct public proof nonces. `test_retry_binds_new_control_identity` checks a new physical attempt with the same seed, both old-boot and new-boot wrong identities, and cold verification. |
| Invalid turn could not be saved | `sessions.py` 400–418 hashed an invalid envelope but kept only its normalized public fields. `grading.py` 867 reconstructed a different request. One action was charged and the receipt failed to commit. | `test_malformed_request_can_recover` covers five malformed inputs, a changed commitment, correction, actual submission, grade and reopen. Store the inert invalid-request digest only. A verifier may reconstruct a charged INVALID transition from that digest. It cannot treat the rejected input as a successfully executed action. |

### Parent P1.9 · draw isolation and invalid requests

The current producer is `bacb124fd77c9b4100c364d9702b621dab1aee98885117867a8ffdb7444705c2`. T13 receipt `a58fe6286c1a96b05a16c5a7dd8eae115e50c0adb32ea23b4e4827ab4ea5e118`. The archive index and 12 source replacements are in `results/full-application-rl/v13/fixture/proof/objects/59194f37e2cc915b9b7ffa6bb813d095cb28fc982e9250138f4d94d56052b506.json`. All 56 reconstructed inputs and the 23 history references were checked. The `ninth` group names `cdaadc72844692a046c12432f92f3fc82f0b37c116e457a942f36b242dc9c5d7` with the two initial failures, directed checks and final cases. A loop-variable lint diagnostic in the new test helper was corrected before freeze.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `6cb5ceb5db2c3f5d538edddf6e9f56c65d1d33424f9822735ae84c30e611cf59` | 7,361.786 ms |
| T12 | `37c4ab68a2a6821b49f5a9c1ada6cf0aa22b61956d794694f04b8a90897e9258` | 2.329 ms |
| T04 | `6248d607ea8af4f3820ac174aacf354fe77cb02107d6763e57feb3615a9da768` | 4.335 ms |
| T05 | `aa3af92db7650b37259300fc74c692059aaa8148bd0ba85c2ab034857dfc1f43` | 64.503 ms |
| T13 | `a729a78b65e0011d20cff3bf3740ca46ea9f65d1f3710ac10a448c69d7ed2dbe` | 650.853 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "a729a78b65e0011d20cff3bf3740ca46ea9f65d1f3710ac10a448c69d7ed2dbe"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider tests/full_application_rl/v13/test_pipeline.py -q -W error -k "test_retry_binds_new_control or test_public_draw_cannot_reuse or test_malformed_request_can_recover"
```

The controller now creates its public identity after receiving its control lease. Startup uses the original study, writer boot and physical control attempt. The separate receipt replay derives the same identity from the recorded control lease. The fixture verifier also rebuilds the expected physical job independently of the public fields. In a local test, the second draw first tried the neighboring evidence, then committed its own correct actions. The five malformed input cases leave 31 actions available, with unchanged files. The user-visible payload excludes the malformed raw input. This check establishes internal consistency under the trusted fixture writer. It provides no independent transport authentication.

Direct verification of each (task, study, boot, draw, seed) join found three separate submission receipt prefixes `f720479b6e6b`, `999319216be1` and `efd1eaa50378` for draws 0, 5 and 10. All three reconstructed the same final tree and (1,1) grade with control grades (0,0), (0,0), (0,0) and (0,1). The 42 receipts and 24 public action identities are distinct in this fixture. Semantic digest `e73d985a4e1491533b7f9a01e2029012186df9a27db02e237e70a03eeca1df8c`. T01 retained 20 UNSENT, 30 UNKNOWN and 10 SETTLED outcomes across 60 process cuts. Across 258 commits the median was 0.3212 ms, nearest-rank p95 was 0.5941 ms and maximum was 1.7505 ms. T13 recorded 33,443,840 peak process bytes. Host free RAM was 7,014–7,051 MiB across the five stages. These measurements include concurrent testing. All five verifications were limited to local fixture scope, with execution refused and production blocked.

#### Independent implementation review P1.9 · withheld

Three fresh reviewers independently used the same P1.9 producer, T13 root, receipt and index above. All verified the frozen 47-file archive, discovery lock, 12 overlays, 56 current inputs, 23 history references and four T13 parent reports. The earlier ten-row P1.1 evidence table remains applicable to all three. No production prerequisite was substituted with local observations. The single-workflow billing walkthrough replayed correctly for each reviewer. Tests used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` under disabled plugin autoload and temporary directories.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r9a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 968 passed in 106.10 s. Reproduced a grade completed at time 1 before its submission at 10 with ten accepted records after reboot. Checked 120 projected histories and 16 failures. Archived verification confirmed HOLD. |
| pr13p1_r9b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 968 passed in 106.78 s. Fresh billing replay matched all three semantic traces. Role, proof, grade-type and event changes were refused. Reproduced a missing link between the two complete-workspace failures and their standalone diagnoses. |
| pr13p1_r9c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 968 passed in 107.03 s. Recalculated the discovery summary from 12 events and 104 attempts. Reproduced grade completion at 0 and a receipt with a later submission parent at 10. Checked 7,747 definitions, one projected edge and zero newly qualified rows. |

| Finding | Reproduction on P1.9 | P1.10 retest |
| --- | --- | --- |
| A and C · important | `ledger.py` 584–701, 1010–1034, 1215–1347 and `grading.py` 789–892. Under concurrency two, a grade could use a parent created after the grade job completed. | `test_no_grade_before_input` requires the predecessor to exist before admission. Reject the early grade and tool, reject attachment after settlement of the parent, then retry in order and cold-audit. The recorded parent list must match at admission, completion and replay. |
| B · important | `grading.py` 481–535 and 890–901. The standalone syntax and import tests used one file. Real fixture submissions retained the consumer. The integrated path returned unsupported for both. | `test_precollection_in_complete_workspace` reaches both exact two-file failures through a scheduled patch and submission. Require two distinct diagnostic starts with separate healthy reference IDs, status NOT_REACHED_PATCH_INVALID, grade (0,0) and a matching cold audit. Altered diagnostic evidence fails. Keep ambiguity unscored. |

### Parent P1.10 · causal admission and two-file failures

Frozen producer `73935f7ec89224d53a6a5862e9ccfb328e1c467218b538afb561a399a05c5739`. T13 receipt `28b40099d16a9f2da993958f5622db857351b1189d83e42b0d69f3102efe68e9`. Reconstructed all 56 inputs and checked all 24 history references through `results/full-application-rl/v13/fixture/proof/objects/9df45441675ffbd5bcd0754b317338b135e9d8d7e6a21ace934646563dd0e642.json`. The `tenth` group references `97cb4527b109178e26234836b06263e65c84b13e1c8effaab1b52f0e6b6c914e`. The directed tests first reproduced both defects. The older orphan and cross-draw tests now require a refusal before allocating a slot as well as at commit.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `1d2536e44962d0dd05f9e5ae9d7c28e1597f05d1f4fb9588402f68deefac9fab` | 7,529.881 ms |
| T12 | `319bd1090abe12c7083de0f1789f080e36a95aa463ef156780e3c76270a6fc63` | 2.127 ms |
| T04 | `968ae7b38c09a41e77ab97225beac2fcba7c8740991791e3c4a9dd067376791d` | 4.386 ms |
| T05 | `99fba1215c682dc90fdda51f4f76ae1a0ce2e19370069b84a9ebeae73740c5bb` | 71.146 ms |
| T13 | `4a650cebcde4269006439fb002e5e1bb2fa4a4a17863bb114f4851191ce98801` | 676.054 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "4a650cebcde4269006439fb002e5e1bb2fa4a4a17863bb114f4851191ce98801"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider tests/full_application_rl/v13/test_pipeline.py -q -W error -k "test_no_grade_before_input or test_precollection_in_complete_workspace"
```

The three repetitions yielded one semantic ID `e16107b7ef5b657f6b46ee919552434ae9c42c3edbedfd7dc91e00d2e109b3bb`. All 42 receipts were distinct. Submission parent prefixes `f1aa8dd4b490`, `423f95347f68` and `2c770b6fa4ac` matched the submitted trees, task, study, seed and draw. The nominal grades stayed (1,1) for the submitted repair, (0,1) for an unsubmitted valid workspace and (0,0) for each incomplete control. The two pre-collection failures are additional regression tests. They do not count toward the held-out production mutant denominator.

Local SQLite commit latency across both stores and 258 commit calls had median 0.31085 ms, nearest-rank p95 0.5120 ms and maximum 0.7331 ms. The recorded controller peak was 33,296,384 bytes. Available RAM observations ranged from 6,953 to 6,967 MiB. The T01 fault tests produced 20 UNSENT, 30 UNKNOWN and 10 SETTLED cases. No provider calls or guest execution occurred. The fixture run shared system resources with the tests and cannot establish production throughput.

#### Independent implementation review P1.10 · withheld

Three independent reviewers inspected the P1.10 producer, T13 lock, receipt and revision index above with the same frozen ten-point checklist. The per-gate evidence in the P1.1 table still applies. All agreed that local replay and deterministic selection supply no live corpus, difficulty, expert, host or release evidence. Tests used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error` with temporary directories and the paths below.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r10a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 971 passed in 107.19 s. Verified the frozen proof and discovery archive. Reproduced a premature refused grade shortening a later grade deadline. |
| pr13p1_r10b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Ledger, operations, sessions, grading, pipeline and selection suites 186 passed in 60.75 s. Used a temporary source entry point after stdin failed under multiprocessing. Reproduced three mismatched proof labels and a test sequencing deviation. Reported 26 history logs. Counting the ten explicit history groups in that index gave 24 references and 214 entries. |
| pr13p1_r10c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 971 passed in 107.40 s. Verified the archive and replay. Found that an early refusal could start either a tool or grading clock even though no job ran. |

| Finding | Evidence on P1.10 | Resolution and retest |
| --- | --- | --- |
| A and C · high | `ledger.py` 597–612, 648–658 and 754–763. Claiming a grade at 0 before submission started the clock even on refusal. At 200 s the valid grade failed instead of receiving 180 s. C reproduced it at 192,100 ms after eight 24 s actions. | P1.11 ties the episode to the first durable observation and a job watchdog to actual admission. `test_refused_work_does_not_start_clock` compares clean and premature grade and tool histories through a cold restart. `test_real_grade_retry_inherits_launch_deadline` prevents a retry obtaining extra time. |
| B · important | `pipeline.py` 554, 562, 584 called a default configuration value, eight unique job IDs and zero draws proof of dispatch refusal, fairness and lineage closure. | P1.11 names the three counters `fixture.default_scope`, `fixture.distinct_dispatch_ids` and `fixture.model_draw_count`. `test_factual_proof_labels` checks all three. The distinct tests `test_proof_cannot_dispatch`, `test_fair_dispatch` and `test_fail_closed_lineage` still exercise behavior. |
| B · process limitation | The original T01 history `4ed758de04385c7fa3423dc365c6d926317f70eeab96ad5fa9a4bc5d1e2d2598` includes three consecutive failing tests for unknown sends, fencing and reserve cuts before a shared implementation. They initially failed because Ledger was missing. | This was a deviation from one behavior per red/green cycle. The record is immutable. Separate passing regressions now test those behaviors. They cannot establish a different development history. |

### Parent P1.11 · start clocks at admission

Producer `9f1ee0e4a737b3974b3e6dfc3ab3113bd1e282bb6dd68a010342991a39325c9d`. T13 receipt `adb39595c7b33315c4c418f6493b23589d63686ef401bcc08f3968e969618b55`. The [fixture index](../../results/full-application-rl/v13/fixture/proof/objects/86b7939b0cc6874bd6ac895d10f4fb37f4637fad9daac92e10785b1f0f6a388f.json) binds 12 overlays on the unchanged validation-12 archive. All 56 input hashes and 25 history objects matched. The 219 log entries include failed and passing development runs. The `eleventh` group links `e2b3b8f5422ef09c1833b3acf4ea9ec88ec69bf7badddd3ef9a9cca722fa812f`. No new generation claim depends on these logs.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `36c7b1eac31dfc04e875946aebd1915b4849fce4f9b908ec9a39ff6f3a8eea0f` | 7,363.396 ms |
| T12 | `1e3e4f60f0ccdc908ce5ac764600e80f7b3343b117cc8f1ed03ef0d9e0b365d5` | 2.202 ms |
| T04 | `4a7e5999d29a72c629740a2fa9cc69df8744a6cb3d65035f3ab6b1a70c779b35` | 4.452 ms |
| T05 | `d648bee32484fb252f395aac49a12bfc5c46da334449065549c9941107cadbf3` | 69.733 ms |
| T13 | `cb14e491f6cd169a02b64646b536f3a0fb6d089a2da8038784514bca4d319a2a` | 686.418 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "cb14e491f6cd169a02b64646b536f3a0fb6d089a2da8038784514bca4d319a2a"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider tests/full_application_rl/v13/test_pipeline.py -q -W error -k "test_refused_work or test_real_grade_retry or test_factual_proof_labels"
```

The early-refusal and clean sessions both started observations at 610,100 ms, submitted after eight actions at 802,100 ms, waited five seconds and began grading at 807,100 ms. Both received a deadline of 987,100 ms. Both finished one millisecond before expiry. The test checked all ten local results on cold replay. Separately, grading interrupted after launch at 5,000 ms retained its initial 185,000 ms deadline upon authorized retry at 10,000 ms.

Direct receipt checks confirmed the same submitted tree, patch and grade for each draw with its own submission parent (`3af2238e30a4`, `9dffd4aca100`, `d00ed4627475`). The repeated semantic result was `f1d7c2f99400ef5c16e5d1cb1bdcd1731e2d3303b16a8925cb6adddd2ad94d53`. There were three sessions, 24 distinct public requests, 42 distinct receipts and zero model draws. The submitted fix earned (1,1), an equivalent unsubmitted workspace (0,1), and the three incomplete cases (0,0). The 60 local interruption tests gave 20 UNSENT, 30 UNKNOWN and 10 SETTLED. Across 258 local commits the median was 0.32185 ms, nearest-rank p95 0.5414 ms and maximum 0.7579 ms. Recorded T13 peak process memory was 33,624,064 bytes. The five stages observed 6,681–6,882 MiB of available RAM. Other tests ran concurrently. All measurements apply only to fixtures.

#### Independent implementation review P1.11 · withheld

All three assignments named the same T13 lock, producer and revision index above. Two independent reviews were returned. Each used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` in temporary directories, checked the archive, overlays, parent reports and history hashes, and reproduced the original discovery HOLD using validation-12. Their observations support the P1.1 per-point evidence table. No production row received credit.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r11a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 975 tests passed in 115.67 s. Verified 42 receipts and three matching trials. Reproduced loss of an inconclusive grade and a successful replacement under the same physical identity. |
| pr13p1_r11b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 975 tests passed in 121.63 s. Verified the five expected grade pairs, the discovery evidence for 104 attempts and the 101-state selection fixture. Reproduced late rejection of a reserved grade slot. |
| pr13p1_r11c | No votes | Automated review stopped this assignment for possible cybersecurity risk. No completed assessment, no replacement and no inferred score. |

| Finding | Reproduction on P1.11 | P1.12 change and retest |
| --- | --- | --- |
| A · high | `pipeline._grade_input` returned an infrastructure verdict with both rewards null. After scheduler completion, `grading.verify_fixture_effect` rejected the payload. `ledger.commit_local` left the job CLAIMED, then RECLAIM_PENDING. Before expiry a successful grade on the same attempt erased the original failure. | Store a terminal QUARANTINE receipt for the verified submission and physical execution. `test_null_grade_is_terminal` replays the record after restart and rejects a changed cause or successful replacement. `test_trial_retains_failure` checks the policy and control paths through the export and stop decision. |
| B · moderate | Control draw 3 could reserve, dispatch and finish, then fail at `grading.py` 881–883 because the successful policy slot is excluded from controls. | `ledger._workflow_job` refuses this index before claim and during audit. `test_reserved_grade_index` rejects draws 3, 8, 13 and 4093 without any ledger event and accepts all four authorized control indices. |

### Parent P1.12 · retain inconclusive grades

Producer `f5ad153e59aeb2bf8d04d997bbb24d70d1302e874f3f4d25277d3e163c0468de`. T13 receipt `ac12c394f041028ae10e95fc30e635db312d1981a9fbc26feff786e1ce80c52a`. Reconstructed all 56 inputs using the 47-file validation-12 archive and 12 overlays in the [frozen index](../../results/full-application-rl/v13/fixture/proof/objects/0792a505c0511e1f367d90b7e2e12ebb1de949f02addb98331efe0818d637c62.json). Checked 26 test history objects. The `twelfth` group references `0a96a6c79e89bc1c860596e6d95182df821185cfc35d602194798ff5393247c6`. This log includes one setup error accessing the default pytest temp root. The test now uses an isolated temporary directory. A preliminary assertion accidentally rebuilt a valid grade in the earlier format. The subsequent direct failure reproduced the unbound workflow effect. Both are retained. The two development hashes per entry describe the targeted module and test. Use the full index for the other final inputs including the ledger and grader.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `25608c9ae9755750500e2f71f6bbd044d6740aae77d4135139724dee2e131fdd` | 7,530.350 ms |
| T12 | `91c50434fda37544ad9e45274a37c344286f1346cc94141bc530f9053c380c69` | 2.356 ms |
| T04 | `7e4d737bd2e97cbe4c0cf087f57ddce44ebbb6631cafc9e330d299d4369a3c7e` | 4.497 ms |
| T05 | `fe7ee8e4d6bdb59a6eb1745b4fed6f0fe862f16511386c154e7438310deb7b1b` | 65.549 ms |
| T13 | `fe9ec972cc8838f2fc68e06ce4adf9b99ca1c84dc7b39803b77a129390837778` | 675.195 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "fe9ec972cc8838f2fc68e06ce4adf9b99ca1c84dc7b39803b77a129390837778"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider tests/full_application_rl/v13/test_pipeline.py -q -W error -k "test_reserved_grade_index or test_null_grade_is_terminal or test_trial_retains_failure"
```

In an additional temporary copy of the verified five reports, injecting an infrastructure failure at the first physical grade produced nine successful local records and one quarantined grade. Injection at the third physical grade produced one successful control and one quarantine in the control study. In both cases `pipeline.command` returned 1, retained the prior verified pointer and printed an address matching the failure bytes. The test removed its temporary copies. Both policy rewards stayed null. These are simulated faults. A trusted local writer supplied the cause. Independent live diagnosis is still unverified.

The three healthy trials produced semantic ID `556e12f4e3e458d06e26e4791849b1ca3c6b7f12b08cb713f08cd03b5e2a8505`. Verified the tree, patch, study, task, seed, boot, draw and submission parents `7a359c705464`, `4f2cef5ca87f`, `5054a2a21051`. The 42 receipts, 24 requests and three public session IDs were distinct within their respective sets. The control and policy outcomes matched P1.11. T01 recovered 20 UNSENT, 30 UNKNOWN and 10 SETTLED states. Across 258 SQLite commits median latency was 0.32255 ms, nearest-rank p95 0.5528 ms and maximum 1.7216 ms. Peak recorded T13 process memory was 33,595,392 bytes. Available RAM across the five reports was 6,700–6,852 MiB. Tests overlapped with these measurements. Production capacity was zero.

#### Independent implementation review P1.12 · withheld

Three independent reviewers checked the same P1.12 producer, T13 lock, receipt, 47-file archive, 12 overlays, history and validation-12 discovery record. The ten-row P1.1 evidence table applies to each report. Each marked the ten preliminary inventories, one confirmed edge, 634 unqualified proposals, zero feature closures, unqualified stateful projection, ungraded transfer attempts, missing calibration and expert trajectories, local-only runtime evidence and missing release lineage insufficient. Each used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error`, no plugin autoload and temporary directories.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r12a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 980 passed in 121.45 s. Recomputed discovery HOLD from SQLite. The current producer refused the old archive, as required. No archived executable rerun. Injected an infrastructure outcome at grade eight and found only grades seven and eight. |
| pr13p1_r12b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Ledger, operations, sessions, grading, pipeline, selection 195 passed in 73.76 s. Reconstructed all 56 inputs. At grade six, a changed value in repeat two produced no preserved report. An infrastructure failure retained only one grade ID. |
| pr13p1_r12c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 980 passed in 122.42 s. Checked discovery hashes and 104 attempts. Reproduced a contradiction after successful submission on episode and control ledgers. Altering the first observed binary grade left no failure object. |

| Finding | Evidence on P1.12 | P1.13 correction and retest |
| --- | --- | --- |
| C · high | `ledger._finish` 1038–1046 refused a bound failure after a valid accepted grade before reaching the dispute path. The accepted grade was still usable after restart. | `test_accepted_grade_then_failure` and `test_null_grade_is_terminal` require preservation of both observations, quarantine and no reusable success across reboot in either order. Run on the episode and control modes. If an accepted result becomes disputed, revoke the study. A job quarantined from the start never had a reusable result. It leaves unrelated draws available. |
| A and B · important | `pipeline.py` 101–126, 137, 159, 219, 240–248 previously closed temporary ledgers before copying completed trials. | `test_trial_retains_failure` reconstructs the ordered history across trial boundaries at positions 1, 3, 6, 8 and 15. An earlier test expected parents only at position 1. Episode grades occur at 1, 6 and 11. Retained the failed check and fixed the assertion. |
| B and C · important | `pipeline._grade_input` 90 raised before recording typed disagreements. | `test_trial_retains_mismatch` checks numeric terminal and repeated panel disagreement, unexpected shapes and grader errors. `test_trial_retains_interruption` checks ordinary exceptions during boot, a tool operation and control grading. Retain prior streams and the most recent auditable prefix. |

### Parent P1.13 · recover the full grading history

Producer `96e80afa6bf4bb7429113a264cdc948054b589bcaef9e4742dbf35fb9c69761f`. T13 receipt `0f600dc05a3e0a18ee43e4948dd968e103b7b486176a8f7ca44875de14efae2b`. The [frozen revision index](../../results/full-application-rl/v13/fixture/proof/objects/c1da492688a6d1783b5e0c93add2d5bb95cdee2e9e867e1c213902fd25046c4b.json) plus the unchanged validation-12 archive reconstructed all 56 inputs. Checked 27 history objects containing 242 development records, including failures. Group `thirteenth` links `2f481c3ebda8082f787dbba2211f2333f72d736e5a6b271a1029765caecc7b7d`.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `9d969ff2f75bd82cf4abf847275645dc0aafe2fee70880cdbbf8e8ce933cb04b` | 7,332.007 ms |
| T12 | `e8acc3238fbbc4b3ba04c6974891ebdb7dc3c65070e15fed338554f3f02cbac3` | 2.178 ms |
| T04 | `23dd21776e2bcf392d9a98b1805c67f6139634046d92b3601e2032b1213416a0` | 4.414 ms |
| T05 | `e9bb62ee76e4eb338468dbc2efacbff2fecaaae7cfb2582e34c619701ae9c48a` | 68.680 ms |
| T13 | `f23a604278b75389fe4eb3b30fcbe684aeae3bc2266552e7c33b28e2575a559b` | 684.944 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "f23a604278b75389fe4eb3b30fcbe684aeae3bc2266552e7c33b28e2575a559b"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider tests/full_application_rl/v13/test_pipeline.py -q -W error -k "test_trial_retains or test_null_grade_is_terminal or test_accepted_grade_then_failure or test_one_complete_lineage or test_denied_boot or test_precollection_in_complete or test_fail_closed_lineage"
```

In five temporary copies of the verified five-stage reports, injected the following faults during `pipeline.command(["check", "T13", "--study", "fixture"])`. Each returned 1 with the address of a restricted failure object. Independently walked each stream, checked the event chain, matched each receipt with a unique job and validated all referenced bytes against the public ancestry and private comparator. Each retained the original success pointer. The temporary copies were removed. The local tests exercise the same fault classes using temporary stores.

| Physical grade | Injection | Retained streams | Reconstructed job receipts | Reconstructed grade IDs | Cause |
| ---: | --- | ---: | ---: | ---: | --- |
| 1 | Changed terminal score | 1 | 10 | 1 | integrity |
| 3 | Infrastructure unavailable | 2 | 12 | 3 | infrastructure |
| 6 | One cent disagreement in repeat two | 3 | 24 | 6 | integrity |
| 8 | Infrastructure unavailable | 4 | 26 | 8 | infrastructure |
| 15 | One cent disagreement in repeat two | 6 | 42 | 15 | integrity |

In the nominal run all three repetitions had semantic ID `fe1207706209cea7ee9c776c030160d5430d5fdc6a117928938351c33133bc1e`. Submission parents `a82e329f6ffb`, `248f425d71ea` and `6e9df2404e5f` linked to the expected study, task, seed, boot, draw and submitted tree. The 42 receipts, 24 public requests and three sessions were distinct within their groups. Nominal grades were unchanged. T01 yielded 20 UNSENT, 30 UNKNOWN and 10 SETTLED outcomes. Across 258 SQLite commits median latency was 0.3288 ms, nearest-rank p95 0.5411 ms and maximum 9.054 ms. Peak T13 process memory was 33,681,408 bytes. Available RAM ranged from 6,187 to 6,479 MiB across stages. Tests ran concurrently. All results describe the local fixture.

#### Independent implementation review P1.13 · withheld

All three fresh reviewers independently verified the P1.13 anchors, four prerequisite reports, 47 archived files, 12 overlays, 56 current files and 27 test histories. Each checked the original validation-12 discovery and reached the same ten individual insufficiency judgments described in the P1.1 table. They ran `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error` on ledger, operations, sessions, grading, pipeline and selection with plugin autoload disabled and temporary directories. No live runs or external rights review.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r13a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 219 passed in 78.36 s. Reconstructed the three trials, 42 receipts, all masks and no-submit diagnostics. An opaque local accounting payload could include live authority labels. Integrated modes correctly refused them. |
| pr13p1_r13b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 219 passed in 78.76 s. Reproduced missing or duplicated evidence at study startup, an extended standalone probe timeout and incomplete historical red/green metadata. |
| pr13p1_r13c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 219 passed in 78.24 s. Verified the 12-event, 104-attempt discovery record. Independently reproduced the reset of public tool and probe time allowances at dispatch. |

| Finding | Evidence on P1.13 | P1.14 correction and retest |
| --- | --- | --- |
| A · minor | `ledger.py` 1131–1147. Opaque accounting data labeled live and sealed could appear inside a fixture receipt. No live promotion. | `test_accounting_rejects_mixed_authority` rejects contradictory roles, scopes and policy fields even in nested objects. Test a clean accounting receipt and audit. |
| B · high | `pipeline.py` 155–179, 202–224 and 305–340. Failed freezes 3 and 5 lost the prefix. Failed freezes 2, 4 and 6 duplicated the previous episode. | `test_failure_between_studies` interrupts entry, freeze and close at each of six positions. Check the exact number of prior records, no duplication, stage index, evidence and no success pointer. Episode and control stores no longer overlap. |
| B and C · important | `operations.py` 309–337, 401–425. A public job expiring at 60,000 could retry at 60,002 with a deadline of 120,002. | `test_recovered_job_preserves_original_watchdog` exercises expiry, early recovery, queued expiry and one millisecond before timeout on tools, probes and whole-build caps. Check both a tighter inherited limit and the original limit. |
| B · evidence limitation | Some T01 and T13 records had a filter and file digest only. The initial P1.13 failure exposed a missing field with `KeyError`, short of a targeted failing assertion. | Preserve the incomplete development history. New runs record each node, fixture source, fixture digest, source inventory, code digest, command, exit code and diagnostic. The new evidence cannot retroactively establish missing earlier observations. |

### Parent P1.14 · nonoverlapping studies and fixed retry budgets

Producer `e8e8f8f9e1bba04eb98d30b1df36953f7df050f5fca86cc42b1e26bb380d562d`. T13 receipt `3caa76d73933af90e54fa72e56d079c6f8055c1804b04e1156f0cb74f52a6213`. The [frozen revision index](../../results/full-application-rl/v13/fixture/proof/objects/d4a210e50c06020608573e2c137846bfc14c1f50850ec9a739bb6486cc1cab2b.json) and the validation-12 archive reconstructed all 56 inputs. Checked all 30 direct history references. In group `fourteenth` the red and green records bind the 45 Python inputs per run. Recomputed fixture and code digests and checked equal node sets and matching syntax trees across the formatting changes. Confirmed all original scheduler test definitions were preserved.

| Study | Test history | Red then green |
| --- | --- | --- |
| T12 | `11a6d4c0b5436e711d760b8229d6d23493b71e85253d8c9c6e3dec83230ed06f` | 6 failed, then 6 passed |
| T01 | `207a38c08f98c59dffb1e590000bbcb9db3b949015cd92f1ba3fef711178464f` | 1 failed, then 1 passed |
| T13 | `ff7ed7b95d8fac2e785a9ec63f8b072daaff0066df037f95eb7ce1950959419b` | 18 failed, then 18 passed |

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `3e879ec75dc1921c539ad468134cad125bf4f64f09647b56edd868e23e5cf06a` | 7,269.735 ms |
| T12 | `1a3089070fa6c2eb9fdef47db0272b0789f8fb13ba98be0de51b36bbdba5392e` | 2.163 ms |
| T04 | `8dc7a5b16e93699d4c145031cf9abf5fa6ba758a8f4d73564a3f6b85f00a93dd` | 4.310 ms |
| T05 | `cd638daadce835c4a085ff1843ae14c2b359399191ddbc8e1ec12a9f0a7e2c0c` | 75.528 ms |
| T13 | `790cd9d57f92bd01209c954fece287e497fd83f8baf5a82e7f6b128f728fa160` | 698.254 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "790cd9d57f92bd01209c954fece287e497fd83f8baf5a82e7f6b128f728fa160"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
foreach ($stem in "operations","ledger","pipeline") {
    & $py -B -m pytest -p no:cacheprovider -q -W error --tb=short "tests/full_application_rl/v13/test_$stem.py"
}
```

The isolated modules passed 18 tests in 0.18 s, 56 in 9.61 s and 130 in 67.91 s. The five P1.13 command injections again returned 1, retained the original pointer, and reconstructed 10, 12, 24, 26 and 42 receipts respectively. The nominal three repetitions had semantic ID `d2d48b6e7f628581e27199908d1c6c17780ac9f87c5f954ccb8b2858e4a967de`. Direct checks matched the immutable submission parents `fdc77a4f9f8b`, `b0287776b23b`, `f888298687f2` with their grades, patches, studies and draws. All 42 receipts, 24 public request IDs and three session IDs were distinct in their groups. T01 retained the 20 UNSENT, 30 UNKNOWN and 10 SETTLED outcomes. Across 258 SQLite commits median latency was 0.3631 ms, nearest-rank p95 0.5587 ms and maximum 4.1822 ms. Peak T13 process memory was 33,398,784 bytes. Available RAM ranged from 6,549 to 6,659 MiB across stages. Concurrent local tests were active. Production work stayed blocked.

#### Independent implementation review P1.14 · withheld

Each reviewer verified the P1.14 root, its four parents, the 47 archived files and 12 overlays, test histories and discovery lock independently. Each found the P1.1 ten-row production evidence gaps unresolved. All evaluations used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error` with isolated temporary storage and plugin autoload disabled. All identified limitations below are retained.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r14a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 1,029 passed in 131.02 s. Recomputed the discovery report. After tool turn 6 admission one damaged object lost all seven receipts. Confirmed the original T01 sequencing and test digest limitations. |
| pr13p1_r14b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Ledger, operations, sessions, grading and pipeline 237 passed in 87.29 s. Selection 7 passed in 0.07 s. Corrupting one object after grading admission lost nine receipts and eight intact artifacts. |
| pr13p1_r14c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 suite 1,029 passed in 132.32 s. Recomputed the discovery report. A 31-second simulated delay during real file sync exposed missing late-write deadlines. |

| Finding | Evidence on P1.14 | P1.15 correction and retest |
| --- | --- | --- |
| A and B · high | `pipeline.py` 133–198. The diagnostic path retried the failed full audit. The second failure retained neither the event chain nor unaffected objects. | `test_partial_evidence_after_object_loss` deletes or damages one temporary file at every stream. Require only hash-checked data, mark untrusted and block consumption. Both original failure timings also passed a direct command-level retest. |
| C · medium | `ledger.py` 1114, 1183, 1208. Unknown-send deposits and signed dispositions could log stale times and release a reservation after a write exceeding 30 seconds. | `test_late_flush_watchdog` tests deposit, signed loss and signed settlement at −1, 29,999, 30,000 and 31,000 ms. Preserve ambiguity and full exposure on failed writes. Reopen before checking the balance and eventual timely recovery. A regression temporarily prevented receiving a signed resolution while a clock hold was active. Retained the failure. The corrected path permits a timely resolution while independently denying new work under that hold. |
| A · evidence limitation | Earlier T01 and T13 filters and the first batched failures remain incomplete process evidence. | Preserved without editing. The P1.14 and P1.15 test histories give individual IDs and source and fixture hashes. Earlier observations cannot be reconstructed as fresh experiments. |

### Parent P1.15 · partial records and late write limits

Producer `925ff52fbc590bde01f0941f82ce87130ed7824381fe16388cdf6088f9254a1e`. T13 receipt `df6b892ee3bd30bbe83a85de7ae42680bd69de1d232aa5fca4586e1c35c9a207`. The [frozen revision index](../../results/full-application-rl/v13/fixture/proof/objects/70201cb938dec39e0631943b9aaabec06c50a5606e6f7f5f5389dfb30eb169c0.json) and unchanged validation-12 archive reconstructed 56 inputs. Checked all 32 direct test history references. The `fifteenth` group links T01 `c2eedfe658b2efa077aaa461c3c8a8489c06432f0a7f8d10a9ca0d9abc00dfee` and T13 `f5bbb7ed7b5dadccaf8bc06b346af9a8beeef54a4df3d6766857cc0c7f275ab1`. Each started with 12 failing tests. All 24 passed after the corrections. The three existing handoff cases also passed.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `687cab2c5a8888865a9c16282b04a03a103e51356c09403f54a6c0b8efb96a0b` | 7,310.747 ms |
| T12 | `91c9ab85a976ad8b8780b578c09802f0c709bced2fbe8842a2c65eb6fbbd133a` | 2.174 ms |
| T04 | `9ddd84465b5baa5851ec3707e3244e49c053e109d439b580063594763b0eccbd` | 4.517 ms |
| T05 | `f62813b333896b31759cb8c4d3739839b74b8f1e257af8abc4db99f95d6a8f5d` | 81.880 ms |
| T13 | `294fb3de1a9708d25214b77f18036477b024fbbfb025a50f1cd32b7850aefef5` | 679.863 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "294fb3de1a9708d25214b77f18036477b024fbbfb025a50f1cd32b7850aefef5"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
foreach ($stem in "ledger","pipeline") {
    & $py -B -m pytest -p no:cacheprovider -q -W error --tb=short "tests/full_application_rl/v13/test_$stem.py"
}
```

The individual modules passed 68 in 10.08 s and 142 in 72.61 s. Two extra temporary invocations of `pipeline.command` changed one data file to `{}` after admission of tool turn 6 or the first grade. The former retained seven receipts with six intact objects. The latter retained nine receipts with eight intact objects. Each captured one damaged digest, returned 1, preserved the old success pointer, retained no audit attestation and was explicitly UNTRUSTED. Those temporary copies were discarded.

Three nominal repetitions had semantic ID `c028bab6fb893754e235398c190c5229eee7ff7413d53a95f8fc557338432353`. Direct checks confirmed the grade attached to each submission parent `ab41947016e4`, `f16e7ce993b3` and `4db4ea919def`. All 42 receipts, 24 public requests and three sessions were distinct within their groups. The 60 T01 process interruptions yielded 20 UNSENT, 30 UNKNOWN and 10 SETTLED. Across 258 SQLite commits the median was 0.33705 ms, nearest-rank p95 0.5406 ms and maximum 1.6749 ms. T13 peak process memory was 33,398,784 bytes. Available RAM across stages ranged from 6,509 to 6,596 MiB. Other tests ran concurrently. These timing measurements do not establish production capacity.

#### Independent implementation review P1.15 · withheld

Three assignments received the same P1.15 anchors and rubric. Two assignments ended without votes. The sole completed review reconfirmed all ten production gaps from P1.1. No replacement assignments in this round.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r15a | No votes | Automated review stopped the assignment for possible cybersecurity risk. No completed report. |
| pr13p1_r15b | No votes | Automated review stopped the assignment for possible cybersecurity risk. No completed report. |
| pr13p1_r15c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Verified T13 and its parents, 56 inputs, 255 history entries, 12 discovery events and 104 attempt records. `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` passed 1,053 tests in 135.87 s. Reproduced 123, 124, −123 and −124 cents with preserved 200. Reported a legacy lookup union of 25/52, a distinct metric from any individual retrieval strategy. Neither counts as a V13 lookup measurement. |

**C · medium.** `ledger.py` 768–793 accepted a control ticket with foreign study and repository labels and an otherwise legitimate lease and payload. The integrated caller created only canonical labels. The probe showed no foreign result acceptance. P1.16 reconstructs the whole job from the lease. `test_dispatch_requires_canonical_ticket` tests study, family, both, workflow, inherited deadline, absolute deadline, ID and operation. Require no queue, event or balance change for each mismatch, then one legitimate receipt. C also noted the preserved T01 process deviation.

### Parent P1.16 · broker-owned scheduling metadata

Producer `eab41165ee60765a7e4b402c339ba48cecbad683c4a48407bd54b2434f56a4f6`. T13 receipt `bc6436bc6a92c2fd401b98ef081b402f45b9c9ac3b685672eb3c642d14c71ec5`. Reconstructed all 56 inputs with the original validation-12 archive and the [frozen revision index](../../results/full-application-rl/v13/fixture/proof/objects/69bf1c740c60c67451b3e986a92e3e46d506ac60fa454bfede2851a291f5ac72.json). Verified 33 direct history references. The `sixteenth` group includes `c2debbba97f14868b273d41969d52d50f06036174d7e4e5c435fcff0e4ce5385`, with the initially failing dispatch assertion and the targeted pass. The ledger module passed 69 tests in 12.79 s.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `89b34215228dcaf2dd57687120169f65507e9c9ea56b604cb1a3664a868ae432` | 10,073.017 ms |
| T12 | `3f7a251a61505cd3990dbd48639afb797540d0d482439d39bf85b1ebfde5b356` | 2.189 ms |
| T04 | `37d007181fce275af58cdf50f56d646677869093481b6f1f883be8dcea739920` | 4.193 ms |
| T05 | `27d2c4d6517a3a5d0e1aa6d5165bbc39c6a8a45ba96dc960a79186da8facdaeb` | 63.305 ms |
| T13 | `baaca34a25fadb8a0c82e8080844afbaba143919c5f9e010ba37feb6670998e6` | 666.849 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "baaca34a25fadb8a0c82e8080844afbaba143919c5f9e010ba37feb6670998e6"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short tests/full_application_rl/v13/test_ledger.py
```

The P1.15 damaged-object injections again returned 1, preserving six of seven or eight of nine intact objects and all corresponding receipt events. The five P1.13 grading fault probes again retained 10, 12, 24, 26 and 42 job receipts and kept the success pointer unchanged. In the normal run, all three repetitions produced semantic ID `9efaaf38f57b6fe2cbcb1eab6a35124b127c5b2b9362a648d58a279d9adeb67a`. Matched grade and patch bytes against submission receipts `deec513a38b3`, `f9db3c6ce396` and `3f1c85a6c0b1`. All 42 receipts, 24 public requests and three sessions were distinct within their groups. The 60 T01 interruptions produced 20 UNSENT, 30 UNKNOWN and 10 SETTLED. Median latency across 258 SQLite commits was 0.3144 ms, nearest-rank p95 0.5317 ms and maximum 0.7626 ms. T13 peak process memory was 33,202,176 bytes. Available memory across all stages ranged from 6,340 to 6,503 MiB. Other tests were active. All measurements concern simulated jobs on the local controller.

#### Independent implementation review P1.16 · withheld

Each fresh reviewer verified the same T13 lock, four parent reports, producer, archive, overlays and validation-12 evidence. All three found the ten production rows unsupported for the reasons in the P1.1 table. Commands used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error` with isolated storage and plugin autoload disabled. All three reviewed the local fixture only.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r16a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 269 tests in ledger, operations, sessions, grading, pipeline and selection passed in 103.05 s. Reproduced missing grading after real scheduler expiry, both during an action and while idle. |
| pr13p1_r16b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Same six modules passed 269 tests in 104.05 s. Rebuilt the discovery HOLD. No runtime failure reproduced. Reconfirmed that original T01 individual green runs remain unproven. |
| pr13p1_r16c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 262 passed in 103.60 s for the five P1 modules and 109 in 2.47 s for selection and verification. Checked 33 histories, regenerated the discovery summary and found no local failure. Reproduced the 25/52 legacy lookup union and 10/10 name baseline. |

**A · important.** `ledger._predecessor` at 264–265 required an earlier committed submission even when the scheduler had already refused an expired action. The earlier simulated time-cap test advanced the scheduler by one millisecond per call. In the integrated paired-clock test, 15 actions at 40 s each reached the actual ten-minute boundary. The late tool was fenced correctly but the grade could never start. An idle expiry exhibited the same problem.

### Parent P1.17 · time-cap grading on the durable workspace

Producer `aa96fb4f611c3a2323253d101709f9cdcee5bb74d9a8741f92e6ed7cd86f52fa`. T13 receipt `f9741395f4615262e9ea8ed239068c5eb81fca48823443fe4b5327bd8349cb4a`. The [frozen revision index](../../results/full-application-rl/v13/fixture/proof/objects/d9e1717b79331f903409c5cc16f3725f7d12b3df91a3d8a062bfc9a9b7f1ec5c.json) and original archive reconstructed 56 inputs. Verified all 34 direct history references. The `seventeenth` group links `0178959af24663ddd1137bca730e4ea3fa8ca88f4f6e3800131ac084c0a8a9c5`. The first red run saw a temporary storage access error in one case. Repeated before implementation and observed five failures at the intended missing-cap assertion. The five cases passed after implementation. Added one adversarial late-edit case and reran all six successfully.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `ff2532b58780c89b7421623dcb79ea7d763cfafc52dbd33ffec681e48d8958be` | 10,023.002 ms |
| T12 | `3fd55db9210beda9b9e1a9c5d7cde3e7b177d6fc11f3dd01d8d6a1d8897471a3` | 2.317 ms |
| T04 | `d9fc46dd9973476b20e4eb143a2a9e38646115d9be7487c205a4113a1bb769f3` | 4.766 ms |
| T05 | `38bf33631d1a551204dfc2aad8be4a28a548686002becdd1d5fa306b27175cd7` | 65.883 ms |
| T13 | `17b1e51030e441b44ef5521ddab9973957dc106bdf0ffce2cc303e6064d7a591` | 680.515 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$lock = "17b1e51030e441b44ef5521ddab9973957dc106bdf0ffce2cc303e6064d7a591"
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock $lock
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short tests/full_application_rl/v13/test_pipeline.py -k test_broker_time_cap
```

With the first public observation at 100 ms the scheduler deadline was 600,100 ms. The simulated lease, supervisor and controller clocks progressed together during actions. Before cleanup the ledger refused a new grade. On restart the admitted grade reconstructed the immutable parent. Invented submission status, expired action receipts and unresolved cleanup were rejected. Closing the prefix did not consume a public action.

| Saved actions | Expiry case | Terminal reward | Workspace diagnostic |
| ---: | --- | ---: | ---: |
| 0 | Idle on starter | 0 | 0 |
| 5 | Idle on partial repair | 0 | 0 |
| 5 | Correct final edit arrives too late | 0 | 0 |
| 7 | Idle after repair | 0 | 1 |
| 14 | Submit arrives at deadline | 0 | 1 |
| 14 | Idle with correct files | 0 | 1 |

Ledger, sessions, grading and pipeline passed 69, 16, 17 and 148 tests respectively in 12.89, 1.75, 0.97 and 82.79 s. Both damaged-object cases and the five grading fault injections reproduced the P1.16 results. All three nominal trials gave semantic ID `f9655c0f4e852c633e1b603178bb1161977063bbe453eba165337682fda26bd9`. Checked parent receipts `49e54ced6fec`, `3d513aaaaf5b` and `ff8c8175fdc5` against each grade and patch. The trials had 42 distinct receipts, 24 distinct requests and three distinct sessions. The 60 local process cuts left 20 UNSENT, 30 UNKNOWN and 10 SETTLED. Across 258 SQLite commits median latency was 0.32495 ms, nearest-rank p95 0.5551 ms and maximum 1.2072 ms. Peak T13 process memory was 34,127,872 bytes. Observed free RAM ranged from 6,372 to 6,488 MiB with tests active. No real agent or repository was run through this simulated timer.

#### Independent implementation review P1.17 · withheld

A, B and C independently verified T13 `17b1e51030e4`, its four parents, the producer, 34 history references, archive and overlays, plus the separate 12-event and 104-attempt discovery chain. The same ten missing production observations in the P1.1 table apply. The reviewers used the project interpreter with `-B -m pytest -p no:cacheprovider -W error` and isolated local storage.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r17a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 passed 1,060 tests in 155.98 s. All five execution requests returned 2. Recomputed discovery HOLD. No local blocker reproduced. |
| pr13p1_r17b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Disjoint V13 runs passed 275 tests in 107.27 s and 785 in 44.85 s. Checked four CPU pairs with medians of 14.067 and 8.548 s, 110 simulated queue faults and 60 process cuts. No local blocker reproduced. |
| pr13p1_r17c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. First attempt with pytest.main through standard input had a Windows process spawn failure and 1,059 passes. Direct module run passed 1,060 tests in 150.76 s. Reproduced both issues below. |

**C · high.** In `ledger.py` lines 809–846 a stale claim after restart was correctly refused. However, its proposed scheduler had already acquired incident reporting privileges and could place a durable host hold that blocked unrelated work. Require current claim, clock and deadline checks before the first binding. Test ownership and valid subsequent work through another restart.

**C · medium.** At lines 1249–1307 an unsigned late usage record of 10 prevented either a signed 20 or a signed loss from resolving an unknown 50-unit send. Require preservation of contradictory observations, a resolution that identifies the observations it resolves and idempotent audit on restart. Neither issue authorized external activity or produced a positive production result.

### Parent P1.18 · scheduling authority and disputed usage

Producer `c3222260f09344820533134901d15414e7b4284cd4f16353338b217d0d8ed530`. T13 receipt `16a837819a0d08cf190b299f0aaeb72bcb2a82e9e8bc62ab204a1284ba9486cc`. Reconstructed all 56 input files from validation-12 and 12 overlay files in the [revision index](../../results/full-application-rl/v13/fixture/proof/objects/9e87e9dfed1cd5afaa8030fa7e9506c9a05e13e839cb061225a1cbc461a9c020.json). Verified its 35 history references. Only `ledger.py` and `test_ledger.py` changed relative to P1.17. The `eighteenth` group links `0ec06ff8a37e428077d5128627d84f877e58051757f4827098e5ec2a39a3def8` with the following outcomes.

- Four initial failures for the stale claim, wrong clock, expired lease and changed worker showed supervisor acquisition before validation. All four passed after reordering. A host-loss notification from the refused queue cannot block a valid claim. The valid queue can commit a baseline and subsequent work survives restart.
- Four initial failures for a signed resolution of conflicting observations. First retest passed two. Both full-loss cases failed because historical observations could no longer be checked after entering LOSS. Allowed read-only receipt construction in LOSS so replay can authenticate prior observations. All four then passed. For an unknown send with a 50-unit hold, the adjudicator selected 10, 20 or a full loss of 50 with two deposits, and a loss of 50 with a single deposit. An earlier signature cannot resolve a later conflict. Repeated signed settlement across two restarts yielded one send, one disposition and no residual hold. These are fixture units.
- Ledger passed 77 tests in 13.23 s. A separate filter across ledger and pipeline passed 40 tests in 1.91 s. Both damaged objects returned untrusted. Injecting invalid grades, infrastructure failure or inconsistent repeat grades at physical grade positions 1, 3, 6, 8 and 15 produced exit 1 each time and preserved the T13 lock.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `02faf48911a1cc8348c571ab74271119c3fff663d6ab6360659b1ecea3c69bed` | 10,143.982 ms |
| T12 | `3b100d9d6e5f8350880518376d4159c8418979b0d46433bdcbed00552a188fa8` | 2.233 ms |
| T04 | `a0a2927cfb7e3348afec838b4ff98e938d3e07a4f5e2260f57d60ac9b9143bb2` | 4.723 ms |
| T05 | `3c410e075742b7a55e4e1d6430f362f466c75887d8afe9c0060e0c4cd3d0d0da` | 65.108 ms |
| T13 | `91b8911ed609ca7a21a9f9f55430cd0b97680ce94ecce8dc0b9d0e726f4da682` | 670.023 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$b = "tests/full_application_rl/v13"
$p = "experiments.full_application_rl.v13"
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short "$b/test_ledger.py"
& $py -B -m $p verify T13 --study fixture --lock 91b8911ed609ca7a21a9f9f55430cd0b97680ce94ecce8dc0b9d0e726f4da682
& $py -B -m $p execute T13 --study fixture
```

The five check/verify pairs used different hash seeds. Each returned the same fixture root on verification and BLOCKED for production. T13 execute returned 2. The three simulated trials had the same semantic digest `c0fbe28d5156f5becd87f07000eeaa5bed1f9f2b1168d2fdb7156a0e76f24922`. Matched grades and patches against parents `f6c7d0991dd4`, `fc9b2aaff934` and `9e447e0a704f`. Observed 42 receipts, 24 distinct requests and three distinct sessions. Sixty process cuts produced 20 UNSENT, 30 UNKNOWN and 10 SETTLED outcomes. Across 258 commits the median was 0.33095 ms, nearest-rank p95 0.6175 ms and maximum 2.4894 ms. Peak T13 process memory was 34,004,992 bytes. Available RAM varied from 6,365 to 6,471 MiB. Detected capacity was zero for the live profile. All figures concern local fixtures.

#### Independent implementation review P1.18 · withheld

The three reviewers separately verified the T13 lock above, producer, history index and discovery ledger. All ten production requirements remained unsupported in every report. The P1.1 table describes the missing observations. All ran `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` with plugin autoload disabled and separate fixture storage. No reviewer executed an acquired repository or used a provider.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r18a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 1,068 passed in 155.06 s. Recomputed archived discovery, checked the current-source rejection and reproduced the timing defect below. |
| pr13p1_r18b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 1,068 passed in 156.37 s. Checked the 35 history references, 56 producer files, 42 receipts, 104 observed discovery attempts and two recorded Docker outputs. Reproduced the authority defect below with a changed worker. |
| pr13p1_r18c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. 1,068 passed in 155.02 s. Independently reran T13 in 664 ms with peak 32,591,872 bytes, 42 receipts and production blocked. Checked altered grade rejection and 100 small selection cases. Reproduced the authority defect with a completed ticket. |

**A · important.** At `ledger.py` lines 842, 854 and 881, the broker expected all successive samples to share an exact millisecond. Five of 20 valid default-clock admissions failed and a one-millisecond step made the failure deterministic. Use one broker timestamp to start both watchdogs. Check expiry and ensure a caller cannot backdate or move a deadline forward.

**B · important, C · medium.** At lines 827–855 the established queue accepted a stale backup signal before verifying the claim. A changed worker or an already completed job could permanently block a healthy host. A rejected job could not claim a reward or send work. Require valid lease, time, one-shot eligibility and workflow ancestry before reporting a job-supplied incident. Preserve concurrent faults from authorized work and independent supervisor reporting. Check restart and valid continuation.

### Parent P1.19 · validating every dispatch on the broker clock

Producer `0f5263666207faa68cabef35de58dfb8c031e48ac12a9e2f1d04f2c62008a543`. Receipt `cea0e3c341b7e2a6a3e2b1e048ed0e3e27c1747afda42b735d9a0bb186483275`. Reconstructed 56 inputs from validation-12 and the 12 overlays in the [revision index](../../results/full-application-rl/v13/fixture/proof/objects/aba4e49e89d3842f92b96192ec5c9be968f9e910e9b705c80fff268c92977e02.json). All 36 history references verified. Group `nineteenth` links `d19ffc4066399da951d004b5282fad19e6f5f60051f71880b86a8720aa68d4eb`. Inspected `ledger.py`, `test_ledger.py` and the format-only `test_grading.py` changes, including syntax tree equivalence for the latter. No change to fixed reference vectors, stage schemas, clock limits, task roles or the registered protocol.

- With a moving clock and delays of 1, 17 and 44,999 ms, all three initially failed at the equality test. All passed after using one internal sample. The lease due in one millisecond still required reclamation if the commit arrived late. A separate loop created 100 fresh databases under one temporary directory using the default clock. For each, schedule a boot at `db.clock()`, require its deadline to equal recorded admission plus 30,000 ms, finish the boot and commit the public baseline. Reopen and check exactly one LOCAL on audit. All 100 passed. Admission advanced by one millisecond twice. This checks clock behavior, with no inference or VM startup.
- For a bound scheduler, five of seven cases incorrectly recorded an incident before the authorization fix. Both invalid timestamps were already refused. All seven then passed, including a changed worker, expired attempt, replay after completion, duplicate active attempt and missing workflow parent. Each allowed valid follow-up work and a clean restart. The simultaneous authorized fault tests remain in `test_pipeline.py`. The filtered scheduler run passed 49 tests in 2.93 s. Reran both new groups on the final bytes. Ledger and grading passed 104 tests in 14.42 s.
- With no registered live host, all five checks verified as fixtures under differing hash seeds. The command to execute T13 returned 2. Two damaged-object cases returned UNTRUSTED. The five grade injections at 1, 3, 6, 8 and 15 returned 1 with the stage pointer unchanged. Sixty process interruptions yielded 20 UNSENT, 30 UNKNOWN and 10 SETTLED. The UNKNOWN rows keep their liability.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `d37d0759daad6348d12f765eabde2496f6776065aa34d1ed38ff6339451f9f3c` | 10,160.165 ms |
| T12 | `4d97cca838a82a2450f97105c56964d437fd69529691948244afd8bf2ffa6057` | 2.187 ms |
| T04 | `5d7a67762937a20b85f481ccf9c0648be3e531b77b314809e1c13effe2aef6cf` | 4.328 ms |
| T05 | `5523487aaad9c47059d6c1b07815dd5f601da94fed63b1b432a74dd880765aac` | 74.676 ms |
| T13 | `47c7ae54e140b518446bc65bbf82a31da041e4b98706fc3c5d5b8f3887d1be06` | 681.868 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$b = "tests/full_application_rl/v13"
$p = "experiments.full_application_rl.v13"
& $py -B -m $p verify T13 --study fixture --lock 47c7ae54e140b518446bc65bbf82a31da041e4b98706fc3c5d5b8f3887d1be06
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short "$b/test_ledger.py" "$b/test_grading.py"
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short $b
& results/capability-training/v/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error --tb=short tests/full_application_rl/v12 $b
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v13 $b
& .venv/Scripts/ruff.exe format --no-cache --check experiments/full_application_rl/v13 $b
```

Use separate fresh temporary directories for concurrent runs. The three trials gave semantic digest `48e5915211036e4e9ab780cdc54ef2de189b8047c15b6c0de8e9208ba4ea1473`. Matched saved parents `b5a7b199f124`, `3e7208ab5b3f` and `03b0fc977799` to their patches and grades. Observed 42 receipts, 24 requests and three sessions. Across 258 commits the median was 0.33715 ms, nearest-rank p95 0.56990 ms and maximum 0.82690 ms. T13 peak process memory measured 33,038,336 bytes. Available memory across the five reports was 6,260–6,340 MiB. Production capacity zero. These local controller timings cannot estimate native repository throughput.

#### Independent implementation review P1.19 · withheld

All three reports verified the T13 parent chain, environment and discovery evidence. Their ten production observations agree with the P1.1 table. There is no production vote in favor. A disclosed exposure to prior reports and is excluded from blind acceptance. No vote was replaced. The reviewer identified an actionable provenance defect. The process limitation reported in earlier rounds remains in the original history.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r19a | 0 0 0 0 0 0 0 0 0 0 | **Diagnostic 0/10**. Reported scores and runtime identity issue before a broad search accidentally showed earlier report excerpts. An initial Windows run through standard input had a process creation failure. Direct module invocation passed all 1,078 tests in 150.52 s. Verified 36 history objects, 12 discovery events, 104 attempts and 30 grade invocations. |
| pr13p1_r19b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Passed 293 ledger, operations, sessions, grading, pipeline and selection tests in 109.59 s. Checked 56 inputs and 36 histories, 22 fixture control executions, 60 process cuts, 110 queue faults and the 101-state tie result. Found no local blocker. |
| pr13p1_r19c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 passed 1,078 tests in 157.74 s. Fresh temporary lineage yielded 42 receipts. Rejected changes to receipt uniqueness, event completeness, role and workspace grade. Found no local blocker. |

**A · medium.** `pipeline.py` lines 417, 599 and 870 computed the producer from files alone. A SQLite version change altered the outer study and receipt, while the producer and the nested ledger identifiers remained the same. This contradicted the shared receipt contract. The pinned root still rejected mismatches. Bind producers in the five reports and their underlying receipts to both the exact source and runtime. Reject cross-runtime replay. Also retain the T01 test-order deviation documented above. Test commands used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error` and disabled plugin autoload. These reviewers did not independently reproduce live repository runs or historical red states.

### Parent P1.20 · receipt identity includes the runtime

Producer `5a073cfb9d1715c553536001fdb6521ca7fe9a34abe04c8a23ae6d852b22ae47`. T13 receipt `d8e048af6be50b3fd9ba52da82c3095f982ba37066e653372f7cfee28ff7369a`. The [immutable index](../../results/full-application-rl/v13/fixture/proof/objects/202e715f71c48e3d6772caf01628cd4a3d7d7bed4f46dd94e82a0bc7d169d2b7.json) binds validation-12 and 12 overlays reconstructing 56 producer inputs. Verified all 38 history references. Changed `ledger.py`, `pipeline.py` and their two tests. Reference hashes for operations, sessions, grading, public billing and private controls remained unchanged.

- `twentieth.T13` is `29864c1bfed78283fb1b98162dab957a9c282ab6b4651862cb83319284b02a80`. The first test setup was refused access to the shared pytest temp directory. Switched to an isolated TemporaryDirectory. Observed a producer mismatch before implementation. The first passing run took 12.83 s. After sharing the runtime profile with accounting, the regression passed again in 14.10 s.
- `twentieth.T01` is `3e16b506ca16ce6a31e9480699dec2ca199222d8f66ae4f2d41a0c6d3b62e354`. The initial run proved that inner accounting records used a placeholder producer. The final run passed in 11.39 s. Both normal receipts and the ten child-process settlement receipts use the runtime-bound identity.
- All five outer receipts and all 42 episode and control receipts carry the producer derived from files, Python, platform, SQLite version, scope and phase. Directly substituting a different Python, platform or SQLite version at assembly fails. With a simulated change in the loaded SQLite version and identical source, a new lineage has new study IDs in both streams. The previous bytes fail validation under that identity and pass after restoring the original profile. This checks metadata binding. No second SQLite binary was installed or benchmarked.
- Both damaged-object trials returned UNTRUSTED. Injecting a bad numeric grade at position 1, lost infrastructure at 3 and 8, or inconsistent repeats at 6 and 15 returned 1 and preserved the prior root. The five scoped checks verified under distinct hash seeds. T13 execute correctly returned 2.

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `1f14c6876d0266b9fddc35959e3fcb37ea28df8a0b77b4c5fd7e6024be36b273` | 11,112.869 ms |
| T12 | `5979dd672f86f413adbf223c2020cb6b173a8f63d99637499952e2c195d2c7c1` | 2.1885 ms |
| T04 | `e46dad2435b9c4dd141349efb12bdc0179a65d3f9263c60cf9a20004a764742b` | 4.301 ms |
| T05 | `b613bb8042a276bb90872c720db8e964f1729401cbb5d79ba7656d0425d2186f` | 77.971 ms |
| T13 | `4fa08b6b1db1dd82ba9f8c94a7cc61a6b7b02167256ffdf766d8063325adfe24` | 671.755 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$b = "tests/full_application_rl/v13"
$p = "experiments.full_application_rl.v13"
& $py -B -m $p verify T13 --study fixture --lock 4fa08b6b1db1dd82ba9f8c94a7cc61a6b7b02167256ffdf766d8063325adfe24
foreach ($module in "ledger","pipeline") {
    & $py -B -m pytest -p no:cacheprovider -W error -q --tb=short "$b/test_$module.py"
}
& $py -B -m pytest -p no:cacheprovider -q -W error --tb=short $b
& results/capability-training/v/Scripts/python.exe -B -m pytest -p no:cacheprovider -q -W error --tb=short tests/full_application_rl/v12 $b
```

The suite runs used unique temporary directories. Trials 0, 5 and 10 produced the same semantic digest `0c0c20d9f3622a23d47faaaf0fa8b4c0bac585d7be4dbc338a14a904f6d14f47`. Checked grade and patch links to parent receipts `41a2ca7657d0`, `c53281ebfa3e` and `3b6f451fe226` with 24 distinct requests in three sessions. Sixty process cuts yielded 20 UNSENT, 30 UNKNOWN and 10 SETTLED outcomes. Across 258 commits median latency was 0.3145 ms, nearest-rank p95 0.5206 ms and maximum 0.6305 ms. Peak T13 process memory was 34,234,368 bytes. Free RAM ranged from 6,257 to 6,395 MiB. Production capacity stayed at zero. Timings are local under concurrent testing.

#### Independent implementation review P1.20 · withheld

B and C separately verified the immutable T13 root, producer, receipt, 38 history objects, original archive, overlays and discovery ledger. Both independently rejected every production criterion for the missing evidence in the P1.1 table. Each used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` with plugin autoload disabled. Neither ran live repositories or new provider workloads.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r20a | No votes | Automated safety review stopped this assignment for possible cybersecurity risk. No final report. No substitution. |
| pr13p1_r20b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 passed 1,080 in 191.80 s. Recreated the semantic digest and 42 receipts. Rejected lease, control and verdict changes and missing events. Unknown 10-unit hold survived restart. Found no local blocker. |
| pr13p1_r20c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. V13 passed 1,080 in 192.56 s. Reproduced the billing grade pairs and the replay defect below with an independent second draw. |

**C · high.** At `ledger.py` lines 1092–1110, 1192–1193 and 1531–1536 two valid actions from the same checkpoint and request ID led to a durable conflict. A second controller listed the directory instead of locating the source lines. SQLite preserved both observations and issued quarantine. Replay required a grade failure on every LOCAL conflict, so both hot audit and cold restart failed with `unverified contradiction` even for the same ledger's unrelated draw. Preserve both legal observations without allowing either to be consumed. Test malformed and identical retries, quarantine propagation to dependent results, hot and cold replay, and availability of unrelated evidence.

### Parent P1.21 · replay of competing tool actions

Producer `9de341759f6fd272d85fcebe9b8940665ce2c17ec54a17adacb4800c9eb0742e`. T13 receipt `29201eebad796218d0da94474463c9696800abce89b7a9a407b3a22a1a856c84`. The [revision index](../../results/full-application-rl/v13/fixture/proof/objects/a15c66423ac6f98ad9b892ad6ba1eee46f6af85218110b8e3ab7cb529ad70ee9.json) and validation-12 archive reconstructed 56 producer inputs including 12 overlay files. Verified 39 direct history references. The `twentyfirst` group links `b7163c931270de7fc69f617fbfcf2fcd534f1bee177dedb4527f5faba78550d9`. Only `ledger.py` and `test_ledger.py` changed from P1.20. No change to the five fixed reference vectors.

Independently reproduced the review case in memory with and without a subsequent read depending on the disputed locate result. Both hot audits raised `unverified contradiction`. Confirmed two red tests for the same cause before editing. Both passed in 0.29 s after separating valid competing tool outputs from failed grading. Ten targeted dispute and failure checks passed in 0.73 s. All 90 ledger tests passed in 26.81 s.

| Input at the original request ID | Result |
| --- | --- |
| Exact replay of the locate response | Receipt unchanged |
| Directory listing with a forged tree digest | Refused before dispute |
| Reproduced directory listing from same checkpoint | Contradiction recorded. Both alternatives ineligible |
| With one read depending on locate | Two quarantined attempts. Original baseline and unrelated draw still available |
| Without dependent read | One quarantined attempt. Same two baseline rows available |
| Cold audit after either conflict | Reproduces the same quarantine set and refuses new work on the revoked study |

| Stage | Fixture lock | Wall time |
| --- | --- | ---: |
| T01 | `edcf4b2ddd3defab4e23f063c4bbf219b9caeda06942fd1b651ade025bb079b4` | 11,637.514 ms |
| T12 | `f2370f2ec94eb502bd4d660363f814ab61d116691368ac8aa1b1b98b530be12c` | 2.189 ms |
| T04 | `5d3a15c98430ee6b923a538d1f9fac8a52907c4d1f66d6925577c8215d20408d` | 4.327 ms |
| T05 | `f5deca36ef1916f321f70cbd762e16a0a87180c573da15d7adfb038c9d16a2fc` | 71.476 ms |
| T13 | `af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8` | 672.941 ms |

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$b = "tests/full_application_rl/v13"
$p = "experiments.full_application_rl.v13"
& $py -B -m $p verify T13 --study fixture --lock af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short "$b/test_ledger.py" -k test_disputed_tool_replay_is_auditable
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short "$b/test_ledger.py"
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short $b
& results/capability-training/v/Scripts/python.exe -B -m pytest -p no:cacheprovider -W error -q --tb=short tests/full_application_rl/v12 $b
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v13 $b
& .venv/Scripts/ruff.exe format --check --no-cache experiments/full_application_rl/v13 $b
```

Both suites ran concurrently with unique temporary directories. The five fixture locks verified under different hash seeds. Execute T13 returned 2. The two damaged-object probes returned UNTRUSTED. The five injected grading errors at calls 1, 3, 6, 8 and 15 returned 1 without advancing the stage. The 60 local process interruptions retained 20 UNSENT, 30 UNKNOWN and 10 SETTLED. The same semantic digest `fc8afb0683466c8fa70db652c5dc9be7fcf396203097528bafce82ce1f2dac17` recurred for all three trials. Checked parent receipts `cfffde749071`, `bd353543df74` and `310ad2692f54` against saved patches and grades. The three local sessions yielded 24 requests and 42 receipts. Across 258 commits median latency was 0.33715 ms, nearest-rank p95 0.5255 ms and maximum 0.8724 ms. T13 peak process memory was 33,259,520 bytes. Available RAM across the five runs was 6,050–6,286 MiB. No production slots were available.

#### Independent implementation review P1.21 · production withheld

All three reviewers received the identical revision index, T13 root, producer, discovery archive and [frozen ten-point implementation rubric](../../specs/008-production-repair/generation-v1/checklist.md). They worked independently with read-only access to these inputs. All three verified the four parent stages, original 47-file archive, 12 overlays, resulting 56 inputs and 39 history references. The tests used `.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/full_application_rl/v13 -q -W error` or equivalent ordering with plugin autoload disabled. The following table preserves the individual scores. No averaging or substitution.

| Reviewer | Gates 1–10 | Report |
| --- | --- | --- |
| pr13p1_r21a | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Passed 1,082 tests in 199.90 s. Rebuilt the discovery summary, verified the five grades, 42 episode receipts, one claim winner, 60 distinct crash traces and the unresolved and reconciled balances. No additional local blocker reproduced. |
| pr13p1_r21b | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Passed 1,082 tests in 201.60 s. Checked the full history prefixes and discovered the T01 order deviation independently. Replayed the archived producer, 12 discovery events and 104 attempts, the four masks, preserved 200 cents and no-submit case. Live request returned 2. No local runtime failure reproduced. |
| pr13p1_r21c | 0 0 0 0 0 0 0 0 0 0 | **0/10**. Passed 1,082 tests in 190.18 s. The initial standard-input harness had 1,081 passes and one Windows process timeout because spawn could not load standard input. The module command passed. Cold T13 reproduced the semantic digest in 700.47 ms with peak 33,296,384 bytes. Retained a 99-unit unknown hold through restart, blocked inference and settled a repeated signed 41-unit response exactly once. No P1 acceptance defect reproduced. |

| Gate | Required observation still missing | Local evidence and consequence |
| --- | --- | --- |
| 1 | Ten signed family admissions including three new families and two reproducible builds each | Ten discovery inventories. Eight analyzed, two inventory-only. No compliant live worker or reset pairs. |
| 2 | Native behavior graph and ten demonstrated capabilities | 7,747 definitions, 5,293 static call edges, one confirmed projected edge. |
| 3 | 150 independently qualified representatives, 45/45/60 origins and 90/30/30 roles | 634 distinct parseable starters. Eleven of 20 controlled projections showed a difference with the comparison preserved. Zero qualifying dependency matrices in two attempts. Zero admitted tasks. |
| 4 | 30 stateful tasks and 15 historical feature tasks | One hand-authored reduced sequence. No feature closure from 54 leads. |
| 5 | Independent oracle, native comparator and measured rejection on at least 150 distinct invalid controls | Typed fixture checks only. The production rejection rate is unknown. |
| 6 | Reviewed mechanisms, complete split audit and executable lookup threshold | Seven provisional groups. Eleven transfer queries and four proposals without executable verdicts. No rate can be claimed. |
| 7 | Equal-budget development arms, fresh policy calibration and localization | Structural controls only. No empirical difficulty or learning inference. |
| 8 | At least 50 selected experts including at least 15 natural recoveries | Synthetic selection tie solved in 101 states. Zero approved demonstrations. Recovery fraction undefined. |
| 9 | Paired live speed, capacity, restoration and cost | Eight local CPU trials, two archived Docker projection runs, simulated queue and local process faults. No live throughput claim. |
| 10 | Production lineage through qualification, roles, calibration, verified expert selection and export | Discovery and simulated receipts were separately verifiable. The production route remains disabled. |

**Process deviation.** The original T01 red trials for unknown send, fence and grant, and the reserve/send cut preceded a shared implementation. Early records do not uniformly bind individual node IDs, fixture hashes and source hashes. Those observations cannot be retroactively upgraded. The latest isolated behavioral regression records both failing and passing test executions under the same node IDs. Keep the missing historical evidence explicit.

**Stop condition.** The frozen local controller cannot produce the missing live measurements. The [phase plan](../../specs/008-production-repair/plan.md#phases-and-dependencies) requires separate host admission, a runtime architecture decision and a pre-outcome source index for real execution. The current search can fill at most 9/25 training and 3/6 development history seats. Address that source shortfall before committing to builds or calibration. See [measured discovery](#validation-12--reproducible-discovery) and the [itemized planning case](#cost-planning-under-a-zero-dollar-grant). Do not change Docker settings for these local checks. For a two-worker qualification run the separate x86-64 Linux KVM and Firecracker host needs at least four logical CPUs, nine GiB available RAM after inference reservation and twelve GiB free temporary storage. The final ten families require 300 live paired resets, independent rights and oracle reviews and the full capacity protocol. Exact authorized provider budget and expenditure are USD 0. No model call, training, upload, commit, push or completion email. Any change to the frozen implementation or evidence requires three fresh independent reviews.

## LG1 · open evidence and reproduction

Rohan approved a separate local study after the production host preflight. The [frozen design](../../specs/008-production-repair/local-generation-v1/checklist.md) continues to require independent grades for ten components and overall integration. The [review history](../../specs/008-production-repair/local-generation-v1/review.md) distinguishes design votes from implementation findings. No private or paid work was authorized for this study. Run from the project root on the original host with existing pinned bare Git clones and V12 wheels.

```powershell
$py = ".venv/Scripts/python.exe"
$lr = "results/full-application-rl/v13/local-generation-v1"
$env:PYTHONPATH = (Get-Location).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
& $py -B "$lr/recheck_local.py"
& $py -B "$lr/structural_census.py"
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short --basetemp="$lr/test-tmp-$([guid]::NewGuid().ToString())" tests/full_application_rl/v13/local_generation
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v13/local_generation tests/full_application_rl/v13/local_generation
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8
```

Each immutable dashboard input is a SQLite journal and a caller-retained manifest digest. The standalone `recheck_local.py` is an ignored local diagnostic. Its eight locks are also in `test_diagnostic_replay`. For a new intake use a new name and retain the exact printed lock. Do not use a stored model response or live inference. A new run cannot borrow an earlier study's grading authority.

```powershell
$m = "experiments.full_application_rl.v13.local_generation"
$name = "open-" + [guid]::NewGuid().ToString("N")
$inputId = & $py -B -m $m prepare --input $name --family hukkin/tomli --operation generate
if ($LASTEXITCODE) { throw "input preparation failed" }
$release = & $py -B -m $m check --input $name --input-lock $inputId --profile discovery --run $name
if ($LASTEXITCODE) { throw "diagnostic incomplete" }
& $py -B -m $m verify --run $name --lock $release
```

Only open subjects may run. Discovery reproducibility requires distinct input, build and ledger identities with equal semantic results. When viewing sealed SQLite data, use the verifier or a SQLite URI with `mode=ro&immutable=1` after the writer has closed. Ordinary read-only WAL connections can add files. Keep failed or incomplete attempts, even when the next run succeeds.

### Measured development results on the original host

| Journal | Observation | Limits on interpretation |
| --- | --- | --- |
| baseline-pilot-01 | 11 pinned families, 39 selected modules, 6,684 passing and 39 skipped nodes per repeat, 22 builds totaling 47.49 seconds | These subsets cover neither the entire repositories nor a blinded benchmark. |
| trace-pilot-02 | Seven complete traces and four overflows | jmespath, Click, packaging and cachetools were not admitted to the mutation screen. |
| history-open-01 and history-overlays-01 | 9,173 commits, 814 leads, 748 reversible overlays, 747 distinct starter trees, 68 overlays with issue links and 145 with feature hints | Neither link nor commit language establishes immutable problem text, isolation or solvability. |
| history-replay-02 | 12 selected changes, 48 builds in 100.13 seconds. Four repeatable native assertion failures with preservation, seven other outcomes and one failing fixed baseline | The four are Click 0551bf53 and 1241abae, validators f7aa5930 and webcolors 9631d16c. Exclude cachetools a14178f0 because its reference also failed. |
| discovery-screen-01 | 168 behavioral proposals, 66 selected. Two builds each in 220.16 seconds total. 15 broad hits, 17 survivors, 31 other failures and three incomplete starters | **Correction after review** Only 10/66 failed the designated node. Five of the 15 failed another node. The six infra attempts were h11 collection errors over three starters. None of these collection failures count as behavioral evidence. Original records retained unchanged. |
| open-controls-01 | Six variants, two native and two separate probe builds each. 24 builds took 34.66 seconds. Reference and alternate passed all 15 native and 199 additional cases. The starter failed 2 and 14. A public-example-only patch failed 0 and 14. Two one-sided mistakes each failed 0 and 3 | Same-author development cases. These do not enter the blind challenge denominator. |
| worker-pairs-01 | 118 production files and 1,401,776 bytes per trial. Four alternating pairs with cold and warm conditions, 16 trials and 1,888 physical file jobs | Host analysis only. All 16 semantic digests matched. Docker ran serially. |
| paired-open-b and paired-open-c | New runs on seven complete families matched semantic digest `084cea758106f3cd9d526e487e5c8039512d3eb61b6281540b1f860e13ff953e`, with 168 B candidates and no D nominations | These are reproducibility runs, not 336 distinct tasks. Neither repeats the original 66-task screen. |

Individual attempts and witnesses are in `attempts-01.jsonl` under the study root. SHA-256 `4d75e3d5702534df34a804376732617418e327a513e4a0f21655c6bfed4a3863`. The file is a convenience export. SQLite is authoritative. For example the older between implementation rejects zero at (0,0,0) and (0,−1,3). The 199 additional cases cover a finite subset of legal bounds and a missing value. Of the two named zero examples, only (0,0,0) occurs in the original 200-element grid. No out-of-domain generalization is claimed.

| Workers | Cold wall median | Warm wall median | Cold / warm summed worker CPU medians | Cold / warm median peak per process | Maximum in flight |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 412.4 ms | 266.8 ms | 226.6 / 234.4 ms | 37.3 / 37.5 MiB | 2 |
| 2 | 302.4 ms | 145.7 ms | 226.6 / 203.1 ms | 36.9 / 37.7 MiB | 4 |

Measured warm throughput was 442 vs 810 files/s. CPU intervals use Windows process clocks, which quantize short file work. Cold means fresh pool, without filesystem cache eviction. Admission reserves 512 MiB for the host and 512 MiB per worker, checks free disk space and bounds outstanding work at twice the chosen width. The Docker VM reported 2,057,805,824 bytes and 10 CPUs. No Docker settings change was needed for these sequential builds. No live policy scaling result follows.

### Interpretation and retained failures

`trace-pilot-01` stopped on a truncated 8 MiB child receipt. The new worker flags capped traces explicitly and gives them no discovery admission. `history-replay-01` stopped on an empty child receipt. A later run froze the child encoder and classified empty output as a protocol failure. The older validators revision used LICENSE instead of LICENSE.txt. Review the file at the exact commit. The first paired study A verified on publication. A later read-only SQLite inspection created transient sidecars, so the two retained clean reruns are B and C. Original failures remain on disk. The default Windows pytest temporary directory was inaccessible. A fresh per-run `--basetemp` inside the approved evidence tree resolved the six setup errors after the first 53 passes.

Full ancestry review is O(V+E) for V commits and E parent links. History overlays read one full tree per retained fix and are I/O bound. Mutation indexing is linear in parsed bytes plus sorting, with at least one full parse per transformed variant to validate the inverse. Pairing siblings can be quadratic in calls per parent. The 20,000-call cap and 100,000-line cap impose abstention. The current D checker cannot meet the quota with this inventory. The structural census across all 118 files found 1,845 synchronous functions, 283 undecorated single-return functions, eight direct nested-call wrappers, and zero direct comparison consumers of the supported form. This concerns the implemented matcher. It does not establish absence of real dependencies.

Paid provider spend is USD 0. No policy trials, training, remote writes, qualification grants, authenticated verification panel, empirical difficulty, challenge rejection rate, transfer rate or production certification. An independent custody implementation and an executed private study are still required. Retain the existing production gate and the [previous cost protocol](#cost-planning-under-a-zero-dollar-grant).

### LG1 · implementation corrections and evidence limits

The first independent implementation audit is preserved in the [local review log](../../specs/008-production-repair/local-generation-v1/review.md). Snapshot `formative-02` under `$lr/review` has freeze SHA-256 `37e8c6d614f2519491b00d74c00b7ef07599e8c55e7cbb147485e43fd4c7f982`. This is a retained intermediate snapshot with a failing historical replay test, no review credit. It records `scale-02` and two new clean studies `screen-02a` and `screen-02b`. The latter each executed 153 fresh native builds across seven open families, with the same semantic digest `34e73e875504d7662069dbf77adab7383ce6410f9c6c8ef98c504c178767305c`. The new and original screens have only 39 common starters, so their 66-item yields cannot be compared as a paired experiment.

* Of 168 proposals, 66 had executable bindings. Of those 66, 13 hit a named assertion twice and preserved a separate test, 10 were off target, 22 survived, 15 failed without satisfying the behavioral rule and six failed collection. These are mutation screens. Five hits are in h11 headers, seven in cron, one in between. Nine edits toggle a boolean. `replay-transfer-03.json` records each proposal, first exclusion and physical build IDs. Of 217 unique assertion locations keyed by family, test node, source and line that failed twice, none was broken independently by edits in two different production files. This observation is limited to the exercised mutations.
* The isolated ancestry and repair graph and a second in-process computation agree. Thirteen distinct sites become four transitive components with sizes 10, 1, 1, 1 after 28 exact and five span links. This graph uses the affected function pairs and site keys on open data. It omits private cases and prior-corpus adjudication. Component counts do not establish independent repair mechanisms.
* An open development stress test indexed other observed repairs by exact single-line replacement. Search the entire broken package for a unique match, choose the most frequent applicable replacement, resolve ties in task ID order, apply it and compare all production bytes to the known healthy source. Including relatives gives 1/13 exact reconstructions. Leaving each component out gives 0/13, with three nonidentical edits and ten unmatched. Unmatched and nonidentical outcomes say nothing about behavioral equivalence. The official attack needs independent native and hidden grading. `title-screen-01.json` separately records file localization by the parent name-only algorithm on four public issue titles, one top-1 and two top-5. Their update dates postdate the fixes.
* `control-coverage-03.json` recomputes the 199-case truth table by explicit finite intervals and audits repeated raw receipts. Three wrong repairs passed every native test. In this grid, nine two-case sets kill all three, such as (0, None, 0) and (0, −2, None) in value/lower/upper order. Exact inclusion-exclusion over samples without replacement gives a 1.894% chance for ten uniformly selected cases to kill all three. The smallest uniform sample with at least 95% chance is 140. This is conditional on known mistakes in this grid. The minimum sets were identified after observation. Retain the full panel and use a separate author and unseen mistakes before estimating verifier recall.
* `dependency-feasibility-03.json` joins the old frozen trace with a stricter static census. Seven complete traces contained 16,850 production calls, 5,164 cross-file calls and 78 unique cross-file caller/callee pairs. The 33 nested scalar matches were all `_escape_inner` feeding `Markup.__new__`. Four overflowing traces are reported separately. None of the 118 production files had the required direct comparison consumer. A read-only search of four additional disjoint Git histories found zero consumers across another 129 files and 1,691 synchronous functions. These were Arrow, Flask, Trio and transitions. Cookiecutter was excluded for links. All five are now development prospects only. No claims of unseen execution. Source revisions, license blob IDs, path manifests and search code are local. No project code was imported by that scan.
* Narrow direct composition currently provides no route to the required 60 D seats. Additional workers cannot create absent code shapes. Broader proof would require a versioned change, a separately frozen cohort and independent review. An observed call or identical scalar alone is insufficient. A promising next proof would follow a specific value through a local assignment to an argument across a module boundary, replay an intervention changing only that producer and recheck each partial repair against the same endpoint. Retain all quotas and negative controls.

The evidence root contains local diagnostics. Their outputs use exclusive creation. Read existing artifacts without overwriting them. SQLite must be opened with URI `mode=ro&immutable=1` only after publication. Use the matching frozen source snapshot for old versions. Current CLI plans reject producer drift. No grant, signed independent private catalogue or isolated evaluator was provisioned by these diagnostics.

### LG1 · integrated discovery with historical controls

Version `e5d0dc083f80f0456c55d2a203119cb1a095bb3f132b80b9ab3ae756dc111ea3` identifies the producer, including the tests. `suite-v03` input lock `ace0387e7faa7ec7c8c8a36c9ca1571f297db288d0aa861a38b6275e8dc95fa1` binds eleven open sources, generator, two-worker cap and all discovery operations. `cohort-03a` release lock `63194c89a3056e34da82011fff3ed3956f8af9f941e3371ac981646cdfde9707`. The qualifying study has no assigned roles. Use this table only for feasibility. A zero under an overflowing trace indicates that behavioral screening was withheld.

| Open project | Native nodes | Trace | History leads | Distinct static starters | Historical hits / tried | B proposals | B tried | Named hits |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| tomli | 7 | complete | 14 | 14 | 0/0 | 16 | 0 | 0 |
| jmespath | 72 | overflow | 61 | 51 | 0/0 | 0 | 0 | 0 |
| click | 107 | overflow | 255 | 199 | 2/2 | 0 | 0 | 0 |
| markupsafe | 74 | complete | 13 | 13 | 0/0 | 3 | 3 | 0 |
| packaging | 5,496 | overflow | 224 | 223 | 0/2 | 0 | 0 | 0 |
| iniconfig | 90 | complete | 12 | 12 | 0/0 | 3 | 3 | 0 |
| h11 | 43 | complete | 82 | 82 | 0/0 | 59 | 21 | 5 |
| validators | 120 | complete | 58 | 58 | 1/1 | 26 | 24 | 8 |
| colorama | 26 | complete | 15 | 15 | 0/0 | 16 | 0 | 0 |
| cachetools | 334 | overflow | 65 | 65 | 0/5 | 0 | 0 | 0 |
| webcolors | 354 | complete | 15 | 15 | 1/2 | 45 | 15 | 0 |
| **Total** | **6,723** | **7 complete** | **814** | **747** | **4/12** | **168** | **66** | **13** |

The fix-side tests are unchanged in the 12 historical pairs. `a14178f0` failed its reference and is excluded as invalid. Four hits refer to `0551bf53`, `1241abae`, `f7aa5930` and `9631d16c`. None has a complete pre-fix issue and independent authority trail. History screening and B screening have different evidence requirements. Do not pool them into an accuracy estimate. The 145 static feature hints do not establish isolated features. No reward is issued.

`adjacency-03.json` is a second exploratory analysis of the same seven complete traces. Mapping the caller and callee to unique functions by qualified-name suffix, path and initial line leaves 43 potential pairs of reached edit lines. Requiring at least one recorded scalar argument or return on the callee leaves 23 across h11, validators and colorama. This over-approximates value flow because one test can invoke both functions multiple times. No pair receives D credit. Expanding the scalar join alone is unlikely to solve the quota shortfall.

During reconstruction, stored historic Python strings triggered invalid-escape SyntaxWarnings during AST parsing. These were source warnings on the host static path. No historical Python was imported into the host. `tests-05.log` records a clean `-W error` run on the local tests. The 164 per-node receipts include one failed intermediate green attempt on the worker schedule and the successful retest. `test_diagnostic_replay` failed on an older semantic projection and subsequently passed with its original worker lock, without regenerating any pilot evidence.

For the integrated study each setup, native run, registration and decision is independently represented in SQLite. Re-expanding a study checks the scheduled job order, every edited file, fixed test digests, both attempts and identities, CPU participation and timing linkage. An edited or truncated run cannot reuse the original external digest. Authenticity of an externally trusted executor remains a separate requirement. The CLI cannot currently dispatch scored work even if a caller supplies arbitrary identifiers.

```powershell
$m = "experiments.full_application_rl.v13.local_generation"
$lockA = "63194c89a3056e34da82011fff3ed3956f8af9f941e3371ac981646cdfde9707"
& $py -B -m $m verify --run cohort-03a --lock $lockA
if ($LASTEXITCODE) { throw "unverified study" }
```

`verify` re-reads the pinned bare Git data and the published SQLite file. No Docker or model dispatch. The old `tests-04-partial.log` failure and the first screen remain visible. `formative-01` and `formative-02` refer to earlier producers. Their historical outputs may inform a regression test but may not be scored as fresh cohort trials.

### Strict repeat failed on one time-dependent trace

`cohort-03b` release lock `33bd445efdbce4658e6a3f86b597861a10e029caa2ce783c4b6f24ce927530f3`. Both runs individually passed cold CLI verification. Both produced 213 fresh builds and 1,888 physical CPU file jobs, for 4,202 distinct attempt IDs across both. Native grades, all summary counts, candidate identities, rejection labels, control statuses and CPU semantic results matched. **Strict cross-run comparison failed.** The first result has semantic ID `d01e63c103584d50727b80bbf26ad69c7c1f7faa178009b15726068d22567fa8`. The second has `6c6d9f3b4b4c0de8635620bc933499a9f67757e54f2efc76a98b555a4c26459b`.

The unmodified `paired_audit_03.py` stops at `AssertionError: outcomes`. `drift_03.py` records the failure in `drift-03.json`, walks the two ledgers in order and retains all 14 changed calls, from one job at zero-based index 19. The [upstream test at the exact commit](https://github.com/jmespath/jmespath.py/blob/2812594e69d43098ef60f81f4efc404c071b0418/tests/test_functions.py#L11-L19) constructs two inputs from the clock. The observed outputs are strings containing those wall-clock times. It passed both times. Its trace was also independently ineligible because of overflow. Keep its trace in the denominator. No timestamp was erased, no suite changed, and no rerun can overwrite a recorded job.

```powershell
$lockB = "33bd445efdbce4658e6a3f86b597861a10e029caa2ce783c4b6f24ce927530f3"
& $py -B -m $m verify --run cohort-03b --lock $lockB
if ($LASTEXITCODE) { throw "unverified study" }
# Reproduce the blocking assertion. This command should fail on outcomes.
& $py -B "$lr/paired_audit_03.py" cohort-03a $lockA cohort-03b $lockB
```

`observation-faults-03.json` records a separate in-memory fault-injection test. The 13 original positives replayed. Reused nonces, altered tests, absent assertion location, wrong uid, swapped repeats, missing preservation, failed teardown, wrong source, unreported import and second-run recovery were applied separately to each positive. Of 130 modified observations, 91 were refused, 13 missed the target, 13 were unresolved and 13 drifted. Zero retained a positive status. These are evidence-integrity checks on altered copies. There are zero independently authored hidden mutations in this denominator.

| Study | Workers | Cold wall / CPU median | Warm wall / CPU median | Peak process memory cold / warm | Warm files/s | Max outstanding |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 03a | 1 | 453 / 258 ms | 286 / 242 ms | 36.5 / 36.8 MiB | 412 | 2 |
| 03a | 2 | 344 / 242 ms | 178 / 203 ms | 36.0 / 36.4 MiB | 664 | 4 |
| 03b | 1 | 518 / 180 ms | 365 / 172 ms | 35.9 / 36.6 MiB | 323 | 2 |
| 03b | 2 | 696 / 203 ms | 422 / 234 ms | 36.2 / 36.6 MiB | 280 | 4 |

Each cell uses four observations on the same 118 files. Peak is the median of the largest individual process peaks in each trial, not total memory. Windows process counters quantize short CPU intervals. Warm speedups of 1.61× and 0.87× show substantial variability. Prefer one worker locally. Docker remained sequential. Study publication took about 554 and 859 seconds from input creation to manifest, including 386 and 612 seconds in native jobs and 59 and 136 seconds in the static generation jobs. The parent tests overlapped part of 03b. End-to-end timing is descriptive. The inputs, job counters and raw timings remain in the journals. At zero qualified output from each run, qualified cost per task is undefined.

All separate formal requirements remain active. After a protocol change use a new cohort and repeat the three independent audits. Rights review, evaluator custody, pre-fix specifications, independent valid alternatives and hidden challengers are external inputs. Exercising coordinator fixtures does not supply them.

### LG1 · targeted retests after the three formative-03 audits

Current local snapshot `review/formative-04/freeze.json` SHA-256 `736f536e04aae6ba1016bf28bfb853ab505f84c6b7e9471719f5efb490bceee2`, producer `9018d3251a6a5b5448c62781362a643e5744edc08af5c5515e66555af2d6f584`. The original 11-family all-operations study has an unresolved strict repeat failure. This version repeats the two previously defined development workloads independently. It does not supersede that failure. The new verifier rejects old producer IDs. To reproduce old checks use the archived version with its original inputs.

| Study | Immutable release ID | Measured result |
| --- | --- | --- |
| scale-04 | `1e8c54157443152a32f078df0d31d74d319fe6a8697ae89b39a57bc40f25c430` | 11 projects, 22 baseline builds, 6,684 passes and 39 skips per baseline, 16 matched trials. 53.1 s to publication. |
| screen-04a | `8dc429636b178b992d6424fcf9a2731f8c947e7f3159035ff0f388d494ef739c` | Seven complete-trace projects, 99 builds, 184.4 s to publication. |
| screen-04b | `0dab6c78dad901cecf2fb3f0d0220425ea2c14cbdbf5dfc64d97b76cd2dcd457` | Same workload in fresh storage, 99 builds, 188.6 s to publication. |
| Docker bridge from `test_private_regrade` | `7cee0fea0417798df8e56bc8b113113885f18bdb1d5487cfdff2867fe6b86464` | Eight separate builds. Both replacements passed native checks. The alternate passed the extra panel. The public-only patch missed 14 cases each time. Test actors, no qualification authority. |

The targeted studies used the same project selections as `scale-02` and `screen-02a/b`. `diagnostic-04.json` records 2,116 distinct attempts across 228 Docker builds and 1,888 file jobs. The two screens matched full semantic ID `cb0372ba415ed57f54d8227a16ef85f42884b3458a474e6ac9f955b6f6c4f5be`. Each found 209 reversible static history starters and executed three historical pairs, with two native hits and one nonqualifying. The original 168 behavioral nominations lost 66 for the reviewed code boundary, 36 for missing assertions, and 33 because no unique line was prebound. The 33 executed twice produced eight named failures, 12 survivors, ten off-target and three nonqualifying. All eight are in validators and form one connected group with 21 exact and four span edges. No unrelated transfer pool remains. Report the shortcut rate as unavailable. A stricter screen lowers the apparent diversity, which matters more than the fraction 8/33.

The 98 altered records in `forensic-04.json` test the reviewers' exact counterexamples on retained earlier evidence. All lost positive status. Five of 13 previous hits already had an ambiguous assertion, so the changed-data probe is not independent of that refusal. One writer test now calls `os._exit(42)` while a native intent is durably recorded only in the WAL. Recovery reads a temporary copy and returns unresolved without dispatch. The original db, shm, wal and input bytes are preserved in the freeze. Controls deliberately leave a stale replay unsealed. Signed production custody is unavailable.

With one CPU worker the cold/warm wall medians on 118 files were 378.4/225.0 ms. Two workers gave 277.6/134.3 ms. Summed worker CPU medians were 210.9/195.3 and 195.3/179.7 ms. Peak per process stayed below 37 MiB at these medians. The maximum outstanding work was two and four file jobs. Wall measurements now equal the durable job elapsed field measured before SQLite result persistence. Earlier runs included result writing in a separate stopwatch. Do not pool those intervals. Docker builds remained sequential and subject to machine load. No production scale or empirical difficulty estimate follows.

Tests ran with plugin autoload disabled, `-B -m pytest -p no:cacheprovider -W error -q --tb=short` and separate unique `--basetemp` under the local results directory. The 91-test local suite passed in 84.27 seconds, including Docker execution. A separate `tests/full_application_rl/v13 --ignore=tests/full_application_rl/v13/local_generation` run passed 1,082 in 207.95 seconds. The latter overlapped some screen jobs. Ruff check and format check passed on 19 local Python files. The previous T13 fixture lock verified and remains blocked for production.

```powershell
$m = "experiments.full_application_rl.v13.local_generation"
& $py -B -m $m verify --run scale-04 --lock 1e8c54157443152a32f078df0d31d74d319fe6a8697ae89b39a57bc40f25c430
& $py -B -m $m verify --run screen-04a --lock 8dc429636b178b992d6424fcf9a2731f8c947e7f3159035ff0f388d494ef739c
& $py -B -m $m verify --run screen-04b --lock 0dab6c78dad901cecf2fb3f0d0220425ea2c14cbdbf5dfc64d97b76cd2dcd457
```

The original input directories `scale-v04` and `screen-v04` bind their exact selections and worker settings. Input locks are `263e2221e4223c59bf3e2356dac4e56da4441d7de657a7fe91f9483171a40881` and `fc1ebc7cee04c9d7b1e63302972c480e4c56cbdc75f527cf2148b48d4d4a6651` respectively. Any fresh check needs a previously unused run name.

## LG1 · formative-05 local evidence

**Decision on the data.** Withhold all eight positive behavioral observations. All eight belong to a single connected group in validators. Seven are now known to admit exact one-edit repairs from package source alone. The eighth, `e7c7be57`, also flips one Boolean. All are development examples exposed to the person designing the diagnostics. No independent prompt or challenger exists for these examples. Qualification remains at 0/150, including zero of 60 dependency tasks, zero of 30 required stateful tags and zero of 15 required feature tags. The number of distinct accepted mechanisms, pre-filter shortcut solve rate, held-out rejection rate, RL success probability and cost per accepted task are unavailable.

Producer `afeb576b9863d55716ba7856be1d26540a1ab51b051296a008da883b5d3ef661`. Local evidence root `results/full-application-rl/v13/local-generation-v1`. Snapshot `review/formative-05/freeze.json` hashes to `b7c3eb44e9cd6eee57e30d9709057918626c65d9f33608f0e0466a4950fe3040` and covers 24 scoped files within 80 producer inputs, 23 release locks across versions and 261 supporting files. Older results are historical. Never add their counts to the latest run.

| Study | Fresh execution | Time from input write to release manifest |
| --- | --- | ---: |
| scale-05 | 11 families twice, 6,684 passed and 39 skipped per suite, then 16 matched CPU trials | 51.2 s |
| screen-05a | 7 previously traced families, 93 independent Docker builds | 174.9 s |
| screen-05b | Same scope, fresh storage and nonces, 93 builds | 173.2 s |
| test_private_regrade | 8 independent builds using a test authority and two replacements | Within the 55.62 s LG1 suite |

All four studies together have 2,104 distinct physical attempt IDs in `diagnostic-05.json`, comprising 216 Docker builds and 1,888 scheduled file jobs. Two validators replacements both pass the native suite. The alternative satisfies 199/199 additional checks twice. The public-only change misses 14 twice. The cases and both derivations were known in advance to the developer. This is a verifier regression check. A held-out challenge requires a distinct author and precommitted evidence. The unrelated 11-family raw trace replay discrepancy remains open.

### Attrition and shortcut replication

Both screens gave semantic digest `57b482ea9622cb7417459e02445bbc68be9a202c94b1bd6ebe8b1ba279a01145`. Each traced seven suites, reconstructed 209 static historical starters and executed three historical pairs twice per side. Validators `f7aa5930` and webcolors `9631d16c` produced targeted native failures. Webcolors `340eb9bc` did not qualify. None has a signed pre-fix issue packet. Out of 168 behavioral starters, 66 were outside the reviewed change boundary, 36 lacked an assertion, 33 had ambiguous assertions and three lacked an unaffected control in the relevant module. Of 30 exercised twice, 11 survived, eight failed elsewhere, three were nonqualifying and eight hit the named assertion. Five were already flagged by the minority guard rule before execution. Seven cron failures each preserve another test in the cron suite. No unrelated donor survived grouping. Zero successful transfers on an empty donor set cannot yield a measured rate.

`guard_05.py` attempted to extend the previously fitted rule to null and compound conditions. It reproduced the same five exact edits, made 13 wrong edits on other starters, and changed one of seven clean controls. `disjunction_05.py` retained the original rule and the compound negation test only. It proposed seven edits across the same 30 starters and no edits on the seven clean trees. Each proposal exactly restored the entire original production package, including `53ac4a8f` and `544d3e88`. For example, a malformed cron step returned True under a disjunction that rejects nondecimal or sub-unit steps. Flipping that return restored the original bytes. Both scripts agreed across replays. They fitted a rule on the inspected examples. Their results are exploratory and leave the signed-off criteria, original labels and denominator unchanged.

### Resource measurements and reproducibility

Median of four paired trials per cell, 118 files per trial. The CPU interval now ends after writing the CPU result to SQLite. The follow-up timing event is outside the interval. Peak is the median of the maximum per-worker measurement in each trial. It is not the combined working set.

| Workers and state | Wall ms | Summed CPU ms | Peak MiB | Maximum queued plus active | Files per second at median |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 cold | 387.8 | 210.9 | 35.9 | 2 | 304 |
| 2 cold | 289.3 | 210.9 | 36.7 | 4 | 408 |
| 1 warm | 250.0 | 218.8 | 36.3 | 2 | 472 |
| 2 warm | 136.0 | 179.7 | 37.6 | 4 | 867 |

This is 1.34× cold and 1.84× warm for CPU preprocessing on this machine. Docker dispatch stayed serial. The parent tests overlapped some screen work. Do not use these intervals as a production scaling estimate. The present Docker Desktop configuration supported these builds. No Docker setting change was needed. The earlier production isolation requirement is separate.

`tests-07.log` holds 104 passing tests in 55.62 s. `tests-parent-05.log` holds 1,082 passing tests in 196.56 s. The commands and test flags in the previous section apply, with fresh temporary directories. Ruff check and format check passed on all 19 local files. T13 fixture lock `af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8` verified and still reports BLOCKED. Parsing historical Python literals emits invalid-escape warnings in the discovery CLI. They do not count as failures by an agent. The strict test suites ran with warnings raised.

```powershell
$py = ".venv/Scripts/python.exe"
$m = "experiments.full_application_rl.v13.local_generation"
& $py -B -m $m verify --run scale-05 --lock 0c24bfd6b86a0affd074e6ada9e1e7300d84b3479554f6e30e6583b4efb6bdde
& $py -B -m $m verify --run screen-05a --lock 54d0297e77826c76e91a2e9ed08c911f4f322fa702815f2d1a33ff78ecf85011
& $py -B -m $m verify --run screen-05b --lock 3ffe06635c7491e5aa051197ae3e2d0f3a58bf4289a0d5c786d19c5bf3293227
```

`scale-v05` input lock `cfbfdfe2a862cc70324e3394007d9b87f550bc722ab97cbe766b45dadeae08b8` and `screen-v05` input lock `8e2ececa9d4e00c268d910e7afbe514b4a3f9541a799fd21371c82aba549e40e`. Use fresh IDs for any new check. The diagnostic scripts use exclusive-create output and are archived for audit. Do not overwrite evidence to rerun them.

**Blocking conditions.** The permissive static ceiling in `ceiling-05.json` found zero plausible R9 terminal comparisons across 247 files in 15 open snapshots. No additional worker can create such endpoints on those revisions. A future protocol can test multi-statement data flow while retaining same-endpoint counterfactual replay, exact invocation/operand evidence, the complete repair and all proper subsets, preservation and challenge requirements. This requires a versioned change before exposure to new cases. Freeze any deterministic clock handling separately. No change to existing baselines is permitted. Software still lacks a working scored chain from signed intake through roles, executed interventions, independent controls, complete attack sweeps and final selection. `check --profile scored` deliberately stops. Independent pre-exposure grants, source history, issue and requirement packets, isolated custody and genuine blind authors are missing. No payment or training is authorized by these tests.

## LG1 · formative-06 local evidence

**No local release.** A third exploratory source-only rule from the formative-05 review repaired the remaining example. In `between.py`, the starter returns True when the middle operand of an ordered range comparison is None. Restoring False there repairs the entire modified package. Retire all eight exposed examples. The new producer records the source-only prediction before executing a candidate and checks that applying the proposed edit restores every original package byte. The experiment still runs those candidates twice to account for them.

`review/formative-06/freeze.json` under `results/full-application-rl/v13/local-generation-v1` has SHA-256 `6a0497b0573d2ffadbb295b4a76ede974bbd7c32198883eb2c976d16645e2a83`. The producer is `c4533d03e23ecada5b1358a69a025626cc50404e8246cfe9612c27c1217f61e8`. Verified 24 scoped files, 80 producer paths, 27 current and prior release locks, and 294 supporting hashes. The 27 are evidence history. Only the four studies listed here use this version. Do not pool repeat attempts as additional tasks.

| Study | Elapsed to manifest | Results |
| --- | ---: | --- |
| `scale-06` | 52.2 s | Eleven paired open baselines with 6,684 passing tests and 39 skips per round, 22 builds, 16 CPU trials |
| `screen-06a` | 176.1 s | Seven complete open traces, 93 builds, eight reproducible target failures flagged as exact repairs |
| `screen-06b` | 172.5 s | Same 93-build plan on a new ledger with disjoint physical attempts |
| Test-only regrade `7a2ec92d927f2f4684ff3e57b4762589dcc6bdff9ba3c33d5a64e71fe6b25989` | Within local tests | Eight builds, both replacements passed the native suite. Extra probes disagreed with the public-only replacement on 14/199 cases twice. The alternate missed none. |

Both 7-family screens gave `faedd4f6b01fa8e59a85a92edb6532d4d39e5d70b5ea14c04b24ca6da9068df2`. `diagnostic-06.json` and `guard-06.json` record 2,104 distinct physical nonces across the four studies and the matching source-only comparison. Of 168 behavioral mutations, 66 were outside the reviewed surface, 36 lacked assertions, 33 had ambiguous assertions, and three lacked controls. Of 30 attempted twice, 11 survived, eight failed off target, three did not qualify and eight failed the named test while preserving a second check. The source-only rule restored 8/8 of those failures. It abstained on all 22 other attempted starters and the seven healthy packages. Both runs are replays of the same exposed cases. No pre-filter solve probability follows. All eight share a single connected component, leaving no unrelated donor set. Of the 209 static history starters, only three pairs ran, with two targeted native hits. None has a signed pre-fix issue. Zero qualified history, behavior or dependency representatives.

The checker now requires separate locked releases, verifies each and rejects nonce overlap, the same study or an input mismatch. Cross-version release files and equal summary dictionaries cannot demonstrate an independent replay. `retest-06.json` covers the prior seven-family failures, 15 retained Colorama overlays under both warning settings and cross-study authorization replay against test identities. This localized parser correction leaves the prior JMESPath live clock mismatch on the 11-family trace study unresolved. Four overflowed traces on that study supply no complete dependency evidence.

CPU medians used the same 118 files in four pairs per cell. One worker took 382.4 ms cold and 238.4 ms warm, with 203.1/234.4 ms summed CPU and 36.0/36.7 MiB peak worker memory. Two took 280.0/132.9 ms, 171.9/195.3 ms summed CPU and 35.7/36.3 MiB peak worker memory. Warm rates at those medians were 495 and 888 files/s, a 1.79× ratio. Queued plus active jobs peaked at two and four. The parent test suite overlapped some screen work. No concurrent Docker throughput, policy difficulty, cost per accepted task or training benefit is established.

### Reproduction on the same locked machine

All three discovery runs executed and verified with `-W error` and verified again under the default policy. The local suite ran with `-B -m pytest -p no:cacheprovider -W error -q --tb=short`, plugin autoload disabled and unique temporary directories. `tests-08.log` contains 112 passing tests in 56.12 s. `tests-parent-06.log` records the 1,082 parent tests in 193.99 s. Ruff check and format check passed for all 19 local Python files. T13 under the same original fixture lock remained BLOCKED for production. The study retains 229 TDD receipts including two failed green retests from earlier rounds.

```powershell
$py = ".venv/Scripts/python.exe"
$m = "experiments.full_application_rl.v13.local_generation"
& $py -B -W error -m $m verify --run scale-06 --lock 5396999eebddba261221611f686a92c5ab803c7ef7bc62f7e0dcc5a17440aedb
& $py -B -W error -m $m verify --run screen-06a --lock c6c18ef38d210d98b4ad5b119b274754373ca53c19643c920d62d799c598c724
& $py -B -W error -m $m verify --run screen-06b --lock cbdf8b70ed1ea2d6d49f390124a719c4f47b071dfbc6526fd5eb7ab32479b848
```

Discovery uses `intake/scale-v06` with input lock `3b2b4741bccd0eb7676e0ef597a7a7ba1fb99b2c187f1bac217772e23991129c` and `intake/screen-v06` with lock `23552a9ea197ec5bcb03ed3eb270508120267e6b7c819ff8edb02478a6f2bb48`. The first uses `--operation baseline --workers 2 --benchmark`. The second uses `--operation generate --workers 1`. Both use the exact family list in their input manifests. For an independently authorized new attempt use `check --profile discovery --input NAME --input-lock HEX --run NEWNAME`. Do not overwrite any original ledger or read prior sealed families.

## LG1 · formative-07 local evidence

**Decision.** HOLD. Zero of 150 qualified. The current producer is `52f583ad84093f590367ab367033e459591ac97951509ed79ae90a041c15c9a0`. Local snapshot `review/formative-07/freeze.json` under `results/full-application-rl/v13/local-generation-v1` hashes to `e298c0d1f83323a8eec7106b58e77ff8672c41f795069794c16d6fe4ac94af80`. It binds 24 scoped files, 80 producer inputs, 31 historical and current releases and 332 supporting files. The 31 releases cover different producers. Only four belong to this version.

* `scale-07` ran for 53.7 s to publication. There were 22 builds for 11 open baselines twice, matching at 6,684 passes and 39 skips per round. Each suite retains its complete module set. Sixteen CPU trials each processed the same 118 files.
* `screen-07a` and `screen-07b` ran for 176.0 s and 176.2 s. Each used 93 fresh builds across seven projects and gave semantic result `faedd4f6b01fa8e59a85a92edb6532d4d39e5d70b5ea14c04b24ca6da9068df2`. Both had the same 168 behavioral candidates, 138 blocked, 30 attempted in duplicate. Eleven survived, eight failed off target, three were nonqualifying. All eight named failures had exact source-only repairs, one connected group and no unrelated donor. The 209 static historical starters led to three reviewed history trials, two native hits and no approved issue packet. No eligible D, stateful or feature proof. This is the same open workload as formative-06. The results do not multiply the number of distinct candidates.
* `test_private_regrade` on the new producer again used eight physical builds. Native tests accepted both replacements. The 199-case development grid ran on two fresh builds per replacement with zero alternate mismatches and 14 public-only mismatches each. The same author designed the checks and the negatives. The result gives no held-out rejection rate. The root is `c5368f5c38511fee517e5c0e9662c0075ddbcee46669982dd0c8c463308ffae9`.
* `diagnostic-07.json` verifies 2,104 disjoint physical identifiers, including 216 physical Docker attempts and 1,888 CPU file jobs. `guard-07.json` retains all outcomes, including abstention on 22 attempted mutants and seven clean packages per screen. The fitted rule was exposed to the examples. The denominator for a genuine lineage-out evaluation remains unavailable.
* `retest-07.json` verifies 40/40 in-memory malformed receipts refused on prior open data and two unresolved recoveries on a fresh abrupt writer interruption. `fail-stop-07/abrupt` retains the original unsealed WAL. Never open it directly with a writable reader. These are fault-injection results, separate from unseen repair challenges. Inventory and trace locks were built from previous runs on the same open data. They detect later omissions and changed paths, with no attestation of pre-exposure independence.
* Single and dual CPU workers gave cold wall medians of 356.1 and 282.5 ms, warm medians of 229.6 and 138.5 ms. Cold aggregate CPU medians were 179.7 and 187.5 ms, warm 203.1 and 195.3 ms. The per-process peak medians stayed below 37 MiB. Outstanding work peaked at 2 and 4 jobs respectively. Warm preprocessing was 1.66× faster on this run. Docker stayed serial. Hardware and settings were unchanged. No inference about production concurrency or training benefit.

The existing local and parent commands passed. `tests-09.log` shows 120 local tests in 56.28 s. `tests-parent-07.log` shows 1,082 tests in 191.03 s with some concurrency with screen work. Ruff check and format check passed on 19 files. The parent T13 fixture verified with production blocked under the original digest. All three discovery studies verified offline with and without `-W error`. Retained logs include failed TDD attempts.

```powershell
$py = ".venv/Scripts/python.exe"
$m = "experiments.full_application_rl.v13.local_generation"
& $py -B -W error -m $m verify --run scale-07 --lock 1bf45f47d5e01fc58a3e32e7e9f50b5ed6d199519eb4491440fcb79d60c3ab6a
& $py -B -W error -m $m verify --run screen-07a --lock 0278167126b122fedad11b21186b21bf9ffcdf4944aa96a6853f6dd6ae0cc48c
& $py -B -W error -m $m verify --run screen-07b --lock ec48b878855c153dc0ec581668df4862da52ed6c7b69c433abffed3065f2416c
```

The corresponding prepared intake locks are `f8439217c9524b938b8473012eaba26002bff9ea36bbcf76384e6e03c7fc4d3b` in `scale-v07` and `8825fde9ef2c4bf23cfdc0421e0655d00eaf3d14f4a5010192214b4019beb066` in `screen-v07`. The current SHA for this local evidence is independent of the unchanged Git branch tip. No private source, paid call, training, commit, external publication or notification.

## LG1 · formative-08 local evidence

**Decision — HOLD.** No qualified release or empirical policy results. The measured engineering gains are in pre-seal checks and failure handling. Neither the candidate pool nor the number of qualifying representatives increased. At this version `check --profile scored` refuses every invocation, including ones with a custody argument. There is no live signed stage 0–8 implementation. Providing an API key, a larger Docker VM or registry credentials would not fix that gap.

Frozen manifest `results/full-application-rl/v13/local-generation-v1/review/formative-08/freeze.json` has SHA-256 `ad732e83307af08050b077b6d7d8f21985bbe261a785984d6f00608ec609287f`. Producer `956951c3eca930074ab3723d64c5a3298e35e1bcf2026e2d4d0c093fad1d34c0`. Checked 24 scoped files within 80 producer files, 375 supporting hashes and 35 current and earlier release locks. Four releases belong to this producer. Every other release remains historical. Source snapshots, design and earlier results remain separate.

| Current release | Elapsed to manifest | Direct evidence |
| --- | ---: | --- |
| scale-08 | 54.5 s | 22 fresh native builds on 11 repositories, identical 6,684 passing and 39 skipped nodes per baseline round, then 16 CPU batches |
| screen-08a | 178.1 s | 93 builds on seven previously traced packages, including 30 paired behavioral interventions and three historical snapshot pairs |
| screen-08b | 177.8 s | Same selection and new physical attempts, identical semantic digest `faedd4f6b01fa8e59a85a92edb6532d4d39e5d70b5ea14c04b24ca6da9068df2` |
| test_private_regrade | Within 57.68 s suite | 8 fresh test-role builds, root `55bb1d555435d3b60013da0b0986d7fd878c89708996bc89f813eac61546772b` |

`diagnostic-08.json` reconciles 2,104 physical attempts across those four releases. These include 216 Docker builds and 1,888 CPU file jobs. The two repeated screens are one exposed sample. Each reconstructs 209 static historical starters. Of three exercised twice per side, two trigger native regressions. None has the independently frozen original issue packet. Among 168 behavioral nominations, 66 fall outside the reviewed edit surface, 36 lack an assertion, 33 have multiple possible assertions and three lack a matching preservation case. Of 30 executed twice, 11 survive, eight fail off target, three do not qualify and eight produce the intended failure. `guard-08.json` shows all eight can be repaired exactly by a fitted source-only rule that abstains on the other 22 and the seven healthy packages. They form one connected group. There are zero eligible unrelated donors. No blind solve rate exists. Of 197 distinct repeated assertions, zero span two changed modules.

The verifier diagnostic accepts both replacements under the published native suite. The alternative passed 199/199 additional checks twice. The other passed 185/199 twice. The designer saw the cases. No independent held-out repair challenge is reported. `retest-08.json` records refusals on all 54 pre-seal fault injections using the earlier open records, plus two detections of the same unresolved intent after process termination with no changes to the retained crash files. `watchdog-08.json` records two independent test workers sleeping for 30 seconds, forced to time out after 0.5 seconds. Cleanup took 3.90 and 3.89 ms after timeout. Neither child remained active. These timings cover forced local cleanup only.

The CPU test ran 118 real files per trial, four alternating pairs per state. Cold wall medians were 369.0 and 287.8 ms with one and two workers. Warm medians were 233.1 and 139.2 ms, or 506 and 848 files/s. This 1.67× warm ratio includes persistence of the CPU result. Median summed CPU was 210.9 ms for one and 195.3 ms for two in each state. Median per-worker peak stayed below 37 MiB and backlog high-water was 2/4 jobs. Builds ran serially under the existing Docker Desktop allocation. No production scaling or per-accepted-task cost is available.

### Commands and checks

`tests-10.log` has 129 passes in 57.68 s and `tests-parent-08.log` has 1,082 passes in 190.79 s. Parent tests overlapped some discovery builds. The two runs used fresh, separate temporary directories and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`. The current local tree passed both Ruff checks on 19 files. The existing T13 fixture verified with its original lock and production BLOCKED. No new software installation or subscription. The matching discovery invocations used the prepared scale-v08 input `fe13fc4481d2373c40dc8335d935ddca8a3300083ef70cfb210a57728fe312af` and screen-v08 input `a9cc9e5771434b17960510663a2556e73ceeb47909542bc74c58e2d9367cffdd`. Independent verification succeeded with warnings treated as errors and with default warnings.

```powershell
$py = ".venv/Scripts/python.exe"
$m = "experiments.full_application_rl.v13.local_generation"
& $py -B -W error -m $m verify --run scale-08 --lock c0a31d4e2c6deb09f97ff04ae3738c9feb08bf6c396ac2629758118068d9a0ab
& $py -B -W error -m $m verify --run screen-08a --lock 10cbfec9bc09f57b18f3303d53b150bf0e1ffb103887e9b6ce7464b68344f976
& $py -B -W error -m $m verify --run screen-08b --lock 5db5ac800fa2ceef98563bf8c1eb3454f3fae6b2931ba7811e4149958cb0e742
```

The earlier 11-family full-trace comparison still fails on a clock-reading JMESPath test. Do not infer successful full trace replay from `scale-08`. The original 247-file census across 15 projects and the separate necessary-condition check found zero candidate terminals for the current D proof. The exact site must return a comparison on a direct formal, with strict single-call restrictions. The generic dependency graph contains real interactions, but the frozen syntax excludes them. More CPU cannot fill the 60 D seats on these revisions. A prospective amendment could instead prove causal transfer across a multi-statement function by matching typed operands, ordinals, a complete def-use path and all counterfactual repair subsets, plus an unaffected control on every subset. Keep the previous proof, failed attempts, quotas, novelty, review and challenge thresholds intact. Do not reuse any exposed example as a blind test.

## LG1 · formative-09 local evidence

**HOLD.** The approved local work improved integrity checks. It did not produce a qualified set. No model execution, API charges, training, separate Linux host, deployment or publication. The team should not train on these discovery examples. The authorization for pushing to GitHub and sending a completion email remains conditional on the full acceptance gate.

```text
pinned public blobs -> offline Docker (one job at a time) -> clean test inventory
       |                               |
 history overlays            bounded line and call capture
       |                               |
 three selected replays      B nomination -> assertion binding -> paired trials
                                       |
                              shortcut diagnosis and exclusion
                                       |
                    SQLite intent/result log -> manifest -> cold verification

 separate test-only two-replacement verifier -> diagnostic only
 scored custody, dependency masks and independent challenge -> unavailable
```

The updated producer is `5d7c8852537935f88bc9f1be6d6b053eb04fce626cce1314c3670cb387c20ab3`. The prepared discovery plans used the same sources and operations as formative-08 with a changed producer only. The release root commits the actual run including its physical attempts. The outcome digest compares semantics independently of those attempts.

| Code check | Result |
| --- | --- |
| Local suite, `tests-11.log` | 139 passed in 60.35 s |
| Remaining V13 suite, `tests-parent-09.log` | 1,082 passed in 194.90 s while screening ran |
| Ten targeted regressions | Each failed before the fix and passed afterward. Two duplicate failed test invocations are also retained. |
| Ruff lint and format | 19 files passed both |
| Locked T13 fixture | Original lock verified. Production remains BLOCKED. |

`retest-09.json` retains 65 rejected alterations of *formative-08* observations, including 11 omitted imports. Four earlier overflows falsely marked complete and seven corruptions of a real collection failure were rejected in separate tests. None are unseen invalid repairs. The writer crash exited 42 after committing intent. Two opens diagnosed the unresolved intent without altering its files. Two workers exceeding a deliberate 0.5 s timeout were gone after 5.574 and 7.412 ms of cleanup, as recorded by `watchdog-09.json`. Manifest visibility under file sync failure was tested using an injected exception on Windows. Power loss and POSIX publication were not tested.

**CPU results.** The host ran 16 matched batches of 118 real files, alternating by worker count, with one semantic digest. Each timing includes the committed result. The warm one-to-two-worker wall ratio is 1.62×. These jobs parse and process source. The ratio cannot predict Docker, trainer or qualified-task throughput. The per-file CPU timer returned zero for 1,694 of 1,888 jobs. All other reported samples were multiples of 15.625 ms, so the CPU medians below are approximate. Use whole-process intervals before forecasting cost.

| Workers | Start | Median wall ms | Files/s | Summed CPU ms | Median worker peak MiB | Queue high |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | cold | 378.2 | 312 | 195.3 | 36.45 | 2 |
| 2 | cold | 283.2 | 417 | 210.9 | 35.81 | 4 |
| 1 | warm | 229.8 | 513 | 218.8 | 37.32 | 2 |
| 2 | warm | 141.5 | 834 | 187.5 | 36.58 | 4 |

Use the pinned Python, offline image, original 2,057,805,824-byte Docker allocation and one concurrent build. No Docker configuration change is needed for these specific runs. Interactive container execution, distributed throughput and production sandbox qualification remain outside this result.

### Formative-09 ledger roots and measured outcomes

Frozen `review/formative-09/freeze.json` SHA-256 `10d2783eeb09ba0eeb65be610f7bfe2a45183f0c734e78e2e5856b2aa974afe8` under `results/full-application-rl/v13/local-generation-v1`. Its 24 scoped paths include 19 Python files and the five unchanged design documents. Checked these against all 80 producer inputs and verified 418 extra hashes plus 39 retained release locks. Four of the 39 belong to this producer. Across those four, the diagnostic reconciles 2,104 unique physical attempts consisting of 216 Docker builds and 1,888 CPU jobs. This total excludes all earlier releases. The 216 builds include eight test-only bridge builds.

| Release | Wall to manifest | Root |
| --- | ---: | --- |
| scale-09 | 55.5 s | `0391c03f3f8bc923d0b89cd11c22d9b74d24f34b0fa74baebe919029d97fad07` |
| screen-09a | 181.7 s | `11aa93f8e5ca995deb82c2aeb94d04a74c676068b8f85f8115572e7efe143efd` |
| screen-09b | 182.8 s | `b4a90c776056d8988f942d698e26ac69802e312f3ff85972229190fe601cf562` |
| private regrade **test fixture** | Included in local suite | `329c61b4f38cb344187097ce6e02475e46596f0a13d6d6346c450aadef851348` |

The scale plan `scale-v09`, input `67139ec300aae7d0813ae0b81a964a331584c4bd09a8c178cf1cb4f597711ff0`, ran two fresh native builds each on 11 open projects. Each pass had 6,684 successes and 39 skips. The narrower `screen-v09` input `24f50bf0ef394dd05ccf7226025a26061cadf9bcca6c074cf2378242f6432e07` ran twice on seven of them. Each run has 93 builds and a matching outcome digest `faedd4f6b01fa8e59a85a92edb6532d4d39e5d70b5ea14c04b24ca6da9068df2`. This comparison does not erase the earlier clock-dependent disagreement or the four overflows in the larger trace population.

* Each screen registered 168 behavioral starters. The reasons for excluding 138 before trial were 66 outside the reviewed mutation surface, 36 unresolved assertions, 33 ambiguous assertions and three without a preservation control. Of 30 tried twice, 11 survived, eight failed off target, three did not qualify and eight hit the intended assertion. These rates describe one exposed sample.
* Example `53ac4a8f…` changed `False` to `True` at `src/validators/cron.py:22`. Invalid cron input `*/5 * *-1 * *` then reached the intended failure at `tests/test_cron.py:59`, while the ordinary all-wildcard case still passed. The same source-only rule restored the exact bytes for that task and all seven other targeted examples. It abstained on all 22 other trials and seven clean projects. This rule was fitted after inspection. The eight hits form one connected component. The primary transfer diagnostic has no unrelated donors. No independent solve rate is available.
* The screen retained 209 historical overlays. Three were actually replayed and two produced a native hit. No authorized issue packet and no qualifying history cohort. No dependency candidate was generated. Of 197 distinct native assertions that failed consistently, zero occurred across different intervened modules. This is an absence of shared observed failures in the exercised set.
* The two diagnostic replacements passed the native suite. On the extra 199 examples, the alternative agreed on all cases and the public-only edit differed on 14 cases twice. The author saw the cases. This checks the verifier bridge under test authority only. `diagnostic-09.json` sets qualified to zero because the program withholds all admission. Treat accepted yield, unseen rejection, model solve rate and cost per accepted example as unavailable.

### Reproduction commands

Use new unused temporary directories for fresh pytest invocations. The archived test directories and discovery runs must stay immutable. These are the tested command forms. The three releases verified with both default and strict warnings. The tests used `--basetemp` with fresh GUIDs. Pytest and CLI commands exited zero.

```powershell
$py = ".venv/Scripts/python.exe"
$m = "experiments.full_application_rl.v13.local_generation"
$a = "experiments/full_application_rl/v13/local_generation"
$b = "tests/full_application_rl/v13/local_generation"
$lr = "results/full-application-rl/v13/local-generation-v1"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short $b "--basetemp=$lr/test-tmp-$([guid]::NewGuid())"
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short tests/full_application_rl/v13 "--ignore=$b" "--basetemp=$lr/parent-tmp-$([guid]::NewGuid())"
& .venv/Scripts/ruff.exe check --no-cache $a $b
& .venv/Scripts/ruff.exe format --no-cache --check $a $b
& $py -B -W error -m $m verify --run scale-09 --lock 0391c03f3f8bc923d0b89cd11c22d9b74d24f34b0fa74baebe919029d97fad07
& $py -B -W error -m $m verify --run screen-09a --lock 11aa93f8e5ca995deb82c2aeb94d04a74c676068b8f85f8115572e7efe143efd
& $py -B -W error -m $m verify --run screen-09b --lock b4a90c776056d8988f942d698e26ac69802e312f3ff85972229190fe601cf562
& $py -B -m experiments.full_application_rl.v13 verify T13 --study fixture --lock af53e6c2ec046c7137c85ed038d7cdb51765bb8ae0cf17794dfaf488ec6c99d8
```

No changes were staged or committed. Branch `feature/coding-rl-v1` remained at `cd36b5e714ef63e4041de7489db9192c0ece68f0`. LG1 is untracked within the wider pre-existing V12/V13 worktree. The LG1 path set contains ten implementation files, nine test files, the five design documents and the append-only review log. Fourteen Python paths differ from formative-08, seven in each tree. No predecessor design file changed. `git diff` for tracked living docs includes earlier work. See [code map](../architecture/file_map.md#lg1-follow-up-after-formative-08) and [audit register](../../specs/008-production-repair/local-generation-v1/review.md).

## LG1 handoff decision and scope of a possible successor

**Proposed work only.** No LG2 files have been created. The owner approved LG1 and the V13 floors. The project change gate requires a separate decision to extend the observation contract and what can qualify as dependency evidence. The LG1 spec also requires a superseding design bundle. Preserve the LG1 designation and results. Never recertify a previously inspected example as unseen.

The current obstacle has two distinct causes. In LG1 contracts R9/R10, a qualifying consumer returns a single comparison directly on an unchanged formal against a literal. The `ceiling-05.json` analysis of 247 package files from 15 inspected repositories found no even loosely matching terminal. It allowed decorators, extra statements, either operand order and nesting. One additional repository was excluded because of a link. This is a result about these snapshots only. Independently, the CLI blocks scored jobs, the discovery path skips multi-file candidates and the signed evaluator handoff is incomplete. A previously unseen eligible endpoint would not correct those code gaps. The public baseline runs succeed with the current Docker settings. Increasing CPU or API spend would address neither cause.

### Proposed LG2 preflight

Retain ADR-017, ADR-027 and existing V13 isolation and resource gates. Add a versioned, reviewed causal proof for a deterministic multi-statement path. Keep the original strict path available for comparison. A candidate with two files earns dependency credit only after every proper repair subset still fails the same independent endpoint and an unaffected control passes across all subsets. The additional proof must also demonstrate which calculated value traveled between the files. Keep all numeric gates and the same three-review rule. No new model calls, training, installations, key generation, service, sealed access, changed credentials or change to original evaluation roles.

| Proposed path | Action and interface |
| --- | --- |
| `specs/008-production-repair/local-generation-v2/{spec,plan,contracts,tasks,checklist,review}.md` | Add Spec Kit bundle with ordered hash, frozen hypotheses, actor scopes, review register and all original floors. Obtain independent design review before code. |
| `docs/architecture/architecture_decisions.md` | Append one ADR for the new causal proof and observation version. Preserve LG1 R9/R10 and remaining rules in their original namespace. |
| `experiments/full_application_rl/v13/local_generation_v2/{__init__,__main__,intake,custody}.py` | Add `prepare`, `check`, `verify`, registry-derived discovery and authorization, replayable lane handoffs. |
| `experiments/full_application_rl/v13/local_generation_v2/{tracing,interventions,verification,audit}.py` | Add performed-call and value-use receipts, mandatory subset jobs, history and state replay, oracle and challenge joins, both attack sweeps, schedule and replay. Import tested parent helpers only where version and contract allow. |
| `tests/full_application_rl/v13/local_generation_v2/{__init__,test_cli,test_intake,test_custody,test_tracing,test_interventions,test_verification,test_audit}.py` | Add contract, failure, scale and Docker integration checks. Test actors remain disjoint from real roles. |
| `results/full-application-rl/v13/local-generation-v2/` | Add fresh run directories, SQLite ledgers, raw evidence, test transcripts and locked reports only. |
| `docs/development/{progress,handoff}.md` and `docs/architecture/file_map.md` | Update measurements, code map, commands and owner decisions. No deletions or edits to the LG1 freeze. |

```text
curator manifest + independent requirements     prior exposure registry
                 |                                          |
         two cold baselines                         role custodian
                 |                                          |
     observed call, return and value use + signed role and behavior IDs
                 |
     H historical fix   B behavioral edit   D two/three-file intervention
                 |               |                |
           one frozen ranking per family, no replacements after outcomes
                                 |
                isolated subset trials and preservation controls
                                 |
    lane-local oracle + alternative + independent invalid-repair challenge
                                 |
         duplicate graph, attack replay, assignment, second attack replay
                                 |
             private evaluator audit -> signed aggregates or HOLD
```

1. **Prove feasibility before dispatch.** Screen open public permissive snapshots statically and compare strict vs additional evidence routes on the same sources. This is an upper bound. Enforce generic onboarding via a pre-registered source and dependency manifest, two independently executed baselines and full ancestry. Reject changes to the suite, origin, role, prior status, mixed history, unsupported execution and incomplete input. Compare ordered import and test manifests. Preserve the JMESPath clock discrepancy as unresolved. Any clock control must be declared prospectively in the new registry and validated against ordinary execution. Baseline costs grow with suite time. Source and ancestry traversal cost O(B+V+E) time for B bytes, V revisions and E links with an indexed set of visited revisions. Bound object sizes and disk as in LG1.
2. **Trace and intervene.** Use exact source byte hashes and byte spans, test and invocation ordinals, executed instruction offsets, direct caller link, typed input, return and load/store records for a restricted deterministic subset. Trace values through local assignments and branches with a single reaching definition. Reject unsupported aliases, affected side effects, ambiguous invocations, mixed origins, mismatched stack frames or incomplete traces. Treat equal values on their own as insufficient. Require counterfactual replacement at the exact use to change the expected downstream observation and an unrelated replacement to leave it unchanged. Repeat each probe alongside uninstrumented tests. Use O(T+E) expected time and space for T observed operations and E indexed transfer edges. Stop at the frozen capture limit. Profile cold and warm costs separately.
3. **Reject fake coupling.** For files A and B in lexical order play masks 00, 01, 10 and 11 twice. The witness must fail on 00, 01 and 10 at the same semantic endpoint, pass on 11, and a separate control must pass four times per repeat. Reject a passing partial, an earlier exception, same scalar from another call or two bugs affecting unrelated results. For three files, require seven failing masks and one passing mask. Each candidate costs O(2^k × S) per repeated suite of duration S, k=2 or 3, plus intervention, hidden and negative-control work. No inferred joint behavior from pairwise counts. Preserve H/B/D quotas. Bind stateful shortest legal replay and independently isolated feature history as additional tags only.
4. **Verify custody and judging.** Use the existing detached verification tool and out-of-band public registry. No private key creation. Each authorized local actor recomputes the exact expected subject inventory from its verified parents and retains the private commitment nonce and underlying bytes. Refuse missing trios, stale permits, empty coverage, duplicate registration, cross-role transfers, wrong actors, failed resets, fabricated verdicts or contradictory grades. Sign and verify each approved handoff under distinct domains. No scorer bypass. Require lossless observation frames for every supported return and declared exception. Use the full R7 projection including insertions and deletions. Execute both attack modes both before and after assignment. With N queries, U training members and R rules, the original sweep has R(N+U) planned evaluations before applicability checks, the selected sweep R(150+90). Retain refusals. Keep the current graph preflight and exact bounded solver. Worst case all-pairs comparisons are quadratic in records before feature costs. At 10 records one can inspect every graph edge. At 1,000 use the worker cap and preflight. A 10,000-record batch exceeds the existing 4,096 limit and must refuse before matching. No partitioning that drops leakage edges.
5. **Cost and stop rules.** Use one serial Docker job and the measured one/two-worker CPU scheduler with bounded queue, shared deadlines, memory reserve, admission checks and a single SQLite writer. Measure aggregate CPU over whole worker intervals as well as elapsed wall time to avoid timer quantization. Refuse partial or interrupted episodes. Use fresh execution IDs to check cold replay. Never count unknowns as negative rewards. The local proof requires at least 500 distinct starters, 150 accepted with 45/45/60 H/B/D, ten families including three new, 30 stateful and 15 feature tags, 30 mechanisms with effective count ≥20, five new mechanisms and ten capabilities. Retain all other checklist cells including 100% reference and valid alternative acceptance, 100% no-op rejection, ≥95% pre-retirement rejection on ≥150 independently invalid repairs, no retained survivor, ≤5% lineage-out union solves before filtering and zero known leakage. A single missed cell withholds release. Freeze and collect three fresh independent reports on exactly the same inputs after every change.

Proposed checks use the existing environment. `prepare` consumes a named, prospectively registered local input. `check` returns a fresh release root. The placeholders below stand for those outputs. No such LG2 command has run.

```powershell
$py = ".venv/Scripts/python.exe"
$m = "experiments.full_application_rl.v13.local_generation_v2"
$a = "experiments/full_application_rl/v13/local_generation_v2"
$b = "tests/full_application_rl/v13/local_generation_v2"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short $b
& $py -B -m pytest -p no:cacheprovider -W error -q --tb=short tests/full_application_rl/v13
& .venv/Scripts/ruff.exe check --no-cache $a $b
& .venv/Scripts/ruff.exe format --no-cache --check $a $b
& $py -B -m $m prepare --input $registeredDiscovery
& $py -B -m $m check --profile discovery --input $registeredDiscovery --input-lock $inputLock --run $newRun
& $py -B -m $m verify --run $newRun --lock $newLock
```

The next decision concerns the protocol and paths above only. Even after approval, real confirmation needs independent operators, reviewed manifests, archived pre-fix requirements and private evaluation custody. Test actors may validate software behavior without satisfying those independent roles. No spending is requested for this work.

### Formative-09 review disposition and retests for the proposed scope

The three blind reports and open P01–P07 findings are in the [review register](../../specs/008-production-repair/local-generation-v1/review.md#independent-implementation-reviews-of-formative-09). The two starter counts use different representations. H hashes Git file modes and object IDs, B hashes the included files by content. There are **at most 377 starter records** and no verified count of distinct complete trees across H/B/D. A new canonical projection must precede quotas.

Add P03–P06 to the proposed successor's regression checklist before implementing the new proof. Reject a two-file behavioral edit, changed mask identity, a no-op that differs from its starter, a replaced in-domain trace value, unlabeled ancestry, a shared-commit transfer and a transitive bridge. Keep an unknown challenge unresolved. Bind exact normalized starter bytes, site and operand observations to independently verifiable repeats. These defects remain open on the frozen producer. They do not change the observed discovery verdict. The LG1 approval does not permit silently changing its evidence schema or accepting a broader form of causal proof.

### LG2 discovery reproduction · 2026-12-23

The preceding LG2 proposal was approved and implemented under [the new files](../architecture/file_map.md#v13-local-generation-second-observation-protocol). Keep the earlier decision record and experiments. [LG2 implementation history](../../specs/008-production-repair/local-generation-v2/review.md). Hold every independent evidence gate. A visible package never acquires an unseen role.

Run from the project root with the matching checkout and interpreter. The verified producer includes the Docker executable, the fixed image, interpreter and wheel metadata and 101 source, spec and test hashes. All diagnostic data live in `results/full-application-rl/v13/local-generation-v2`. The three closed roots below refer to D01.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$p = '.venv/Scripts/python.exe'
$m = 'experiments.full_application_rl.v13.local_generation_v2'
& $p -B -m $m verify --run lg2-d01b --lock 5d7f00fa248dfa3432c96e631c6d81b4918d1604cb98e11bb331765259560fdc
& $p -B -m $m verify --run lg2-d01d --lock 08db98edbceff1ffd872b6fcb648651b99acfd645f0069d8c02818c981d866c3
& $p -B -m $m verify --run lg2-d01c --lock a48926d6f62c2050923eccddd976f50b43a2a9a88a55766bca5ef9f558965ca6
& $p -B -m $m check --profile scored
```

The first three commands require the original matching producer, prepared input, pinned bare sources and local artifacts. The fourth is a refusal test and should return 2 without independently authorized custody. An offline read of a closed SQLite ledger must use `path.resolve().as_uri() + "?mode=ro&immutable=1"` with `uri=True`. A connection with only `mode=ro` can create sidecars and invalidate directory membership. Never use immutable mode to observe an active writer. For a running study use ordinary file metadata only.

To reproduce a new local discovery use `prepare --input flow` and `check --profile discovery --input flow --input-lock <digest> --run <fresh-name>`, then verify the printed release. Repeat with another name and compare the two lock pairs via `audit.compare`. Use `open` for the roster measurement. Do not pool runs across versions. The only executed two-file changes allowed here are the two pre-registered webcolors literal changes on the explicit selector. Other history and dependency leads remain unbound. A failed or interrupted build retains its attempt. Keep the builder cordoned if teardown is uncertain.

**Capacity.** The D01 Docker daemon reported version 29.10.2, 10 logical CPUs and 2,057,805,824 bytes of memory. These sequential diagnostic builds cleared the one-GiB VM gate. No Docker configuration change is indicated for this run. The 512 MiB per-child address space limit is separate. The one- and two-worker comparison covers host AST analysis only. Keep the parent production capacity gate independent. This experiment supplies no basis for a production parallel Docker throughput claim.

### Local-01 dispositions and the next protocol boundary

Use the [review register](../../specs/008-production-repair/local-generation-v2/review.md) for the independent votes and attempt log. Local-01 is historical. Its commands above require its original matching implementation. Later producers must refuse prior inputs and releases. Never edit those ledgers to make them pass.

The approved fixes include signed history resolution, validation of executed opcode positions against an independently compiled program, authenticated ordinary and controller native receipts, graph reconstruction from full ancestry, protected novelty slots and one-way verification of a transferred training record. These are fail-closed checks with a required operator interface. A new process has no production auditor callbacks. Only independent operators can attest their grants, original records, commitments and grade receipts. The independent source review, archived issues, unseen cohort, raters, challenge authors, prior-corpus custodian and authorized evaluator are still missing.

#### Proposed follow-up preflight, no implementation or authority change

The Local-01 B5/C5 sizing regression used 120 controlled bundles containing a 70 KiB field. An ordinary phase result reached 17,309,599 bytes. The evaluator intent reached 34,600,860 bytes. Both correctly refused the 16,777,216-byte limit. Neither number estimates yield or a real cohort size. The current webcolors runnable projection is 72,926 bytes before any metadata. Repetition of such bytes in both the approval and the transfer is a concrete capacity risk. A larger VM would leave the same refusal in place.

The next proposed milestone changes the protected evidence schema and custody protocol. It is outside the current frozen review. Require an independent design review of compatibility, trust boundaries and the new canonical format before implementation. Preserve prior versions, quotas and exposure rules. No external services or dependencies are proposed.

| Path | Proposed action |
| --- | --- |
| `specs/008-production-repair/local-generation-v3/{spec,contracts,plan,tasks,checklist,review}.md` and `docs/architecture/architecture_decisions.md` | Add a versioned Spec Kit bundle and append one decision on per-operation receipts, retained raw bytes, entry-point custody and compatibility. |
| `experiments/full_application_rl/v13/local_generation_v3/{__init__,__main__,evidence,operator,execution,assembly}.py` | Add private streaming reads and a new writer. Keep the previous reader for its original version only. Use independently provisioned operator roots with compiled-in domain adapters and detached signatures. Never import executable code from data, manifests or caller paths. |
| `tests/full_application_rl/v13/local_generation_v3/{__init__,test_evidence,test_operator,test_execution,test_assembly,test_cli}.py` | Red-first tests for bounded writing, interruption, replay, authorization, role separation and withheld partial cases. |
| `results/full-application-rl/v13/local-generation-v3/` | Fresh ignored receipts, actor-free tests, adverse runs, transcripts and review freezes. Keep all prior evidence. |
| `docs/development/{progress,handoff}.md` and `docs/architecture/file_map.md` | Append outcomes, capacity and reproduction steps. No deletions. |

```text
trusted registrar -> signed actor and operation bindings -> single-use permit
                                      |
                      per-job durable SQLite intent
                                      |
       authorized native execution -> streamed private raw chunks
                                      |
              ordered length and content digests -> signed completion
                                      |
        evaluator verifies all chunks, roles, predecessors and decisions
                                      |
                  approved aggregate or unresolved HOLD
```

Use a private, lane-scoped ordered manifest of content digests and lengths. Preserve SQLite authority, domain-separated IDs and the 16 MiB event cap. Reserve the entire pending record and disk headroom before launching. Store raw evidence once within each authorized lane with no cross-role existence oracle. A 1 MiB maximum chunk would allow a 70 KiB field in a single raw chunk. Keep a cumulative 8 GiB run bound and 1 GiB free-space floor, account for journal and handoff copies. Prefer streaming to increasing the single-event limit. Bytes hashed and read grow linearly with input plus replayed evidence, metadata with the number of chunks. Constrain writer memory to the chunk and a bounded pending window. Verify manifest order, byte counts, digests and authorization before opening the next operation. Missing chunks remain unresolved. Wrong content or duplicated permits reject. Do not auto-retry an ambiguous physical attempt.

Retest 120 × 70 KiB, a complete 150-task controlled cohort, boundary sizes, disk exhaustion, reordered or missing chunks, crash before and after the durable intent and refusal to authorize an unregistered callback. Test zero disclosure of hidden bytes or counts. A genuine confirmation also needs the external actor-held records, approved unseen sources and live independent domain readers. Controlled fixtures can only test the software. Authorization for new storage does not substitute for source or role approval. No paid calls or training. Proposed verification commands from the project venv are `python -B -m pytest -p no:cacheprovider -W error -q --tb=short tests/full_application_rl/v13/local_generation_v3`, the same command on all V13, targeted Ruff checks, two cold local replays and the unchanged three-review gate.

### Current LG2 replay for Local-02

Use the existing venv, pinned files and bare repositories. `lg2-d02a` and `lg2-d02b` are two pristine discovery builds of the same experiment, each with 60 isolated invocations. `lg2-d02c` is the separate 11-family census. These commands did not invoke the agent or touch hidden data.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$p = '.venv/Scripts/python.exe'
$m = 'experiments.full_application_rl.v13.local_generation_v2'
& $p -B -m $m verify --run lg2-d02a --lock 6dc0500cfe88ecd7e04007282313e9236807b473a5a9c156cc480d5dd8c4cd01
& $p -B -m $m verify --run lg2-d02b --lock cf8f16aa7662dc4c1c6752d8b6b196d5bc6bd2153e29e9e263567b75176dfcb2
& $p -B -m $m verify --run lg2-d02c --lock 384d9bf5803eda81726b79c65862f43de7a4f40b6931ae12b220d2ab764cb28a
```

Prepared inputs are `7b1ed647e99eecaac5b354e76e2a1e0fdb09191709a9d911e2f21ac026957074` for flow and `959f24e677bfebce816a83cf072884d5da8ab370b591db6cf871adbb7c8a4cad` for open. The producer is `076811dc8500fde0fa8973ac743cd5f35abf84a6f878233cc61eb68155f20179`. `checks/lg2-d02` includes the three matching CLI verification transcripts and the strict repeat comparison. `checks/lg2-attack03` covers rehashed alterations. `checks/lg2-cross02` audits the raw SQLite results with the standard library alone. `checks/lg2-size02` records actual file sizes used to assess the per-event limit.

### Additional preflight for the signed family catalogue

Local-02 C1 demonstrated that a source revision and a repository family cannot share one identity for placement. The previous proposed follow-up also needs an explicit change to the signed intake and routing contract. This is a new proposal only. No implementation, registry, trust or protocol change took place. Add the following responsibilities within the same paths in [the follow-up preflight](#proposed-follow-up-preflight-no-implementation-or-authority-change).

| Proposed path under the V3 directories above | Responsibility |
| --- | --- |
| `specs/008-production-repair/local-generation-v3/{spec,contracts,plan,tasks,checklist,review}.md` and `docs/architecture/architecture_decisions.md` | Include family-level placement, snapshot-level public evidence, canonical candidate grouping, explicit compatibility rejection and the approval matrix in the proposed ADR. Freeze and obtain independent design review before code. |
| `local_generation_v3/operator.py` | Derive the family registry from signed origins and ancestry. Verify immutable history entries, signed role bindings, suite and issue approvals in the authorized process. A separate registrar must provision it. |
| `local_generation_v3/execution.py` | Resolve each authorized fix and its exact direct parent, retain the fix's regression suite on both workspaces, replay reversals and jointly rank all entries. Run disjoint native repeats in the existing isolated builder. |
| `local_generation_v3/{evidence,assembly,__main__}.py` | Bind the catalogue root, input order, slot, allowed operations and output commitments to each receipt. Recompute every decision from the signed stream, including discarded candidates. Refuse an LG2 pin in an LG3 run. |
| `local_generation_v3/{test_operator,test_execution,test_assembly,test_evidence,test_cli}.py` under the proposed test root | Test signature, revision and family substitution, actual repeated-tree collapse, cross-role leakage, joint ranking, storage admission, and cold reconstruction from a fresh process. |

`register_family(origin, ancestry, primary, history, approvals)` would derive one slot per disjoint repository family. Each ordered history entry would bind the fix and parent source IDs, both commit IDs, test overlay, regression selector, archived issue digest, independent source approvals and permitted behavior routes. A behavior would bind one exact source ID in that family. All history entries inherit its placement, including earlier revisions. Resolve repository ancestry before ranking. Reject shared ancestry across splits or any hidden/public role change. Births and exclusions are immutable before verification outcomes. Only the primary snapshot supplies B/D nominations. The per-family H history scan, D combination cap and top 100 per family per origin each apply once across the whole family.

`rank_family(family, associations)` would verify both projected trees before accepting a history proposal, derive each public StarterID from the complete runnable workspace and run the inherited H/B/D priority, seeded ordering and deduplication once over the union. Two linked issue descriptions can map to one tree. They contribute two associations but only one starter. A different parent with a different starter can contribute another candidate. Changing a route, test name, issue or metadata cannot manufacture a different underlying repair mechanism. Preserve later lineage clustering and all original frequency and transfer gates. Counting revisions as new families would leak shared history across roles.

```text
signed family slot + immutable fix/parent catalogue
       -> authenticate issue, test overlay, ancestry and source bytes
       -> project candidate trees -> deduplicate and rank once per family
       -> one durable permit per authorized execution
       -> lane-private receipts and manifests -> cold replay -> aggregate gate
```

Use a visited revision index to bound ancestry work by O(V+E) for V commits and E parent links, excluding input sorting. Reading and hashing B authorized bytes costs O(B). Verify entries one at a time. Deduplicating and sorting N candidate associations costs O(N log N) comparisons for fixed-length keys and O(N) metadata, with canonical bytes retained on disk for equality and tie checks. Keep lineage and per-family caps unchanged. Applying each independent history fix adds at least two clean baseline runs plus its own intervention and control matrix. This will likely dominate local wall time. Check eligible distinct starter upper bounds and reserve disk **before** allocating confirmation jobs. Hold when a placement cannot meet its own quota. Never replace failed jobs with newly chosen cases.

Require 5/5/5/5/5/2/2/2/7/7 distinct eligible history seats across the locked slots. Test the exact boundary and one short per slot, permutations, duplicate issues on a single real parent, two different commits yielding one projection, non-parent and merge commits, duplicate ancestry under an alias, mixed grants and an altered overlay. Replay the original webcolors collision and the phase-six lower bound. Recompute counts, salts, references and raw bytes after a cold restart, reject omissions and prevent disclosure of private bytes or interim counts. Keep the three independent 10/10 reviews on a common freeze, all earlier V13 floors, all original role separation and the commands and no-cost limit in the preflight above.

The design and local software tests could proceed under a new schema decision. Scored confirmation would still need a genuinely separate operator, trusted intake and issue approvals, independent oracle and challenge authors, raters, an approved prior corpus and three unexposed eligible families. Buying model calls or increasing Docker memory would not supply those inputs.

### Current LG2 replay for Local-03

Use the matching producer `40d49725acfa18e2edfa1b18ad632ae6df6be17b994103e0bfed86c4baa13eab`. A different producer must refuse all three releases. Retain previous versions. The same five LG2 design file hashes and LG1 predecessor apply. Prepared input for the two flow trials is `fcde40b0e65f7c21bffcbda57e0af3131da3ca5b4267cc5f9ab0b065afabf765`. Prepared input for the open census is `2a83ae821e22f761f82ce082d0df6197112af917c4850d4e41ab87b26981bbbe`. Run in the project directory with its original local bare archives, frozen venv, client binary, base image and four wheels.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$p = '.venv/Scripts/python.exe'
$m = 'experiments.full_application_rl.v13.local_generation_v2'
& $p -B -m $m verify --run lg2-d03a --lock ee274be998cf08a40196493abb124fe3797c0ab1f31d5365e4fa83fe9625fec5
& $p -B -m $m verify --run lg2-d03b --lock 85e9abae86a6a3b96a96f67145a449672cad782aa036dbc63814cd40ba032e67
& $p -B -m $m verify --run lg2-d03c --lock a418e21e443c9da43bddb7ebc2704b974f5d6f67bb4484c73b366ce1eae81621
& $p -B -m $m check --profile scored
```

The discovery commands returned 0 with `verified discovery` and `qualification=HOLD`. The scored command returned 2 for absent authority. `results/full-application-rl/v13/local-generation-v2/checks` contains the new CLI transcripts and locks in `lg2-d03`. `lg2-cross03/direct.json` contains the standalone SQLite audit, `lg2-attack04/rehash.json` holds the six tamper checks, and `lg2-size03/{measure,capacity}.json` contains the workspace sizes, bound calculations and collision counterexample including the exact inspection programs. Read the original bytes only on immutable, closed snapshots. Run any new experiment under fresh names in the proper lane. Preserve all prior failures.

The [proposed storage and operator boundary](#proposed-follow-up-preflight-no-implementation-or-authority-change) and [signed family catalogue](#additional-preflight-for-the-signed-family-catalogue) must be considered together. The current hardware passed this local gate. None of the three earlier missing inputs, protected registration, genuine new families and independent judgments, can be inferred from hardware or test success.

### Additional preflight for prior-only ancestry

Local-03 A4, B4 and C4 independently found a conflict. The graph requires a complete authorized ancestry proof for every family. Current evaluation accepts only placed or transferred sources. Previously closed and incompatible repositories cannot enroll. Dropping them would invalidate leakage checks. Under the proposed LG3 decision, add a separate read-only prior-overlap purpose to the signed registry. This would expand the approval and evidence schema. No principal has been granted that purpose and no old assessment or sealed source may be opened.

Use the same proposed paths and review procedure as [the original LG3 preflight](#proposed-follow-up-preflight-no-implementation-or-authority-change) and [the family catalogue extension](#additional-preflight-for-the-signed-family-catalogue). Include the purpose, signatures, verification and cross-version refusal in the six proposed spec documents and ADR. In `operator.py`, verify a separate independent archive custodian's signed, versioned inventory commitment, prior role, exposure, family, ancestry coverage, comparison tokens and permitted use. In `evidence.py`, retain the signed overlap evidence in the evaluator's private stream. In `assembly.py`, require an exact authenticated join with the full prior inventory and new family registry for both sweeps. The evaluator can use the grant only to detect overlap. Prior records can never create candidates, requests, references, donors, rewards, denominators or solver seats. Source access, executable content, arbitrary fallback and reclassifying an excluded family remain forbidden.

```text
archive custodian -> signed prior-only overlap records ----+
                                                         |
approved current registries -> validate ancestry union -> global graph
                                                         |
                 quarantine full connected components -> both sweeps
```

An independent archive custodian would attest the complete set of comparison records without copying source or tickets from a protected corpus. For example, if open task A links to prior-only record P and P links to evaluation task B, both A and B must be excluded even if there is no direct edge between them. Missing records or authorization remain unresolved. Preserve all predecessor exposure and role rules for earlier open families. Define a versioned canonical comparison representation and independently validate that it can support every required detector. If a protected comparison cannot be provided or computed safely, refuse clearance.

Use the same one-million ancestry-pair ceiling for the combined registry. Count incoming bytes and all authorized records under R12 before graph admission. For V revision-family entries use an external SQLite index with O(V log V) indexing and O(V) disk. A disjoint-set forest uses linear space in the number of entities and nearly linear time in entities plus authenticated links. Feature comparison retains the existing bounded pair and work counters. Never infer no overlap from an exhausted budget. Extend `test_operator.py`, `test_evidence.py`, `test_assembly.py` and `test_cli.py` in the proposed test scope. Include previously excluded families, aliasing, direct and transitive links, stale or missing prior inventory, changed parent, uncertain comparison, withdrawn grant, repeated proof, donor attempts in both sweeps, and byte-for-byte inspection of the public projection. Run the same tests and cold replay in the proposed preflight. Independent approval of the external archive evidence is a separate dependency.

### Current LG2 replay for Local-04

This round changed only `verification.py` and `test_verification.py` within the scoped snapshot. Producer `5efb4241e9557541bd4e06b4661e248e8d03cf12bca57c21c71e7855806f42aa`. The two flow runs used input `0b9c89f1c5995fc1c5ac866da6cca4a793fdabeb47c8dad70334919bd141e1c3`. The open census used `125b576e41eaee9e138dc7e7f2863b330321993b50c1ee1833abedc617d21077`. Use this producer and original immutable local data for these locks only. Current commands from the repo root follow.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$p = '.venv/Scripts/python.exe'
$m = 'experiments.full_application_rl.v13.local_generation_v2'
& $p -B -m $m verify --run lg2-d04a --lock ef53e429c72d5c42fa35318425b3a745ed9547f0db8d65449d76cf097e7f4c9f
& $p -B -m $m verify --run lg2-d04b --lock 2f9f66d4e461d1e56348a71f6695d2a3201726bc9e0c14a92b250a40c5e05790
& $p -B -m $m verify --run lg2-d04c --lock 36e95d424bd29b0760598d9d4951c4f7c6972b9cef15e5668f7cfab94b195b66
& $p -B -m $m check --profile scored
```

The final command is a refusal test (exit 2). The other three succeed for discovery while retaining the qualification hold. `results/full-application-rl/v13/local-generation-v2/checks/lg2-d04` preserves the exact fresh `prepare`, `check` and `verify` commands and inputs. `lg2-cross04` retains the independent direct SQLite audit, `lg2-attack05` the six altered copies in memory and refusal outcomes, `lg2-size04` the collision and capacity calculation transcripts, and `lg2-t05` the static and regression checks. The source of truth is the closed database in each run. The open census checked all available discovery data. Never use the exposed roster for confirmation.

The next architecture decision combines [bounded evidence storage and trusted cold execution](#proposed-follow-up-preflight-no-implementation-or-authority-change), [several historical revision pairs per family](#additional-preflight-for-the-signed-family-catalogue), and [signed comparison-only legacy coverage](#additional-preflight-for-prior-only-ancestry). All three changes require a versioned contract. No LG3 files have been implemented. Provisioning independent actors and blind cohorts remains a separate requirement. The proposed engineering work does not require API spend.

### LG3 decision request

The LG2 implementation gate is **HOLD** after [four rounds of frozen review](../../specs/008-production-repair/local-generation-v2/review.md#implementation-review-local-04). The project requires a new scope decision for a changed signed schema or operator trust boundary. The proposed next decision covers three parts as one engineering change.

1. [Replace the oversized signed event and implement cold operator execution](#proposed-follow-up-preflight-no-implementation-or-authority-change). The proposed operator must contain concrete independent readers for intake, authenticated ordinary and traced native runs, H/B/D, state and feature evidence, oracle, alternatives, challenges, codebook, graphs, both attack sweeps and assignment. Derive every stage's dispositions from original subject and raw evidence. Resolve authenticated staff-held records through permission-scoped adapters. A supplied verdict is never proof. Retest actual generic two-/three-file interventions, every proper subset, signed reference/alternate/NOP controls, counters, replay and substitutions. If operator credentials or proofs are absent, refuse scoring.
2. [Bind multiple fix and parent pairs per family](#additional-preflight-for-the-signed-family-catalogue) and retain joint ranking and immutable split placement.
3. [Accept separately authorized prior-only evidence](#additional-preflight-for-prior-only-ancestry) for the leakage graph with no source access or donor eligibility.

The three linked sections specify the exact paths, algorithms, acceptance tests, costs, risks and commands. Add only the proposed versioned files, ADR and living-document updates. Preserve earlier releases. Require an independent design review before code, then the unchanged three fresh perfect implementation reviews on the same frozen evidence. No installation, public upload, access to protected originals, real identity provisioning, spending or training is included. Real third-party evidence cannot be manufactured through software changes. No change to local Docker is required for the tested serial discovery profile.

### LG3 checkpoint — 2026-12-24 11:30 PT

Rohan approved multi-revision-per-family registration and answer-reuse checks. Do not implement the prior single-primary design. Current design is review 14 with hash 179ad1bbe6ebd71551a9190feb3a7fdcce12918838b43584888bc3af9257b033. It has not passed its latest independent review. Review 13 failed with findings in the append-only review record. Return to the full spec, contracts, plan, tasks and rubric checklist before coding. Prior design snapshots and every review remain preserved.

Current state. No LG3 Python implementation, tests, task generator, agent rollouts, training or new Docker task runs. Empirical result is confined to already approved public LG2 webcolors evidence. It verifies two prior locks, 16 disjoint native receipts across all four masks and two cold repeats in each run. Using public source files, the registered patch self-restores the passing tree for three broken masks, while direct cross-partial patch transfer fails. This is one family with one underlying public fix, not a multi-repository rate. A synthetic partition control gave zero incident-only text alerts and 10 versus 11 expanded alerts at the corresponding full-text boundary. No independent benchmark cohort has been sourced.

Known LG3 tasks. First pass all ten design rows with two consecutive independent reviewers scoring every cell 10/10 against one unchanged hash. Then implement through TDD in the six authorized Python modules and their six tests. Preserve all 3,276 original gate bits, source and split isolation, review logs and raw evidence. Add R14 snapshot enrollment and health, consistent public CandidateID, inherited global ranking and 10,000 visit cap, source-specific tracer identities, answer-transfer adapter, full-text graph, fixed denominators, exact two-repeat independent grading, no-refill veto and real resource admission. R14 states minimum two independently healthy revisions per family while original seats remain per family. Ensure prospective registration can represent a failed third snapshot without outcome-based deletion. Keep API/contract equality and exposure tests. Resolve mismatches with inherited contracts before coding. Do not change quotas or confirmation rules. R14 operation arithmetic and candidate-grading demand are unvalidated. Design blocks when real inputs do not fit. Controlled fixtures do not prove qualification.

Checkpoint commit. Rohan requested a GitHub checkpoint at 1 PM Pacific and status email. Time passed while design reviews and edits were underway. Commit and push are explicitly authorized for the complete tracked and untracked checkpoint. Check status and diff, include everything in current working tree, preserving user changes. Do not force push or discard. Verify remote SHA. Email personal Gmail srohanjp@gmail.com, profile Rohan Jayaprakash, link_id link_6ad0137d3e7881919942a7219d4cd74a. Subject may say Status complete only if task complete. Here it is unfinished, so use truthful subject LG3 checkpoint at 1 PM. Report design hash, review status, blocker, current remote commit, progress and next steps. Do not claim production ready.

Next agent order. 1. Read AGENTS.md, research-engineering-copilot and relevant Superpowers skills. Review design 14 and newest findings. 2. Fix every finding and restart independent 10-row reviews on a new frozen bundle. 3. Obtain second consecutive independent perfect review and fresh final pass. 4. Update ADR-029 and progress/file map within approved scope. 5. Code red to green per named task with isolated implementation agents and review after each. No external or paid model calls. 6. Run specified full unit, Ruff, static, storage and Docker checks, preserve evidence. Stop at actual external authority/repository requirements with real HOLD. 7. Freeze final producer and require three separate fresh blind implementation reviews, each every original row 10/10. Fix and restart all three on any change. 8. Final-release commit/push only after reviewed clean release. Keep checkpoint separate. 9. Provide presentation and final status email with subject Status complete only after actual completion.

Path and tool facts. Workspace C:\Users\sroha\Projects\capability-bench-setup, branch feature/coding-rl-v1, origin https://github.com/RohanJP18/capability-bench.git. Use .venv/Scripts/python.exe -B, plugin autoload disabled, ruff.exe --no-cache, immutable SQLite URI for closed evidence and standard-library hashes. Docker 29.10.2, 10 CPU, 2,057,805,824 bytes reported memory. No new budgeted tools or paid calls. Existing V12/V13 and README/docs changes preceded this amendment. Never amend, reset or force push history. results/full-application-rl/v13/local-generation-v3/review/design-01 through design-14 preserve five-file hashes and code-free snapshots.

### R15 latest design review 2026-12-24 11:30 PT

Frozen bundle is 2e783af85e2ac7b19826f7158fef12c133f2a9839508c3ae88af646820559419. Fresh independent reviews are pending. R15 fixes design-14 F3–F7 and R12 donor restoration with exact prospective/evidence join, original comparator ordering, all six rules and explicit calculation. The source added to design-15 is still a paper protocol. Independent review may identify mistakes. Do not implement until all rows pass consecutively twice and final fresh review passes. Current additions: exact 18×18 upper bounds are capacity constraints, not claims real cohort fits. Existing family quotas imply 18 selected training rows per family. Recalculate every formula independently. The latest review or changes after design-15 invalidate its hash.

Rohan's 1 PM PT checkpoint is for the current complete repo, not release completion. Commit and push before emailing. If design reviews return after 1 PM, record their actual status and carry them to follow-up. Always preserve fail findings. The final mail recipient is srohanjp@gmail.com. Make a status checkpoint email, since release criteria are unfulfilled. The user granted authorization to email and commit.

### Checkpoint handoff addendum — review 15

Review 15 returned after initial checkpoint notes. Latest exact frozen design is 15, not 14. Hash 2e783af85e2ac7b19826f7158fef12c133f2a9839508c3ae88af646820559419. Reviewers agree design 15 remains blocked. Source/intake placement adapter, nomination exact ordering and caps, reuse rule-to-donor mapping, grader transcript causality and counts remain unresolved. Full scores and evidence are recorded in local-generation-v3/review.md. Returning reviewers scored many rows 10 but scored generation 8, shortcuts 3 and integration 3 in one review. There has not been two consecutive perfect reviews. Nothing is implementation-ready yet. Fix and re-freeze the whole five-file packet. Preserve every failed version. Restart fresh review until every row earns 10 twice consecutively and obtain another fresh final review on same hash.

One reviewer reported 6 inherited attack rules, not 8. Use attacks.RULES. Verify counts algebraically and via tests before updating thresholds. Candidate nominations must exactly match inherited first-failure ordering. Run real source-specific fixtures for 65th site, per-revision source hashes and changed activation reaches. Keep family-wide counters and fixed order. Scope approved by Rohan permits multiple revisions per family, with one split and family seat budget. A separate same-family public answer reuse gate is required. It must test donor self restoration, individual patch transfer, aggregate rules, strict majority and plurality reconstruction using only registered training public inputs. All outcomes receive fresh independent grade evidence. Reject dev/sealed/unknown donors and never refill selected seats. Full results, metrics, and accessible source bytes are private.

Rohan asks for a ready-to-paste fresh Codex prompt by Gmail. Prompt should instruct new agent to read AGENTS.md, project copilot, Spec Kit and Superpowers skills; open the whole LG3 packet and handoff; maintain scope and zero-cost constraint; resolve all review findings; iterate design reviews before coding; then TDD modules and tests; record real commands and failures; preserve legacy evidence; make no release claims; and stop only at external source/role constraints with exact evidence. Use existing repo and branch. Since no implementation has begun and review is open, identify this as a checkpoint. Do not call work complete. Commit/push checkpoint and send email with actual remote SHA.
# LG3 implementation checkpoint - 2026-12-24

Implementation is in progress on the approved Design 38 V3 scope. The current working tree includes a first bounded evidence ledger, receipt bookkeeping, R22 policy-time primitives and a fixed authority-root check. Focused V3 tests pass 11/11. This does not complete LG3: the production operator, multi-revision execution, assembly, complete CLI replay and end-to-end chain remain unfinished. Scored operation stays blocked without the administrator-provisioned `/etc/capability-bench/lg3` authority files and independently authorized source, role and reviewer material. Do not treat local fixtures as trusted observations. No model runs, spending, staging or commits have occurred.

## LG3 discovery input hold

The family edit limiter now checks each edit against its source revision and calls the inherited limiter once on the combined edits. The controlled two-snapshot case matched the inherited output for 65 sites and six possible substitutions per site, including reversed registration order. The focused LG3 suite passed 12 tests on Python 3.12.11.

The first real discovery input read, `intake.rows("flow")`, raised FileNotFoundError for `results/full-application-rl/v13/local-generation-v1/intake/scale-v09/input.json`. The adjacent LG1 `inputs` directory containing the pinned bare repositories is absent. Restore the original LG1 discovery artifact tree and matching V12 upstream wheel store from the checkpoint machine to run the webcolors and 11-family acceptance studies. The local Docker Desktop daemon was also unreachable during this check. Task nomination, reuse grading, integrated replay and external reviews remain outstanding.

## Recovery of public discovery inputs

Recovered the exact scale-v09 discovery plan. Fetch each of the 11 revisions in LG1 sources.OPEN into its expected bare repository, retain its full ancestry and initialize the bare HEAD at the pinned commit. The original handoff records the formative-09 producer ID. Using that ID, the original source order, the baseline and benchmark operations and two workers reproduces the frozen plan. The unmodified LG2 intake reader accepted the existing lock `67139ec300aae7d0813ae0b81a964a331584c4bd09a8c178cf1cb4f597711ff0`. The V12 dependency reader downloaded all four pinned wheels and checked their hashes. Docker Desktop started and fetched the pinned image.

The LG2 intake and historical webcolors snapshot tests and the focused LG3 suite passed together (15 tests). A controlled family with two 6,000-combination paths produced 6,000 visits from the first path and 4,000 from the second. It recorded the remaining 2,000 and kept the same suffix commitment after reversing registration order.

Owner approved fresh runs for the lost predecessor check. Two new webcolors flow runs were independently verified and had the same outcome digest `c553141547af1a79a2aa509c4dcf750859ab0feb9ac60f278b1f0752542e7e1a`. A new 11-family open diagnostic verified with outcome digest `d5ca5aa12f45731f8583e4cac02aeadb600ef5bf9bffa409b52be824cc89ec1c`, 22 native attempts and 16 CPU jobs. These runs don't recover or reproduce the lost historical observations. They are fresh diagnostic evidence with production BLOCKED.

The complete V13 and LG2 suites pass 278 tests in 72.49 seconds after the macOS memory-probe adjustment. The focused LG3 suite passes 13 tests. Ruff could not run because it is not installed and the exact pinned tool is absent from the offline cache. Remaining DOD work includes complete signed operator and placement, H/B/D family associations, all answer-reuse prediction and grading rules, two-receipt custody, full cold replay, adversarial acceptance tests and three fresh independent implementation reviews. No completion email or repository publication has occurred.

### LG3 continuation note, 2026-12-24

The current code additionally implements inherited 7a/7b query and donor populations, all six answer-reuse rules, individual transfer, self-restoration, starter-deduplicated majority/plurality, exact grade-key grouping, signed blind plan/outcome checks with two ordered receipts per key, typed input-class partitions, finite adjacent boundary validation and a no-refill ten-seat reuse veto. Focused LG3 verification is 19/19; Ruff and format checks pass. Full V13 verification passes 1,458 tests with 47 skips in 155.64 seconds after restoring all 11 pinned bare inputs and using `/private/tmp` to avoid the macOS temp alias.

Still outstanding: authenticated pre-placement ancestry union and anchor-only seats, full H/B/D family associations, 15-store operator joins, maximum-shaped workload admission, complete cold replay and CLI behavior, full R22 structural complexity classification, and the mandated adversarial tests. The fixed production authority root is absent. Three fresh independent implementation reviews are required after the final code and evidence packet. Do not call LG3 complete or send a completion email before those gates pass.

### LG3 implementation checkpoint, later on 2026-12-24

The earlier continuation note above is historical and its list of unfinished code is stale. Current code now includes cross-snapshot source and ancestry checks, anchor-only family placement, canonical family-wide nomination, no-refill failure handling, inherited 7a/7b populations and separate denominators, six reuse predictors, direct transfer, self-restoration, consensus, exact grade keys and signed plan/outcome validation, R22 partition/boundary and complexity classification, exact workload arithmetic and capacity admission, plus serial 15-store join and raw-ledger replay checks. The focused assembly regression now passes after correcting a fixture that accidentally described a valid path.

The command line deliberately holds. Discovery check has no LG3 physical-intent adapter; discovery verify has no LG3 cold verifier and refuses LG2 locks; scored mode has no canonical read-only loader for all 15 store records. This missing loader is a protocol/integration gap, not a reason to fall back to the LG2 reader. The fixed authority directory `/etc/capability-bench/lg3` and real authorized operator, rater and reviewer evidence are also absent. Local injected-verifier tests do not satisfy production trust.

Still required by the frozen task plan: a fresh-process positive full-chain rehearsal across all 15 stores and 27,000-plus grade shapes, measured maximum-shaped storage and workload admission, complete CLI cold replay, the two flow runs and 11-family census against current pinned inputs, and three fresh independent 10/10 implementation reviews over one unchanged evidence packet. R22 transition evidence currently checks a connected non-repeating path and common criteria fixtures, but the frozen transition record does not encode state-by-state fixture snapshots, so the full ordered traversal claim is not established. Until these items pass, LG3 is not complete and no completion email is due.

### LG3 scored CLI reader amendment, 2026-12-25

The scored CLI now has a fixed read-only layout: canonical `store-chain-v1.json` in the registry-pinned coordinator root and `store-NN/evidence.sqlite3` under the registry-pinned lane root for each ordinal in the frozen 15-store order. The loader checks path-derived scope, canonical bytes, link count and external allowance. Scored verify checks caller pins, replays the signed coordinator chain and replays each sealed evidence ledger against its signed completion root. A successful automation result stays `review_pending`, qualification HOLD and production BLOCKED. It cannot dispatch or write. This contract amendment is producer-pinned.

The focused LG3 suite passes 72 tests and Ruff plus format plus `git diff --check` pass. A final complete V13 rerun and three independent read-only reviews of this exact packet are pending. The real fixed authority files and trusted signatures remain absent. The full 27,000-plus grade-shape cold-chain rehearsal, final flow/census runs and state-by-state R22 traversal proof also remain open.

### LG3 cold-reader correction, 2026-12-25

The scored CLI paragraph immediately above that described a central `store-chain-v1.json` bundle and `store-NN` ledgers was superseded after checking the frozen plan. The implementation now reads each store from `<lane-root>/<phase>/store`, reads its plan, approvals, ready, permit and completion sidecars, and loads each claim from the coordinator's frozen `K("claim-slot",[study,previous or ZERO])` directory. It requires exact directory contents and canonical bounded sidecars. The phase 8 reader now verifies three ordered aggregate signatures from the evaluator and two auditors and checks that their bodies match the final join and each other. It still does not independently recompute the aggregate counts and checks from raw scientific evidence. Discovery intent collection, discovery cold verification and task-generator integration are also not implemented.

Final verification on this tree: 75 LG3 tests pass; full V13 passes 1,514 with 47 skipped in 149.64 seconds under `/private/tmp`; Ruff check, Ruff format check and `git diff --check` pass. Three internal reviewers confirmed the latest validator changes but returned HOLD. Their final task-generation scores were 4, 5 and 5 out of 10; integration scores were 3, 4 and 2. The full DOD is not met. Remaining work includes end-to-end generator and policy-budget wiring, production receipt resolution, independent scientific aggregate recomputation, maximum-scale and positive cold-chain rehearsal, trusted execution provenance, fixed external authority, full cohort/census acceptance, and three authorized external implementation reviews. These blockers are evidence and integration gaps, not missing owner permission.

### Latest continuation, 2026-12-25

Task generation is now wired through `execution.generate_task_packages` and replayed by `verify_task_generation`. Each selected candidate gets exactly one candidate-bound contract, complete classifier evidence, acceptance checks and two signed rater attestations. The sealed package preserves the full nomination row. Missing, extra, duplicate or altered inputs hold. The policy is fixed to core 600 seconds or advanced 1,200 seconds; all other task limits stay unchanged.

The cold grade resolver now checks the authenticated raw ledger operation subject, task ID and canonical two-receipt order against the signed grade roster, and verifies the authorized grader receipt signature over run, grade plan, grade key and ordinal. `verify_cold_grade_outcome` exists, but the production custody reducer still does not call it. Phase 8 still verifies matching evaluator/auditor signatures without recomputing scientific counts from cold 7a/7b evidence.

Current latest-tree verification: LG3 78 passed; full V13 1,517 passed and 47 skipped in 150.88 seconds; Ruff check/format and `git diff --check` pass. The controlled 32,760-row 70 KiB record fixture models 4,708,594,800 bytes for two receipt copies and holds before dispatch against 1,024 MiB external storage. It is not the required real maximum-shaped planner/SQLite writer run. Three fresh internal code-slice reviews returned HOLD; their findings and the one disproved finding are recorded in `review.md`. DOD remains unmet. No commit, push or email has been sent.

### LG3 generated-task diagnostic handoff, 2026-12-25

Latest controlled generator-to-agent evidence is in `progress.md` and `specs/008-production-repair/local-generation-v3/review.md`. Two candidates from one synthetic family passed template expansion, complexity classification, package generation, and replay. The live Codex CLI completed both tasks under their 600-second core and 1,200-second advanced limits. Hidden behavior checks passed 9 core cases and the advanced parsing/aggregation cases. This shows the new task contract, parameterized templates, diversity report, renderer, and diagnostic runner work together on controlled inputs.

This does not qualify source-backed nominations or production trust. The local test signatures are not external authority. `/etc/capability-bench/lg3` is absent. Production custody still needs cold physical-grade receipt resolution and phase-8 recomputation from raw 7a/7b records. Capacity still needs a bounded maximum-shaped rehearsal through the actual planner and SQLite writer. The active full V13 run must use `--basetemp=/private/tmp/<fresh-name>` to avoid macOS `/var` alias rejections.

### Final LG3 implementation handoff, 2026-12-25

The generator-to-agent diagnostic is complete for controlled inputs: deterministic parameterized templates produced both a core and an advanced package; both replayed from the generation commitment and both passed real local Codex runs plus hidden behavior checks. The earlier 1,600-receipt / approximately 61 MB SQLite slice was superseded by the complete-donor four-task slice documented in the continuation below. A fresh full V13 result is pending for the latest changes.

Production DOD remains blocked by concrete evidence and authority gaps. The host trust directory `/etc/capability-bench/lg3` is missing. The frozen cold-store format does not persist a defined signed grade plan, full roster, grade receipts, and outcome packet; custody therefore now refuses at phase 7a. The frozen stores also do not expose the raw phase-7a/7b scientific inputs needed to feed the phase-8 recomputation helper; aggregate verification now refuses without those inputs. Three authorized independent reviewers must attest to the final exact implementation packet before reviewed status can be claimed. Do not treat the diagnostic run or internal code reviews as those attestations.

Worktree remains unstaged and uncommitted. No push or email was sent. The user asked for email only after DOD; do that only after the missing authority and contract/evidence gates are resolved and the final external attestations pass.

### LG3 continued implementation status, 2026-12-25

The prior paragraph's custody and capacity statements are superseded by this continuation. `verify_production_custody` now selects canonical cold payload bytes during authenticated ledger replay. In evaluation phases 7a and 7b it requires exactly one phase input, grade plan, and grade outcome; verifies their subject, task, phase, and ordinal bindings; checks exactly two physical `grades` operations per signed roster key; verifies receipt and outcome signatures through the pinned trust interface; and supplies both phase inputs to phase-8 scientific recomputation. The positive custody integration test replays both phases with test-only signatures and reaches aggregate verification. The missing-input test still holds before grading. This proves the code path under a controlled verifier, not production trust or actual frozen-host stores.

The capacity test's admitted slice uses the real population builder with its complete local train donor set and the real proposal planner. It generated 448 proposals and 576 physical 70 KiB receipts across phases 7a/7b. Each phase wrote 288 receipts / 20,643,840 payload bytes; database peak 21,991,424 bytes; WAL peak 160,712 and 164,832 bytes; SHM peak 32,768 bytes; scratch peak zero; elapsed 0.97 and 0.89 seconds; Python peak memory 2,202,206 and 2,220,027 bytes. The 32,760-query cap case generated 1,048,320 proposals and held before dispatch due to the frozen phase proposal cap. It is not a maximum full-donor storage run.

The checked-in `tools/lg3_task_generator_diagnostic.py` reruns finite task generation and deterministic replay, calls the local Codex CLI sequentially in isolated workspace-write roots, then runs hidden core normalization and advanced ledger/report checks. Durable evidence: `results/full-application-rl/v13/local-generation-v3/diagnostics/controlled-agent-run-2026-12-25/`; generation root `00d837a3453206540943062af0af495b1c5c376b9671aa775949523a654c443e`; advanced 40.36 seconds / 1,200-second budget and core 32.65 seconds / 600-second budget, both exit 0 with hidden checks passed. It uses one synthetic family and test-only raters. It does not prove task grounding across authenticated repositories, production scheduling, calibrated difficulty, or cohort yield. Model identity was unavailable in the CLI events.

The focused LG3 suite passed 96 tests in 63.48 seconds. Ruff check and format check passed for the LG3 code, tests and diagnostic script. A full V13 rerun is in progress from `/private/tmp/lg3-v13-continuation-final-20261225`. Three new internal read-only reviewers are reviewing the task-generation, cold-custody, and capacity/integration slices; their results are advisory and cannot replace the required three authorized external 10/10 reviews. No staging, commit, push, or email has occurred.

Remaining production gates are concrete: `/etc/capability-bench/lg3` and the authorized signer material are absent; there is no configured production source/template registry or production generator caller; source-grounded diversity across real families is not demonstrated; the positive custody test uses controlled evidence; the 32,760-query workload correctly holds at the fixed phase cap; full current cohort/census acceptance, state-by-state R22 traversal evidence, and the three authorized final implementation reviews remain outstanding. The current worktree is not DOD-complete.

### LG3 latest-tree verification and remaining DOD gates, 2026-12-25

On the latest tree, focused LG3 passed 96 tests in 73.80 seconds and full V13 passed 1,535 tests with 47 skipped in 225.29 seconds. Ruff check, Ruff format check, and `git diff --check` passed. Grade custody now enforces canonical raw operation order and binds each physical receipt signer to the authorized role named by its exact raw operation. Capacity admission requires positive limits for all three cold payload operations and commits the receipt limits, cold limits, and resulting byte/page reservations into its root.

The controlled admission inputs are still caller-provided and not bound to a production signed operation plan. The 150-ID rehearsal carries a preselected roster from 7a into 7b; it does not derive the 7b roster from confirmed 7a reuse hits. The task runner's prior successful Codex evidence remains the current agent-run result. A fresh attempt failed before task execution because local in-process app-server startup returned `Operation not permitted`; no old result was overwritten. The runner now writes generation inputs and an artifact manifest after successful runs, with a fresh output-directory command and generator-script hash.

DOD is still open. Missing items are the production source/template registry and caller, source-grounded diverse tasks across the real family cohort, fixed host authority and authorized signer material, persisted production grade packets and phase-8 raw evidence, a derived 7a-to-7b selection/capacity rehearsal, full cohort/census acceptance, and three authorized external reviews of the exact final tree. The internal code review results do not satisfy the external review gate. No commit, push, or email has been sent.

### Controlled agent-run repeat, 2026-12-25

The restricted-shell Codex app-server denial was resolved by running the already-approved local diagnostic in the host execution context. The advanced task completed in 42.62 seconds and the core task in 23.23 seconds. Both exited 0 and passed hidden behavior checks. Generation root remained `00d837a3453206540943062af0af495b1c5c376b9671aa775949523a654c443e`. Durable evidence is `results/full-application-rl/v13/local-generation-v3/diagnostics/controlled-agent-run-repeat-2026-12-25/`. Its manifest verifies all 11 retained output files and the generator script hash; generation inputs and the full generation record are retained. This resolves reproducibility for the controlled example only. It does not establish source-grounded task diversity, real-family yield, production trust, or empirical difficulty.

### Source-grounded task cohort checkpoint, 2026-12-25

Added `experiments/full_application_rl/v13/local_generation_v3/source_tasks.py` and `tools/lg3_real_source_tasks.py`. The builder reconstructs real upstream repairs from the approved pinned bare repositories: the starter is the exact fix tree with production blobs restored to the direct parent, and the reference is the complete fix tree. It verifies exact Git blob and mode provenance, then replays the repair to the exact fix tree. Task requests come from upstream change records and real changed tests. No behavior is generated from task templates.

The durable source cohort is `results/full-application-rl/v13/local-generation-v3/source-tasks/source-grounded-cohort-2026-12-25/`. It contains ten source trees from ten distinct projects: tomli, jmespath, click, markupsafe, packaging, iniconfig, h11, validators, colorama and cachetools. Replay rebuilt all ten from local Git and verified all 3,447 manifest entries. Diversity has ten distinct pinned revisions, historical fixes, starter roots, changed-test sets and production-path sets. Measured structural mix is six core tasks at 600 seconds and four advanced tasks at 1,200 seconds. Advanced is the current multi-production-file and multi-test-file proxy; it is not calibrated human difficulty. The ten changed-test clean-pass/starter-fail outcomes were observed in individual networkless Docker runs, but the raw logs were not retained, so the cohort's test gate must be rerun before formal admission.

A separate webcolors pilot used the local Codex CLI for 70 seconds and changed only `src/webcolors/_normalization.py`. Five direct public API rounding cases passed. The full project pytest run did not complete. The machine now has about 116 MiB free, Docker Desktop reports an I/O error for its image store, and `docker desktop restart` failed because it could not write its host log and could not enumerate processes. The local LG3 suite result is 86 passed and 12 failed at evidence-ledger free-space guards. Full V13 and all ten post-agent test runs remain blocked by this storage condition. This is an environment hold, not evidence that the source tasks passed agent grading.

Focused source-task and agent-runner tests pass 4/4. Ruff check, Ruff format check and `git diff --check` pass. Use `PYTHONPATH=. .venv/bin/python -B tools/lg3_real_source_tasks.py --replay-root results/full-application-rl/v13/local-generation-v3/source-tasks/source-grounded-cohort-2026-12-25` to verify source reconstruction and hashes. After host storage is repaired, rerun candidate clean/starter admission and the ten agent attempts; grade submissions in the networkless Docker sandbox. The full LG3/V13 DOD remains open, as do the existing trust, production evidence and external review gates. No commit, push or email has been sent.

### H scale probe and manual GitHub run, 2026-12-25

Added `tools/lg3_h_scale_probe.py`. It preserves each source's history lead order, applies the 100-candidate per-source cap, materializes task records from exact pinned Git trees, records structural rejections without refill, and reports source, fix, starter, test-path, production-path, complexity, prompt-size and time-budget diversity. It does not claim Docker admission or agent success.

The ten pinned projects expose 510 H candidates under the existing cap. The static probe built 498 task records from them; 12 candidates lacked a recognized changed test case and were rejected without replacement. At 100 requested candidates it built 95 tasks across all ten projects, with 95 distinct fixes and starter trees, 56 changed-production-path sets, 59 changed-test-path sets, 57 unique production paths and 68 unique test paths. At the full 510-candidate cap it built 498 tasks, with 169 production-path sets, 180 test-path sets, 100 unique production paths and 125 unique test paths. Path sharing grows with cohort size and is reported directly. The 510-candidate cap means this pinned H roster cannot produce 10,000 tasks in one generation pass.

The stricter advanced rule requires at least two changed production files, two changed test files and two changed test cases. The full static pool contains 59 advanced and 439 core candidates. This is measurable structural evidence, not calibrated difficulty. E2E clean-pass/starter-fail validation still has to admit the selected ten, and real-agent runs still have to measure task difficulty.

The first two GitHub runs reached Docker admission and exposed an environment gap: historical JMESPath tests import `ply` and `nose`, which the original offline image did not contain. All 14 scanned JMESPath candidates failed at clean-reference collection before starter testing. Added checksum-pinned `ply 3.11` and `nose 1.3.7` wheels to the isolated V12 test image. The third run then passed all ten source-family admissions and selected six core plus four advanced tasks. Its final artifact-copy step failed because the task writer placed the starter tree at the task directory root while the workflow expects `starter/`. This is being corrected and rerun; the Docker-backed clean-reference and starter-failure checks themselves passed.

Added `.github/workflows/generate-h-tasks.yml`. It runs the focused source-task checks, fetches and verifies all ten pinned full histories, records the scale probe, builds the networkless Docker test image, validates the generated ten-task cohort, shows `TASK_PREVIEW.md` in the Actions summary and uploads only task prompts, starters, diversity and scale reports. The private reconstruction cohort and candidate test evidence are not in the downloadable task artifact. The implementation is pushed on `feature/coding-rl-v1`. A manual dispatch attempt returned 404 because GitHub only exposes `workflow_dispatch` after the workflow is on the default branch. A branch-scoped push trigger has been added to run it on this feature branch without changing the default branch. That run is pending; its result decides whether the ten tasks pass their full historical acceptance suites. The host Docker store remains blocked by low disk space.

### H source-pool scale expansion, 2026-12-25

Supersedes the ten-source, 510-candidate measurements above for the scale probe. The fixed ten-family cohort and its placement remain unchanged. The separate H pool now has 51 verified pinned source projects and five retained source-reader exclusions. The 12,000-attempt probe reports the actual pool ceiling: 10,849 attempts, 10,384 reconstructed task records and 465 structural reconstruction rejections. The first 10,000 attempts reconstruct 9,560 tasks. At the full pool there are 10,384 distinct fix commits, 10,382 starter trees, 3,636 test-path sets and 3,836 production-path sets. It contains 803 advanced and 9,581 core tasks; core gets 600 seconds and advanced 1,200 seconds. Median changed tests per task are 30, median changed production files are 1, and median prompt length is 391 characters. This demonstrates more than 10,000 source-history task records, not 10,000 Docker-admitted or agent-run tasks.

The scan found four commits with unsafe paths in Jinja. H now retries only those affected history batches commit by commit, rejects the unsafe commits under the inherited rule, and continues scanning the rest of the project. A focused regression test covers this behavior. The scale summary uses exact bit-mask path-overlap counts and does not materialize quadratic pair details.

The focused CI command passes 28 tests with 10 expected skips. Ruff check, Ruff format check, workflow YAML parsing and `git diff --check` pass locally. The updated GitHub workflow has not yet completed on this exact tree. The fixed ten-task cohort still has earlier local admission and agent evidence, but its Docker acceptance gate and the broad LG3/V13 qualification gates remain separate from this H scale result.

### H V4 fixed-roster result, December 25, 2026

This supersedes the earlier difficulty claims. All ten fixed projects have a reproducible repair with identical test collection, a passing reference and a failed test body in a changed file on the starter. The nine core tasks have a 600-second limit. Packaging has a 1,200-second limit and requires Hypothesis and sortedcontainers for its property tests. Only Packaging passed advanced admission. Both h11 advanced starters failed test collection. The strict run retained 43 decisions and stopped three advanced projects short. More reruns of the same histories cannot close this gap. Preserve the fixed roster, failed registrations and rejected candidates.

The original ten projects have 8,772 commits, all within the scan windows. The local fixed-roster report contains 750 attempts, 13 structural rejections and 737 reconstructions. Only three meet the structural threshold, spanning two projects. The reports count 736 starter trees, 735 distinct production edits and 730 edit patterns after normalizing identifiers and literals. Five projects account for 86.4% of the records. Reproduce with the commands in `specs/008-production-repair/local-generation-v3/source-grounded-tasks/plan.md`. For the full research pool, run `tools/prepare_lg3_source_inputs.py --mode scale` first. Some optional public mirrors were released locally to recover disk space.

For the ten exact preview IDs, nine core agent runs passed on the first attempt. Median elapsed time was 66.73 seconds, with a range of 46.89 to 142.68 seconds. Packaging's first CLI process exited 101 after 301.17 seconds. The cause was not confirmed. A fresh run passed in 660.01 seconds. That is ten passing submissions across eleven attempts. Every passing submission preserved the selected reference passes and passed the independent checks, 21 cases in all. These new examples were authored separately using only the public prompts and starter context. Each control suite passed on the reference and failed on the starter. They are diagnostic probes, with no claims of sealed evaluation or authorized independent review. One successful advanced run cannot calibrate a tier. An extra core Packaging attempt belongs to an earlier preview and is excluded from these ten task IDs.

Under the ignored `results/full-application-rl/v13/local-generation-v3/source-tasks/` root, see `h-v4-fixed-01/report.json`, `h-v4-ceiling.json`, `h-v4-strict-04/generation_hold.json`, `h-v4-strict-04/candidate_attempts.json`, and `h-v4-diagnostic-summary/summary.json`. The local diagnostic manifest verified 1,849 files. The last full V13 run passed 1,552 tests with 47 skips in 256.70 seconds after earlier resource holds. Focused checks after the shortage-message change passed 34 with 10 skips. The broader LG3 production signing, formal evaluation, independent review and six-core, four-advanced gates remain open.

### Historical generation V5.1, December 26, 2026

Start with [results](../../specs/009-h-task-complexity/results.md) and [reproduction instructions](../../specs/009-h-task-complexity/plan.md). From a prepared checkout, `python -m tools.prepare_lg3_source_inputs --mode preview` followed by `python -m tools.lg3_h_v5 public-preview ./h-preview` creates the ten measured tasks. To inspect the post-study clarifications for h11, JMESPath and Packaging, use `python -m tools.lg3_h_v5 review-preview ./h-review`. Those public IDs have no scores. Every altered request requires a fresh edition and verification.

Under the ignored `results/full-application-rl/v13/local-generation-v3/h-v5/` root, retain `private`, `proof1`, `proof2`, `pilot`, `fair1`, `fair2`, `fair3`, `fairpilot`, `confirmation`, `pool1`, `pool2` and `screen1`. The accepted V5.1 controls are `fair1` and `fair3`. The unstable timing observation in `fair2` is inconclusive. Use `tools.lg3_h_report --audit` with these two accepted runs, the two fresh pool scans, `fairpilot` and `confirmation`. The revised pilot plan begins `85726f183250`. The report checks job and submission identities against local evidence. It cannot confer production approval.

The study completed 105 fresh draws across two pilot editions and one confirmation. SC-005 failed. Keep observed outcomes and closed slots intact. Repeating these same tasks until rates look favorable would bias the result. Future cohorts should target interactions that force choices between working algorithms, specify direct-call compatibility and verify those contracts independently before freezing the roster. The two native witnesses in Boltons and Pluggy are starting points for review only. The production roster, training, signing, external review, B, D and CI stay separate.

### Historical generation H6, December 26, 2026

The [task gallery](../../specs/010-h-difficulty/tasks-preview.md) and [measured results](../../specs/010-h-difficulty/results.md) describe the new development cohort. Keep prior results. From the repository root in the prepared environment run `python -m tools.prepare_lg3_source_inputs --mode h6` and `python -m tools.lg3_h_v6 public-preview ./h6-preview` to see all ten requests and restore each starter. The [plan](../../specs/010-h-difficulty/plan.md) covers the private workflow.

Under the ignored `results/full-application-rl/v13/local-generation-v3/h-v6/` root, preserve `private`, `review-a`, `review-b`, `review`, `check-d`, `check-e`, `pilot`, `functions`, `recovered`, `search`, `backlog`, the dependency studies and the working logs. The first three exploratory control directories include compressed receipts. They predate the final protocol or calibration. Only `check-d` and `check-e`, in that order, define the pilot. Plan ID prefix `a73c5a34aec8` binds the actual speed limit. The supplementary query results cannot enter any pilot denominator.

Use the delivery and registration stages in Pluggy and the clipping and union stages in Packaging as examples of controls that isolate real behavior. Resolution of a previously unstated contract can remove apparent difficulty. Do not remove those clarifications to make a task score lower. No advanced problem qualified for a confirmation group. Keep all slots closed. Future H work needs independently runnable, deeper historical contracts and declared project test environments. The LG3 production roster, signatures, review and training remain separate.

### H6 recovery and lock diagnostic | December 26, 2026

See the [runtime instructions](../../specs/010-h-difficulty/native-runtime.md) and [additional results](../../specs/010-h-difficulty/native-results.md). Preserve the ignored `h-v6/work/continuation` directory, including the two SQLite surveys, pinned wheels, wrapper plan and jobs, original discovery observations, source snapshots, repeat grades and aggregate logs. No original scores changed. The workspace currently uses the same frozen local route. Do not pool these five Filelock submissions with the original 50 attempts across ten tasks.

The first and second Filelock starter controls failed 24 and 25 cases. All five agents fixed the 24 consistent failures but broke a previously passing cancellation case. Future tickets for this kind of task must distinguish work already admitted by the backend from new work. Keep the clarified example separate from the measured request. The problem is now exposed. New calibrated claims require independent reviewed tasks and fresh runs. Run timed cache tests without concurrent container jobs to avoid inconclusive timing. The underlying thresholds remain unchanged.

### H6 contract boundaries | 2026-12-26

Keep the two [independent contract checks](../../specs/010-h-difficulty/contract-probes.md) in discovery. Preserve the original challenges and alternate implementations under `h-v6/work/continuation/contracts/private`. A passing rendering round trip can disguise incorrect parsed fields. The historic Click fix changes a previously working non-repeated option. Any later investigation must keep both upstream failures visible.

### Complete H6 whole-file survey | December 26, 2026

Use [remaining-files.md](../../specs/010-h-difficulty/remaining-files.md) to replay the 301-case queue. Keep the complete `h-v6/work/continuation` tree, including `remaining-files`, `efficiency-leads`, and both private inputs and diagnostic evidence under `contracts`. Use `contracts/1860/diagnostic-host` for attrs measurements. The sibling directory contains the zero-event start failures. Keep `contracts/9988/diagnostic` for SQLAlchemy. The summaries verify saved evidence without dispatching new agent draws. These cases were selected after discovery. Do not merge them into the original pilot.

The most serious remaining discovery limitation is the 275 unusable reference executions among 301 follow-ups. A previously captured collection error does not reliably distinguish missing project files, unavailable dependencies and incompatible plugins. Preserve the original dispositions during environment recovery. A later screen must check all intended case IDs actually ran. SQLAlchemy silently filtered module-level tests. Allow enough free space for temporary mirrors and at least 1,280 MiB after allocations for fixture execution. Use a separate time window for speed controls.

## 2026-12-26 | H7 isolated development study

Base `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d` on `feature/coding-rl-v1`. Start with the [spec](../../specs/011-h-multistage/spec.md), [evidence ledger](../../specs/011-h-multistage/results.md) and [runbook](../../specs/011-h-multistage/quickstart.md). Check the read-only `python -m tools.lg3_h7_panel progress` before any dispatch. Panel `9de7c694f6c3ed6ab596719362d99e493dbd4885ad263d6a1d99234eafa8752e` fixes 200 attempts, at most 405 stage processes and 810 grades. The authoritative private root is `results/full-application-rl/v13/local-generation-v3/h-v7/`. Avoid concurrent duplicate runners. Keep the previous smoke editions, rejected attempts, cache measurements, exact source pins and trial ledger. Do not retry an exposed draw or transform a development success into a production seat. Activation of the original V13 production benchmark still requires all independent safeguards.

All 211 H7 tests passed including local controls. The host had roughly 1.2 GiB free during verification. The inherited capacity-dependent tests passed using an isolated temporary filesystem, and the inherited workload measurements passed on targeted rerun. This is a development handoff only. No release authorization, publication or completion email is recorded here.

## 2026-12-26 | H7 final experiment disposition

Local work on `feature/coding-rl-v1` is based on `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d`. See [acceptance decisions and per-task measurements](../../specs/011-h-multistage/results.md), the [operating instructions](../../specs/011-h-multistage/quickstart.md) and [remaining tasks](../../specs/011-h-multistage/tasks.md). All primary and comparison positions are closed. Four interrupted reservations and eight withheld downstream stages remain part of the audit. The final check was a read-only checkpoint and full replay against the original report. No replacement or new confirmation work was dispatched.

The local agent solved all 96 valid primary attempts in a median 120.78 seconds. Both the 20% to 40% solve target and 480 to 900 second median requirement failed. The only two comparison misses were negative daylight-saving offsets on the same dateutil task. No correctness-preserving speed failure was observed. The corrected packaging pilot reached the time band on one task. Replication requires new families, and the current calibration cannot qualify. Do not overwrite historical controls, mix pilot and calibration, or recast a failed result as a release. No push, external review, production approval or completion message was made.

The verified full regression command in the runbook passed 2,055 tests and skipped 47 earlier artifact-dependent checks. All H7 source, tests and tools passed lint and formatting. Keep private SQLite databases, solver state, hidden references and grading material under the ignored results root.

### H8 discovery | 2026-12-26

At `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d` with local changes on `feature/coding-rl-v1`, use [Spec Kit 012](../../specs/012-h-feature-discovery/spec.md), [commands](../../specs/012-h-feature-discovery/quickstart.md), [results](../../specs/012-h-feature-discovery/results.md) and [the file map](../architecture/file_map.md#v13-h8-automatic-feature-discovery). The operational CLI is `tools.lg3_h8`. Preserve the ignored `results/full-application-rl/v13/local-generation-v3/h-v8/` directory including pins, wheels, studies, traces and transcripts. Earlier producer versions are replayable from the saved evidence. Do not mutate the old ledgers to match newer logic.

Inspect `development-02` for verified examples and `nested-01` position 2 for the one candidate at threshold. Use `stage-replay` with `boundary-01` to verify the reference sequence. Compare `screened-02` against both earlier studies with `overlap`. Every draft intersects existing work. No new independent trial follows from a rerun. The diagnostic `diagnostic-02` reuses an existing independent implementation. It validates a verifier change only.

The next evidence needed is a new supply of verifiable, non-overlapping features and independent real workloads. The live path covers documented whole features. Independent staged admission, timing qualification, pilot and scored dispatch remain incomplete. Require eight fresh whole-feature pairs and two performance pairs before the 60 development attempts. No H8 solver attempt, scored release, completion email or external upload took place.

### H9 pilot handoff | 2026-12-27

Spec Kit selects [013](../../specs/013-h-feature-pilot/spec.md). Read the [observations and failed gates](../../specs/013-h-feature-pilot/results.md), [sprint backlog](../../specs/013-h-feature-pilot/tasks.md) and [runbook](../../specs/013-h-feature-pilot/quickstart.md). Use `.venv/bin/python -m tools.lg3_h9 report --edition all-01` for the retained local construction results. Keep the pinned histories, source archive, H7/H8 exposures and all editions. Do not pool diagnostic rows with the development run. The twelve reserved families stay closed.

The pilot produced 0 eligible starters from 542 unexposed changes. Replay matched all construction results with zero dispatches. In newly named test functions the compiler mapped three distinct obligations for zero changes. The current implementation depends on upstream tests already exposing documented, independently testable behavior and a combined effect. Fixing only missing packages would leave at most one of six executions with a proposed control plan. No prompts were released to trial agents. No task met the difficulty or diversity gate.

A next design should first demonstrate one automatically reconstructed development example with separate private checks for each public requirement and their interaction. Preserve the original regression suite and prove a partial repair fails for the intended behavior. New inputs, runtime or policy require a fresh edition. The recorded edition was deliberately offline with no live budget or reviewers. A future live edition needs its own runtime verification, independent reviewers and dispatch allocation. H9 cannot grant H8 release approval.

### H10 handoff | 2026-12-27

Spec Kit now selects [014](../../specs/014-h-generated-checks/spec.md). Start with the [results](../../specs/014-h-generated-checks/results.md), [open tasks](../../specs/014-h-generated-checks/tasks.md) and [commands](../../specs/014-h-generated-checks/quickstart.md). Keep the H9 `all-01` ledger, mirrors, H10 `_requests`, earlier editions and final `practice-03` and `dev-02` ledgers. Only `.venv/bin/python -m tools.lg3_h10 inspect --edition practice-03` may preview the excluded ticket. Do not disclose the pending development draft.

One of 541 development changes passed the interaction checks. The eight initial plans allow at most six distinct tasks. Removing linked PR and issue text reduced the proposal count from eight to seven. The extra plan failed native tests. A separate local experiment on 11,502 earlier exclusions yielded room for at most three more under the tested rules. No live trial or completion email. Review the source strategy with Rohan before starting another design. Keep all exposure, independent review, blind build, selection and grading requirements intact.

### H11 empirical diagnostic | 2026-12-27

Use the [runbook](../../specs/015-h-empirical-actions/quickstart.md) and [evidence](../../specs/015-h-empirical-actions/results.md). Preserve the SQLite database under the ignored `results/full-application-rl/v13/local-generation-v3/h-v11/` directory. Retain every disposition, including the incomplete follow-up scan and the original Click outage. Use `replay --recover --edition click-01` to inspect the independent replacement grades on the same unchanged submissions. `click-02` is the revised request. Never pool those samples. The new verifier screen applies prospectively.

The pilot's paid protocol ended at $16.652804 in combined cost and holds. No further inference is scheduled. Deployment needs a reviewed revision with the workflow and a separately authorized hosted secret. The current proof is local. Keep the private development sources out of public artifacts and preserve the distinction between observed raw failures and fair tasks.
### H12 checkpoint | 2026-12-27

Read [H12 results](../../specs/016-h-history-chains/results.md) and [run instructions](../../specs/016-h-history-chains/quickstart.md). Use the original h-v11 SQLite ledger with the recorded hosted debit. Cumulative exposure was $21.758642. Docker Desktop was stopped after grading under disk pressure. Restore capacity before a new batch. Preserve original and recovery results. The developer follow-up signal produced valid early failures but all corrected tasks were solved. Do not qualify the underspecified 3/6 as difficult.

### H13 phase 1 checkpoint | 2026-12-28

Use the [operator guide](../../specs/017-h-grading-reliability/quickstart.md) before interpreting any H11 or H12 result. The raw job can diagnose misses. Only a pinned H13 review can issue scores. `audit` requires no Docker or API. `check` runs the additional controls in the existing sandbox. `score` validates those pairs and the original ledger offline. A missing or disputed rule invalidates the entire group.

The [review](../../specs/017-h-grading-reliability/results.md) caught five known request or verifier defects. Three separate blind solvers passed and five deliberately wrong variants failed as expected. The original paid ledger is unchanged. The 13 archived attempts for the three approved tasks all passed. No new difficult-task claim follows. Maintain the private evidence and a separately trusted digest for future use. H14, paid work and publication are outside this checkpoint.

### H14 checkpoint | 2026-12-28

For continuation on another machine, start with the [H14 PC handoff](../../specs/018-h-dependent-history/HANDOFF.md). It covers the later Cachetools and Packaging proofs, the interrupted agent study, and the private evidence needed to resume.

The runner and score controls are tested. Real candidate supply blocks the pilot. The bounded ranked search and compact-history search did not produce a task eligible for independent review. Preserve all candidate failures and avoid reporting a collection error as a model miss. The [operator guide](../../specs/018-h-dependent-history/quickstart.md) documents generation, preparation, review, freeze and replay. No new model calls. The shared ledger has $3.241358 available under the existing ceiling.
