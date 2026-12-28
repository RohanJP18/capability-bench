# H9 implementation and development evidence

[Spec](spec.md) · [Runbook](quickstart.md) · [Review gates](checklists/requirements.md)

**INCOMPLETE | 0 of 10 eligible tasks, 0 of 30 live attempts.** The experiment ran out of verifiable tasks before any agent saw a prompt. It cannot establish difficulty, solve rate, diversity of qualified tasks or scale. The largest loss was mapping real changes to three publicly described behaviors that the private tests could check.

## Scope

Development only. No H9 trial result authorizes H8 release, calibration, production, training or a claim about 10,000 tasks. H7 and H8 remain unchanged. Development inputs and private ledgers are stored under the ignored `results/full-application-rl/v13/local-generation-v3/h-v9/` directory.

## Reproduction and first experiments

On the existing `feature/coding-rl-v1` worktree at `fccf4c99021fd48a4aaf9318c66ff2fd1e90dc9d`, the H8 construction entry point rejected the assertion route for the inspected JMESPath merge. The failure was `missing assertion control protocol`. The first H9 CLI command failed with a missing module. History, CLI, task, guest, control, selection and trial tests began with missing imports. Later failures included a raw Git parser treating CHANGELOG filenames as commit boundaries, nested method indentation in duplicate analysis, and a refused builder consuming an attempt. Regression tests cover all three.

The first syntax scan on 17 origins covered 2,991 nonroot changes. It found 89 structural leads in two streams. Excluding the two inspected JMESPath changes left 87. This broader filter allows changes to existing tests and single-file multi-operation changes. The original [42-lead census](research.md) used a different predicate. Do not add the two counts.

The excluded boltons rehearsal at revision `675afd8a9213a67f2dc114aeee5573d8a2ca1221` recorded eight independent Docker executions. Parent, child, starter and reference each passed 414 checks twice. The unchanged starter therefore failed the intended-difference gate. This real example cannot count as a qualified feature.

An early compiler diagnostic on the original 17 origins left 41 unexposed leads across nine origins. It recorded 53 physical pairs. The first rejection reasons were insufficient public observations for 19, dynamic assertions for eight, changes to earlier guarantees for seven, removed native checks for two, invalid execution or collection for two, and license checks for three. Zero were eligible. Subsequent compiler changes addressed input binding, receiver and nested-call resolution, simple static test loops and additive test cases. A checker failure during further diagnostics led to a source-drift guard. Interrupted diagnostic attempts are never evidence of difficulty.

A separate health-only check in `health-03` revisited 90 interrupted inputs from `diagnostic-02`. Each attempted a single native parent run. Twelve returned exit code zero, 32 returned one, 16 returned two and 23 returned four. Seven had a Docker error or timeout. One of the twelve zero exits still reported a collection issue. This explains why a zero exit alone cannot establish a working environment. None of these checks count as paired evidence in the formal run.

## What the code does

| Component | Implementation and evidence boundary |
|---|---|
| Discovery | `h9_history.py` verifies pinned development origins, reads first-parent Git data and compares normalized syntax of production operations and assertions. The preliminary scan is broader than the final public-intent screen. Unsupported histories remain in the loss report. |
| Lineages | `h9_select.py` uses H8 closure on change, API symbol, normalized operation body, predicate and implementation similarities. A whole qualified symbol acts as a conservative overlap region. Earlier H7 panel origins are excluded when precise coordinates are unavailable. This may lose independent features. |
| Reconstruction | `h9_tasks.py` builds the parent and child, private test suites, public API contracts and clause evidence. It currently supports documented Python APIs and a subset of statically interpretable pytest and unittest observations. It does not fetch external issues or PR conversations. |
| Guest | `tools/lg3_h9_guest.py` runs offline V12 Docker verification. It checks exact inventories, outcomes, skip reasons and physical identities. The separate public solver adapter carries only production code and the ticket. |
| Interactions | `h9_controls.py` groups related edits, proposes omissions, pairs and shortcuts, and requires a combined behavioral witness, independent solution and signed review through the CLI. A parser match on its own has no difficulty credit. |
| Measurement | `h9_trials.py` freezes 30 draws, verifies two grades per submission, distinguishes infrastructure from behavioral failure and rebuilds the decision. A public and private review is additionally required for zero-solve tasks. |
| Orchestration | `tools/lg3_h9.py` uses a separate SQLite store, immutable reservations, bounded policy and explicit dispatch controls. No automated result grants final LG3 approval. |

