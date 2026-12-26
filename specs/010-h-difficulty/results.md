# Historical repairs H6 | Results for December 26, 2026

[Open the ten tasks](tasks-preview.md) | [Plan and commands](plan.md) | [Study data](study.json) | [Discovery data](discovery.json) | [Checklist](tasks.md)

The [follow-up on project environments and Filelock](native-results.md) is separate from this frozen pilot. Its agent attempts have their own denominator. The [complete multi-file screen](remaining-files.md) covers 413 nominations including the earlier 82. The two additional verified examples, [attrs](attrs-task.md) and [SQLAlchemy](sqlalchemy-task.md), were each solved on all five separate diagnostic attempts.

**H is still open.** The agent solved all ten tasks on every attempt, including 20 of 20 advanced attempts. Every advanced task scored 5/5. Each needed 1/5 or 2/5 to qualify for confirmation. Zero qualified. The longest task, Packaging, took 255 to 347 seconds. More work did not produce a low solve rate.

## What changed

1. The request states the actual contract. An HTTP repair must work for direct users of the lower-level writer. Version range operations must preserve prerelease policy through later combinations. The request for a retired query task explicitly describes its constructor argument.
2. Two new historical repairs address plugin defaults and network validation. Eight other starters were used in a previous development edition. All ten belong to different projects within this study. The previous edition and its failures remain in [the prior results](../009-h-task-complexity/results.md).
3. The cache test exercises the first few evictions after many updates. A solution that defers maintenance until eviction can be correct on every small example and still spend too long processing the burst.
4. The discovery tools restore whole files or individual functions in every combination. They record whether each change is necessary and whether the changes affect the same result. Public previews are separate from grading data.

## Agent trial

The local Codex CLI 0.180.0 requested `gpt-6.3-astra` at medium effort in fresh ephemeral workspaces, with web search and subagents disabled. The offline V12 grader checked submissions. The report reconciled 50 unique pilot attempts against the saved submissions and verified the timing evidence. This is a development measurement on one route. It provides no estimate of performance across other models or sealed projects.

| Tier | Attempts | Solves | Budget in seconds | Minimum | Median | 90th percentile | Maximum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core | 30 | 30 | 600 | 26.1 | 39.3 | 104.8 | 115.6 |
| Advanced | 20 | 20 | 1,200 | 59.3 | 75.7 | 295.3 | 346.6 |

The median advanced run took 1.93 times as long. Some core cases took longer than advanced ones. For example, Click took a median of 106.8 seconds and Pluggy took 63.5 seconds. There were zero incorrect, inefficient, timed-out or invalid pilot attempts. Raising the time limits would not address the observed problem.

### What the grader actually checked

Each row is one repair. Checks count executed tests for the reference. Independent cases are included in that number. Failure counts run from the untouched starter through any single-stage repairs to the complete fix. The shortcut column shows failures on a deliberately incomplete solution. Neither those examples nor timing controls enter the agent solve rate.

| Project | Tier | Checks | Independent | Failures by repair stage | Shortcut | Solves | Median seconds |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| hukkin/tomli | core | 24 | 9 | 5 / 0 | 4 | 5/5 | 29.0 |
| tartley/colorama | core | 26 | 3 | 4 / 0 | 4 | 5/5 | 42.2 |
| pytest-dev/iniconfig | core | 49 | 3 | 6 / 0 | 3 | 5/5 | 44.3 |
| pallets/markupsafe | core | 37 | 3 | 4 / 0 | 3 | 5/5 | 27.6 |
| tkem/cachetools | advanced | 263 | 3 | 8 / 5 / 5 / 0 | 2 | 5/5 | 61.0 |
| pytest-dev/pluggy | advanced | 36 | 7 | 17 / 16 / 15 / 0 | 5 | 5/5 | 63.5 |
| python-hyper/h11 | advanced | 73 | 4 | 14 / 9 / 8 / 0 | 3 | 5/5 | 84.7 |
| python-validators/validators | core | 89 | 13 | 19 / 0 | 5 | 5/5 | 37.2 |
| pypa/packaging | advanced | 5,625 | 4 | 41 / 17 / 12 / 0 | 2 | 5/5 | 295.3 |
| pallets/click | core | 167 | 3 | 8 / 0 | 2 | 5/5 | 106.8 |

