# H6 follow-up | Make the historical test environments reproducible

## Goal and decision rule

Continue US3 and FR-103 with the same [success criteria](spec.md#success-criteria). The first H6 study showed that most known fixes could not exercise the full interaction test. The public pilot and all its decisions remain frozen. The immediate goal is to recover real defects on fresh histories with unchanged upstream tests.

## Before running the full screen

1. Reproduce the original collection problems in V12 with the existing inputs. On the same project histories check whether upstream build outputs, test dependencies and explicitly declared pytest plugins recover the reference. Never manufacture a version, fetch code based on a failed import, weaken an assertion, change a test, treat a collection error as a defect, or expose protected evidence.
2. Run a new discovery screen across all distinct multi-file nominations for Filelock, HTTPcore and hyper-h2. These three have a working reference in the initial environment checks, multiple historical files and state transitions or asynchronous behavior. They are a purposive development sample. Preserve the earlier capped screen. Reuse its static filters and duplicate checks, in original index order, with all 34 qualifying changes from these origins. No model outcome is used to choose this queue.
3. Require the actual upstream reference to pass and the original broken tree to fail within a changed test. Keep all file subsets for two or three changed files when both endpoints run. Require identical collection and coverage. Do not count async tests silently skipped for a missing plugin. Distinguish a failure isolated to one file from a joint failure.
4. Reproduce any promising cases in fresh containers and verify the same test outcomes. A candidate is still subject to a separate review, an independent implementation, new challenges and the unchanged calibration rules. A replay of a stored receipt is not an independent evaluation.

## Implementation

`tools/lg3_h_runtime.py` and its locked wheel manifest supply test support. `tools/lg3_h_native.py` drives the queue, records receipts and exposes aggregate results. New tests are under `tests/full_application_rl/v13/local_generation_v3/test_h6_native.py`. The original grader, protocol, installation, cohort and roster stay fixed.

```text
registered histories -> exact pinned tree -> offline test support
                     -> reference -> starter -> all partial changes
                     -> evidence database -> counts and review candidates
```

Reconstruct the version module for the two projects with generated version files using the parent commit, the repository's tags and the pinned version generator in a separate container. Hold it constant across all masks. Use the same V12 image, zero network, read-only filesystem, 384 MiB, one CPU and 180 seconds per test invocation. Do not run upstream build scripts or install plugins on the host. For example, a project using AnyIO needs its pytest plugin explicitly loaded even when AnyIO is importable. A bare install can pass synchronous tests and skip asynchronous checks.

Nomination is linear in the index size, followed by sorting the selected records. A task with F changed files has at most 2^F test runs, F at most three. Runtime is dominated by Git restoration, container startup and test duration. The bound on live workers controls concurrent memory and scratch use. Receipts and dependencies stay private. Check fresh execution, restart, changed policies, altered records, missing version evidence, path collisions, plugin selection and coverage before release. Use Python 3.12, pytest, Ruff and Git whitespace checks.

## Follow-up for additional interaction candidates

Registers from separate static review can nominate further diagnostics outside the fixed 34. From the fresh changes whose native test outcomes reproduced twice, take 1390, 2570, 272, 247 and 5348 for two or three whole-file parts, plus 276 and 2910 for exact two-function splits. For 1092 the six changed files implement the same three operations in two interfaces. Remove the exact path component `_sync` or `_async` to identify corresponding source modules. Require each path to have one and only one counterpart, preserve every byte on restoration and test both implementations as one unit. Apply this rule to all four- or six-file repairs with at least two changed test cases in the registered HTTPcore history. This adds 1470, 1552 and 2315. No other grouping, module substitutions or hand-selected exclusions are permitted.

Use `tools/lg3_h_layers.py` to check each mask including both endpoints. Report identical evidence requirements for file and function variants, and counts for every original index, including runner errors. Fresh verification of stability must precede any further admission. A discovery record alone never authorizes agent dispatch or fills a seat.

## How to reproduce the screen

The same pinned source pool, unmodified V12 grader image and original local histories are required. The three-project mode supplements them with 23 pinned pure Python wheels. Each wheel is checked by SHA-256 before use. Build metadata is derived in a separate guest. Only registered plugins are loaded. The V12 defaults stay intact. Filelock requires pytest 9.0.3 for this history, including exception groups. The other two projects retain V12 pytest. A changed code file, image, profile or dependency manifest invalidates the SQLite resume policy. The ordered result digest omits wall time, physical run identity and console text, retaining observed pass and failure sets.

```sh
export PYTHONPATH=.
ROOT=results/full-application-rl/v13/local-generation-v3
P="$ROOT/h-v5/pool1"
C="$ROOT/h-v6/work/continuation"
python -m tools.lg3_h_native "$P" "$C" "$C/primary" --workers 3 --fetch
python -m tools.lg3_h_native "$P" "$C" "$C/primary" --workers 1
python -m tools.lg3_h_layers "$P" "$C" "$C/layers"
python -m tools.lg3_h_layers "$P" "$C" "$C/layers"
```

The second invocation verifies saved decisions in a different run of the command. To obtain new physical observations use a fresh output directory. Keep earlier receipts. A collection problem, failure outside a test body, missing coverage, skipped async tests due to missing plugins or an unavailable worker cannot support a difficulty claim.

For the additional [five-agent diagnostic](wrapper-diagnostic.md), `tools/lg3_h_wrapper.py` was used once on the signed-in local development route with the same model and tool settings as the H6 pilot. The diagnostic's separate pre-dispatch receipt is bound by hash and held locally. To check the five saved processes and replay their two grades from the preserved local inputs use `python -m tools.lg3_h_wrapper_report "$P" "$C" "$C/wrapper"`. A missing grade is run in a fresh offline container. Earlier grades are checked in place. No new attempts are issued by this command.
