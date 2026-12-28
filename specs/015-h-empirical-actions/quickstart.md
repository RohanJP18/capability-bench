# H11 | Inspect a generated task

[Why we are running this](spec.md) · [Design](plan.md) · [Measured results](results.md)

## GitHub Actions

After publication, open [Generate H source-grounded tasks](https://github.com/RohanJP18/capability-bench/actions/workflows/generate-h-tasks.yml). Select **Run workflow**, a revision with H11, then **h11**. Keep the two cost fields at zero for the first check. The old preview and scale modes run independently. The H11 job is restricted to a manual first attempt by the repository owner.

| Input | What to enter |
|---|---|
| count | Start with 1. Up to 20 accepted requests, subject to a 40-change scan and the job timeout. |
| offset | Zero starts at the beginning. Increase to skip that many source changes, including rejected ones. In the tested catalog 7 selects Base16 and 12 selects the help wrapping example. |
| attempts | 0 for controls only. An integer from 1 to 6 requests fresh paid attempts per accepted task. |
| seconds | Wall time per attempt, up to 1,800. The editor also stops at 12 model turns. |
| model | Select the exact diagnostic model. All reported H11 live trials used `gpt-6.3-astra`. |
| budget_cents | 0 for controls. A positive amount up to 2,500 applies to the entire new workflow run. An attempt needs enough available for the maximum cost of the next call. |

Read the summary from the top. The first table shows how many candidates survived. Open a task to see the request and each outcome. The oracle is the upstream fix. No-op is the untouched starter. If either control fails its expected direction, the candidate is excluded before a solver sees it. Counts omit skips. A valid unsuccessful submission is a measurement. An incomplete run fails the workflow check. The summary may show controls alone when a later step fails. The first failed step explains where it stopped.

Download the `h11-results-*` artifact within 14 days. It includes `summary.md`, `report.json` and, after successful replay and packaging, `public-tasks.zip`. In the inner ZIP, each numbered directory has a plain-text request, license, origin, starter and a patch per submitted attempt. In a disposable copy of a starter, use `git apply --check ../attempt-01.patch` and `git apply ../attempt-01.patch` to inspect the changes. Treat source and patches as untrusted. Do not execute them on the host.

A paid job requires an explicitly authorized Actions secret named `CAPABILITY_BENCH_OPENAI_API_KEY`. The secret is passed only to the solver step. Do not paste it into inputs or the repository. Each hosted runner has a fresh ledger. It cannot share the pilot's local ceiling. A new paid workflow is a new budget decision. Do not rerun a partially charged job.

## Rehearse locally without API calls

From the repository root use Python 3.12 with pytest and the existing Docker runtime. The fetch and image steps need network access. No credential is needed. Use a fresh edition name each time.

```bash
export PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python tools/prepare_lg3_source_inputs.py --mode preview
python -c 'from experiments.full_application_rl.v12.sources import deps; deps(fetch=True, property_tests=True)'
python -c 'from experiments.full_application_rl.v12.sandbox import build; build()'
python -m tools.lg3_h11 prepare --edition preview-check --source preview --count 1 --offset 7
python -m tools.lg3_h11 grade --edition preview-check
python -m tools.lg3_h11 replay --edition preview-check
python -m tools.lg3_h11 bundle --edition preview-check
```

The public workflow pulls the pinned base image explicitly before building. The local CLI writes to `results/full-application-rl/v13/local-generation-v3/h-v11/`. Keep its SQLite database private. Only the three files listed above in a public preview directory are intended for publication.

## Inspect the recorded pilot locally

```bash
python -m tools.lg3_h11 replay --edition public-03
python -m tools.lg3_h11 replay --edition screen-05
python -m tools.lg3_h11 replay --edition callbacks-01
```

Replay uses local evidence, verifies the frozen inputs and recomputes all decisions with zero new model or guest calls. It refuses missing evidence, substitutions and changed decisions. The private `h10` source requires the previous study code and local databases. It is disabled on Actions. `--repeat EDITION/1` on prepare copies the exact first admitted task from that source and rechecks the controls. Never pool an earlier attempt with the repeat cohort.

For an independently authorized paid edition, set the number of attempts and the budget together during prepare. The only networked inference command is `python -m tools.lg3_h11 solve --live --edition NAME`, between prepare and grade. Keep one local ledger for all spending. No deployment, secret creation or additional paid run is needed to inspect the stored pilot.

## Recover a total grader outage offline

An eligible outage has no grades at all, only stored submissions and the same sandbox outage for every slot. After fixing the environment, run the following once. The original report stays untouched. These commands share its paid attempts and cannot invoke the model. If the recovered grade already exists, skip the first line.

```bash
python -m tools.lg3_h11 grade --recover --edition click-01
python -m tools.lg3_h11 replay --recover --edition click-01
python -m tools.lg3_h11 bundle --recover --edition click-01
```

Look in `click-01/recovery/`. A task with any existing physical submission grade or any missing model submission cannot use this path.

## Verification

```bash
T=tests/full_application_rl/v13/local_generation_v3
P=experiments/full_application_rl/v13/local_generation_v3
python -m pytest -q -p no:cacheprovider "$T"/test_h11_*.py
H11_DOCKER=1 H11_LOCAL=1 python -m pytest -q -p no:cacheprovider "$T"/test_h11_*.py
ruff check tools/lg3_h11*.py "$P"/h11_*.py "$T"/test_h11_*.py
ruff format --check tools/lg3_h11*.py "$P"/h11_*.py "$T"/test_h11_*.py
```

The second test command requires the private H10 archive and pinned Docker image. The other checks need neither. Shell parsing additionally uses PyYAML when available. None of these tests call an inference endpoint.