### Runtime paths and evidence

```text
history.origins -> history.discover -> selection.lineages -> ranked leads
  -> tasks.reconstruct -> tasks.nomination -> tasks.validate <-> guest.run
  -> compile_ticket -> project -> controls.propose -> controls.verify
  -> blind solution -> signed review -> selection.select -> trials.schedule
  -> trials.attempt -> double grades -> audits -> trials.seal -> trials.replay
```

The run processed the full catalog through discovery. Six surviving candidates entered validation. The next lines describe the available implementation, exercised in parts on fixtures. Every eligible submission would go through the guest. The command owns the SQLite records. The CLI does not read the diagnostic JSON or CSV to decide eligibility. The [plan](plan.md) describes the computational limits. Discovery scans bounded Git histories, parses changed blobs and keeps up to 64 small parsed summaries. Reconstruction reads full parent and child trees for each surviving change. The dominant costs here were repeated tree reads, syntax analysis and guest runs. The total host peak was not measured.

The worktree includes seven new H9 Python modules, seven new matching tests, the untracked 013 spec directory and earlier local H7 and H8 work. The tracked diff at review covered four previously modified files with 100 insertions and 3 deletions, including the existing Spec Kit pointer. The H9 sections are in the [file map](../../docs/architecture/file_map.md), [progress](../../docs/development/progress.md) and [handoff](../../docs/development/handoff.md). The index was empty. No H9 commit or external publication was made.

## Separate verification exercises

The integration suite includes an invented two-operation ordering example. The guest builds the reference, finds the expected failing assertions, verifies both partial fixes and shortcuts and stops before any paid or live builder is permitted. This exercises real Docker and pytest on synthetic input. It gives zero credit toward the ten real tasks.

The simulated 30-draw campaign has 10 solves, 20 verified failures, 60 submission grades and 40 additional control reproductions. Its replay launches no jobs. The same synthetic evidence is rejected when presented as live. The 14 protocol examples test numerical boundaries and decision precedence. None is a real agent result.

## Expanded development experiment

All 20 missing registered histories were restored as local bare Git mirrors at the approved revisions. The wider roster is the complete development catalog at preflight, independent of ranking or solve outcomes. The 12 reserved families remain closed. The registry admitted 76 of 82 origins. Three projections were ambiguous (Django, Pygments, hpack), two upstream trees contained syntax outside the supported parser (Black and SQLAlchemy), and the funcy registration differed. These six remain in the denominator.

Two clean scans in `discovery-rehearsal` and `all-01` produced identical ordered candidates, exclusion rows, graph and counts. The `all-01` registration took 27.17 seconds and discovery took 342.17 seconds on this machine while other verification jobs were running. These are observed wall times, unsuitable for extrapolating cost per hard task.

| Step | Count | Interpretation |
|---|---:|---|
| Development origins admitted | 76 of 82 | Source admission only |
| Changes compared with first parent | 13,977 | At most 200 history entries per origin |
| Structural leads | 712 | Multiple operations and distinct assertions |
| Overlap components before exclusions | 273 | A component may contain several changes |
| Exposed components | 68 | 170 lead changes excluded transitively |
| Remaining leads | 542 | 338 multiple-file and 204 single-file changes across 52 families |
| Remaining components | 205 | No task or difficulty credit |
| Upper bound after family cap | 87 | Before public evidence, guest checks, interactions, challenge quotas and blind solves |

The scan digest under the `counts` domain was `a42711985c7bf5ea2127a2ffd61e6031fd3420d7f4d4c361975cecadc8aed00e`. The edition ID was `f4b4348e47d701e61fdc236f0a91fd4b042e0fd0005caa527e0ea7fe71d8e14a`. Its producer digest was `e6bf96b096a984887aea603e5a668e2b4f36388004abc13e79e45dc25d16912b`. The ignored local source archive `all-01-source.zip` retains the 14 H9 source and test files. The base worktree and historical H7/H8 adapters are also required.

## Why candidate supply overstates likely yield

A read-only diagnostic compared the unqualified names of public changed operations with calls in the changed test functions. Of 542 leads, 398 changed at least two public names. Only 87 had two changed names in one test. Only 35 had those names together and in separate tests. This approximation misses aliases and indirect effects, and a call may be unrelated to the assertion. It is a diagnostic, never a selection or difficulty rule.

