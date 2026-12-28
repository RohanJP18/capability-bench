# H8 development results

[Acceptance criteria](spec.md) · [Test-first backlog](tasks.md) · [Commands](quickstart.md) · [Scoring protocol](contracts/protocol.md)

**Development evidence only.** This record separates drafting, control verification, difficulty nomination and live evaluation. The 12 reserved families have only provenance and exposure checks. No H8 calibration or confirmation draws have been performed. H7 remains closed.

## Decision

The automatic path works on a small sample. The work stops short of an eligible difficulty pilot. The best score came from a familiar, overlapping feature. Running the same projects again cannot fill the missing independent seats.

| Sprint | Exit status | Measured position |
|---|---|---|
| 1. Automatic extraction | Demonstrated | Four real projects, four verified features and a failed fifth input. A clean generation repeat recovered identical draft order and bytes. |
| 2. Discovery | Below target | More than 100 nominations from five or more healthy projects, but no ten verified independent features across five families. |
| 3. Fair grading | Partial | Two fresh rounds on four features in one run. Ten-task blind audit and complete isolation evidence are still outstanding. |
| 4. Difficulty | Below target | One previously exposed feature at seven. Three cumulative reference steps. Zero admitted staged, timed or combined tasks. All eight B and two D pilot pairs missing. |
| 5. Scale | Incomplete | Seed limits, ledger recovery, overlap detection and assignment checks are implemented. No locked 10,000-seed campaign, 80-task calibration manifest or proven recovery at scale. |
| 6. Real agents | Closed to dispatch | No valid pilot cohort. No live complete evaluation runner, calibration or confirmation. The trial logic is exercised with test records. |

| Release gate | Decision on this evidence |
|---|---|
| SC-801 | Open. Four verified whole features in the repeatable development run. No 100-task production run. |
| SC-802 | Open. The 2,225 nominations in the wider scan were capped and did not receive independent construction. No measured campaign yield at 10,000. |
| SC-803 | Open. The tests for family caps and taxonomy exist. There is no accepted multi-family panel supporting ten distinct mechanisms. |
| SC-804 | Open. Whole-feature controls, cumulative reconstruction and historical speed measurements have different evidence and separate limits. |
| SC-805 | Unmeasured. Zero of 60 pilot attempts and zero of 500 primary attempts. Solve rate, time and failure mix are undefined. |
| SC-806 | Unmeasured. Twelve reserved families remain unopened for task discovery. |
| SC-807 | Partial. Local inspection, regression results and private replay exist. Production evidence and resource accounting are incomplete. |

## The repeatable development run

The private root is `results/full-application-rl/v13/local-generation-v3/h-v8/`. The new run is `development-02`. The single `pipeline` command in the runbook chose drafts and builder positions automatically. Per project it retained up to two reversible starters and spent up to four independent construction attempts across the entire roster. The storage allowance for this development ledger was 512 MiB. The separate private intake directory has its own 512 MiB limit.

```text
Pinned clean project + tests
  -> double baseline -> attributed test trace -> candidate groups
  -> reversible cuts -> public examples -> broken starter and retained tests
  -> hidden checks bound to requirements -> blind alternate implementation
  -> wrong and partial implementations -> two fresh control rounds
  -> witnessed mechanism and neighbors -> development pairing check
```

| Development origin and revision | Tests passing on intact tree | Groups before alias collapse | Candidate seeds | Drafts |
|---|---:|---:|---:|---:|
| rspeer/ordered-set · 9dfc91c27c0c56df2536036bec4a5b3f717ef2ba | 30 | 30 | 33 | 2 |
| ubernostrum/webcolors · 0c51232c0afc0b2f68b56850a4b6aaf46cda9d0a | 682 | 53 | 58 | 2 |
| more-itertools/more-itertools · ffcfe0b4e63c75fe1470b8b25a29b0e698a9a587 | 560 | 560 | 494 | 2 |
| scrapy/w3lib · 7576e1865d646e137e3b7e95e5121d58846558ff | 241 | 158 | 134 | 2 |
| marshmallow-code/marshmallow · 3af05df9846b2727047b40b90df4c7e4e0b01095 | Collection failed | 0 | 0 | 0 |
| Total | 1,513 | 801 | 719 | 8 |

