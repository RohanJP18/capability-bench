# Source-grounded task generation plan

## Scope and existing evidence

The final LG3 cohort still uses the fixed ten approved family seats from the V13 `OPEN` roster. H scale measurement has a separate catalog of pinned, licensed source projects and their full local Git histories under `results/full-application-rl/v13/local-generation-v1/inputs`. The expanded catalog adds projects from the Django, HTTP, PyPA, pytest, web, documentation, type-checking, and SQLAlchemy ecosystems. Fifty candidate projects currently pass source, pin, ancestry, and license verification. Five additional registrations remain in the catalog as exclusions because the inherited source reader rejects Git submodules or symlinks. Extra candidate projects only increase the H measurement pool; they do not become family seats or change final cohort placement.

The Spec Kit feature CLI is not installed in this checkout. Keep the standard Spec Kit feature artifacts (`spec.md`, `plan.md`, `tasks.md`) here and follow their status, requirement, design, and verification structure. Do not install a project-wide tool or change `.specify/memory/constitution.md`, whose scope is Coding RL V2.

## Data flow

```text
approved pinned source record
        |
real Git ancestry and commit diff
        |
real production and test change pair
        |
fix commit tree, with production blobs restored to parent
        |
source project workspace + real test command + grounded task request
        |
clean-pass / starter-fail checks
        |
local coding agent -> real project tests -> independent hidden checks
        |
source and behavior diversity report
```

## Design

1. Reuse the existing `local_generation.sources` reader, `generators.history_leads`, and `generators.restore` as the source-history authority. Do not add another Git parser or synthesize candidate code.
2. For each eligible source, load the exact fix tree from the pinned bare repository. For each real production edit, replace the fix blob with its exact parent blob and parent mode. Keep test edits from the fix commit. Recompute the expected fix tree by reapplying all edits and require an exact match.
3. Select candidates deterministically from restorable history rows and run one task per source family. Preserve rejected rows and reasons. H scans allow up to eight changed production files; inherited V13 history discovery retains its three-file default. Advanced requires at least three changed production files, two changed test files, ten changed test cases, and 8 KiB of production edits. The E2E scan considers up to 16 candidates meeting the broad advanced shape and 32 core candidates per source, because the packaging history showed its known clean repair at core rank 25. Ten fresh Codex diagnostics on the stronger cohort all exited successfully without timing out. Advanced median solve time was 75.1 seconds versus 61.9 seconds for core. This supports a modest separation, not a claim that advanced tasks take many minutes.
4. Build each task contract from the project and candidate records: origin, pinned revision and tree, parent/fix IDs, production roots, exact changed upstream test paths, source-derived task request, and byte hashes. The request uses the upstream change description and a fixed submission instruction. It does not create behavior by filling templates, parameter grids, synthetic packages, or substituted code.
5. Bind core tasks to 600 seconds and advanced tasks to 1,200 seconds. Do not relabel tasks to force a mix. If ten source families cannot support the planned balance after test admission, report the exact shortage.
6. Run the clean fix and defective starter against the changed upstream tests and the registered suite files present in that historical source snapshot before admitting a task. Record any pinned suite paths absent from the historical tree. Give each project its source package import roots. A narrowly scoped standard-library compatibility shim is recorded for colorama's legacy `mock` test import. Dependency, storage, and environment failures are infrastructure holds, never task failures or passing evidence.
7. Render each selected workspace from retained source bytes in a fresh isolated directory. Run Codex with the task tier budget. Reject test edits and added or removed project files. Run the same source tests on the returned tree. The current slice does not call these public source tests hidden checks and does not create production reviewer authority.
8. Replay task construction and compute diversity from source records, actual tree bytes, changed tests and production paths, test cases, and outcomes. Keep prompt wording and template counts out of the diversity numerator. Keep the one-task-per-source constraint explicit; ten source projects do not demonstrate within-project scaling.

## Scale and agent evidence