Of these 35, one failed materialization, 31 lacked three supported documented observations, two lacked a documented interaction, and one reached control planning but had ambiguous changed definitions. The most common unsupported test shapes in this subgroup were assertions outside the accepted grammar and dynamic decorators. Node counts are highly correlated within projects. They are not independent tasks.

## Construction on all 542 leads

All counts here are for `all-01`. The same candidate can have several problems. Each appears once at the first failed check. The [runbook](quickstart.md) describes the exact environment and commands. The old H8 symptom is reproducible with `.venv/bin/python -m pytest -q tests/full_application_rl/v13/local_generation_v3/test_h9_cli.py -k existing_h8_entry`.

| First failure | Multiple files | Single file | Total |
|---|---:|---:|---:|
| Could not safely materialize the historical tree | 12 | 11 | 23 |
| Could not link three distinct documented requirements and a combined behavior to supported test observations | 320 | 193 | 513 |
| Failed baseline or test collection | 6 | 0 | 6 |
| Eligible starter | 0 | 0 | 0 |

The 23 source failures comprised 11 invalid records, 5 unreviewed terms, 4 unsupported layouts, 2 unreviewed BSD texts and 1 ambiguous or missing license. Of 519 successfully materialized changes in 195 lineages across 49 families, 483 lacked three distinct supported observations. A further 30 lacked a documented interaction. These losses describe the compiler's coverage. They do not imply that the upstream changes are simple or undocumented.

Six changes in four projects and five lineages reached execution. That is already below the target of ten in five independent families, even if every execution were successful. The guest produced 18 physical records, two per check. No physical launch failed. All 18 execution IDs were distinct. Each pair matched on grade key, tree, suite, exit code and passed, failed, errored and skipped node inventories.

| Project and development revision | Observed result | Additional static obstacle when proposing partial fixes |
|---|---|---|
| Rich `f000c3149` | The parent passed 855 tests twice. The child and reference passed 927 twice each. Each had 25 skips. The private suite on the starter failed to collect because it imported new symbols including CellSpan. | Inseparable import |
| urllib3 `19caccd3d` | Missing generated version module during setup | Ambiguous changed definition |
| jsonpickle `bc6f40804` | 259 passed, 22 skipped, three collection skips for missing NumPy, pandas and sklearn. Exit code zero alone was insufficient. | A proposal exists, unexecuted |
| Rich `59b1aca63` | Missing pkg_resources during collection | Inseparable import |
| Rich `3a109ccdf` | Eight pre-existing baseline failures | Ambiguous changed definition |
| Werkzeug `671537e0e` | Missing ephemeral_port_reserve during setup | Change group limit |

The final column comes from a separate static diagnostic. It earned no qualification credit. Only jsonpickle would have reached a proposed control plan if the guest problems alone disappeared. Even for this candidate there is no evidence yet of a passing interaction test, an independent solution or a fair task.

### How much could the compiler read?

A separate read-only pass over the 519 materialized changes applied the same observation parser, recording each reason instead of discarding unsupported test functions. The per-change outcomes matched all original disclosure decisions. In changed test files, 425 changes yielded no recognized requirement, 44 yielded one, 14 yielded two and 36 yielded at least three. Only eight changes had any recognized combined observation. Six met both conditions.

The initial nomination step looks at every test in the changed files. Old tests in those files can make a candidate look promising even if they exercise behavior the starting code already supports. As a diagnostic, restrict the count to functions whose file and qualified name were absent from the parent. This approximation counts some renames and misses additions to existing parametrized tests. It does not determine which tests actually fail.

| First parser result for newly named test functions | Count |
|---|---:|
| Unsupported assertion form | 1,506 |
| Dynamic decorator | 1,006 |
| Dynamic assertion | 838 |
| Missing or ambiguous public API evidence | 568 |
| Unresolved fixture or helper | 127 |
| Ambiguous assignment | 120 |
| Other unsupported shapes | 178 |
| Recognized | 26 |
| Total | 4,369 |

At least three newly named functions were available in 372 changes. Across all 519 changes, the compiler linked zero distinct obligations in newly named functions for 504 changes, one for 12 changes and two for three changes. No change reached three this way. Of the six candidates sent to Docker, five had zero recognized obligations in newly named functions and one had a single obligation. The private diagnostic is `all-01-observation-audit.json`. Repeated functions across revisions are counted per change. These counts cannot estimate how many tasks a stronger compiler would pass.

### Which part needs to change?

