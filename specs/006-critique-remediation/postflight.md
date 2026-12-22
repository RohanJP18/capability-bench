# V11 engineering postflight

**Scope delivered.** The owner requested autonomous remediation of the complete critique, including all feasible local checks. The findings table and report distinguish fixes from residual evidence gaps. Work stayed within the V11 source, tests, specification, ignored results and additive living docs. No dependency installation, paid API call, external publication, access to the private assessment, new Qwen training, commit or push. Historical results and study decisions remain unchanged.

The original two-seed verifier missed an additional parser defect. I retained the original screen and implemented a separately versioned grade and follow-up. The tool example also caused a reproducible filename error. A separately specified matched intervention preceded the local API change. Both decisions are documented in [replication](replication.md) and [legend](legend.md). The only gradient controls ran on synthetic CPU inputs. The follow-up fails the threshold for a new training pool. An external security review, matched independent comparisons, a measured reinforcement update on real tasks and distributed service evidence remain outside this delivery.

## Local changes

Branch `feature/coding-rl-v1` at `c8162552`, with existing unrelated modifications. The whole checkout had 56 short status entries at review. The scoped view was as follows.

```text
 M docs/architecture/file_map.md
 M docs/development/handoff.md
 M docs/development/progress.md
?? experiments/full_application_rl/v11/
?? specs/006-critique-remediation/
?? tests/full_application_rl/v11/
```

The tracked stat for the three documents included pre-existing work, 185, 124 and 115 inserted lines respectively. The V11 headings begin at lines 284, 172 and 161 respectively. The added sections document the new module boundaries, evidence command and decision to hold training. No staged changes. New files are untracked and absent from ordinary Git diff. Scoped untracked inspection used `git ls-files --others --exclude-standard` and per-file `git diff --no-index` against the empty file. The 31 source files, 30 test files and 14 specification files are inventoried individually in the delivered manifest. See the [architecture and component analysis](README.md) for code responsibilities and the runnable walkthrough. No previous cleanup or branch reset was needed.

Key changes include `gateway.VERSION = "repair.v2.1"` and `revision.VERSION = "repair.grade.2"`. The new deployment decision requires both a successful control matrix and a separately authorized screen with at least two distinct confirmed mechanisms and no missing attempts. No automated training call follows from that predicate.

## Commands and results

Windows PowerShell from the checkout root. The recorded regression and focused commands used separate fresh temporary directories. Below, the unique temporary paths are regenerated on each invocation. CUDA visibility is disabled only for unit tests. The focused suite uses the already installed ML environment and local tokenizer. Load, real grading and inference are separate from pytest. No inference is required for package verification.

```powershell
$py = ".venv/Scripts/python.exe"
$q = "results/capability-training/v/Scripts/python.exe"
$r = "results/full-application-rl/v11"
$a = "experiments/full_application_rl/v11"
$b = "tests/full_application_rl/v11"
$env:CODING_RL_TEST_IMAGE = "python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b"
$env:CODING_RL_TEST_DOCKER = "1"
& $py -B -m pytest --basetemp "$r/t-$([guid]::NewGuid().ToString('N'))" -p no:cacheprovider --tb=short -q --ignore=tests/full_application_rl/v11 --deselect=tests/test_design.py::test_split --deselect=tests/test_readiness.py::test_manifest_integrity
$env:CUDA_VISIBLE_DEVICES = ""
& $q -B -m pytest -p no:cacheprovider --basetemp "$r/focus-$([guid]::NewGuid().ToString('N'))" --tb=short -q $b tests/full_application_rl/v9/test_grammar.py
.venv/Scripts/ruff.exe check --no-cache $a $b
.venv/Scripts/ruff.exe format --check --no-cache $a $b
```

| Check | Outcome | Limits |
|---|---|---|
| V11 and V9 grammar | Exit 0. 291 passed in 13.50 s | Includes real CPU gradients, offline tokenizer, synthetic cases, parser, expiry, seals and failure handling |
| Other repository tests | Exit 0. 995 passed, 1 skipped, 2 deselected in 367.82 s | The base environment lacked Torch for V9 grammar. That module ran in the focused suite. Two protected-data tests were deliberately excluded. |
| Ruff | Exit 0. All 61 Python files passed lint and format checks | Static validation only |
| Local screen replay | Exit 0. `analysis --local` reproduced 648 draws and 216 groups | Checks installed model files, tokenizer and frozen configuration |
| Gateway | Two live scripted successes. A separate README example graded the unchanged starter zero. | Local Docker. No independent hostile workload or service certification |
| Frozen archives | V9 and V10 original ZIP hashes matched the earlier delivery | Digest list below |

The test receipts are `checks.txt` and `regression.txt` in the V11 output directory. Tool outputs from the real runs are identified by [finding](findings.md), including adverse results. The bundle verification uses only Python 3.12 and the package contents. The final archive digest and extraction receipt live outside the ZIP to avoid a self-reference.

```text
V9  b263da230a0e25d6055db1b7991c549bc6373a556e2da386c81cf9977318aca8
V10 c80df38e925a65a3e786442c98ce646232416cda86d1befa43b4ce0439b6bc2f
```

The recorded Qwen data comes from a single Windows workstation. Model runs used the cached Qwen3-1.7B base and the existing clean-17 adapter. All model output here is observational. Hold different protocols, budgets, repeated seeds, synthetic checks and reviewer controls apart. New claims of transfer would require a fresh preregistered comparison. No production launch or further milestone has started.
