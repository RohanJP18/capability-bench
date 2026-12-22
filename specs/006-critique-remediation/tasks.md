# V11 task quality and verifier audit

**Decision.** Use the 24 single-fault applications only for the locked development diagnostic. Keep the other 12 applications out of model sampling. A new six-entry parser error survived both seed panels on several tasks. The original verifier therefore fails the training promotion check. The separate challenge is a diagnostic and cannot change frozen grades.

## What the tasks measure

A developer reads a compact Python event report, reasons about state and repairs a wrong calculation. These are authored synthetic probes. They support comparisons between open repair, repair at a supplied location and recognition among four supplied lines. They do not establish production maintenance ability, difficulty in human hours, domain transfer or a validated training distribution.

| Range | Application semantics | Structure | Intended use |
|---|---|---|---|
| 0–11 | Hiking altitude, descent from a prior summit, earliest maximum, repeats, returns, consecutive positive elevations | Two implementations per contract, one fault each | Development |
| 12–23 | Card balance, overflow, shortfall, refused withdrawals, fees, freeze after refusal | Two implementations per contract, one fault each | Development |
| 24–29 | Six contracts reused from development | New program and two interacting faults across modules | Structural reserve |
| 30–35 | Receiver sign switches, runs and silence | Two implementations per contract, two interacting faults across modules | Family reserve |

A second implementation can replace a prefix accumulator with a set, counter, run grouping or a different traversal where the contract permits. For example, descent can track the greatest previous altitude and loss in one scan, or compute all altitudes and take the lowest suffix from every starting position. The reserve scans backward while retaining the lowest future altitude. All three return 7 on steps `[4,-2,-2,1,4,-7,2,5]`. A simple endpoint calculation returns zero. Multiple implementations share semantics by design. No seed increments the task count.

## Interfaces and data flow

```text
contracts.answer + fixed checks + generated pairs → cases and integer answers
private templates → tasks.build → source and edit tuples
                              ↘ tasks.public → broken files and one example
                    qualify.programs → Docker controls + fresh runtime.grade
                                      → SQLite receipts → offline replay and exports
                    diversity.describe → cluster and cross-split overlap report
contracts.challenge + new parser mutant → separate Docker grades → promotion veto
```

- `tasks.build(index, seed=81173)` returns clean files, private edits, cases and integer answers. `public` copies only the ticket, starter and first example. `choices` exposes the correct line, starter and two other wrong lines **only** to the diagnostic menu builder, which must shuffle. Public code and examples are identical across seeds.
- Each request is one object with an optional `events` list of 0–64 integers from −9 through 9. Missing lists behave as empty. Repeated events count in order and each line starts fresh. The ticket defines starting values, ties, equality thresholds, silent readings and returned metric. Wrong input types, extra keys and overlong arrays are outside the generator contract. The oracle rejects them. There is no malformed-input recovery requirement for workers. Each result must be exactly one JSON integer. Booleans, floats, exponents, nonfinite literals, objects and extra lines fail the runtime wire tests.
- The contract oracle imports no worker code. It enumerates prefixes and endpoint pairs, simulates individual card units or counts signal boundaries. Hand-computed examples and independent test literals constrain shared mistakes. Seeds 81173 and 92027 use 19 common cases plus eight generated metamorphic pairs per task. Appending zero preserves a maximum but adds one repeated altitude. Prepending zero adds one return. Appending a nonzero reading preserves longest silence. Reserve panels include 20 extra fixed counterexamples. Random cases are correlated across reports. Neither seed is an unseen assessment.
- Qualification requires the clean reference, alternate patch and another implementation to pass. It rejects every nonempty remaining fault subset, the two additional wrong menu choices when present, a program memorizing only the public example and a worker reading only two events. Every wrong program must also fail privately. Four menu output vectors must be distinct. Each fault needs a case where it alone fails among the single faults. A joint failure must differ from both singleton outputs. Early development probes exposed an uninformative card example and missing isolation or interaction witnesses. The example and reserve panels were corrected before sealing.
- The authored controls run inside Docker. Separate fresh `runtime.grade` containers use the existing image digest, no network, a read-only root, an unprivileged worker and a 7 s process deadline. The host computes all expected answers and checks each independent integer output, runtime key and per-case flag. No student program runs on the host. SQLite claims and receipts are authoritative. An interrupted claim, missing configuration, changed task, inconsistent wire or infrastructure error blocks admission. `qualify.admitted()` reconstructs the 24 private task digests. It is a screening gate only.

## Measured evidence

Real Docker Desktop runs on the local Windows host (Core Ultra 5 225F, Python 3.12.16 coordinator), two grading workers. The initial stages contain one extra authored-control container per panel. Times are wall seconds to the summary, excluding the subsequent offline readback. Per-grade timings include Docker startup. Memory peaks and human repair time were not measured. No paid calls, model draws or training in this component.

