# Complete the multi-file discovery screen

[Spec](spec.md) | [Existing screening](native-runtime.md)

## Preflight

Test the unused portion of the multi-file nominations. Freeze the remaining population before grading. Preserve the original 82 attempts with two per project. Remove all IDs already covered by either of the additional 34 and 11 case surveys. Remove by task ID, since those surveys overlap the capped queue or fall outside this screen. No outcome, origin availability or agent result changes selection.

```text
existing index -> nominations without truncation -> remove previously attempted IDs
-> one temporary history at a time -> isolated V12 tests -> SQLite -> ordered report
```

Use the public entry point `tools/lg3_h_remaining_files.py` and mirrored tests in `tests/full_application_rl/v13/local_generation_v3`. Preserve V12, the existing support wheel manifest, earlier survey code and data, and the original pilot. Use existing registered dependency support where available, with other origins using the standard V12 image. No new plugin registration, no new eligibility rule and no agent dispatch. Worker count may vary during replay. Update this spec, checklist and living docs.

For N rows and T tests on a selected change, the initial scan needs O(N) working storage. Each nominated change has two or three files. Test at most eight subsets of one project in isolated guests. Check the reference first, then a changed native test must fail on the starter. Only then test partial repairs. Check per-file and combined effects with the existing classifier. Collecting or running a test can fail. Such failures remain visible. Do not use an absent result as evidence of complexity. Group jobs by origin for temporary history reuse, save completed jobs transactionally, and reduce by original index regardless of completion order. Expect temporary Git history and container startup to dominate. Keep one temporary project at a time and reuse existing mirrors without modification.

Check the queue against the stored earlier studies. Test overlaps, damaged records, stale policy, missing jobs, receipt reuse and replay. Run Ruff, pytest and Git whitespace checks. Summarize exact observed runtime, disk use, outcomes and coverage. The screen can only nominate further controls.

## Separate follow-up on the first new shared effect

The first previously unscored shared failure observed in the queue came from attrs 1860. This is exploratory selection. Keep it separate from the two earlier contract probes. Do not assign a seat. Use the same two-pass evidence checks in `tools/lg3_h_contracts.py` with the existing pinned attrs test dependencies. Add the adapter and its manifest in `tools/lg3_h_attrs.py` and `tools/lg3_h_attrs.json`, plus tests next to the other contract tests. Independently author the private checks and alternative from the broken modules and the request below, before running them.

> Repair attrs converter pipelines on initialization and later assignment. A Converter instance must be callable with (value, instance, field). Its wrapped callable receives value, followed by the actual instance when takes_self is true and then the actual attribute when takes_field is true. Preserve argument order and identity and support all four combinations. Keep converter pickling, including a usable named __call__ method with the same name after round trip. Pipelines may interleave ordinary single-value callables and Converter objects. Apply them in order to each previous result, carrying the same context. A plain converter must still receive just the value. setters.convert must supply all three arguments to a Converter, including one provided by a custom adapter, and must still work with no converter. Preserve the normal validation order, user exceptions and the existing Python package API.

Exercise the real adapter in isolation, then pass an independently working adapter to the setter and finally exercise ordinary assignment with a mixed pipeline. A solution that discards field context must fail a challenge. Require both fresh evaluations to match exactly for the same six control sources. A public preview must contain only starter modules, the request and its allowed files and time limit. No admission or automatic pilot refill.

## Standalone diagnostic protocol for the validated attrs task

The unchanged V13 classifier verified two independently necessary stages and assigned the advanced tier twice. Both full solutions passed 94 active tests, with the same one inactive upstream test across all 12 control runs. Use the standard V13 inventory check on each submission, requiring the same collection and all 94 active results. Use `tools/lg3_h_attrs_diagnostic.py` with the signed-in local development route. Run exactly five fresh attempts with Codex CLI 0.180.0, model request `gpt-6.3-astra`, medium effort, no web search or subagents and 1,200 seconds each. Record the complete plan and slots before launch. Grade submitted source twice in new offline containers. Distinguish invalid edits, execution failures, policy timeouts and inconsistent evidence from reproducible semantic failures. A lost job cannot be redrawn. Results are separate from the Filelock attempts and both H pilots regardless of the outcome. Do not use a post-selection diagnostic as confirmation.

## How to repeat the checks