A second diagnostic looked for partial-fix opportunities before requiring public documentation. It used changed production files only. Among 542 leads, 219 could produce a candidate pair and shortcut, 88 of those retained the old test bodies under the supported preservation rules and had at least three newly named tests. Six of the 88 contained two changed public names together in a new test. Only two also used these names separately in other new tests. Neither cleared the formal disclosure gate. These name checks miss indirect calls and may count unrelated ones. They establish neither feasibility nor a hard upper bound.

A method that depends on upstream authors already writing separate checks and an integration check in a supported form has very little evidence to work with here. A useful next experiment would extract requirements from public change requests, examples and API documentation, then generate independent private checks of each requirement and their combined effect. Require each new check to run on both versions and on the partial fixes, protect the original suite and keep all disclosure and independent solution requirements. Try that first on one excluded development feature. No new experiment or change to the H9 decision rules is included in this result.

### Resource use

The environment was Darwin arm64, Python 3.12.11, pytest 8.4.2, Git 2.54.0, Docker server 28.3.2 and Ruff 0.17.7. Registration and scanning preceded a 422.70 second interval from the first recorded draft write through the last. This interval excludes work prior to the first write. The 18 guest runs recorded 80.649 seconds combined, including 53.515 seconds inside the test runner. Per-run elapsed median was 3.151 seconds and nearest-rank p95 was 9.115 seconds. Maximum reported guest worker RSS was 77,084 KiB. The main SQLite file measured 15,822,848 bytes. No full-machine peak or separate time series for queue depth was collected. These timings apply to the local machine with concurrent diagnostics.

Qualification returned `not enough independent starters`. There was no roster, freeze, independent builder request, review packet, agent draw or submission grade. Model requests, tokens and incremental model charges were zero. Time and cost per qualified task, success rate and median solve time are undefined. Missing draws are not failed attempts. The default development policy also disables live dispatch and has no enrolled reviewers. It cannot be used as a live edition.

### Replay and retained evidence

A separate process ran `.venv/bin/python -m tools.lg3_h9 replay --edition all-01`. The command exited successfully with zero dispatches. Removing only the two replay fields gave an exact match to both the original construction output and the report, including the incomplete result. The study contains 542 completed candidate decisions, 18 guest records and 18 physical identity records. The registered producer still matched after the test additions.

The authoritative file is `h-v9/all-01/study.sqlite3` beneath the local results root. Sibling files `all-01-preflight.json`, `all-01-discover.json`, `all-01-construct.json`, `all-01-report.json` and `all-01-replay.json` are stage summaries. Other files with `static-check`, `observation-audit` or `interaction-audit` in the name are read-only diagnostics. Replaying rejected candidates gives no live agent evidence.

### Status by sprint

| Sprint | Implemented and exercised | Evidence still required |
|---|---|---|
| 1 | Reproduced the smaller census. Two full discovery results agreed. | Structural capacity exceeded ten. Only six leads had supported public behavior and integration evidence at nomination. The full discovery exit remains open. |
| 2 | The compiler, projections and Docker checks ran. | Zero eligible real starters. Even the first successful real end-to-end example is outstanding. |
| 3 | Partial fixes, shortcut checks, selection and review binding passed fixture tests. | No independently solved and reviewed tasks, no eligible challenge categories and no ten-task roster. |
| 4 | A simulated 30-slot campaign exercised scheduling and double grading. | No real draws and no measured difficulty. |
| 5 | The offline decision examples passed. | No live decision, task matrix, per-task judgments or live replay. All six [evidence checks](checklists/requirements.md) remain open. |

### Verification

From the repository root with the environment in the [runbook](quickstart.md), `T` denotes the local generation V3 test directory.

| Command | Observed |
|---|---|
| `H9_GUEST_TESTS=1 .venv/bin/python -m pytest -q "$T" -k h9 --tb=short` | 368 passed, 1,019 deselected in 34.24 seconds, including two Docker integration tests |
| `.venv/bin/python -m pytest -q tests/full_application_rl/v13 --tb=short` | 2,804 passed, 63 skipped in 717.74 seconds before the final eight test-only additions |
| `H8_GUEST_TESTS=1 .venv/bin/python -m pytest -q "$T/test_h8_cli.py" --tb=short` | 32 passed in 54.71 seconds, including nine opt-in checks skipped in the broad run |
| Ruff lint and format check | All 14 H9 Python files clean |

The overlapping suites cannot be added. Live solver isolation has a runtime probe and simulated solver tests. Real solver behavior remains untested for H9. The private source archive reflects the test suite at registration. The eight later test cases cover missing pins, forks, generated source, renamed parameter variants, exposure by renamed operations, independent scans, storage denial and the original H8 rejection. They did not change the registered runtime.

