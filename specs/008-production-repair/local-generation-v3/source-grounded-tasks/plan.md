# Source-grounded task generation plan

## Scope and existing evidence

The final LG3 cohort still uses the fixed ten approved family seats from the V13 `OPEN` roster. H scale measurement has a separate catalog of pinned, licensed source projects and their full local Git histories under `results/full-application-rl/v13/local-generation-v1/inputs`. The expanded catalog adds projects from the Django, HTTP, PyPA, pytest, web, documentation, type-checking, and SQLAlchemy ecosystems. Fifty-one candidate projects currently pass source, pin, ancestry, and license verification. Five additional registrations remain in the catalog as exclusions because the inherited source reader rejects Git submodules or symlinks. Extra candidate projects only increase the H measurement pool; they do not become family seats or change final cohort placement.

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
3. Preserve candidate order and identifiers. H scans allow up to eight changed production files. The inherited V13 discovery path retains its three-file default. Check up to 16 broad and 32 other candidates per project. V4 requires three changed production files, two changed test files, ten new or modified test functions and 8,192 bytes of production edits. Cancel identical lines inside each file, even when moved. Count the remaining added and removed lines including their terminators. Compare syntax trees by class and function name, ignoring source positions. A fixture-only edit can expose a regression but contributes no changed test functions.
4. Build each task contract from the project and candidate records: origin, pinned revision and tree, parent/fix IDs, production roots, exact changed upstream test paths, source-derived task request, and byte hashes. The request uses the upstream change description and a fixed submission instruction. It does not create behavior by filling templates, parameter grids, synthetic packages, or substituted code.
5. Bind core tasks to 600 seconds and advanced tasks to 1,200 seconds. Do not relabel tasks to force a mix. If ten source families cannot support the planned balance after test admission, report the exact shortage.
6. Run the upstream tests and the registered suite files present at the historical revision on both trees. Record missing registered paths. Require identical test collection and at least one test body in a changed test file to fail on the starter and pass on the clean fix. Collection errors alone never suffice. Use a standard-library shim for Colorama's historical mock import. Only Packaging property tests need the extra checksum-pinned Hypothesis and sortedcontainers wheels. Fetch these before entering the offline test runner.
7. Render each selected workspace from retained source bytes in a fresh isolated directory. Run Codex with the task tier budget. Reject test edits and added or removed project files. Run the same source tests on the returned tree. The current slice does not call these public source tests hidden checks and does not create production reviewer authority.
8. Replay task construction and compute diversity from source records, actual tree bytes, changed tests and production paths, test cases, and outcomes. Keep prompt wording and template counts out of the diversity numerator. Keep the one-task-per-source constraint explicit; ten source projects do not demonstrate within-project scaling.

## Scale and agent evidence

The scale probe interleaves history-derived candidates across the pinned source projects in stable source order. It reports requested candidate attempts separately from source-backed tasks reconstructed by `build_history_task`; rejected candidates are retained in the attempt count and never silently replaced. History windows remain capped at 5,000 commits per project and source roots retain the inherited reader's 256 MiB limit. A source containing an unsafe path no longer aborts unrelated commits: H retries that batch commit by commit, skips only commits that violate the existing path rule, and records the skip count by source. The probe uses bounded bit-mask aggregation for exact shared-path pair counts rather than storing a quadratic pair list.

The earlier V3 scale run reconstructed 10,384 task records from 10,849 attempts across 51 projects. It retained 465 rejections. The first 10,000 attempts yielded 9,560 records. The full scan found 10,384 distinct fixes, 10,382 starter trees, 3,636 test-path sets and 3,836 production-path sets. The earlier counts of 803 advanced records and 30 median changed tests are withdrawn. The old counters included unchanged contents of touched files. Use the V4 report for difficulty and test counts.

The workflow provides two independent diagnostics. Preview verifies the ten fixed projects, both test runs and source replay, then publishes prompts, starter trees and provenance. Scale interleaves all projects, reports full and prefix counts and writes a JSONL index with original rejection positions. Raw fixes, submissions and private evidence stay out of downloads. The local strict CLI continues to require exactly six core and four advanced projects. Public previews cannot dispatch agents.

The earlier ten saved submissions were retested in Docker. Their selected reference suites passed 8,838 tests with 15 skipped. Their starters failed 77 tests. The submissions matched the reference passes. Those were regrades of old attempts. The previous timing comparison is invalid for V4 because none of the four old advanced tasks met the corrected size requirement.

## Complexity and resource bounds

With W workers, memory holds at most W concurrent source scans, their current task trees and the retained index. The source reader caps each tree at 256 MiB. Tree verification and hashing scale with total bytes materialized across candidate snapshots. Test parsing and line counting are linear in touched source bytes. Aligning changed hunks with SequenceMatcher can take quadratic time on repetitive files. The probe trims common edges first. For N tasks, shared-path bit sets use up to N bits per path. Intersections count matching pairs without constructing a list of every pair. Worker results are consumed in catalog order. Slow large histories dominate full-scan latency.

## Alternatives

- **Keep finite templates:** rejected because task behavior remains authored independently of the real source and historical change.
- **Generate prompts from names alone:** rejected because project names and paths do not prove that the task's tests expose a real defect.
- **Use arbitrary commits without test changes:** rejected because a task needs a source-grounded executable failure signal.
- **Use all source projects without an exact restoration proof:** rejected because a mismatched historical source can create a task that does not correspond to its real repair.

## Verification commands

Run from the repository root with `PYTHONPATH=.` in the project's Python environment. Use a fresh path for each run. The fixed-roster check works without Docker.

```sh
python tools/prepare_lg3_source_inputs.py --mode preview
python tools/lg3_h_scale_probe.py --fixed-roster --index h-attempts.jsonl > h-report.json
python -c "from experiments.full_application_rl.v12.sources import deps; deps(fetch=True, property_tests=True)"
python tools/lg3_real_source_tasks.py --preview --skip-agents --output-root h-preview
python tools/lg3_real_source_tasks.py --replay-root h-preview
python tools/lg3_real_source_tasks.py --skip-agents --output-root h-strict
```

Read `advanced_seat_screen` first. A project with two eligible fixes can occupy at most one advanced seat. The current ten pinned histories contain 8,772 commits. Of 829 potential changes, 750 entered reconstruction, 13 were rejected and 737 records were built. The three structurally advanced changes come from Packaging and h11. The Packaging starter fails 34 test bodies and its clean reference passes 5,618 selected tests. Both h11 starters fail during collection. The strict cohort is short by three advanced projects.

The static pool includes 736 distinct starter trees, 735 distinct production edits and 730 normalized edit shapes. Production paths form 209 sets and test paths form 210. The median change modifies one test function. Packaging supplies 30.7% of records and the largest five projects supply 86.4%. No claim of independent skills follows from these figures. To reproduce the wider research scan, prepare with `--mode scale` and run the scale tool without `--fixed-roster`. This fetches additional public mirrors on demand.

Use the focused source-task tests, then the full LG3 and V13 suites. Run Ruff and format checks on changed Python files. Run source package build/replay and clean-pass/starter-fail checks on the selected source tasks. Run local agent diagnostics only on packages that pass those checks. Retain a new evidence directory under `results/full-application-rl/v13/local-generation-v3/source-tasks/` with manifest hashes. Never overwrite earlier diagnostics.