Use the H6 study inputs from the [runtime and dependency surveys](native-runtime.md), including the saved capped, native and paired queues. The original profile database supplies the IDs. The remaining screen uses existing mirrors when present, fetches missing ones temporarily, and never runs project code on the host. A run with the same output checks saved evidence and schedules missing records.

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ROOT=results/full-application-rl/v13/local-generation-v3
H="$ROOT/h-v6"
C="$H/work/continuation"
python -m tools.lg3_h_remaining_files "$ROOT/h-v5/pool1" "$H" "$C/remaining-files" --workers 3
python -m tools.lg3_h_remaining_files "$ROOT/h-v5/pool1" "$H" "$C/remaining-files" --workers 1
```

To view [the exact task](attrs-task.md) with its 19 starter files, use the prepared pinned attrs history and a fresh directory. The preview command has no dependency on the private study directory. The validation command requires the separate private bundle and a fresh evidence destination. Use `--replay` on an existing one. The recorded five-draw study is replay-only.

```sh
python -m tools.lg3_h_attrs preview ./attrs-preview
P="$C/contracts/private"
A="$C/contracts/1860"
python -m tools.lg3_h_attrs validate "$P" "$H/work/wheels" "$A/evidence" --replay
python -m tools.lg3_h_attrs_diagnostic replay "$P" "$H/work/wheels" "$A/evidence" "$A/diagnostic-host"
```

## What the attrs task requires

Calling a converter directly must forward the requested arguments. Later, the assignment hook has to pass the actual object and field to that converter. For example, when a converter builds a string from the name of the field being assigned, providing a boolean flag or omitting the field gives a different result. A second conversion must receive the previous output. The task also covers constructor calls, validation, exceptions and serialization.

| Control | Checks failed in each run |
| --- | ---: |
| Original broken project | 31 |
| Converter change only | 14 |
| Setter change only | 29 |
| Historical repair | 0 |
| Independent alternative | 0 |
| Shortcut missing field context | 6 |

The [control report](attrs-controls.json) shows the V13 proof assigned the advanced tier. It checks 67 upstream cases, 24 independently authored cases and three stage checks. One additional upstream case was consistently inactive. The two working versions passed the same 94 cases in each of two fresh evaluations. The stage checks isolate both operations and demonstrate a combined outcome that neither partial fix can deliver. The known shortcut failed four independent cases. All 12 physical controls used different executions and measured 21.22 runner seconds in total. Four earlier stage-only probes were exploratory and are excluded. Structural eligibility does not establish difficulty.

## Additional search for efficiency work

A separate [exploratory screen](performance-leads.json) checked pinned histories in Cachetools, Packaging and Boltons. Search commit messages case-insensitively for performance, quadratic, speed up, slow, O(1), faster or optimi[sz]. Retain profiled single-file edits with at least one changed test and exclude the existing H6 roster by ID. Commit messages only nominate cases. This search makes no timing claim.

Of 11 leads, six starters passed the available tests. One reference failed. One reference and one starter had collection or execution problems. Two changes reproduced actual defects. The Packaging fix at 1376 passed four additional checks on repeated mixed inputs twice. The main issue is normalization of iterable elements. No measured separation between efficient and slow solutions exists. The Boltons cache at 6409 returned an older value through mapping conversion and removal after an overwrite, even with the historical fix. Both additional runs showed the same failures. The 22 recorded test results include four supplemental observations. No eligible efficiency task, solver error or seat was credited.

## Native interaction follow-up | SQLAlchemy 9988

SQLAlchemy 9988 is the only new screened change with both isolated and joint native failure witnesses. Recheck its native masks from another independently fetched mirror before authoring controls. Bind the immutable source, test inventory, an independent implementation and fresh challenges. Use the same six-control design, two new execution rounds, driver settings and no-refill rule as the attrs diagnostic. The shortcut omits support for a boolean-valued custom operator. Only a verified advanced control set can be considered for the separate five-draw diagnostic. A failed reference, alternative or control stops that case before dispatch. Use `tools/lg3_h_sqlalchemy.py` with a pinned input manifest and mirrored tests.

> Extend SQLAlchemy's custom SQL operators to support optional python_impl on Operators.op, Operators.bool_op and operators.custom_op. Preserve SQL expression building for SQL operands, including hybrid properties and operator precedence, comparison status and return types. With plain Python values call the implementation with the original operands in order. A missing implementation must raise sqlalchemy.exc.InvalidRequestError with "Custom operator '<op>' can't be used with plain Python objects unless it includes the 'python_impl' parameter." In ORM EvaluatorCompiler, evaluate custom operators with python_impl, including inside comparisons and combinations, propagate SQL nulls before calling Python implementations, and reject unsupported operators. For a missing implementation raise evaluator.UnevaluatableError when compiling with "Custom operator '<op>' can't be evaluated in Python unless it specifies a callable using '.python_impl'." Support mapped string concatenation, startswith, endswith and hybrid expressions. EvaluatorCompiler.process should accept additional criteria as an implicit AND. Preserve the existing comparison, boolean, null, tuple and membership behavior and fail clearly on unsupported operations.

## Measured screen results

All 413 multi-file nominations now have a recorded disposition. The original cap covered 82, the other two surveys contributed 30 more distinct in-scope changes and this [remaining queue](remaining-results.json) covered 301 across 29 projects. These are attempts. They include 1024 and 3330 from the earlier pilot. They do not represent 413 new runnable tasks.

| Remaining disposition | Count |
| --- | ---: |
| Reference collection or execution failed | 222 |
| Runner unavailable on reference | 53 |
| Original fix failed its tests | 4 |
| Starter collection or execution failed | 7 |
| Starter already passed | 2 |
| No changed-test failure on starter | 1 |
| Unrelated partial failure | 1 |
| Partial repair introduced regression | 3 |
| At least one unnecessary change | 5 |
| Shared but incomplete isolation | 2 |
| Joint and separate native failures | 1 |

The three-worker run took 633.55 seconds. The SQLite file occupied 47,759,360 bytes. There were 73 usable native test receipts. Failed starts and collection errors have dispositions even when there is no full receipt. A single worker reread all 301 decisions in 0.77 seconds with the same digest. The replay issued no new test jobs. Use the runner failure category as an investigation queue. The original native probe does not preserve enough detail to attribute all such failures to missing packages.

The SQLAlchemy masks in a separately retrieved history repeated all 595 outcomes each. Failure counts in file order were 9, 5, 6 and 0. These four additional probes are outside the 73. No outcome replaces a pilot seat.

### Measured agent behavior on attrs

See the [exact request](attrs-task.md) and [aggregate evidence](attrs-diagnostic.json). All five attempts solved it. Elapsed times in draw order were 61.85, 81.75, 69.77, 63.76 and 68.48 seconds. The median was 68.48 seconds against a 1,200 second budget. All ten offline grades agreed. The replay verified all five saved processes and ten grades. This task missed the target of one or two successes and supplies no confirmation evidence.

The first CLI launch failed during initialization for all five processes in the restricted shell. There were no model events, responses, usage records or grades. Both directories retain the byte-identical plan. The processes started on the signed-in host route under the same five slots. No model attempt was repeated or dropped. Keep the empty startup records separate from the five submitted solutions.

### Executing the complete SQLAlchemy inventory

The initial pytest summary reported collection of 612 checks followed by 595 passes. The project's collection plugin had removed module-level cases. A class outside the usual test naming pattern was also filtered, and inheriting the project test base at the root required unavailable fixtures. With plain pytest classes, the upstream suite cleared mapped classes before their use. The final adapter puts each added case in a plain test class and rebuilds the original model for each test. The adapter compares the transformed syntax trees and keeps the independent test bodies unchanged. The inventory guard checks the original 595 identities by digest, every one of the 17 added names, actual call outcomes, and no duplicate or skipped entries. The five setup probes preceding the controls stay outside the measured denominator.

The [SQLAlchemy controls](sqlalchemy-controls.json) repeated over 12 fresh executions with 35.30 seconds of total runner time. The starter failed 23 tests, the operator change alone failed 16, the evaluator change alone failed 17 and the shortcut failed two. Both complete implementations passed all 612 tests each time. These include 14 independently authored tests and three stage checks. The [exact task text](sqlalchemy-task.md) is bound to a new development edition. This does not replace any member of the pilot.

For a local replay, use the original protected inputs and pinned source mirror. If absent, the SQLAlchemy commands retrieve and release a temporary bare mirror.

```sh
S="$C/contracts/9988"
python -m tools.lg3_h_sqlalchemy "$P" "$S/evidence" --replay
python -m tools.lg3_h_sqlalchemy_diagnostic replay "$P" "$S/evidence" "$S/diagnostic"
```

## Software verification

- The clean check of all changed Python modules used Ruff lint and format. The four new test modules plus the native follow-up module passed 42 tests. These counts overlap the wider suite.
- In an initial full V13 invocation using the default macOS temporary path, 57 fixture tests hit the same proof-path protection. The temporary path traversed the operating system link from `/var` to `/private/var`. Reproducing with a physical path removed that error. One interrupted comparison during editing detected a changed test fingerprint. Resolve only the temporary fixture root, preserve the production guard, and check rejection of a nested directory symlink. On the updated tree the affected pipeline test module plus the two initial survey modules passed 160 with two optional skips.
- A subsequent V13 run with the fixture fix recorded 1,771 passes, 47 skips and two failures at the fixture capacity gate while temporary histories occupied disk. The pipeline requires at least 1,280 MiB free to admit this workload. Both failed tests passed together on the same code with sufficient disk. This is a split verification result. The SQLAlchemy checks added after that suite began were tested separately.

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13/test_pipeline.py -k 'receipt_dag or reject_readdressed_metrics'
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13/local_generation_v3/test_h6_{attrs,contracts,native,remaining_files,sqlalchemy}.py
git diff --cached --check
git diff --cached --name-only -- '*.py' | xargs .venv/bin/ruff check
git diff --cached --name-only -- '*.py' | xargs .venv/bin/ruff format --check
```

### Measured agent behavior on SQLAlchemy

All five agents solved the [SQL operator repair](sqlalchemy-task.md). Each submission passed all 612 active checks in each of two fresh offline grades. [Times in draw order](sqlalchemy-diagnostic.json) were 141.39, 131.94, 160.81, 141.98 and 153.96 seconds. The median was 141.98 seconds under the 1,200 second limit. No budget was exhausted. All five attempts remain separate from the frozen pilot.

## Decision

The two verified examples span different projects and observable mechanisms. Both are multi-step semantic repairs, and every diagnostic submission solved them. Neither provides a timed algorithmic challenge. They do not meet the one-to-two solve band, reopen confirmation or change SC-005. The 413-case count measures historical screening coverage. The source profiles, actual control proofs and solver results are separate populations. The completed survey provides no new four-task cohort with a verified efficiency case.