A seed is a hypothesis about related test behavior. An anchor can yield its own hypothesis and one with neighbors. Parameter variants and repeated observed paths are collapsed. These counts reflect nominations. The draft cap can stop extraction before all nominations are exercised. Never use this number as the denominator for a final scale pass. Marshmallow's collected type-checking fixture raised an error during collection in the generic pytest environment. The failed project stayed in the ledger.

Three drafts had fewer than three operations. Another had an assertion that could not be tied to its proposed contract. None of these was eligible for a blind builder. The inspector can display a draft even when it failed subsequent screening.

### Public task previews

These summaries describe operations visible to an agent. Inspect the exact public prompt and starter locally with `inspect --run "$ROOT/development-02" --public --position N`. They carry no claim about how long an agent needs.

| Position | Requested behavior | Failing checks after removal | Preserved checks |
|---:|---|---:|---:|
| 1 | Implement ordered union, difference and symmetric difference, preserving the order of surviving elements. | 3 | 27 |
| 4 | Convert a hex color to RGB, convert RGB to percentages and make conversion from hex to percentages agree. | 463 | 219 |
| 5 | Interleave iterators to the shortest input, flatten one level and insert a separator at a configurable interval. | 19 | 541 |
| 7 | Decode an HTML byte stream using the byte order mark, response headers, document declarations and supported fallbacks. | 15 | 226 |

A high number of failing tests can come from a single parameterized conversion. It earns no complexity points. Blind construction includes a public instruction to design a separate algorithm per missing operation. The evaluator receives no such extra constraint. An independently produced implementation can still be rejected when a body matches the normalized original.

### Decisions for the automatic run

All four independent solutions passed every upstream test and advertised example in both prechecks. Two subsequent physical control rounds screened real alternative solutions, the unchanged broken starter, omissions, partial implementations and applicable shortcuts. Each verified task had at least one control which broke a combined operation while preserving its component requirements.

| Project | Builder seconds | Control receipts | Ranking evidence |
|---|---:|---:|---|
| Ordered Set | 29.43 | 22 | Missing a control isolating a recognized mechanism |
| Webcolors | 28.86 | 20 | 5 points. Dependency depth 2, three requirements, one numerical boundary and four protected neighboring behaviors |
| More Itertools | 41.54 | 26 | 4 points. Dependency depth 2, two modules, three requirements and one numerical boundary |
| w3lib | 36.67 | 26 | Missing a control isolating a recognized mechanism |

Four of eight drafts passed construction and verification. The other four were rejected before a builder was called. All 94 fresh control receipts and their private evidence remain in the ledger. Both rankable tasks fall in the same numerical or ordering category. **Zero reached the whole-feature threshold of seven**. These four distinct implementations cannot establish the required distribution of difficulty or diversity. The two ordered component calls behind a combined result give a depth of two. They do not establish a sequential three-stage task.

Replaying the ledger checked 229 jobs including 203 physical guest executions with zero interrupted or pending jobs. The first reservation to last completion took 598.13 seconds. Cumulative guest time was 454.87 seconds. The four independent builder processes took 136.51 seconds in total. Maximum reported individual guest RSS was 64,220 KiB. The local run folder held 18,321,555 logical file bytes at measurement. Some other development and test processes ran concurrently. These figures cannot establish isolated timing performance.

The clean repetition used a separate, empty working directory under the private H8 root with the same Python code, registered mirrors and copied V12 image descriptor and wheel caches. In 89.45 seconds, 29 new guest executions reproduced all eight public filesets and tickets, source outcomes, IDs and ordering. The ordered public digest was `ddfae88990fec28adfb71911b34c62ee956a0bebba963ff7f55daa7d50dd132f`. The repetition rechecked generation only. Replaying the private parent ledger independently rechecked the stored control decisions. No repeated builder counted as a new draw.

### Wider discovery check

The separate `coverage-01` run used the same code, 18 selected development projects, one draft per project at most, and a zero builder allowance. Seventeen projects qualified for tracing. The Cachetools trace reached the attribution or event limit. The run nominated 2,225 groups and retained 10 drafts. Eighty offline guest executions took 221.64 seconds in total, with a maximum reported individual RSS of 188,668 KiB. Elapsed time was 234.63 seconds. Logical file size was 15,033,471 bytes. Replay checked 109 records. The runs overlap and their counts cannot be added. Neither one is the locked scale campaign.