| Stage | Runtime grades | Case decisions | Invalid programs accepted | Valid programs rejected | Wall s | Median / p95 grade s |
|---|---:|---:|---:|---:|---:|---:|
| Development admission | 384 | 13,440 | 0/240 | 0/144 | 195.89 | 0.891 / 1.016 |
| Reserve admission | 192 | 10,560 | 0/120 | 0/72 | 142.97 | 1.282 / 1.771 |
| Separate challenge including both original panels | 180 | 238,548 | 14/36 on each original panel, 0/36 on challenge | 0/72 on challenge | 79.77 | 0.844 / 0.998 |

These are targeted control applications, with repeats across seeds and shared contracts. They are not an estimate of a population false-accept probability. The initial qualification eliminated all its particular wrong variants. It missed the later adversary. Admission changed neither the binary reward nor the official screen protocol.

### Veto and worked example

A new parser wrongly interprets the first value in a six-element packet as a header. Both original seeds contain the same single six-element history, `[8,-9,1,0,-1,1]`. Dropping the 8 leaves the largest drop unchanged at 9. For `[-9,0,0,0,0,0]`, the correct maximum drop is 9 and the bad answer is 0. This counterexample is a permanent regression test. The parser survived on both seeds for units 002, 003, 012, 013, 014, 015, 018, 019, 025, 027, 028, 029, 034 and 035. Eight are development tasks.

`contracts.challenge(report)` produces 2,181 requests. It enumerates all sequences through length six over each of {−9, 0, 9} and {−1, 0, 1}, removes duplicates, adds missing input and repeats the first history at the end. It covers a small subset of the full 19-value alphabet and is deliberately targeted after admission. A separate pass ran every task's reference and distinct rewrite against this oracle. Every offending parser now has a witness. `qualify.promotion_safe()` reconstructs the sealed challenge, fails closed if evidence is missing and returns **False** for the current fixtures. Do not use original-panel wins as validated training positives. A future protocol would have to lock revised fixtures and repeat admission and calibration. The measured study remains intact.

## Exposure and effective diversity

`diversity.py` analyzes the 504 historical training candidates, a conservative superset of the SFT subsets, alongside all 36 new tasks. This is a code and target overlap check. It does not reconstruct actual model action frequencies. Ordered scripted references use two initial commands, one read/edit pair per defect, test and submit. Counts of actions indicate script length only. The diagnostic itself uses a single response.

| Group | Tasks | Reference / starter ASTs | Normalized patches | Locations | Issue word sequences | Exact / normalized repair scripts | Action skeletons |
|---|---:|---:|---:|---:|---:|---:|---:|
| Legacy train pool | 504 | 10 / 54 | 38 | 30 | 26 | 24 / 24 | 1 |
| Development | 24 | 24 / 24 | 24 | 21 | 12 | 24 / 23 | 1 |
| Structure | 6 | 6 / 6 | 6 | 6 | 6 | 6 / 6 | 1 |
| Family | 6 | 6 / 6 | 6 | 5 | 3 | 6 / 6 | 1 |

AST normalization replaces identifier spellings and literal payloads, retaining node, literal and operator types. Repository digests sort module digests, ignoring filenames. A repair digest preserves the ordered before/after token sequences, with names and literal values abstracted. A location is the path to the edited statement by enclosing field, child index and statement type. Exact script hashes include filenames and line numbers. Normalized scripts retain target code tokens and the action skeleton counts only verbs. In `diversity.signatures`, `shape` means the starter repository AST. In the detailed overlap table `starter` names that field and `shape` denotes the action skeleton. The difference is intentional for the screen consumer.

The audit reports all cluster sizes and inverse concentration, total squared divided by sum of squared cluster sizes. The legacy reference ASTs have an effective count of 5.64 and largest cluster 168. The development issue count is 12 with pairs of size two. Its normalized target count is 22.15 effective, with a largest cluster of two. No cross-split exact normalized repository or complete patch sequence collisions occurred. One normalized individual repair in development also occurs in legacy train, and one in the family reserve also occurs in development. Two individual structural-reserve locations overlap development. All structural-reserve issues intentionally repeat development contracts. No family-reserve issue does.

Nearest-neighbor similarity uses Jaccard overlap on sets of four consecutive AST node types from breadth-first traversal excluding worker.py, word pairs in issue text, or triples of normalized patch tokens. The highest development-to-train algorithm score is 0.069. The maximum within development is **0.84** for 014 and 016, the related overflow and shortfall reports. The maxima for structure and family against development are 0.231 and 0.185. Strong abstraction can merge semantically different operators implemented as differently named functions. Small wording or control-flow changes can split equivalent implementations. These numbers flag inspection targets. They cannot establish absence of contamination or sample independence.

