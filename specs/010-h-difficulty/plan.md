# Implementation plan | Historical task difficulty

**Branch** `feature/coding-rl-v1` | **Date** 2026-12-26 | [Specification](spec.md) | [Tasks](tasks.md)

## Summary

Reuse the V5.1 behavior proof, solver isolation, SQLite dispatch and evidence replay. Add a versioned study definition to select a new historical roster without mutating the old roster. The prior study remains reproducible. Test compatibility corrections separately from any difficulty claim.

```text
Frozen 51-project index -> reconstruct -> native test probes -> partial repair checks
       independently written checks + alternative + reviewed ticket -> edition
       two separate control runs -> replay -> ten-family manifest
       five fresh runs per seat -> confirm every screened advanced seat -> report
       retired query clarification -> separate five-run diagnostic
```

## Technical context and constitution

Use existing Python 3.12, Git object readers, V12 offline Docker, SQLite and pytest. The prior LG3 source and authority rules apply under ADR-017, 029 and 030. The older V2 constitution concerns a different milestone. No added package, assessment data, paid provider, production roster change or new authority. Keep raw evidence under the ignored `results/full-application-rl/v13/local-generation-v3/h-v6/` directory. Expose the solver view and aggregate evidence only.

## Implementation order

1. Recover the original ordered profiles by checking their row and stream digests. Count every attempted change. Probe additional real changes in the mounted histories before allocating a fresh development roster. An unchanged source tree has to fail an upstream test body after its reference passes. Preserve unsuccessful searches separately.
2. Reproduce the three interface problems. Recheck the public contract against direct calls. Exercise the retired JMESPath constructor clarification separately. Carry the HTTP and range clarifications forward. The query diagnostic cannot score a pilot seat.
3. Add a new core repair that distinguishes required network prefixes from aligned host bits. For an advanced plugin task, separate registration from default resolution and require both when a registered plugin actually receives its arguments. Test the range policy at creation and again after combining ranges. Keep real tree overlays and isolated stages. Only the inherited R22 classifier awards a tier.
4. Stress the cache with legal changes in frequency and order. Calibrate on real fast, alternative and slow implementations before dispatch. Require behavioral equivalence and repeated timing separation. A noisy run stays inconclusive.
5. Freeze different prompt, workload or grading inputs into separate identities. Reuse the same admission checks, solver model request and time limits. Require fresh attempts and containers. Read the raw receipts back before exporting results.
6. Publish the task views, the development status of all six criteria and counts including rejected profiles, partials, missing trials and performance failures. Do not count control runs, training examples or diagnostic repeats as independent solves.

## Complexity and risks

For N profile rows, a sequential pass takes linear time in serialized bytes plus O(N log N) for canonical sorting. Index lookups use linear space. Reading an individual historical snapshot also requires the repository walk, blob extraction and overlay comparison. For u units, each reviewed task requires 2^u masks with u at most three, an independent implementation, a shortcut and an optional slow implementation. Store one receipt per physical execution. Docker startup and test runtime dominate. A full study has 50 pilot slots and at most 20 confirmation slots. Each failure needs a second grading run. The separate query diagnostic has five slots. Local agent availability, timing variation, previously exposed families and unsupported upstream dependencies limit inference. Budget expiry and process failure are separate outcomes.

## Verification

Run the focused H tests, the V13 suite, Ruff lint and format checks, and whitespace checks. Test duplicate draws, incorrect public hashes, missing controls, false success, incompatible restart and incomplete coverage. Compare the old report to its recorded edition IDs after sharing the runner. See [results](results.md) for measured coverage and commands.

### Extension to US3 before inspecting the function-level outcomes

The multi-file screen accepts two or three changed Python files, four or more changed test cases, four or more affected functions and evidence of iteration. Keep the first two distinct nominations per eligible origin in original index order. Enumerate every file subset on viable pairs of trees. Only credit an isolated test that fails exactly on the masks where that unit is absent. A joint example fails on every incomplete mask. This nominates a candidate for independent review.

A complementary search handles the single-file majority. Require two or three changed functions, two changed test cases and a possible call between the changed functions. Recover whole function definitions from source including decorators. Apply each subset in reverse offset order, parse it, and verify that all changes together reproduce every byte of the repair. Exclude unrelated edits. Test the first exact split per locally available project and retain the other static results. The local mirror boundary, preserved order and explicit exclusions make coverage visible. Neither search changes a trial slot.

### Fixed study and evidence paths

The ten decisions use [these public requests](tasks-preview.md). This is a new development cohort. It uses eight earlier starters plus a real Pluggy repair and a new validators repair. The previous trial, its edits and the production roster are unchanged. Every score comes from a new workspace. Unchanged starters cannot count twice toward source diversity.

The three clarified tickets have separate evidence. The role of the query argument is tested by `tools.lg3_h_review` outside the pilot. The HTTP and Packaging contracts include the clarification text in the measured pilot. The two accepted validation directories must be in the same order throughout. The first sets the relative speed budget before solving. A task binds that calibration receipt to the exact edition at dispatch. The second must independently separate both efficient programs from the scan and the lazy heap. The second calibration never changes the first budget.