## Development trail and regressions

- The original H7 comparison solved 96 of 96 scorable primary attempts in a median 120.78 seconds. None of those outcomes was reused as H8 evidence.
- Early discovery exposed missing dependencies, missing version data, fixture leakage, source paths required during import and tracing caps. The guest verifies pinned dependency bytes at load time. The builder cannot change which dependencies are selected by editing imports.
- Initial builders for Webcolors and Boltons passed project tests but had at least one body matching the reference after normalization. These development rejections stayed recorded. A matching expression alone does not demonstrate that a builder saw the reference.
- In `smoke7` the Webcolors alternate passed two full suites and three example sessions in each. Twenty physical control receipts passed. The separate More Itertools alternate passed the full suite twice but its material counterexamples initially received no credit. A minimal real guest test showed a reported line of 878 inside the framework for an assertion on line 5 of the test file. Selecting the innermost frame in the collected test file fixed this. A separate diagnostic check of the original alternative, `diagnostic-01`, passed 24 fresh control receipts. This is a regrade of an existing solution.
- `scan9` recorded 489 candidate seeds and 15 drafts across five healthy projects. A single four-operation group could be linked to complete private assertions after allowing a public module to import itself and resolving local assertion helpers. The other groups remained unsuitable. Overlapping projects across editions receive no extra credit.
- `development-01` failed when a reader held an open SQLite cursor while a physical observation was saved. The resulting interrupted jobs remain in that ledger. Regression tests reproduced the lock with both an open iterator and a snapshot transaction. New campaigns use SQLite write-ahead logging, bounded cursor pages and a separate writer lock. During `development-02` a read-only snapshot stayed at 43 completed jobs while another reader observed 44. No reader reclaimed the writer's reservations.
- Interrupted physical calls are terminal. The resume operation seals abandoned reservations and reports the number newly recovered. A full restart of arbitrary interrupted sources is still unproven.

## Timing and scale diagnostics

The H8 timing diagnostic searched 10,849 historical rows with an inherited Cachetools workload. With a cap of eight covered changes, four reached measurement. Three failed native correctness or inventory checks. One passed the nomination filter. Its limiting comparison was 28,725,459 ns versus 1,722,625 ns, about 16.68 times faster. No performance task qualified. The workload had prior exposure, exclusive CPU conditions were unverified, and the admission controls and independent solution were incomplete. This is a timing comparison of implementations, with zero evidence of agent speed failures.

```sh
.venv/bin/python -m tools.lg3_h8 profile --replay-profile 887636ec0307ac5c34a042627bc548941fcf578e5091e4ec0ff96ff8733e2fc1
```

On the larger NetworkX project the original two clean guest baselines completed in about 57 and 59 seconds. The 300-second instrumented attempt failed at the Docker boundary. The guest trace is incomplete. No credit is taken for that project's 4,397 passing tests. A longer trace allowance is separate from the 30-minute solver budget.

## Runtime and cost interpretation

