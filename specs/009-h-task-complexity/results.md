# H V5.1 results | Historical software repairs

**Development result** Ten historical repairs passed reconstruction and control checks. Three requests need clearer wording before reuse. The advanced difficulty target remains unmet. The study can reproduce a large candidate pool, execute real tests and catch partial fixes. The results support neither a claim of 10,000 independently verified problems nor a production qualification.

[Read the ten tasks](tasks-preview.md) | [Specification](spec.md) | [Reproduction](plan.md) | [Aggregate evidence](study.json)

## How the agents did

The corrected pilot returned **36 successes in 50 valid attempts**. The four advanced tasks accounted for **11 successes in 20 attempts**. The main difficulty mismatch was between behavior complexity and actual solve rate. A structurally advanced task can be straightforward to repair. Conversely, the core version-range task took substantial work.

| Project | Tier | Executed checks | Controls | Initial solves | Revised solves | Revised median | Confirmation |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [hukkin/tomli](tasks-preview.md#1-dotted-key-depth-in-toml) | core | 24 | 4 | 0/5 | 5/5 | 28.3 s | n/a |
| [tartley/colorama](tasks-preview.md#2-malformed-terminal-title-commands) | core | 26 | 4 | 5/5 | 5/5 | 48.3 s | n/a |
| [python-validators/validators](tasks-preview.md#3-unicode-lookalikes-in-national-identifiers) | advanced | 230 | 10 | 5/5 | 5/5 | 35.5 s | n/a |
| [pytest-dev/iniconfig](tasks-preview.md#4-inline-comments-and-legacy-mode) | core | 49 | 4 | 5/5 | 5/5 | 47.8 s | n/a |
| [pallets/markupsafe](tasks-preview.md#5-multiline-html-and-escaped-entities) | core | 37 | 4 | 5/5 | 5/5 | 28.1 s | n/a |
| [tkem/cachetools](tasks-preview.md#6-frequency-ties-during-cache-eviction) | advanced | 263 | 7 | 5/5 | 5/5 | 44.8 s | n/a |
| [python-hyper/h11](tasks-preview.md#7-header-spelling-across-http-forwarding) | advanced | 73 | 6 | 3/5 | 0/5 | 88.5 s | n/a |
| [jmespath/jmespath.py](tasks-preview.md#8-fallback-paths-in-queries) | advanced | 35 | 6 | 3/5 | 1/5 | 63.9 s | 0/5 |
| [pypa/packaging](tasks-preview.md#9-prerelease-eligibility-across-version-ranges) | core | 5622 | 4 | 0/5 | 0/5 | 238.9 s | n/a |
| [pallets/click](tasks-preview.md#10-undecodable-filenames-and-error-messages) | core | 167 | 4 | 5/5 | 5/5 | 118.3 s | n/a |

Each row used five independent processes per pilot with a fresh workspace for every draw. The median includes successes and failures. Each control count includes all masks, the alternative, the shortcut and where applicable the slow implementation. The separate cache timing calibration uses additional executions. Fifteen platform-dependent MarkupSafe tests were skipped consistently across variants. No skip earned credit.

### Fairness review

The first pilot recorded 36 successful checks in 50 attempts. Its results include a grading artifact. Tomli required an exact exception message without disclosing that wording. All five original attempts failed that test. The corrected request publishes the message. The revised edition also clarifies API, framing, whitespace and error requirements across the other contracts. The LFU contract stayed unchanged. We reran all 50 slots. The first pilot remains a separate diagnostic. Since the original study motivated the revision, the difference between totals cannot estimate a causal effect.

We checked the failed submissions against additional public examples after grading. The checks below explain the result. They cannot change a score or trigger a replacement.

- **h11** All five revised submissions put Host first on the public HTTP request. All five failed the upstream test when asked to write headers directly. The starter already preserved that lower-level behavior. The ticket mentioned requests and should have named both entry points.
- **JMESPath** All five revised and all five confirmation submissions passed examples for chained fallback and a false value. Four pilot submissions and all five confirmation submissions failed the direct constructor check. They treated the second argument as a collection. The caller can pass one expression. The pilot rate therefore gives weak evidence about the difficulty of implementing fallback itself.
- **Packaging** All five submissions failed checks involving empty ranges, arbitrary non-version strings and a configured prerelease policy. The ticket left details of those interactions implicit. The long solve time alone cannot establish difficulty.

These findings account for every failed submission in the revised pilot. All nine recorded advanced failures involved interface compatibility. Keep the failures in the ledger and treat the difficulty claim as unproven. The [review command](plan.md#evidence-review-and-follow-up) emits three clarified requests under new public identities. They carry no grades. For future contracts, give both a top-level example and a direct call whenever both are graded. State what happens to hidden policy flags at empty and full bounds.

### Difficulty and time

The revised pilot used Codex CLI 0.180.0 with the requested model `gpt-6.3-astra`, medium effort, search disabled and ephemeral workspace-write sessions. Median agent wall time was 48.0 seconds for core and 48.3 seconds for advanced, with 600 and 1,200 seconds available respectively. The development CLI enforces the wall clock. It does not provide external attestation of the served model or full LG3 token, action and context budgets. Interpret these numbers only for this local route and selected set.

The revised pilot recorded 14 reproducible semantic failures, 0 efficiency failures and 0 budget expiries. Every failing submission was independently rerun in a fresh grading container. The separately frozen confirmation covered jmespath/jmespath.py. It recorded 5 valid attempts, including 0 successes. A five-draw result is noisy. None of these measurements establishes representative performance on unseen projects.

The cache grader itself distinguished working code from inefficient code. In the two accepted calibrations, the reference medians were 0.692 and 0.662 microseconds per operation pair at 4,096 keys. The heap implementation took 1.546 and 1.273. The correct scan took 215.227 and 134.454. The limit was 20. A separate calibration had excessive variation and was retained as inconclusive. We ran the full suite of controls again serially before dispatch. No timing rule changed. The deliberately slow control does not count as an agent failure.

## What scaled

The first column counts attempts, including rejected changes. The last two columns count only the corrected pilot members whose source indexes fall in that prefix. Each row is cumulative. An edit shape collapses identifier and literal values. It can still group different problems or separate similar ones. Count behavior diversity only on the independently tested tasks.

| Attempts | Rebuilt | Rejected | Unique starters | Exact edits | Edit shapes | Verified tasks | Pilot attempts |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 98 | 2 | 98 | 98 | 98 | 0 | 0 |
| 500 | 485 | 15 | 485 | 483 | 479 | 5 | 25 |
| 1000 | 977 | 23 | 977 | 975 | 968 | 6 | 30 |
| 10000 | 9552 | 448 | 9550 | 9511 | 9318 | 10 | 50 |
| 10849 | 10376 | 473 | 10374 | 10332 | 10095 | 10 | 50 |

Both scans rejoined the [same frozen export](https://github.com/RohanJP18/capability-bench/actions/runs/51910699222) to Git histories across 51 registered projects. They inspected the before and after Python code and matched the same ordered profile digest. They took 739.89 seconds with four workers and 810.93 seconds with three. Each database was 14,221,312 bytes. These times include fetching missing mirrors, exclude the earlier V4 reconstruction run, and reflect different concurrent activity. Resume reused all 51 completed projects in 0.45 seconds with the same stream. Five earlier registration exclusions remain visible. Of 473 candidate rejections, 471 had no recognized test case in changed tests and two had an unparseable test file.

The additional review queue contains 668 candidates across 38 other origins. A separate screen kept the first nomination per project. Twenty temporary histories had already been released to limit disk usage. Of 18 still available, 13 could not collect or execute the reference suite, one reference failed, one starter passed, and one starter run did not return usable evidence. Two projects, Boltons and Pluggy, had native regression witnesses. These two candidates have no independent proof, calibrated tier or pilot seat.

## Acceptance

| Criterion | Result | Evidence |
| --- | --- | --- |
| SC-001 | Development pass | The full index balances. Ten solver views reproduce and omit grader cases and repair titles. Three need the contract revisions described above before reuse. |
| SC-002 | Development pass | Complete reference and alternate solutions pass. Each designated shortcut and incomplete mask fails. The ten tasks include 39 independently authored challenge checks. |
| SC-003 | Pass | Ten independent project histories, six core and four advanced. Rules cover cache order, HTTP framing, query fallback and identifier validation. |
| SC-004 | Pass | Two fresh sets of 53 graded variants reproduced identical editions and behavioral decisions. An inconclusive timing run was retained separately. |
| SC-005 | Unmet | The target requires all four advanced tasks to screen and confirm at one or two solves out of five, plus real errors in both behavior and efficiency. |
| SC-006 | Pass | Two fresh profile scans and a resumed scan reproduced 10,374 distinct starters. |

## Verification

The V13 suite passed 1,674 tests with 47 skips in 288.75 seconds. Skips include older cases that require local recorded inputs. After adding the compatibility audits and review previews, all 124 focused H tests passed in 37.69 seconds. The report rechecked both control runs, both profile databases, all 50 revised pilot receipts and all five confirmation receipts.

Run `python -m tools.lg3_h_report` with `--audit`, `--private`, `--first`, `--second`, `--pool`, `--replay`, `--pilot` and, when present, `--confirmation` to reproduce the aggregate from local evidence. Separate ledgers retain the initial and revised pilots. Protected tests, implementations, solver workspaces and raw logs are excluded from Git.
