# Operating H7

Start in the checkout root, on the same study revision. Use the existing Python 3.12 virtual environment, the two H5 history pools, registered bare mirrors and H6 wheel caches. Run Docker locally with the existing pinned V12 image. Keep all private receipts under the ignored `results/full-application-rl/v13/local-generation-v3/h-v7/` directory. A code-only checkout lacks the prior history mirrors, credentials, private inputs and physical receipts. A missing ledger is an evidence gap. Do not reconstruct one from the tables in this directory.

## Check the code and fixtures

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
export H7_EXTRA_V12=1 H7_EXTRA_REPLAY=1 H7_EXTRA2_REPLAY=1 H7_EXTENSION_REPLAY=1
.venv/bin/python -m pytest -q tests/full_application_rl/v13/local_generation_v3/test_h7*.py
.venv/bin/python -m pytest -q tests/full_application_rl/v13
.venv/bin/ruff check experiments/full_application_rl/v13/local_generation_v3/h7*.py tests/full_application_rl/v13/local_generation_v3/test_h7*.py tools/lg3_h7*.py
.venv/bin/ruff format --check experiments/full_application_rl/v13/local_generation_v3/h7*.py tests/full_application_rl/v13/local_generation_v3/test_h7*.py tools/lg3_h7*.py
git diff --check
```

Use one quiet host for CPU experiments. Keep concurrent Docker workloads, regression runs, and new reference measurements outside that window. Older graph and scheduler fixtures expect at least 1,536 MiB of free space. Verify available space before a rerun. Each live wave rechecks the originating ledger reserve and the uncompressed input bytes. Check total grade and storage admission separately for any production experiment.

## Rebuild discovery and verify physical controls

The first command checks both pools against the recorded stream and each other. Existing results must match the bytes of the new census. The second command recomputes the longer module histories. Other replay commands load existing evidence. Running the recovery command on a missing ledger may fetch upstream sources and execute fresh isolated tests.

```sh
.venv/bin/python -m tools.lg3_h7
.venv/bin/python -m tools.lg3_h7_projection --scan --replay
.venv/bin/python -m tools.lg3_h7_recovery
.venv/bin/python -m tools.lg3_h7_feature --replay
.venv/bin/python -m tools.lg3_h7_series --replay
.venv/bin/python -m tools.lg3_h7_series --linked --replay
.venv/bin/python -m tools.lg3_h7_projection --replay
.venv/bin/python -m tools.lg3_h7_projection --kind calendar --replay
.venv/bin/python -m tools.lg3_h7_projection --kind dependencies --replay
.venv/bin/python -m tools.lg3_h7_extension --replay
.venv/bin/python -m tools.lg3_h7_performance --replay
.venv/bin/python -m tools.lg3_h7_sources replay --expected a34048201130a5bd6145e24afc92c29d50e7fee47dba032b2961c9df28141fad
.venv/bin/python -m tools.lg3_h7_extra replay
.venv/bin/python -m tools.lg3_h7_extra2 replay
.venv/bin/python -m tools.lg3_h7_panel inventory
```

The inventory command rebuilds every registered case including the combined LFU control. Private source and tests never appear in its JSON. Compare the number of validated lineages, omissions, named mechanisms and independent origins with the [evidence ledger](results.md). A missing control group prevents panel dispatch even when enough other cases exist.

### Fresh proof generation

Only in a separate new study directory or checkout with the original inputs, create discovery first. Run the projection scan without `--replay`. For the whole feature, series, linked series, three projection designs, assertion extension and performance use the same commands without `--replay`. Run `python -m tools.lg3_h7_joint` for the joint controls. For newcomers run the sources command first with `prepare` then `run`, followed by extra with `prepare` then `controls`, and extra2 with `controls`. Physical run identifiers and clock measurements change. Archive new proof digests and a separate study identity. Do not copy cached grades into new attempts.

## Solver diagnostics

Use the locally authenticated Codex CLI with no API key or external agent service configured for the job. The solver receives the production Python projection, visible task requirements, and time remaining. A disposable fresh process works outside the checkout. The named permissions profile restricts shell reads to runtime paths and the active workspace, explicitly denies the home and shared temporary trees, and disables network access for commands. The launcher checks a sibling file before starting. Solver authentication still belongs to the trusted parent client. A successful shell canary is evidence for that boundary only. See [Codex permission profiles](https://developers.openai.com/codex/permissions/).

```sh
.venv/bin/python -m tools.lg3_h7_trials all --legacy --replay
.venv/bin/python -m tools.lg3_h7_panel diagnostics
.venv/bin/python -m tools.lg3_h7_trials all --replay
.venv/bin/python -m tools.lg3_h7_panel smoke --origin pytest-dev/iniconfig --replay
.venv/bin/python -m tools.lg3_h7_panel smoke --origin dateutil/dateutil --replay
```

The first command only recovers older exposed development results. Dropping `--replay` from a current-edition command launches real agents for unreserved draws. Never drop that flag on a legacy observation. An agent timeout, a failed verification and an infrastructure interruption have separate dispositions. Retain a reserved row if its process terminated. Investigate its event file and avoid issuing a substitute draw.

## Freeze, dispatch and inspect

```sh
.venv/bin/python -m tools.lg3_h7_panel calibration --freeze-only
.venv/bin/python -m tools.lg3_h7_panel calibration --workers 4
.venv/bin/python -m tools.lg3_h7_panel progress
.venv/bin/python -m tools.lg3_h7_panel calibration --replay
```

The second command runs real agents. Progress is read-only and reports the maximum planned stage count, open reservations and completed evidence. It never reports qualification. Re-entering the identical command reuses completed records without a new observation. A changed plan, incomplete reservation, divergent grade or unscored infrastructure result requires diagnosis. A comparison uses the same source, grader, draw, time budget and feature as the primary. Timing-capable cases run in dedicated waves. Other cases can use up to four workers across separate projects.

For an independent study, first supply verified cases from fresh origins and run `confirmation --freeze-only` using the original panel root. Confirmation excludes every family recorded by the calibration study and the three pilot directories. The existing reviewed set alone cannot satisfy that condition. Never treat calibration as a held-out estimate. Keep all externally reviewed release permissions, receipts, signatures and controls separate from this study.

## Audit a stopped run

Use `progress` to distinguish recorded, reserved, interrupted, withheld and absent stages. Use `checkpoint` to reconstruct terminal attempts from a read-only snapshot. The latter first rebuilds the cases and controls. Until a trial reaches a terminal outcome it contributes no grade counts to the checkpoint. A progress count can therefore be higher. Partial results have no qualification authority.

```sh
.venv/bin/python -m tools.lg3_h7_panel progress
.venv/bin/python -m tools.lg3_h7_panel checkpoint
```

If the host stopped mid-turn, confirm the old worker processes have exited, inspect just the event types and compare the original roster. A saved answer, error or completed turn is ineligible for the unfinished-turn operation. On confirmed machine interruption only, pass the entire reviewed reservation list as individual arguments to `python -m tools.lg3_h7_panel interrupt --slots`. The action validates the dispatch lock, slot set and event files, then inserts an audit record for each reservation in a single transaction. It cannot issue a solver call. No answer or timestamp is inferred from partial edits. The next identical calibration command rechecks previous receipts and skips the interrupted attempt and all its later stages. Leave unknown or damaged evidence unresolved.

## Diagnose connected changes

```sh
.venv/bin/python -m tools.lg3_h7_interactions
.venv/bin/python -m tools.lg3_h7_interactions --probe replay
.venv/bin/python -m tools.lg3_h7_interactions --probe replay --contiguous
.venv/bin/python -m tools.lg3_h7_interactions --probe replay --contiguous --all-windows
```

The first pass reconciles both historical streams. Subsequent commands replay the strict projection, contiguous endpoint and overlapping diagnostic ledgers. For the first execution of each replace `--probe replay` with `--probe run`. This uses the local V12 guest and original private test files. Each store binds the complete queue, image and worker. The last experiment includes overlapping windows and runs earlier tests against later endpoints. Treat it as a search for incompatible requirements. Never count all windows as independent tasks.

After the full window search, run `python -m tools.lg3_h7_runtime replay` for the guest environment checks. On a new cache use `python -m tools.lg3_h7_runtime run --fetch`. The only downloads are approved pure Python wheel bytes at fixed SHA-256 digests, retained under the private runtime directory. No new dependency is installed on the host. The existing V12 filesystem, process and network limits continue to apply. The diagnostic uses each unique initial revision once and preserves the full list of dependent windows. Its outcome cannot certify later revisions.

Rebuild controls for the three larger cases in the order below. Use `build` instead of `replay` only on initial admission. Preserve unsuccessful validation attempts.

```sh
.venv/bin/python -m tools.lg3_h7_construction replay
.venv/bin/python -m tools.lg3_h7_protocol replay
.venv/bin/python -m tools.lg3_h7_ranges replay
```

The follow-up pilot uses `python -m tools.lg3_h7_panel challenge --replay`. The initial pilot is now replay-only. It froze a separate matched B and C pair for each project. The reviewed report excludes both members of the original packaging pair. Its earlier public contract did not fully specify the grader's expectations. Keep them separate from the 100 primary and 100 comparison draws. The pilot uses the same isolated CLI, cumulative budget and two physical grades. Its projects now belong to the development exposure list.


For the clarified range case, use `python -m tools.lg3_h7_ranges replay --clarified` and `python -m tools.lg3_h7_panel range-check --replay`. On a new store the initial commands use `build --clarified` for controls and `range-check` for two fresh agent attempts. Never merge these diagnostics with the original pilot. The two versions have identical starting trees and checks. Only the second milestone's contract changed.

## Select and inspect tasks by dependency depth

```sh
.venv/bin/python -m tools.lg3_h7_horizon --stages 3 --min-depth 3 --seed 7 --count 20
.venv/bin/python -m tools.lg3_h7_horizon --stages 4 --min-depth 4 --coalesce --count 10 --preview
.venv/bin/python -m tools.lg3_h7_horizon --experiment replay
```

The first command uses the authored stages. The second lets adjacent requests be grouped without deleting text, inventing requirements or adding source edits. Preview lists public requirements, the shared time allowance, IDs and project origins. It omits hidden tests, controls, receipt details and source contents. The selected Python cases retain the original source snapshot and grading callable. The coverage table uses original stage count followed by measured depth. Cases without comparable omission evidence are listed as unmeasured. `--seed` fixes ordering within the eligible source catalog. A new seed does not create independent lineages.

The last command verifies the fixed depth comparison. On an empty study use `--experiment run` to issue two new four-stage development attempts for attrs. Both are treatments of one previously seen project, independent of the original frozen calibration. Their solver workspaces and records stay separate. For diagnostics on the frozen cohort use `python -m tools.lg3_h7_panel checkpoint`. Its `staged` records separate whole-chain performance, first failed stage, recovered attempts and regressions. Interrupted attempts do not add a failure event.
