# Source-grounded task generation plan

## Scope and existing evidence

Use the approved V13 `OPEN` source roster and its local bare Git repositories under `results/full-application-rl/v13/local-generation-v1/inputs`. The pinned intake record contains eleven real projects: tomli, jmespath, click, markupsafe, packaging, iniconfig, h11, validators, colorama, cachetools, and webcolors. The existing history scanner finds and verifies real single-parent repair commits. A read-only pilot traversed all eleven histories and found restorable source-backed candidates in every project, from 12 for iniconfig to 223 for packaging. This establishes candidate availability, not task quality or agent success.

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
3. Select candidates deterministically from restorable history rows and run one task per source family. Preserve rejected rows and reasons. Advanced requires at least two changed production files, two changed test files, and two changed test cases. This is a stronger structural bar, but still a proxy until real-agent solve time and outcomes calibrate difficulty.
4. Build each task contract from the project and candidate records: origin, pinned revision and tree, parent/fix IDs, production roots, exact changed upstream test paths, source-derived task request, and byte hashes. The request uses the upstream change description and a fixed submission instruction. It does not create behavior by filling templates, parameter grids, synthetic packages, or substituted code.
5. Bind core tasks to 600 seconds and advanced tasks to 1,200 seconds. Do not relabel tasks to force a mix. If ten source families cannot support the planned balance after test admission, report the exact shortage.
6. Run the clean fix and defective starter against the changed upstream tests and the registered suite files present in that historical source snapshot before admitting a task. Record any pinned suite paths absent from the historical tree. Give each project its source package import roots. A narrowly scoped standard-library compatibility shim is recorded for colorama's legacy `mock` test import. Dependency, storage, and environment failures are infrastructure holds, never task failures or passing evidence.
7. Render each selected workspace from retained source bytes in a fresh isolated directory. Run Codex with the task tier budget. Reject test edits and added or removed project files. Run the same source tests on the returned tree. The current slice does not call these public source tests hidden checks and does not create production reviewer authority.
8. Replay task construction and compute diversity from source records, actual tree bytes, changed tests and production paths, test cases, and outcomes. Keep prompt wording and template counts out of the diversity numerator. Keep the one-task-per-source constraint explicit; ten source projects do not demonstrate within-project scaling.

## Complexity and resource bounds

Let `C` be commits scanned, `F` total source files, `B` total source bytes, `T` selected tasks, and `P` total bytes in the task packages. History discovery is bounded by the existing 5,000-commit window per source; parsing and restoring are linear in the scanned commit diffs plus the selected trees. Task package size is `O(P)` and memory is bounded by one source tree plus one candidate workspace at a time. Agent runs are sequential so the exact time and memory cost can be measured per task. The source reader retains its existing 256 MiB tree cap and bounded Git object reads. Stop before workspace creation if a source record exceeds those existing limits.

## Alternatives

- **Keep finite templates:** rejected because task behavior remains authored independently of the real source and historical change.
- **Generate prompts from names alone:** rejected because project names and paths do not prove that the task's tests expose a real defect.
- **Use arbitrary commits without test changes:** rejected because a task needs a source-grounded executable failure signal.
- **Use all source projects without an exact restoration proof:** rejected because a mismatched historical source can create a task that does not correspond to its real repair.

## Verification commands

Use the focused source-task tests, then the full LG3 and V13 suites. Run Ruff and format checks on changed Python files. Run source package build/replay and clean-pass/starter-fail checks on the selected source tasks. Run local agent diagnostics only on packages that pass those checks. Retain a new evidence directory under `results/full-application-rl/v13/local-generation-v3/source-tasks/` with manifest hashes. Never overwrite earlier diagnostics.