## Resource analysis

- Each task uses one or two application modules and a JSONL worker with one or two internal import edges total. Development has 12–19 lines, 276–447 bytes and six canonical scripted actions. Both reserves together have 16–22 lines, 398–544 bytes and eight actions. Legacy has ten modules, 112–157 lines and ten scripted actions. All probes share the same wire pattern. Deployment configuration, external services, real repositories and naturally occurring maintenance tickets remain out of scope.
- For a history of length n ≤ 64, hiking oracle prefix recomputation and worst-drop enumeration cost O(n²) time and O(n) space. Wallet simulation uses at most nine unit steps per event and O(n) storage. Enumerating receiver switch pairs and checking intervening readings is conservatively bounded by O(n³) time and O(n) space. Reference programs mostly scan once, with at most linear storage. The suffix-scan descent reference costs O(n²) time. These deliberate independent algorithms fit the input cap and reduce correlated mistakes. A challenge over alphabet size a to depth d costs O(d a^d) input storage for a > 1 before oracle evaluation. Keep d bounded.
- With k simultaneous workers the coordinator admits at most 2k active or queued panel jobs. Each of T tasks runs two seeds and eight separate runtime grades per seed plus one trusted-control check per panel. Enumerating residual subsets scales as 2^f for f faults, capped at f = 2 here. Runtime startup dominates these tiny applications. SQLite uses a single writer. Wire records and case flags grow with total programs times cases. Larger scale calls for profiling and streaming audits before increasing concurrency.
- Normalization is linear in source size for these bounded trees, apart from sorting module digests and repeated parsing per edit. A 512-entry module cache bounds retained parsing results. With R rows, U new tasks and at most G distinct features per row the exact nearest-neighbor pass costs O(U R G) time and O(R G) storage, assuming expected constant-time set lookup. The full overlap command took 2.219 s including gate replay. This direct comparison avoids approximate index errors at 540 tasks.

## Reproduction and evidence

Use the existing environment. The historical ledgers remain untouched. In a fresh working copy, run these commands for new execution. On complete ledgers the same commands verify and export stored evidence without new grades. Never remove a claim to obtain a retry.

```powershell
$env:DOCKER_HOST='npipe:////./pipe/docker_engine_linux'
.venv/Scripts/python.exe -B -u -m experiments.full_application_rl.v11.qualify development --workers 2
.venv/Scripts/python.exe -B -u -m experiments.full_application_rl.v11.qualify reserve --workers 2
.venv/Scripts/python.exe -B -u -m experiments.full_application_rl.v11.diversity
.venv/Scripts/python.exe -B -u -m experiments.full_application_rl.v11.qualify challenge --workers 2
```

The focused test run passed 84 tests in 0.64 s. Ruff lint and format checks passed on eight source and test files. A separate read-only replay compared admission rows and reports against their SQLite records, checked the challenge and promotion veto, regenerated all 540 overlap records and checked the evidence digests below. These checks were scoped to task quality. The broader project regression is recorded separately.

```powershell
$quality = 'results/full-application-rl/v11/quality'
$base = Join-Path $quality ([guid]::NewGuid().ToString())
$tests = 'tasks','contracts','qualify','diversity' | ForEach-Object { "tests/full_application_rl/v11/test_$_.py" }
$sources = 'tasks','contracts','qualify','diversity' | ForEach-Object { "experiments/full_application_rl/v11/$_.py" }
.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider --tb=short -q --basetemp=$base @tests
.venv/Scripts/ruff.exe check --no-cache @tests @sources
.venv/Scripts/ruff.exe format --no-cache --check @tests @sources
```

Private results live under `results/full-application-rl/v11/quality/`. Each subdirectory holds an authoritative `jobs.sqlite`. The two admission folders contain `gate.json` and `panels.jsonl` with failures, isolated and coupled witnesses, program identities and sealed receipt digests. `overlap/report.json` and `overlap/rows.jsonl` hold cluster sizes, resource ranges and nearest IDs. `challenge/report.json` holds affected IDs and concrete counterexamples. Source and fixtures are private and must stay outside model workspaces.

| Evidence | Digest |
|---|---|
| Development manifest | `2fe83d5e56c364fcd60907340210a6d8aad2becf90bd8a8cd2fed257269d5431` |
| Reserve manifest | `57967d8736d2a1ffd048db4f1ba8fffd1ecb9eab520bde7786c5c016c36830a6` |
| Overlap report | `02b27c53e38ff364ff50a791895d27a644f7035218d099292afdf26693107ccc` |
| Separate challenge manifest | `fbf016fb7c3750e9723721b68c2489b0e02db48639a76f191f0e3def22563d12` |
