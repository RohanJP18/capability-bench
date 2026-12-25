# V12 repository repair data — engineering review

## Local expert dataset and paired model study · 2026-12-22

**52 supervised examples are ready for local inspection. The development tasks were too easy for both models.** This release tests whether a function-level patch restores specified behavior in a real Python repository. It does not establish transfer after training or performance in unrestricted coding sessions. The [original discovery record](#original-offline-discovery) remains below.

| Question | Evidence | Interpretation |
| --- | --- | --- |
| Does the data come from real software? | Five upstream projects, seven locked revisions, source, dependency and license digests. | Real library source with selected native tests. Only two defects came from actual parent and fix commits. |
| How much remains after review? | 599 original candidates and 10 new dependency tasks. Starting from 552 original retained tasks, exclude 202 and add nine. | 359 eligible tasks. Training 167, development 64, test 128. This is a development corpus. |
| How many different repairs? | 24 behavior groups in the cleaned original corpus plus nine caller and helper interactions. | 33 manually defined behavioral mechanisms. Counts collapse parameter changes and exclude combinatorial pairings as new mechanisms. The taxonomy has no independent human validation. |
| Does a correct patch pass? | Reference and alternate passed behavioral checks on 359/359 retained tasks. All 359 unchanged starters and 673 additional invalid or incomplete control checks failed. | Counts are task-control associations. Some tasks share a control or reference. A finite suite cannot prove equivalence for every input. |
| How many require work across files? | 79 multi-file, including eight coupled two-file cases and one coupled three-file case. | The other 70 are independent defects in different files. Only nine have joint-failure evidence. |
| Did the models have room to improve? | 30/30 successes for each of Astra and Sol. Ten paired task-level ties. | No observed binary reward variation for either policy in this slice. No training gain or rank ordering follows. |
| Is the expert set independent of search scripts? | 13 fresh Codex contexts produced 91 answers. One belonged to a rejected task. Each of the 90 eligible answers passed two fresh grades. | 26 expert rows removed for similarity to held-out work, 12 for repeated function sets. The 52 retained single-turn edits exclude all 48 legacy script examples and all API development attempts. |
| Is arbitrary agent execution ready? | Live Docker BuildKit self-tests and bounded replay passed. Detached Docker start timed out after 30.125 seconds and was cleaned up. | Only pinned, reviewed inputs may use this execution path. General shell support remains unverified. |

### Architecture and trust boundaries

```mermaid
flowchart TD
    A["Pinned upstream archives and licenses"] --> R["SQLite catalog · seven revisions"]
    W["Pinned Python base and four hashed wheels"] --> I["Local image registry · one reusable image"]
    R --> G["Historical replay · function mutation · dependency graph interventions"]
    G --> C["Reference, alternate, no change, wrong and partial fixes"]
    I --> C
    C --> S["Separate repositories and quarantine overlapping components"]
    S --> D["Development · ten matched inflection tasks"]
    S --> T["Training · public ticket, source excerpts and example"]
    D --> P["Freeze prompt and budgets · reserve cost before each POST"]
    P --> A1["Astra and Sol · three attempts per task"]
    A1 --> H["Review patches and pin digests"]
    T --> E["Independent Codex contexts · manual edits only"]
    E --> H
    H --> V["Fresh non-root Docker worker · no network · writable temporary files only"]
    I --> V
    V --> Q["Host compares behavior and exact native test inventory"]
    Q --> B[("SQLite evidence and exclusions")]
    B --> F["Saturation on development enabled a three-file formatting case"]
    F --> G
    B --> M["Training only · one per function set · assistant-only loss"]
    M --> X["Versioned JSONL and Parquet · compare with canonical rows"]
```

The controls are independent of submitted code. The grader compares observable values to literal outputs on the host and checks the full selected upstream test inventory. An exception during infrastructure setup receives no numeric reward. Candidate behavior is evaluated in separate Python processes. Grading code and native tests are visible to the reviewed worker during verification. Arbitrary hostile patches are outside this trust model.

### A repair where all three files matter

A duration representing 1,500 years displayed as `1 496 years`. The consumer divided by 366, the renderer added one, and the locale helper returned a space. The recorded expert response contains three edits. A subsequent diagnostic replay applied each edit in order. The replay is separate from the expert supervision.

| Action | Observed output | Visible example |
| --- | --- | --- |
| Reset to the injected defects | `1 496 years` | Fail |
| Correct the number conversion | `1 495 years` | Fail |
| Restore 365-day years | `1 500 years` | Fail |
| Restore the thousands separator | `1,500 years` | Pass |
| Submit into a fresh grader | 212 native passes and every required behavior | Reward 1 |
| Reset | Original output and source hash | Fail as expected |

A hidden 2,201-year input failed for each of the three states with exactly one remaining defect. The test detects which change is missing even when fixing one component initially makes the displayed value less accurate. This is a controlled defect on a real call chain. It is not a historical bug report.

A different case tested grouping a rectangular product by row. A faulty implementation used width plus one. One hidden fixture had only one row, so the faulty grouping still produced the right answer. That case and the associated demonstration were excluded. Its observed evidence remains in `edge_rejected`. A future protocol should add a non-square input with multiple rows.

### How the model comparison ran

Rohan authorized a separate V12 ceiling of USD 30 and named Sol 6.2. Astra 6.2 was selected as the same-generation comparator. The paid protocol hash is `f0c5b917f6d794f53ebdf77d087481170da5587dd39c13492a18892d10fe7feb`. The one development repository is inflection. Select one seeded example from each of the ten distinct pairs of five functions. The public prompt contains all five function excerpts, two behavioral reports and their visible examples. All calls used low effort, up to 1,800 output tokens and a 180-second transport deadline.

The tool interface expects one structured `test_patch` request, including named locations, a fault category and exact substitutions. The host validates and tests each proposed edit. The protocol allows a revision if the visible examples fail. No attempt needed that branch. The runner stops for review on unexpected or unpinned outputs. General autonomous repair after an invalid answer remains untested. No chain of thought was collected. Category accuracy measures observable diagnosis only. Source excerpts and reproducer names make localization easier than open-repository search.

| Measure | gpt-6.2-astra | gpt-6.2-sol |
| --- | ---: | ---: |
| Fresh responses / scheduled | 30 / 30 | 30 / 30 |
| Mean pass@1, pass@2, pass@3 | 100%, 100%, 100% | 100%, 100%, 100% |
| Exact localization / category agreement | 30 / 30 each | 30 / 30 each |
| Valid edits / visible passes | 30 / 30 | 30 / 30 |
| Hidden failures / regression failures / infrastructure failures | 0 / 0 / 0 | 0 / 0 / 0 |
| Recovery opportunities | 0 | 0 |
| Median / P95 provider seconds | 2.29 / 3.64 | 1.88 / 2.69 |
| Input / output tokens | 32,805 / 2,649 | 32,805 / 2,831 |
| Reported reasoning tokens | 0 | 0 |
| Estimated USD including cache reads and writes | 0.224454 | 0.0579335 |

The estimator per task is `1 − choose(3 − successes, k) / choose(3, k)`. All ten paired differences are zero. These ten deliberately selected groups share code and behavior. A confidence interval treating 60 calls as independent tasks would misrepresent uncertainty. Recovery has no denominator. The six distinct resulting byte-level source states all matched the upstream AST. Each state ran twice against the selected 455 native tests and 21 behavioral cases. Reusing deterministic grades did not create extra attempts.

The scheduler stored each request before dispatch with an all-in worst-case reservation. Sixty initial requests committed USD 13.20 of conservative bounds. The full two-turn plan was bounded at USD 26.40. The usage-based estimate totals USD 0.2823875, subject to billing reconciliation. Rates and accounting follow the [Astra model page](https://developers.openai.com/api/docs/models/gpt-6.2-astra), [Sol model page](https://developers.openai.com/api/docs/models/gpt-6.2-sol) and [cache accounting guide](https://developers.openai.com/api/docs/guides/prompt-caching). No protected campaign ledger was used.

**Feedback into generation.** The program selects a three-function chain when both model profiles saturate. The chain template was authored during development, with model returns already visible. It is an adaptive discovery step. The paired study did not run on these new tasks, so there is no evidence that this change lowered the models’ pass rates. A subsequent study needs a separate frozen sample with a larger public search space and failures that enable recovery measurement.

### Curation and leakage checks

The original grouped split assigns boltons, humanize and more-itertools to training, inflection to development and toolz to test. The stricter view quarantines all descendants involving `more.take`, `more.nth`, `humanize.ordinal`, `boltons.ordinalize`, `more.ilen`, `boltons.pairwise` and `more.sliced`. They share prefix, index, suffix, counting, window or stride behavior with protected examples. This post-discovery filter was introduced before final export. The original test split had already been scored by the scripted study. It cannot serve as a pristine confirmation set.

The release checks repository, task and parent identities, normalized changes, function names and declared mechanisms. No known cross-split collision survived. An additional scan compared 391 pairs of affected reference functions using five-token shingles from normalized AST dumps. Maximum Jaccard similarity was 0.383 against a review threshold of 0.85. This heuristic cannot rule out semantically equivalent implementations or pretraining overlap.

Each expert session received only a public packet by instruction. Each packet contains disjoint affected functions. Experts shared a model family, and access constraints were procedural. A review digest pins the responses before execution. Every retained patch replayed from the starter source and passed two complete fresh grades. Repeated checks across 90 expert answers produced 70,640 passing native test executions, including repeats. Two setup failures in earlier grader development were excluded. The first involved pytest writing to a forbidden log sink. The second exposed a stack limit problem. The final configuration gives the main process an 8 MiB stack and Python-created threads 1 MiB each. This preserves a native concurrency test that starts 100 threads.

The export keeps one row per repository and affected function set, with a per-function ceiling of 14. Each row passes five binary checks covering replay, repeatability, hidden behavior, native results and edit coverage. These are admission checks, not a human rating. Rows include 33 more-itertools, 15 boltons and four humanize. Optional inverse-frequency weights give each repository one third of total sample mass. That choice can heavily oversample humanize. All 52 response texts are distinct. Of the 52 edits, 38 restore upstream bytes and 21 final file sets are distinct. Never equate the row count with the number of algorithms.

### Runtime, scale and evidence

| Component | Design and cost | Evidence and limit |
| --- | --- | --- |
| Provisioning | Hash dependency bytes and recipe once per lookup, pair image identity with each source revision. Linear in verified artifact bytes. A shared runtime avoids seven redundant builds. | First local build with warm base and wheels took 0.781 s. The next lookup took 0.250 s. Local cache measurements only. |
| Grading | Two workers, SQLite WAL, bounded pairs. Wall time is dominated by Docker startup and native suites. A slow member can hold up its pair. | 81 initial answers graded twice in 600.515 s with 10 logical CPUs and roughly 1.92 GiB for Docker. The nine boundary answers ran separately. No distributed scaling claim. |
| Isolation | BuildKit uses temporary storage capped at 96 MiB. Linux Landlock restricts writes, no-new-privileges is set, UID 65534, zero effective capabilities, no external network route. | Reset, command persistence, symlink rejection, forged-test rejection, fresh grading and reviewed three-file replay passed. Docker Desktop 29.10.2 reported a running daemon, but `docker start` still stalled on a stock image after restart. |
| Cohort audit | Expected linear work for hash membership. Comparing F normalized reference functions costs O(F² L) time at average signature length L. The current diagnostic stores O(F²) scores. | At scale, block by token similarity before exact comparisons. Measured coverage is limited to five libraries. |
| Export | Replay edits, sort N eligible rows in O(N log N) time and serialize B bytes in O(B). The current conversion holds all rows in memory. | A second build reproduced version `3704940fd3df` and matched the canonical SQLite rows with both formats. No tokenizer-specific loss mapping or training was run. |

The completion root is `results/full-application-rl/v12/completion/`. The evidence ledger is `evidence.sqlite3`. Inspect `isolation`, `interactive`, `catalog`, `edges`, `edge_rejected`, `edge_native`, `reservation`, `response`, `paired_grade`, `profiles`, `feedback` and `expert_v1`. Public packets and their answer batches remain under `public/` and `answers/`. The versioned release folder holds `train.jsonl`, `train.parquet`, `tasks.jsonl`, a dataset card, metadata and a hash manifest. All artifacts are local. Source rights require review before redistribution.

From the repository root these commands recheck existing evidence without making inference calls. The release command requires the frozen local records. The last two commands exercise reviewed Docker inputs.

```powershell
$python = 'results/capability-training/v/Scripts/python.exe'
& $python -B -m pytest -q -p no:cacheprovider tests/full_application_rl/v11 tests/full_application_rl/v12
& $python -B -m experiments.full_application_rl.v12.release
& $python -B -m experiments.full_application_rl.v12.provision
& $python -B -c "from experiments.full_application_rl.v12.provision import replay_smoke; replay_smoke()"
```

The paired and expert artifacts have separate provenance. The generated prompts and patch actions are not autonomous tool trajectories. No public release, training, commit or push occurred during this extension.

## Original offline discovery

**2026-12-22 • Local discovery • Release on hold**

V12 can produce and check a small supervised dataset from real Python libraries. The strongest evidence is six plausible repairs that matched every custom example and still failed an upstream regression. The weakest evidence concerns realism. Only two tasks reproduce a historical defect. A search script solved neither of them. No independent expert demonstrated a repair.

## How a task becomes a training row

```mermaid
flowchart TD
    S["Five upstream repositories<br/>seven pinned source snapshots"] --> B["Collect selected pytest IDs<br/>run each suite twice"]
    B --> H["Replay parent commit<br/>and linked upstream fix"]
    B --> P["Inject a faulty expression<br/>inside a named function"]
    H --> Q["Compare observed behavior<br/>with explicit expected values"]
    P --> Q
    Q --> C["Combine two measured defects<br/>only if their failing cases are disjoint"]
    C --> V["Check joint failure and both partial fixes"]
    Q --> D["Split by repository<br/>deduplicate normalized edits"]
    V --> D
    D --> W["Public source and one visible<br/>failing example per function"]
    W --> A["No-change control and bounded repair search<br/>identical starting task"]
    A --> G["Fresh hidden behavior probes<br/>then upstream regression suite"]
    G --> J[("SQLite observations, actions,<br/>rewards and exclusion reasons")]
    J --> X["Training split only<br/>replay successful repairs and mask loss"]
    X --> E["48 scripted rows<br/>JSONL and Parquet"]
    E --> U["Independent audit of stored evidence<br/>and both serialized formats"]
```

### Example 1 — a repair that passed

Task `1c1a99e7…` changes `repeat_each` in more-itertools. Each element repeats one fewer time than requested. The public example asks for the result of repeating the two letters in `ab` twice. The script read the function, ran the example and observed `['a', 'b']`. It changed the repeat count from `max(0, n-1)` to `max(0, n)`, reran the example, observed `['a', 'a', 'b', 'b']` and submitted. The grader accepted this alternative even though the upstream implementation uses `n` directly. The data records observable tool events only.

### Example 2 — a convincing wrong repair

Task `3cf6a284…` comes from the parent of the [boltons fix](https://github.com/mahmoud/boltons/commit/4aa77cddb5d06def130df6f09aefab4018fa487c). With zero splits, the parent wraps the source in an extra list. The script changed the condition from equality to inequality. Its visible example then passed. The private empty-input case still failed, so the episode earned zero. The upstream regression independently failed on the parent and passed on the fix. Another 43 upstream cases passed in both revisions.

The other historical record reproduces [empty interleaving in more-itertools](https://github.com/more-itertools/more-itertools/commit/f51a53bfd2fe9504063a33ef5f4a73e30d82d0e2). The new upstream regression exposed an indexing error on an empty collection of streams. There were 585 preserved passing cases. The script is limited to line replacements and cannot reliably synthesize a missing guard.

## Phase evidence

| Phase | What ran | What the evidence supports |
| --- | --- | --- |
| 1. Ingestion | boltons, more-itertools, humanize, inflection and toolz. Two historical pairs plus three other revisions. | Seven projections with source and license digests. Each selected native suite passed twice with identical sorted test IDs. The seven snapshots total 1,975 passing cases per pass, including overlapping revisions. |
| 2. Isolation | Two fresh unprivileged Docker BuildKit probes wrote and reread a file, then confirmed reset. A separate Docker Desktop interactive start timed out. | Trusted offline automation works. Interactive use with arbitrary agent commands remains unverified. |
| 3. Generation | 35 authored function contracts, 150 explicit input/output probes, 113 single candidates including two historical records, then 486 executed pairs. | 599 candidates. Most variations are controlled expression errors in small library functions. No claim of application-scale task diversity. |
| 4. Verification | Two observations per generated control, host-side comparison, alternate repairs, distinct negative controls, both incomplete fixes for compound tasks. | 553 qualified. Five candidates lacked sufficient witnesses, 37 lacked a distinct detected negative and four compounds failed their joint checks. The joint alternate implementation passed all 1,347 selected native cases on the five reference trees. |
| 5. Split | Hash normalized before/after function ASTs, preserve historical priority and remove one duplicate. | 552 distinct task records spanning 34 repository-qualified functions, 70 component edit signatures and 160 multi-file tasks. Two historical, 68 single procedural and 482 compound. |
| 6. Discovery | Freeze 145 tasks. Use every retained singleton, eight non-training pairs, then 67 seed-ordered training pairs. Run both policies on each. | 290 graded outcomes with zero incomplete pairs. Median script length was 14 logged actions and maximum was 101. This includes edit attempts, tests and restores. |
| 7. Curation | Exclude 145 no-change rows, 36 held-out searches and 61 unsuccessful training searches. Replay edits against public source. Compare both exports with SQLite. | 48 successes, comprising 24 procedural and 24 compound. Eighteen direct trajectories and 30 with recovery. 534 assistant message targets. Zero independent expert demonstrations. |

The first exploratory run is retained in `pilot.sqlite3`. Its controls admitted zero humanize tasks. Additional boundary values and alternative faulty expressions were developed against that pilot before the 145-task protocol was frozen. The main qualification pass was a development iteration. It cannot establish generalization.

### What the verifier measures

An episode starts from a fixed public source projection. Each affected function has a behavior description and one visible failing example. A **fail-to-pass** case is a private check the original submission fails and a correct repair must pass. **Pass-to-pass** cases protect behavior already working. The no-change control must fail. Each changed function needs another failing witness beyond its visible example. For a compound task the failed set must equal the union of its parents' failures. Either parent on its own represents one incomplete repair.

The host compares typed Python representations with independently written literal outputs. Reference, alternate and deliberately wrong variants are tested against that expectation. Both historical pairs have separate upstream regression evidence. Hypotheses and literal outputs came from the same development process, so these are still fallible. Mutation sensitivity is measured on chosen mutants. It carries no guarantee for arbitrary code.

The sparse terminal reward is `1` exactly when all specified probes and the selected native suite pass with the reference test inventory. A failed required check gives `0`. Missing evidence or an infrastructure failure has no numeric reward. No reward model or partial credit is involved. Runtime exceptions raised by a candidate on a behavior case are recorded as mismatches. A failed verification worker prevents a valid grade.

### Paired discovery results

| Split | Repository groups | Retained | Paired tasks | Script solved | No change solved |
| --- | --- | ---: | ---: | ---: | ---: |
| Training | boltons, humanize, more-itertools | 360 | 109 | 48 | 0 |
| Development | inflection | 64 | 15 | 10 | 0 |
| Test | toolz | 128 | 21 | 16 | 0 |
| Total | Five repositories | 552 | 145 | 74 | 0 |

The script solved 45/68 single procedural tasks, 29/75 selected compounds and 0/2 historical bugs. It generated local rewrites from public code, tried at most 16 edits per function and stopped at the first passing public example for that function. It had no access to the original expression, alternate repair, private cases or upstream tests during search. Grading reused native results only for identical final source states within one repository. The 32 distinct native checks vetoed five source states affecting six otherwise passing submissions. These included `DifferenceTest.test_initial` and `ChunkedTests.test_none`, a downstream use of `take`.

**Interpretation.** The script's 74/145 success rate is descriptive. The no-change baseline is zero by construction. The deterministic policy ran once on each selected task. Shared edits, targeted task selection and a single test repository make an independent Bernoulli confidence interval misleading. A pooled rate near 50% cannot demonstrate within-task reward variance, frontier difficulty, SFT transfer or superior performance over another dataset. Measuring reward variance for a target policy requires repeated independent samples on fixed instances.

### Domain and training limits

- The upstream snapshots contain Python files and licenses. The suite selection is one test file per repository. The humanize projection supplies the missing generated version constant for 4.11.0.
- Contracts specify function names and locations. Most paired defects are independent. Structural complexity, multi-file edits and action counts do not establish deep reasoning requirements.
- Holding out repositories blocks direct repository overlap. Similar operations such as prefix extraction occur in multiple packages. Normalized AST matching cannot rule out near-duplicates or pretraining exposure.
- More-itertools contributes 39/48 training trajectories, boltons eight and humanize one. Per-function-set caps cannot guarantee balanced repository representation. This is a pilot dataset for evaluating the pipeline.
- Masks are **message-level**. User and tool messages have weight zero. Reverted edits are also masked. A trainer must map these weights to token spans and review the recovery actions. No training or downstream accuracy measurement took place.
- Local source licensing evidence accompanies the pinned archives. Redistribution, commercial clearance and human review have not been completed. Keep these artifacts private.

## Execution boundaries

The offline runner creates an explicit tar context with the pinned dependencies, snapshot and reviewed job. Docker BuildKit executes as UID 65534 with networking disabled, a fresh run argument and no host project mount. The scripted policy sees only public content. The behavior grader executes trusted synthetic states in separate forked processes with a six-second alarm and a 256 MiB address-space ceiling per probe process. It receives case inputs and returns observations. Expected values remain on the host. Native tests run in new build steps. Build cache persists locally. Never use this batch route for arbitrary uploads.

The separate interactive `Episode` adapter requests one CPU, 384 MiB memory, 48 PIDs, a read-only root, no network, no added privileges, no capabilities and bounded writable temporary filesystems. These are requested limits for the interactive adapter. They are not measured limits of the batch runner. Docker Desktop created containers but did not start them even after a 180-second diagnostic. The adapter cleaned up its own containers. The Docker service was left running. Shell demonstrations remain in a review queue and require their own trusted provenance and validation before any release.

## Scale and operating costs

| Component | Work and memory | First bottleneck and scaling decision |
| --- | --- | --- |
| Source projection | For B decompressed bytes, scan O(B) time and retain selected bytes. Tree digest sorts P paths in O(P log P). | Pinned inputs and digest verification remove repeat downloads. Keep large repositories out until path and dependency coverage expand. |
| Scoped generation | A scoped change parses a module of length L in roughly O(L) time and space for ordinary syntax. F single faults admit O(F²) possible pairs. | Bound pairing to 500 proposals and filter using measured witnesses. At larger F, index eligible faults by repository and use bounded sampling before enumeration. |
| Verification | For S distinct source states and C behavior cases, at most S × C case evaluations per pass. Time per case varies. Host storage is proportional to saved observations. | Share a Docker build per trusted repository batch, fork each state and deduplicate native source checks. A separate fresh grade is required for a submission. |
| Splitting | Parse each unique before/after edit. Hash lookups are expected constant time. Ordering N records costs O(N log N). | Reuse per-edit AST fingerprints. Semantic overlap still needs independent review. |
| Collection | Two in-flight search jobs, a single transactional writer and per-task resume keys. Source transfer, repeated imports and process startup dominate. | The local Docker engine reported 10 logical CPUs and about 1.92 GiB. The two-worker choice limits memory pressure. No scaling curve was measured. |
| Curation | Linear in serialized event bytes plus sorting and source replay. Exports currently materialize all selected rows. | At larger volumes, stream SQLite reads into bounded Parquet row groups. Reruns reuse completed search records under the same protocol and never count them as new attempts. |

The 599-candidate qualification pass took **133.62 s** including repeat controls and historical checks. That is about 4.48 candidates per second under this workload. Median search time was **1.43 s**, P95 was **3.04 s** and the sum of worker times was **241.19 s**. Summed worker time excludes final grading and is not wall time. Peak memory, sustained throughput at larger scale and model cost were not measured. No paid calls were made.

## Reproduction and evidence

Use the checkout root. All run artifacts live under `results/full-application-rl/v12/`. The existing ML virtual environment supplies PyArrow 26.0.1 for export and audit. No package installation or provider key is needed here.

```powershell
$module = 'experiments.full_application_rl.v12'
$python = '.venv/Scripts/python.exe'
$arrow = 'results/capability-training/v/Scripts/python.exe'
& $python -B -m pytest -q -p no:cacheprovider tests/full_application_rl/v12
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v12 tests/full_application_rl/v12
& .venv/Scripts/ruff.exe format --check --no-cache experiments/full_application_rl/v12 tests/full_application_rl/v12
& $arrow -B -m "$module.audit"
```

The last command recomputes decisions from persisted observations. It replays logged edits and checks digests. It does not dispatch new model attempts or rerun all upstream code. Three integration tests require existing discovery artifacts.

For a new discovery workspace, run the following stages in order. Source acquisition needs public network access on an empty cache. The image must be available locally. Each stage replaces its working evidence tables. Preserve the existing run before changing a protocol.

```powershell
foreach ($phase in 'sources','sandbox','verification','partition','runtime','evaluation') {
    & $python -B -m "$module.$phase"
    if ($LASTEXITCODE -ne 0) { throw "Failed stage $phase" }
}
& $arrow -B -m "$module.curation"
& $arrow -B -m "$module.audit"
```

| Evidence | Location |
| --- | --- |
| Acquisition locks and license files inside source archives | `upstream/` |
| Collected passing IDs for each revision and repeat count | `baseline.json` |
| Source states, hidden observations, controls, action logs, grades and exports | `discovery.sqlite3` table `evidence`, keyed by stage and ID |
| Retained task profile and excluded duplicate | `diversity.json` |
| Frozen task order and policy hash | `protocol.json` |
| Split outcomes and training-only failure membership | `evaluation.json` |
| Outcomes by function membership, with compounds counted once for each affected function | `function_membership.json` |
| Batch reset and interactive availability | `runtime.json` |
| Recomputed outcome counts and checks | `audit.json` |
| Scripted examples, masks and content hashes | `scripted/7662286f3f25a14859c2d32d27e1c8b7fc8e2a39de8f58185e56cc75b50c4bb3/` |

**Verification.** V12 passed 19 tests. The combined V11/V12 run passed 199 tests and skipped four V11 modules needing PyTorch in the project environment. Ruff checks and formatting passed for V12. The offline audit reproduced all 290 reward decisions, replayed 145 submissions and matched 48 records in SQLite, JSONL and Parquet. It verifies consistency of stored evidence. It does not prove that every valid algorithm is accepted or every incorrect algorithm rejected.

**Remaining release gates.** Exercise a functioning live Docker worker and fresh shell grading with adversarial submissions. Capture and review independent expert trajectories. The working target of 50 has zero qualifying rows so far. Expand historical defect coverage and audit near-duplicates and rights. Collect repeated target-policy rollouts under a new protocol before claiming difficulty calibration. No public release, training, commit or push was performed.