The scale probe interleaves history-derived candidates across the pinned source projects in stable source order. It reports requested candidate attempts separately from source-backed tasks reconstructed by `build_history_task`; rejected candidates are retained in the attempt count and never silently replaced. History windows remain capped at 5,000 commits per project and source roots retain the inherited reader's 256 MiB limit. A source containing an unsafe path no longer aborts unrelated commits: H retries that batch commit by commit, skips only commits that violate the existing path rule, and records the skip count by source. The probe uses bounded bit-mask aggregation for exact shared-path pair counts rather than storing a quadratic pair list.

The final verified pool contains 10,849 candidate attempts and 10,384 reconstructed task records across 51 projects. At the 10,000-attempt prefix, 9,560 tasks reconstruct, including 737 advanced and 8,823 core tasks. At the full available pool, 10,384 tasks reconstruct, including 803 advanced and 9,581 core tasks. That full pool has 10,384 distinct fix commits, 10,382 distinct starter trees, 3,636 test-path sets and 3,836 production-path sets. Median changed test cases are 30, median production files changed are 1, and median prompt length is 391 characters. The four unsafe-path commits found in Jinja were rejected individually while safe commits continued. Five other project registrations remain recorded as source-reader exclusions. These are candidate-construction measurements, not Docker admissions or agent runs.

The manually triggered GitHub Actions workflow prints the requested 10k and 12k candidate-attempt points separately from its fixed ten-family admission and uploads the preview, task workspaces, source and scale reports, and provenance. Requesting 12,000 attempts reports the actual 10,849-attempt pool ceiling rather than pretending the request was fulfilled. The final ten-family cohort remains ten admitted tasks with six core and four advanced tasks; its earlier local Codex diagnostic cohort had ten successful exits and no timeouts, with a 61.9-second median for core and 75.1 seconds for advanced. Those agent times do not establish that tasks consume their 600/1,200-second budgets.

All ten agents returned code changes only in allowed production files after known generated build artifacts were removed. Six agents reported complete passing suites (tomli, JMESPath, Click, iniconfig, h11, and cachetools); MarkupSafe also passed its available suite with skips. Packaging's task tests passed, while full discovery lacked optional dependencies. Validators' requested changed test files passed, while 34 unrelated full-suite failures remained due optional dependencies and Python-version-specific error text. Colorama's requested task tests passed, while two platform-dependent tests and a pytest reporting error blocked a full-suite result. These are diagnostic agent results, not formal benchmark qualification. They show different projects and repairs, but ten tasks do not establish long-run agent-outcome diversity.

## Complexity and resource bounds

Let `C` be commits scanned, `F` total source files, `B` total source bytes, `T` selected tasks, and `P` total bytes in the task packages. History discovery is bounded by the existing 5,000-commit window per source; parsing and restoring are linear in the scanned commit diffs plus the selected trees. Task package size is `O(P)` and memory is bounded by one source tree plus one candidate workspace at a time. Agent runs are sequential so the exact time and memory cost can be measured per task. The source reader retains its existing 256 MiB tree cap and bounded Git object reads. Stop before workspace creation if a source record exceeds those existing limits.

## Alternatives

- **Keep finite templates:** rejected because task behavior remains authored independently of the real source and historical change.
- **Generate prompts from names alone:** rejected because project names and paths do not prove that the task's tests expose a real defect.
- **Use arbitrary commits without test changes:** rejected because a task needs a source-grounded executable failure signal.
- **Use all source projects without an exact restoration proof:** rejected because a mismatched historical source can create a task that does not correspond to its real repair.

## Verification commands

Use the focused source-task tests, then the full LG3 and V13 suites. Run Ruff and format checks on changed Python files. Run source package build/replay and clean-pass/starter-fail checks on the selected source tasks. Run local agent diagnostics only on packages that pass those checks. Retain a new evidence directory under `results/full-application-rl/v13/local-generation-v3/source-tasks/` with manifest hashes. Never overwrite earlier diagnostics.