Two separate validation passes each ran 49 source variants. The complete fixes and the independent alternatives both passed all 6,389 executed tests in each pass. These included 52 independently authored cases. The study preserved 6,249 prior passing checks. Fifteen MarkupSafe platform skips stayed consistent. Each advanced case had four combinations with an isolated failure for each missing component and a shared failing endpoint. Three examples are plugin registration and delivery, HTTP parsing and writing, and policy propagation across version operations.

The first cache calibration fixed the burst limit at 11.800 microseconds per pair. Median measured costs were 0.711 for the reference and 3.036 for the independent fast solution. The lazy heap and full scan took 77.635 and 123.106. The separate validation run also separated the controls, with a limit of 14.594. Only the first limit applied to all five agent submissions. Their burst costs ranged from 0.856 to 4.090. All five passed both workload checks.

The five HTTP submissions passed both the public example and the direct call. The retired JMESPath task had five further trials with the clarified contract, all successful. That diagnostic is separate from both the 50 pilot attempts and the earlier 0/5 confirmation. These observations are consistent with the ambiguity having mattered. Several inputs changed across editions, so the comparison cannot isolate a causal effect.

## What scales

The report replayed two existing full scans of the same frozen 51-project index. They agreed on order, identities and counts. The runs took 740 and 811 seconds with four and three workers, respectively. Each profile database used 14,221,312 bytes. Five failed registrations remain recorded outside the 51. The table counts pilot tasks that occur within each prefix. Those counts overlap and cannot be added.

| Attempted | Reconstructed and profiled | Unique starters | Distinct edits | Edit shapes | Verified tasks in pilot | Agent attempts |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 98 | 98 | 98 | 98 | 0 | 0 |
| 500 | 485 | 485 | 483 | 479 | 4 | 20 |
| 1,000 | 977 | 977 | 975 | 968 | 5 | 25 |
| 10,000 | 9,552 | 9,550 | 9,511 | 9,318 | 10 | 50 |
| 10,849 | 10,376 | 10,374 | 10,332 | 10,095 | 10 | 50 |

Among 473 exclusions, 471 changes lacked recognised tests and two had unparseable test files. Of the full population, 3,184 had signals of possible dependencies. There were ten demonstrated mechanisms across ten verified pilot families. The pilot has only one observed outcome, success. The index establishes scale for source reconstruction. It cannot support a claim of 10,000 runnable, independently verified, difficult tasks.

## Searching for deeper historical work

- **Whole files.** From 10,849 rows the screen excluded 473 unreconstructed rows, 7,790 outside the two or three file range, 2,172 with insufficient signals, one duplicate and 331 above the project cap. It tried 82 changes across 44 projects. For 56 the reference could not collect or execute tests. Six more lacked a runnable reference and four failed reference checks. Two showed isolated effects alone. None supplied the full interaction proof.
- **Functions in a single file.** The screen nominated 412 changes from 43 projects. The first 131 were available locally. All 281 remaining histories were checked using temporary mirrors of 20 more projects. Exactly 100 split and reassembled byte for byte. A further 252 added, removed or renamed definitions, 13 had ambiguous definitions and 47 included other edits.
- **Execution coverage.** The primary screen tried the first exact split from each of 29 projects. The follow-ups tried the remaining 29 local and 42 temporary-mirror splits. All 100 distinct changes were attempted exactly once in the original environment. Of those, 73 references could not collect or execute tests, 12 returned no usable runner result and three failed tests. The other 12 included five partial regressions, two cases with separate effects only, one with a shared effect only, two with unnecessary changes, one working starter and one partial repair that would not run. None met all interaction requirements.
- **Replay.** All five surveys reproduced their original decision digests from stored receipts. The 281 recovered records, 29 local follow-ups and 42 temporary follow-ups are subsets of the original 412. The whole-file and single-file searches use distinct file counts. No discovery result can award a seat.