The [component bounds](plan.md#algorithms) describe the intended scaling envelope. Current implementation keeps one project's trace and grouped sets in memory. A posting with p selective owners contributes up to p squared group comparisons before neighbor truncation. The cap of 64 keeps that term bounded. Parsing functions repeatedly in large modules, full-suite guest launches for controls and sustaining a complete integration witness are practical limits. Each development job has a durable reservation. Up to 128 job keys are read per cursor page. Full ledger audit is linear in stored evidence bytes before semantic revalidation. Peak host memory, human audit time, campaign-wide time ceilings and throughput at 10,000 eligible seeds have yet to be established. The byte allowance covers ledger and blob admission, with extra disk usage for builder transcripts and auxiliary files.

## How much usable source is there?

The first read-only audit used the same producer revision as `development-02`. The combined local catalog had 78 development entries. The source loader could reconstruct 56. Twenty were unavailable or exceeded Git admission limits, one suite had drifted and one source boundary was ambiguous. No confirmation source was opened.

For each reconstructible tree, index whole function bodies that are safe to remove. Resolve calls to public functions and same-class methods using the control analyzer. Count a function when it can call at least two other eligible operations. Ignore runtime coverage for this first upper bound. The real implementation also requires both calls in the same test and proof that removing each callee independently breaks integration. A function that appears in two overlapping cuts cannot be reused for two task lineages.

| Static rule for the combining function and the two component operations | Combining functions | Projects represented |
|---|---:|---:|
| Current public example rules on all three | 31 | 10 |
| Current public example on the combining function and four or more words of documentation on components | 59 | 13 |
| Documentation plus input and output annotations on all three | 60 | 16 |
| Four or more words of documentation on all three | 234 | 27 |
| Public visibility alone | 479 | 38 |

That edition admitted 967 individual operations to this static screen. Its 31 possible combining functions already fall short of the panel size before health, duplication and failure controls. The 234-row documentation comparison includes 70 NetworkX operations, 51 mpmath operations and 33 Pydash operations. None of those three projects completed full qualification here. The remaining 80 possibilities would still require complete public contracts, two correct implementations, counterexamples, non-overlap and difficulty evidence. Counting documentation as executable evidence would invalidate the experiment.

A second check looked at test assertions on 10 projects with reusable trace inventories. It found 144 same-test combinations. Of these, 119 shared the same JMESPath visitor dispatch operation. Repeatedly remove all groups containing the most frequent remaining operation, with deterministic ties. This gives a cover of size 17 across the 10 projects. Any subset of disjoint groups must use distinct members of this cover, so 17 is an upper bound for independent groups in that sample. No combination produced three admissible requirements through the current assertion compiler. Unsupported literals, dynamic receivers, test statements and examples were recorded. This does not exclude other feature shapes or additional projects.

Private diagnostics are `static-capacity-01.json`, `static-capacity-02.json`, `assertion-supply-01.json` and `assertion-overlap-01.json` under the H8 root. These are feasibility measurements outside the locked acceptance campaign.

## Follow-up search for depth

The first three verified tasks each had one combined operation depending on two component operations. A three-operation task can therefore still be only two steps deep. The follow-up looks for two successive composition points in the same individual trace. It excludes immediate cycles and cuts above twelve functions. It does not create links across parameter variants or independent tests. A nomination remains provisional until controls prove each dependency.

The first deeper extraction produced one seven-operation and one five-operation Webcolors starter. The former broke 99 checks and preserved 583. The latter broke 515 and preserved 167. One was rejected for a delegated assertion and one for an invocation that checked only that every public name resolves. The updated contract reader follows unambiguous public delegations and recognizes calls without assertions solely as protections. Neither can supply a missing positive or a targeted negative witness.

Use a new development manifest with `"nested": true` to exercise this separate search. The follow-up ran on ten development projects under `nested-01`. It reached 1,248 nominations and two deeper drafts, both Webcolors. Both overlap earlier work, so they cannot fill extra seats. The original whole-feature run and later nested search have distinct producer digests. Replays preserve the original observed outcomes. Later contract changes can make formerly declined drafts eligible in a fresh edition.

## Reproduction and version boundaries

The base checkout is `feature/coding-rl-v1` at `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d` with local H7 and H8 changes. CPython 3.12.11 and Ruff 0.17.7 were used. Builder policy requested `gpt-6.3-astra` at medium effort with `codex-cli 0.180.0`. Only the independent builder used the local agent. The pilot and primary solver were never dispatched. This study used no external grading, paid API, publication, CI deployment or training.

| Frozen development input | Digest |
|---|---|
| Development and coverage producer | `15e07973d53b6ca126b4e520144f01b2bec5f290d46a3b7e1ff8ee2544c03338` |
| Nested producer | `689fad9f20618a1944e4217bbf098957ec981babc7bdcf5781f3221325a4b2fc` |
| Iterator development | `cd3fe6935ecf2a7d514b59d020cfea033610964a61cd0472b2666fc0b3b17245` |
| Screened development | `4d77017b6644c04f6e6aefdffd62318e2e03f0429e56b8a62862d5e43f71af34` |
| Cumulative reconstruction | `1b3e7a1184f3e20e446d6f49ce7428f0a5e53fb7f4fda59e272e4f893ade2a2e` |
| Fallback diagnostic | `8697c9ddb057c36725a73ea7bb20b4f8263620e6dc9471c2d86b1d0e112e7f6a` |
| Screened repeat and latest source audit | `c22ec73c8e0030a27fb82ef385dd1db96bdee9b67fa06003e126c58f3bcd95ac` |
| V12 image | `sha256:7189091553a7785e0368048e346a4b9ec27a0b73884a539d4c160f43db622525` |
| Reserved manifest | `d58167cd8ae5b5ceec02a23cf572504524a27d8fab21db582d212c72c308f4e8` |

The version identifier binds source content. It cannot reconstruct a past dirty working tree by itself. The current code can replay stored evidence, and a new production experiment would require a fresh freeze of the exact checkout and a complete resource manifest.

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
ROOT=results/full-application-rl/v13/local-generation-v3/h-v8
.venv/bin/python -m tools.lg3_h8 replay --run "$ROOT/development-02"
.venv/bin/python -m tools.lg3_h8 report --run "$ROOT/development-02" --public
.venv/bin/python -m tools.lg3_h8 replay --run "$ROOT/coverage-01"
.venv/bin/python -m tools.lg3_h8 freeze --run "$ROOT/development-02" --phase pilot
```

The final command is expected to reject the missing pairs. It must not dispatch any agent.


## What changed after the first run

**A structural threshold was reached once. No fresh pilot slot was earned.** In `nested-01` the seven-operation conversion and lookup feature passed 42 control executions. It lacked a discriminating mechanism witness. The five-operation conversion feature passed 30 controls. Its score was 7 of 14. Two points came from a three-node path, two from five requirements, one from a numerical boundary and two from four protected neighbors. It had one production module, zero tested state transitions and no measured speed constraint.

The two independent builders returned in 36.04 and 40.16 seconds respectively. Their role was to check whether a distinct solution exists. Two of the five functions in the second task simply combine other calls. The builder times and the small implementations are reasons to be cautious about the score. Neither builder was an evaluated agent. The earlier four-operation draft overlaps the seven-operation case. The earlier three-operation conversion overlaps the five-operation case. These are development exposures even though the four-operation draft was declined before construction.

### Cumulative reconstruction

The new `stage-check` command replayed the ranked parent, mapped its evidence to a dependency graph, restored complete sets of bodies in dependency order, and ran the unmodified full guest suite twice per prefix. The parent ledger and ranking were unchanged. `stage-replay` reproduced the six executions from their bound records without dispatch.

| Restored behavior | Operations present | Checks newly passing | All passing | Still failing |
|---|---:|---:|---:|---:|
| Untouched neighbors in the starter | 0 | 0 | 167 | 515 |
| Convert a name to hex, hex to RGB and RGB to percentages | 3 | 66 | 233 | 449 |
| Convert a name to RGB | 4 | 446 | 679 | 3 |
| Convert a name to RGB percentages | 5 | 3 | 682 | 0 |

No earlier passing check regressed. This is a working reference sequence. All five whole-body omissions yielded unimplemented operations at the dependent checks. A staged admission additionally requires a predecessor-specific assertion failure with evidence of data or state flow, isolated local checks, and a workspace and prompt which cannot reveal future requirements. The original docstrings in a whole-feature starter reveal the later work. The diagnostic grants zero C or E admissions. No agent was shown these stages.

### Source recovery and screening

- A failed Marshmallow collection reproduced when the generic pytest command collected type-checking fixtures. Only existing, literal subdirectories declared by the pinned project's `tool.pytest.ini_options.norecursedirs` under a test root can now be excluded. All files remain available, and the guest records each exclusion. Glob patterns, complete roots, paths outside the suite and arbitrary options cannot pass this adapter. In `suite-fixed-01` both clean suites passed 1,198 tests. Date strings computed at collection time changed the test IDs. Qualification correctly rejected the project for inventory drift.
- Pydash's later suite depended on a missing typing plugin. A new registration pins development to its pre-plugin parent `f2740b55e59defb87ed6f1faec48b1c3b15565e3`. The previous registration is retained. The first guest terminated during a time-based loop. A diagnostic observed 349,328 KiB maximum RSS entering the next test. The worker now handles repeated deprecations once per location, retaining explicit warning filters. A regression reproduced 2,000 copies from one site. Two whole-suite probes used less than 48,000 KiB each. Both passed 1,830 checks and failed the same callback arity check. No exception was granted. Python Utils and Validators also failed intact baselines. The independent Python Utils v5.0.0 health probe failed 41 checks with 3,840 passes and 941 skips. Three older release trees had zero combining functions under the public example screen. Their results did not replace the registered pin.
- The original extractor skipped a function even when only its nested helper yielded. Edition 2 tracks the function's own scope. A removed synchronous generator remains lazy and raises when consumed. The new iterator test initially had zero eligible bodies. It now verifies deferred failure, byte-exact reversal and an empty iterator shortcut. Async generators remain unsupported. The initial replay after this change requested an omission the old producer had never made. Each new plan now pins the syntax index edition. Legacy evidence uses the original index for neighbor replay.
- In `lazy-01` four of seven sources qualified and produced 1,333 seed nominations and twelve drafts. A four-operation More Itertools cut took a place before its private assertion links were known. The new optional `screened` mode admits only witnessed compositions, checks the public session and all private requirement links before reserving a draft, and records failures. It tries at most eight cuts per seed. A smaller group must appear in the same real test. This is pre-selection, with no replacement of a frozen task or failed builder slot.
- `screened-01` qualified all six inputs and nominated 1,424 seeds. It tried 15 cuts. Six passed draft screening across four projects. Six losses were unattributed checks, one lacked a documented assertion, one lacked a private positive and one required an unsupported example import. No builders were budgeted. Compared with `development-02` and `nested-01`, all six drafts were already exposed. Two disjoint cuts are connected through an older larger extraction. Five distinct groups remain when those links are included, zero fresh.
- The assertion compiler can produce inspection drafts. Independent construction currently requires the documented route. The screened option does not offer a way around this limitation.

### What the new fallback check measures

A simple two-provider return sequence can nominate a dispatch rule. The verifier bypasses only the first non-null choice. It requires an assertion failure on an input which reached the first provider and did not need the second. Another input must use the fallback and still pass with the first choice bypassed. Independent omissions of both providers and the consumer must establish that distinction. Reassigned results, unrelated constant branches, a repeated provider, an incorrect assertion location and a fallback that was never used are rejected.

The original w3lib feature failed mechanism classification. In `fallback-probe-01`, bypassing the first choice broke five checks while 236 still passed and the original 76 skips remained. In `diagnostic-02` the retained, authenticated builder output passed 28 fresh controls and supplied a compatibility and dispatch witness. The reconstructed score before any neighbor probes was 2. This recheck cannot revise the parent or provide a new task. The earlier numerical witnesses and this separate development result support two observed categories across editions. The generator currently has narrow recognition rules for numerical boundaries, parsing and dispatch. The twelve-category taxonomy alone cannot satisfy the ten-category diversity requirement.

### Revised capacity bound

After the index change, a historical Pydash pin and another intake pass, the catalog contains 82 development entries. Of 17 additionally pinned mirrors four passed registration, all with zero public example markers. A further requested remote was unavailable. No reserved family was mined. The runbook calculation now reconstructs 60 projects. Twenty remain unavailable or beyond the Git bounds, and two fail other source checks. The following figures are from `static-capacity-04.json`.

| Combination rule | Possible combining functions | Projects |
|---|---:|---:|
| Public examples throughout | 37 | 10 |
| Public example on the caller and prose on the callees | 67 | 13 |
| Documented and typed throughout | 72 | 16 |
| Prose throughout | 276 | 28 |
| Public visibility alone | 565 | 41 |

The 37 include 14 Pydash, two Python Utils, one Validators and one NetworkX combining functions. Those four projects did not pass the complete health and trace checks. The other 19 possible combining functions span only six families. Overlap, independent construction, exact private evidence and coverage requirements reduce supply further. Even the optimistic 37 becomes at most 31 under the calibration family cap, before checking any tests. The calibration protocol requires 40 whole features alone, plus 30 staged, six timed and four combined tasks. This bound applies to the implemented documented combining rule on these development pins. It says nothing about the contents of reserved sources, which remain closed.

An additional feasibility check allowed prose in place of executable examples on the 17 complete coverage traces. Several potential groups shared the same text-conversion utilities. Multiple candidates also lacked direct test callers. This relaxed screen is diagnostic only. An automatic source of independent, executable examples and positive evidence for different feature shapes would have to be tested before counting any increase in supply.

## Follow-up costs

| Development ledger | Total jobs | Physical guest runs | Guest seconds summed | Elapsed seconds | Max individual guest KiB | File bytes |
|---|---:|---:|---:|---:|---:|---:|
| nested-01 | 174 | 155 | 210.23 | 291.72 | 51,512 | 28,116,314 |
| lazy-01 | 59 | 39 | 109.44 | 112.99 | 217,196 | 7,484,198 |
| screened-01 | 59 | 46 | 92.76 | 96.23 | 188,664 | 5,847,866 |
| boundary-01 | 8 | 6 | 7.35 | 7.52 | 34,960 | 780,464 |
| diagnostic-02 | 63 | 62 | 144.65 | 145.10 | 48,324 | 4,578,703 |

Elapsed time uses the outer reservation timestamps. Some runs overlapped regression tests. Figures reflect logical file sizes at inspection. Host peak RAM, exclusive timing stability and review time remain unmeasured. An alternate tracing prototype using Python monitoring also timed out on NetworkX after 300 seconds. It was discarded.

The syntax pass visits each statement in its scope. A call site with d eligible distinct component operations proposes the complete group plus at most seven ordered pairs for 2 ≤ d < 12. The per-seed limit is enforced across all nominations. The overlap check indexes individual edited intervals and five-token implementation shingles, then closes exact and near matches transitively. Sorting I intervals costs O(I log I). Pair comparisons can be quadratic in the number of drafts sharing a predicate. Stage reconstruction topologically orders R requirements and E edges in O(R + E) work before up to five cumulative suite pairs. Executing real suites dominates the graph work here.

## Repeat, test and handoff record

The screened repeat `screened-02` on the final producer reconstructed the ordered six public views byte for byte, including IDs, prompts and starter files. The observed digest of the encoded list was `8e91a89e728e13faa19eb6eff4b9d179c5c60f4cc1e0cdadec01b02d89f18e0e`. All source seed IDs, cut outcomes and loss records matched. A fresh output directory took 122.24 seconds with concurrent integration tests. The ledger held 59 jobs, including 46 guest executions, 117.86 summed guest seconds, 188,768 KiB peak individual guest RSS and 5,847,849 logical bytes. An in-process repeat of generation on the completed ledger took 0.01 seconds, added no jobs and left all 59 records replayable. This checks reuse of completed work. A crash during dispatch is a separate test.

The additional four inputs in `intake-12` yielded one healthy baseline and trace and no eligible seed. Soup Sieve, Chronyk and Dacite failed their baseline. Whichcraft could be traced. Development inputs were registered before execution. No source content was published.

Run these from the repository root with the environment in [the runbook](quickstart.md).

```sh
H8_GUEST_TESTS=1 .venv/bin/python -m pytest -q tests/full_application_rl/v13 --tb=short --durations=8
H8_GUEST_TESTS=1 .venv/bin/python -m pytest -q "$TEST"/test_h8_*.py --tb=short
.venv/bin/ruff check "$PKG"/h8*.py "$TEST"/test_h8*.py tools/lg3_h8*.py
.venv/bin/ruff format --check "$PKG"/h8*.py "$TEST"/test_h8*.py tools/lg3_h8*.py
git diff --check
```

- The first V13 run encountered 14 failing tests while the qualification function was still missing. The next two runs passed 2,400 and 2,429 tests respectively. The fourth run passed 2,447 tests with 52 skips in 553.58 seconds. It started before the final fallback and overlap edits. Its collection predates those additional tests.
- The final focused run with the updated implementation passed all 405 H8 tests in 83.78 seconds. Ruff checked all 25 Python files. Formatting and whitespace checks passed. Logs are `v13-integration-01.txt` through `v13-integration-04.txt` and `h8-final-02.txt` in the private root.
- The 52 skipped V13 cases are outside H8. They depend on local source mirrors, cold diagnostic results, control receipts, private archives or older recorded experiments. No skipped case contributes positive evidence.
- Public inspection of the ranked nested candidate exposed only its identifier, status, origin, prompt and six production files. Replay checked 229, 109, 174, 59, 59 and 59 jobs for development, coverage, nested, iterator and the two screened studies respectively. The pilot feasibility command rejected the missing B and D pairs before any solver dispatch.

The limiting step is obtaining many independent feature contracts with observable behavior. New research should first measure how many self-contained feature changes have a usable public specification and independent acceptance tests even when they have no example in a function docstring. A separate held-out test must distinguish the behavior of the removed feature from its neighbors. Compare automatic yield and control failures on development sources before committing any new pilot budget. Avoid spending the reserved families or raising the timeout to offset low supply.
