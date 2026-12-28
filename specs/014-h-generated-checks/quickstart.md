# Running H10

[Spec](spec.md) · [Plan](plan.md) · [Results](results.md)

Use a checkout with the frozen H9 producer, local Git mirrors, the 013 `all-01` database and pinned V12 Docker image. H10 uses the project's Python environment and H9 execution sandbox. It does not run repository code on the host.

## Inspect existing results

From the repository root, run the following commands. The two report commands read private evidence and print aggregate counts. Only the permanently excluded rehearsal offers a public ticket preview.

```bash
export PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m tools.lg3_h10 report --edition practice-03
.venv/bin/python -m tools.lg3_h10 inspect --edition practice-03
.venv/bin/python -m tools.lg3_h10 report --edition dev-02
.venv/bin/python -m tools.lg3_h10 replay --edition practice-03
.venv/bin/python -m tools.lg3_h10 replay --edition dev-02
```

Replay recomputes the inputs, projections, checks, interventions and decisions against authenticated receipts. It should show a match and zero dispatches. A match through construction only verifies the construction decisions.

## Local generation

The acquisition command retrieves explicitly linked public PRs and issues using GitHub CLI. It requires read access and network only when creating the local archive. The stored evidence is input to all subsequent local stages. Do not overwrite an archive or use protected repositories as replacements. The API is never contacted from replay or from a grading container.

```bash
.venv/bin/python -m tools.lg3_h10_sources
demo="example-$(date +%Y%m%d%H%M%S)"
.venv/bin/python -m tools.lg3_h10 preflight --edition "$demo" --rehearsal
.venv/bin/python -m tools.lg3_h10 discover --edition "$demo"
.venv/bin/python -m tools.lg3_h10 construct --edition "$demo"
.venv/bin/python -m tools.lg3_h10 inspect --edition "$demo"
.venv/bin/python -m tools.lg3_h10 replay --edition "$demo"
study="development-$(date +%Y%m%d%H%M%S)"
.venv/bin/python -m tools.lg3_h10 preflight --edition "$study"
.venv/bin/python -m tools.lg3_h10 discover --edition "$study"
.venv/bin/python -m tools.lg3_h10 construct --edition "$study"
.venv/bin/python -m tools.lg3_h10 report --edition "$study"
.venv/bin/python -m tools.lg3_h10 replay --edition "$study"
```

The local root is `results/full-application-rl/v13/local-generation-v3/h-v10`. Each edition has an authoritative `study.sqlite3` database. Summaries are disposable. The `_requests` database is shared as an immutable input. Each source revision, change digest, public packet, generated case and receipt is private evidence. Retain original editions on errors. Source drift requires a new edition.

## Measurement boundary

The recorded runs have a 1 GiB ledger budget per edition, 1,200 guest invocations, an 86,400 second ceiling, no authorized builders or enrolled reviewers, disabled live solver trials and zero incremental paid budget. An empty or incomplete roster cannot be evaluated. The command's `qualify` stage checks family capacity before any blind build. A rehearsal cannot qualify, even with a live flag.

Only a separately authorized development edition can supply the [H9 execution and review policy](../013-h-feature-pilot/quickstart.md#review-and-trial-boundary) through `preflight --policy FILE`. H10 delegates existing builder, scheduling and trial operations to the H9 adapter. The stages are `qualify --live`, `freeze`, `evaluate --live --freeze-id DIGEST`, then `replay`. Each command also requires the same edition ID. A public example does not constitute a reviewer, independent builder, graded draw or difficulty estimate.

## Tests

```bash
T=tests/full_application_rl/v13/local_generation_v3
P=experiments/full_application_rl/v13/local_generation_v3
.venv/bin/python -m pytest -q "$T" -k h10
H10_REPLAY_TESTS=1 .venv/bin/python -m pytest -q "$T" -k h10 --tb=short
.venv/bin/ruff check "$P"/h10_*.py "$T"/test_h10_*.py tools/lg3_h10*.py
.venv/bin/ruff format --check "$P"/h10_*.py "$T"/test_h10_*.py tools/lg3_h10*.py
```

The opt-in tests use copies of both retained SQLite files and the original pinned inputs. They disable solver, guest and GitHub dispatch, then deliberately corrupt the copies to verify rejection. They do not change the original records.

### Rechecking the regression suite

The recorded broad test run left 16 opt-in checks for H7 to H9. The paths of those checks are in the local `skips.txt` file. To rerun those checks in this checkout, use the existing historical ledgers, mirrors and offline Docker image.

```bash
R=results/full-application-rl/v13/local-generation-v3/h-v10
H7_EXTENSION_REPLAY=1 H7_EXTRA_V12=1 H7_EXTRA_REPLAY=1 H7_EXTRA2_REPLAY=1 \
  H8_GUEST_TESTS=1 H9_GUEST_TESTS=1 .venv/bin/python -m pytest -q $(cat "$R/skips.txt") --tb=short
.venv/bin/python "$R/check-physical.py"
.venv/bin/python "$R/alternate-check.py"
.venv/bin/python "$R/prose-check.py"
```

The three local scripts check physical pairs, the alternate screen and the contribution of linked request text. They do not change a roster or launch agents. A checkout without the private study data can still run the ordinary H10 unit tests.