## Project counts

The private per-project export is `all-01-funnel.csv`. The table lists all registered projects, including those rejected before scanning. "Found" counts changes with structural evidence. "Excluded" counts overlapping changes and "Leads" counts the remaining changes. "Too few" means fewer than three distinct linked observations. "Executed" counts candidates sent to the guest. Each failed before qualification.

<details>
<summary>All 82 survey rows by project and ancestry family</summary>

| Project | Family | Visited | Found | Excluded | Leads | Source loss | Too few | No joint check | Executed | Eligible |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kludex/uvicorn | same | 200 | 16 | 0 | 16 | 11 | 5 | 0 | 0 | 0 |
| KoffeinFlummi/Chronyk | same | 61 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| PyCQA/isort | same | 200 | 11 | 0 | 11 | 0 | 11 | 0 | 0 | 0 |
| SethMMorton/natsort | same | 200 | 8 | 0 | 8 | 1 | 7 | 0 | 0 | 0 |
| Suor/funcy | not admitted | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Superbird11/ranges | same | 52 | 1 | 0 | 1 | 0 | 1 | 0 | 0 | 0 |
| Textualize/rich | same | 200 | 4 | 0 | 4 | 0 | 1 | 0 | 3 | 0 |
| WoLpH/python-utils | same | 200 | 26 | 0 | 26 | 0 | 26 | 0 | 0 | 0 |
| asottile/pyupgrade | same | 200 | 8 | 0 | 8 | 0 | 8 | 0 | 0 | 0 |
| astanin/python-tabulate | same | 200 | 1 | 0 | 1 | 0 | 1 | 0 | 0 | 0 |
| dateutil/dateutil | same | 200 | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| dbader/schedule | same | 193 | 10 | 0 | 10 | 1 | 9 | 0 | 0 | 0 |
| dgilland/pydash | same | 200 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| django/django | not admitted | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| dpath-maintainers/dpath-python | same | 162 | 5 | 0 | 5 | 0 | 5 | 0 | 0 | 0 |
| encode/httpcore | same | 200 | 6 | 0 | 6 | 0 | 6 | 0 | 0 | 0 |
| encode/httpx | same | 200 | 5 | 0 | 5 | 0 | 5 | 0 | 0 | 0 |
| encode/starlette | same | 200 | 14 | 0 | 14 | 0 | 14 | 0 | 0 | 0 |
| facelessuser/soupsieve | same | 200 | 25 | 0 | 25 | 0 | 25 | 0 | 0 | 0 |
| fastapi/fastapi | same | 200 | 13 | 0 | 13 | 0 | 13 | 0 | 0 | 0 |
| hukkin/tomli | same | 200 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| jmespath/jmespath.py | same | 200 | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| joowani/binarytree | same | 30 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| jpvanhal/inflection | same | 136 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| jsonpickle/jsonpickle | same | 200 | 2 | 0 | 2 | 0 | 1 | 0 | 1 | 0 |
| konradhalas/dacite | same | 200 | 18 | 0 | 18 | 1 | 17 | 0 | 0 | 0 |
| litl/backoff | same | 200 | 9 | 0 | 9 | 1 | 8 | 0 | 0 | 0 |
| mahmoud/boltons | same | 200 | 13 | 13 | 0 | 0 | 0 | 0 | 0 | 0 |
| marshmallow-code/marshmallow | same | 200 | 5 | 0 | 5 | 0 | 5 | 0 | 0 | 0 |
| mewwts/addict | same | 152 | 6 | 0 | 6 | 0 | 6 | 0 | 0 | 0 |
| more-itertools/more-itertools | same | 200 | 15 | 2 | 13 | 0 | 0 | 13 | 0 | 0 |
| mpmath/mpmath | same | 200 | 2 | 0 | 2 | 0 | 2 | 0 | 0 | 0 |
| mrocklin/multipledispatch | same | 168 | 3 | 0 | 3 | 0 | 3 | 0 | 0 | 0 |
| networkx/networkx | same | 200 | 10 | 0 | 10 | 0 | 10 | 0 | 0 | 0 |
| pallets-eco/blinker | same | 200 | 2 | 0 | 2 | 0 | 2 | 0 | 0 | 0 |
| pallets/click | same | 200 | 27 | 0 | 27 | 0 | 26 | 1 | 0 | 0 |
| pallets/flask | same | 200 | 7 | 0 | 7 | 0 | 7 | 0 | 0 | 0 |
| pallets/jinja | same | 200 | 9 | 0 | 9 | 0 | 9 | 0 | 0 | 0 |
| pallets/markupsafe | same | 200 | 2 | 0 | 2 | 0 | 2 | 0 | 0 | 0 |
| pallets/werkzeug | same | 200 | 27 | 0 | 27 | 0 | 12 | 14 | 1 | 0 |
| pre-commit/pre-commit | same | 200 | 11 | 0 | 11 | 0 | 11 | 0 | 0 | 0 |
| psf/black | not admitted | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| pydanny/whichcraft | same | 50 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| pygments/pygments | not admitted | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| pypa/build | same | 200 | 15 | 0 | 15 | 0 | 15 | 0 | 0 | 0 |
| pypa/installer | same | 200 | 4 | 0 | 4 | 0 | 4 | 0 | 0 | 0 |
| pypa/packaging | same | 200 | 30 | 30 | 0 | 0 | 0 | 0 | 0 | 0 |
| pypa/pip | same | 200 | 29 | 0 | 29 | 0 | 29 | 0 | 0 | 0 |
| pypa/setuptools | same | 200 | 9 | 0 | 9 | 0 | 9 | 0 | 0 | 0 |
| pypa/virtualenv | same | 200 | 36 | 0 | 36 | 0 | 36 | 0 | 0 | 0 |
| pytest-dev/execnet | same | 200 | 4 | 0 | 4 | 0 | 4 | 0 | 0 | 0 |
| pytest-dev/iniconfig | same | 95 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| pytest-dev/pluggy | same | 200 | 11 | 11 | 0 | 0 | 0 | 0 | 0 | 0 |
| pytest-dev/py | same | 200 | 6 | 0 | 6 | 0 | 6 | 0 | 0 | 0 |
| pytest-dev/pytest | pytest-dev/py | 200 | 30 | 0 | 30 | 0 | 30 | 0 | 0 | 0 |
| pytest-dev/pytest-cov | same | 200 | 2 | 0 | 2 | 0 | 2 | 0 | 0 | 0 |
| pytest-dev/pytest-mock | same | 200 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| pytest-dev/pytest-subtests | same | 154 | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| pytest-dev/pytest-xdist | same | 200 | 13 | 0 | 13 | 0 | 13 | 0 | 0 | 0 |
| python-attrs/attrs | same | 200 | 7 | 0 | 7 | 0 | 7 | 0 | 0 | 0 |
| python-constraint/python-constraint | same | 46 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| python-humanize/humanize | same | 200 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| python-hyper/h11 | same | 200 | 4 | 0 | 4 | 0 | 4 | 0 | 0 | 0 |
| python-hyper/hpack | not admitted | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| python-hyper/hyper-h2 | same | 200 | 8 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| python-hyper/wsproto | same | 200 | 3 | 0 | 3 | 0 | 3 | 0 | 0 | 0 |
| python-validators/validators | same | 200 | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| python/mypy | same | 200 | 3 | 0 | 3 | 0 | 3 | 0 | 0 | 0 |
| pytoolz/toolz | same | 200 | 6 | 4 | 2 | 0 | 1 | 1 | 0 | 0 |
| pytransitions/transitions | same | 200 | 7 | 0 | 7 | 0 | 7 | 0 | 0 | 0 |
| r1chardj0n3s/parse | same | 198 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rspeer/ordered-set | same | 80 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| scrapy/w3lib | same | 200 | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| sphinx-doc/sphinx | same | 200 | 8 | 0 | 8 | 5 | 3 | 0 | 0 | 0 |
| sqlalchemy/sqlalchemy | not admitted | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| tartley/colorama | same | 200 | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 0 |
| tkem/cachetools | same | 200 | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 0 |
| tox-dev/filelock | same | 200 | 41 | 41 | 0 | 0 | 0 | 0 | 0 | 0 |
| tox-dev/tox | same | 200 | 37 | 0 | 37 | 0 | 37 | 0 | 0 | 0 |
| ubernostrum/webcolors | same | 200 | 3 | 2 | 1 | 1 | 0 | 0 | 0 | 0 |
| uiri/toml | same | 200 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| urllib3/urllib3 | same | 200 | 14 | 0 | 14 | 0 | 12 | 1 | 1 | 0 |
| **Total** |  | 13977 | 712 | 170 | 542 | 23 | 483 | 30 | 6 | 0 |

</details>
