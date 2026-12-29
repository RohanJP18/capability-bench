# H13 verification | 2026-12-28

## What changed

An H11 double test failure is a diagnostic observation. A zero in H13 additionally requires an exact public clause, a reviewed implication, a distinct solution that satisfies the suite and a targeted defect that reproduces each approved site. H12 requires separate evidence for the two changes. The grading logic excludes an entire disputed task from the score. It never converts a disputed failure into a pass.

## Historical reproduction

Before the change the original Click flag experiment replayed as fail, fail, pass, pass, pass, fail. Its prompt omitted the required value of a public attribute. The later prompt explicitly states that requirement. Using only the raw split would have assigned maximum binary variance to this disputed experiment.

| Frozen request | Raw test failures out of attempts | H13 reason | Accepted failures |
|---|---:|---|---:|
| Callback iterator | 6 / 6 | Private state. A scheduling assumption was also documented | 0 |
| Seeded sampling | 6 / 6 | Exact random output required | 0 |
| Click wrapping, original request after recovery | 6 / 6 | Missing rule for overwide words | 0 |
| Click flags, original request | 3 / 6 | Missing field and getter rule | 0 |
| TOML nesting limit | 0 / 1 | No numeric target. The original draw was already unscored | 0 |

These are five known defective requests. All 25 attempts stay unscored, including the three raw passes on the original flag request. The 21 raw failures are unsupported as reward labels. This review does not establish that every submitted patch was correct. Separately, the original Click wrapping, cron and marker ledgers preserve 6, 5 and 2 interrupted grades. Replaying a recovery adds no agent attempts. The original callback, sampling, wrapping and TOML records come from [H11](../015-h-empirical-actions/results.md), with [H12](../016-h-history-chains/results.md) supplying the flag and chain comparisons.

## Controlled checks

Three new, separate solver sessions each received one public request and its production starter. They were instructed to use no other context, tests or feedback. The operator then constructed one deliberately defective variant per obligation and reviewed the mapping. Each version ran twice in the existing Docker sandbox. No new benchmark model calls were made.

| Task | Independent version passed | Defects and exact number of cases caught per run | Archived agent outcomes after review |
|---|---:|---|---:|
| Base16 validation | 193 / 193 | Omit the even-length check, 5 | 1 / 1 solved |
| Cron expression | 62 / 62 | Disallow Sunday 7, 3. Disallow range steps, 3 | 6 / 6 solved after recovery |
| Click flags, corrected request | 611 / 611 | Reject bare options, 2. Resolve the callable at construction, 7 | 6 / 6 solved |

The three independent implementations each scored 1 and the five deliberate defects each scored 0 on their linked obligations. Both receipts agreed in every pair. These are controls, excluded from solve rates. The 13 historical model submissions all passed. Single-draw variance is unavailable. Both six-attempt groups have zero observed variance. The original cron ledger still gives one solve and five unscored attempts before recovery.

## Performance and trust boundary

On this local machine the 16 new physical grades took 23.61 seconds summed over recorded grader durations. Median duration was 1.37 seconds per grade. Three consecutive offline replays per task averaged approximately 0.03 seconds for Base16, 0.07 seconds for cron and 0.61 seconds for Click. These are exploratory measurements on warm local storage. The three private control databases used 446,464, 512,000 and 2,310,144 bytes respectively.

The operator reviewed actual assertion implications and controlled the solver inputs. Independence and semantic correctness still require a trusted operator. The digest pins bytes, without authenticating a person or proving isolation. This is a development review. No external sign-off, paid model comparison, estimate of population error, or improvement to problem difficulty is claimed. A changed documentation rule omitted verbatim from a prompt can trigger conservative rejection even if paraphrased elsewhere. An incomplete native suite can still miss a behavior. Unknown test failures stay unscored until investigated in a fresh review.

## Reproducibility

Follow [the operator guide](quickstart.md). All solver trees, private cases, evidence, original receipts and trusted pins stay outside the tracked source. Eight archived incident and recovery checks and three real control replays use the opt-in local evidence flag. The normal CI suite uses synthetic fixtures only.

## Test commands

Run from the repository root with `PYTHONPATH=.`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` and `PYTHONDONTWRITEBYTECODE=1`. The private evidence flags assume the original development ledger and all three reviewed workspaces.

```sh
T=tests/full_application_rl/v13/local_generation_v3
H13_LOCAL=1 H11_LOCAL=1 H11_DOCKER=1 .venv/bin/python -m pytest -q -p no:cacheprovider -W error "$T"/test_h1{1,2,3}*.py
GITHUB_ACTIONS=true .venv/bin/python -m pytest -q -p no:cacheprovider -W error "$T"/test_h1{1,2,3}_*.py
H13_LOCAL=1 H11_LOCAL=1 H11_DOCKER=1 .venv/bin/python -m pytest -q -p no:cacheprovider -W error "$T"
```

The broader V13 local-generation-v3 run passed 2,098 tests and skipped 18 opt-in legacy checks in 335.47 seconds. It collected before the final ten focused cases were added. The final focused run passed all 483 tests, including those additional cases, in 28.61 seconds. These counts overlap. The local workflow simulation passed 464 and skipped 19 opt-in checks requiring Docker or private records. The workflow YAML parsed and the test step includes H13. Ruff lint and format checks passed for all eight affected Python files. Spec Kit verified the feature directory and required planning files. No hosted workflow was dispatched.