### Test environment diagnostic

In fresh isolated runs, 55 local reference errors recurred across 16 projects. Fifty logs named at least one missing module. These include version modules generated by a project build. A module name alone does not identify a safe or compatible package.

A separate diagnostic covered all 28 affected histories in eight projects with registered pure Python dependencies. Only verified wheels were made available in the guest. No tests were edited. Eight references passed, five from attrs and three from Packaging. Of those eight, three starters already passed, one starter could not run, three partial repairs caused new failures and one showed a shared failure without all the isolating examples. Eighteen references still could not collect or execute and two failed tests. A second set of fresh containers reproduced all 28 decisions. Both passes recorded 29 completed graded runs each, with distinct identities and matching test outcomes. No new task qualified.

As an earlier check outside those groups, Packaging candidate 3090 passed 7,718 reference tests when the guest had the pinned `pretend` package, but the starter could not import a symbol needed to collect the suite. That cannot establish a failed test body. The graded pilot ran with the original environment.

## Definition of done

| Criterion | Status | Evidence |
| --- | --- | --- |
| SC-001 | Development pass | Index balances, ten restored source packages and public requests. No known answer hints or private cases in the solver exports. |
| SC-002 | Development pass | Both control studies passed. All four advanced repairs have separate and shared behavior checks. |
| SC-003 | Development pass | Six core and four advanced tasks in ten projects. Cache efficiency, plugin defaults, HTTP handling and version ranges cover distinct mechanisms. |
| SC-004 | Development pass | Both validation runs agreed on identities and behavior. The first speed limit was bound to the dispatch plan. All saved pilot submissions matched. |
| SC-005 | **Unmet** | Every advanced task scored 5/5. Zero semantic or efficiency failures. No eligible confirmation groups. |
| SC-006 | Development pass | Two full historical scans match. 10,374 unique starters were profiled. Ten tasks received independent validation and pilot trials. |

## Interpretation and verification

The current gate proves that a particular fix needs multiple pieces. It does not predict whether an agent can infer both pieces quickly. The evidence also shows that the fixed grader image excludes a large share of the more complicated upstream suites. A new cohort needs fresh historical repairs with working, pinned project environments. Candidates need independent test authors and alternatives, all partial repairs checked, a public contract and fresh calibration. The present 50 outcomes stay frozen. Repeating a solved task, hiding requirements or shortening the clock would change the measurement.

Exploratory controls exposed timing variation and an issue parsing parameter IDs containing IPv6 addresses. Parameter data is now separated before interpreting test names. The early checks remain local. Only `check-d` and `check-e` supplied the controls for the pilot. The previous edition still replays with its prior outcomes. The discovery tools use independent SQLite checkpoints. Raw submissions, test bodies and process logs remain local. No change to production, reviewer approval, training, B, D or GitHub Actions.

### Verification commands

The [plan](plan.md) lists the exact validation, pilot, reporting and discovery commands. Repository checks used the local Python 3.12 environment.

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13
.venv/bin/python -B -m pytest -p no:cacheprovider -q --tb=short tests/full_application_rl/v13/local_generation_v3/test_h6_{backlog,environment}.py
git diff --cached --check
git diff --cached --name-only -- '*.py' | xargs .venv/bin/ruff check
git diff --cached --name-only -- '*.py' | xargs .venv/bin/ruff format --check
```

An initial suite run hit disk admission limits in eleven tests while temporary Git mirrors were present. A fresh run after those mirrors were released passed 1,730 tests with 47 skips. The skips require pre-existing local histories, cold diagnostics or older studies. The additional focused run passed all eight tests including the six checks added after the full suite started. The counts overlap. The second public export matched the first byte for byte. All ten gallery requests matched the solver text after escaping for Markdown.

The development roster is deliberately selected. Five attempts per problem give a coarse view of difficulty on a single model configuration. No production claim follows from these measurements.