```sh
export PYTHONPATH=.
ROOT=results/full-application-rl/v13/local-generation-v3
OLD="$ROOT/h-v5"
H="$ROOT/h-v6"
python -m tools.prepare_lg3_source_inputs --mode h6
python -m tools.lg3_h_v6 public-preview ./h6-preview
```

Only the public commands above work from a clean prepared checkout. These private commands describe a fresh study in a new evidence directory. The two profile databases are from [the 51-project replay](../009-h-task-complexity/plan.md#reproduction). A fresh study needs the frozen image, original test wheels, private bundles and the authenticated CLI. Each task uses `private/<task ID>/blind.py` and the matching `alternative/` files. The indexed heap file is pinned at `$H/private/<cache task ID>/alternative/src/cachetools/__init__.py`. Never run new draws in place of an existing study.

```sh
python -m tools.lg3_h_review "$OLD/private" "$H"
python -m tools.lg3_h_v6 validate "$H/private" "$H/check-d" --workers 3
python -m tools.lg3_h_v6 validate "$H/private" "$H/check-e" --workers 3
python -m tools.lg3_h_v6 freeze "$H/private" "$H/plan.json" --first "$H/check-d" --second "$H/check-e"
python -m tools.lg3_h_v6 pilot "$H/private" "$H/pilot" --first "$H/check-d" --second "$H/check-e" --workers 6
```

A complete pilot with a qualifying advanced group requires `python -m tools.lg3_h_v6 confirmation "$H/private" "$H/confirmation" --first "$H/check-d" --second "$H/check-e" --pilot "$H/pilot/summary.json" --workers 6`. If there are no qualifying groups the confirmation command refuses dispatch. When a confirmation exists add `--confirmation "$H/confirmation"` to the following report.

```sh
python -m tools.lg3_h_report --study v6 --audit --review-private "$OLD/private" \
  --private "$H/private" --first "$H/check-d" --second "$H/check-e" \
  --pool "$OLD/pool1" --replay "$OLD/pool2" --pilot "$H/pilot"
```

### Larger discovery runs

```sh
python -m tools.lg3_h_interactions "$OLD/pool1" "$H/search" --fetch-missing --per-project 2 --workers 2
python -m tools.lg3_h_functions "$OLD/pool1" "$H/functions"
python -m tools.lg3_h_recover "$OLD/pool1" "$H/functions" "$H/recovered" --workers 3
```

The last command covers exactly the missing mirrors recorded by the single-file search. It uses temporary project histories, verifies the original index binding and never changes earlier nominations. Both searches persist SQLite receipts and support restart. A completed project cannot free a seat or create a pilot candidate automatically.

Whole-function extraction parses before and after definitions with decorators and line ranges. Each of at most eight overlays is checked for valid syntax and the complete overlay must equal the actual upstream code, including whitespace. For a source of B bytes, U edited definitions and T test cases the overlay and failure analysis cost O(2^U × (B + U × T)) plus the actual test execution and Git operations. U is bounded at three. Discovery may miss real fixes that also introduce helpers, imports or other unrelated edits. Those rejections remain visible.

### Additional discovery after the pilot

The pilot left the difficulty criterion open. The original single-file search tested the first exact split per project. For the local follow-up, freeze the remaining 29 exact splits from the original local database as a separate queue, before running any of them. Include every project with a remaining exact split. Recompute each edit and verify its variant hashes, run the same native checks and keep every outcome in index order. These are additional diagnostics only. No earlier slot, nomination, selection or count changes. The recovery database remains a separate survey of projects outside this local boundary.

```sh
python -m tools.lg3_h_backlog "$OLD/pool1" "$H/functions" "$H/backlog" --workers 2
```

### Supplemental project dependencies

The first 34 local reference collection errors from the two capped searches were reproduced in separate offline containers. Several repeat across the same project. This diagnostic tests the registered pure Python test dependencies for attrs, build, pytest-xdist, Packaging, hyper-h2, httpcore, dateutil and webcolors. Include every reference collection or execution failure in these projects from the local whole-file, single-file and backlog surveys. A version-specific generated module, missing source file or unrecognised dependency cannot be guessed. A wheel has to match an explicit hash before the runner sees it. Preserve the full tests, immutable sources and the same masks for each repair.

Use `python -m tools.lg3_h_environment "$OLD/pool1" "$H" "$H/dependency-study" --fetch` in a fresh output directory. Omit `--fetch` on a repeat with a populated wheel cache. This is a separate diagnostic and may only nominate a repair for independent review. It cannot alter the original grading environment or historical results.

The capped function search uses the set of existing mirrors at its start. A fresh checkout prepared with only the ten pilot projects can produce a different local and temporary partition. Preserve the original databases to replay this survey. The combined static search covers all 43 nominated origins. The follow-up deliberately covers only exact splits in the original local partition.

### Complete the exact split census

The two capped passes identified 100 exact splits. The local follow-up left 42 unchecked in 12 temporarily mounted projects. Test all 42 in a separate pass using the original V12 dependencies, before considering any further change to these studies. Require a complete recovery record, preserve all failed first probes and compare the original source hashes for each variant. The combined coverage can only count each of the 100 once. Use `python -m tools.lg3_h_remaining "$OLD/pool1" "$H" --workers 3` after the capped and local passes.
