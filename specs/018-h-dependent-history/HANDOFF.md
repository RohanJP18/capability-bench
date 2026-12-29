# H14 handoff for the next coding agent

## Goal and current state

Continue on branch `feature/coding-rl-v1`. The user wants genuine difficult tasks from real repositories, assessed by real agents with reliable binary outcomes. Keep the study open until real candidates and measured outcomes meet the agreed target.

H13 implemented the grading review. It screened five known grading defects and withheld 21 unsupported failures. Three blind correct implementations passed and five deliberately wrong controls failed. Start with [the H13 results](../017-h-grading-reliability/results.md) and preserve the distinction between an incorrect solution, an ambiguous requirement, and an infrastructure failure.

H14 runs five dependent requests with the agent's submitted code as the next starter. A matched arm gets the same requirements up front. Both arms have the same total time and call allowance and use the same final verifier. The first history-mining approach reconstructed ten real candidates for physical preparation and admitted zero. The replacement [workflow source mode](workflow-sources.md) builds staged features on pinned upstream packages. The Cachetools seed 104 expanded case and the Packaging seed 217 case both passed all five staged reference controls, all four predecessor-omission checks, and five blind alternative solutions plus five targeted-defect pairs per case. Their evidence replayed. These are newly authored features grounded in the public APIs of the two projects. The seeds of one workflow family do not count as separate repositories.

The first Cachetools comparison used GPT-5.4 mini, six attempts per arm, 1,800 total seconds, 60 calls, and 4,096 maximum output tokens per request. At stage one the staged outcomes were fail, unscored, fail, pass, unscored, fail. No whole-chain or whole-request binary outcome was scored because of incomplete model responses. The initial run and its resume recorded $0.853114 in combined charges and conservative reservations. A fresh, separately frozen 16,384-output-token configuration started on the same reviewed task. The Mac ran out of writable storage before the first attempt could be saved. Docker also failed to write logs. No H14 empirical whole-task variance exists.

Prior H14 regression passed 495 tests with local and Docker flags. The two new physical workflow proofs and their reviews also replayed successfully. The pre-push offline replay and CLI suite passed 478 tests and skipped 21 private-evidence or Docker tests. Ruff lint, format, and Git diff checks passed. The latest Docker checks remain the earlier runs recorded above.

## Set up the PC

Use Linux, macOS, or WSL2 with Docker integration. Python 3.12 is required. Run the paid CLI in a POSIX shell because it uses interval timers. Leave several GB of free disk for container builds and evidence. Clone or check out this branch and use the dependency versions pinned by the repo.

```bash
git clone --branch feature/coding-rl-v1 https://github.com/RohanJP18/capability-bench.git
cd capability-bench
uv sync --frozen
source .venv/bin/activate
export PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python tools/prepare_lg3_source_inputs.py --mode preview
python -c 'from experiments.full_application_rl.v12.sources import deps; deps(fetch=True, property_tests=True)'
docker pull python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
```

The public Git branch holds code, specs, tests, and this handoff. The existing run needs private files transferred directly from the Mac over a trusted local connection or external drive. Preserve their paths relative to the checkout. Copy the following under `results/full-application-rl/v13/local-generation-v3/`:

| Source on the Mac | Why it matters |
|---|---|
| `h-v11/h11.sqlite3` | Shared spend ledger, frozen campaigns, agent attempts, and existing grades |
| `h-v14/cache-proof/` | Cachetools reference and blind review receipts, existing summaries, and both frozen roster files |
| `h-v14/packaging-proof/` | Packaging reference and blind review receipts and its approved review digest |
| `h-v13/` (optional) | H13 private replay evidence for the historical grading regression |
| `h-v14/first-physical/`, `compact-physical/`, `compact-v2-physical/` (optional) | Earlier rejected history preparations, with verified compressed ledgers |

Transfer only after checking the old writer is stopped. The three primary SQLite file SHA-256 values at handoff were `aa1f1e83a2cc96e7f336f76fab69465640b37f35fa6b355c4088a8f608b31f69` for H11, `1d57c986d88ac83684d25766ea308ca4edcde22bbf562e5f4fe98a25beda6554` for Cachetools, and `935936c6a6b3d832105ddc014152a1e2b5ed329993a30084135c43f1cc003fa4` for Packaging. A later write will change these checksums. The transferred data includes private evaluation material and must stay out of public Git and Actions. Provision the approved `CAPABILITY_BENCH_OPENAI_API_KEY` separately on the new machine. Preserve the same spending ledger. A new ledger does not provide a new budget.

## Confirm what already happened

The following commands replay with no model calls.

```bash
R=results/full-application-rl/v13/local-generation-v3
C="$R/h-v14/cache-proof"
P="$R/h-v14/packaging-proof"
python -m tools.lg3_h14_cache replay --root "$C" --seed 104 --expanded
python -m tools.lg3_h14_packaging replay --root "$P" --seed 217
python -m tools.lg3_h14_run report --root "$C" --roster "$C/frozen-mini-discovery.json"
python -m tools.lg3_h14_run report --root "$C" --roster "$C/frozen-mini-large-output.json"
```

A fresh clean checkout without the private transfer can regenerate and regrade the references using `prepare` in place of `replay` with an unused root. Rebuilding a reference will not restore old independent reviews, model submissions, or spending records. Recreate the blind reviews using [the operator guide](quickstart.md) if their ledgers are unavailable.

## Continue from the interrupted campaign

1. Inspect the H11 charges and attempts for the campaign identified by the `frozen-mini-large-output.json` manifest through `key("h14/campaign", config)`. The stuck `1/staged/1` row reserved $2.35 and has no final charge or durable attempt. At handoff the shared $25 cap showed $24.961756 charged or reserved. That is exposure, not a provider invoice.
2. Confirm the original solver has stopped and check for an authoritative provider receipt. If only a conservative bound can be established, use the frozen budget and original client call path to verify it before settling through `h11_store.settle`. This slot had a 12-call ceiling and a $0.121728 upper reservation per call, for a $1.460736 upper bound. Keep the original reserve field. Record the recovered slot as interrupted and unscored with the original parent and prompt fingerprints and the reason and bound. A previous settlement attempt failed with a SQLite write error and rolled back. Inspect the ledger before trying again. Never resubmit that slot. For future slots, test limiting the initial reservation to the lesser of available funds and the stage's maximum calls times its per-call cap.
3. Replay the revised campaign after recovering the ledger. Then use `resume`, not a fresh `solve`, with the existing frozen roster, reviewed pin and exact settings. With `--defer-grades`, the solver can retain submissions and proceed without immediate Docker builds. The `grade` command grades saved submissions without model credentials. If the available authorized budget is too small, preserve the incomplete roster. Do not silently drop an incomplete draw or increase spending.

```bash
# Set these from the sole object in "$C/frozen-mini-large-output.json".
# CANDIDATE is its candidate value and PIN is its pin value.
python -m tools.lg3_h14_run resume --root "$C" --roster "$C/frozen-mini-large-output.json" \
  --candidate "$CANDIDATE" --pin "$PIN" --model gpt-5.4-mini-2026-03-17 \
  --attempts 6 --seconds 1800 --calls 60 --output-limit 16384 --budget-cents 235 --defer-grades
python -m tools.lg3_h14_run grade --root "$C" --candidate "$CANDIDATE" --pin "$PIN" \
  --model gpt-5.4-mini-2026-03-17 --attempts 6 --seconds 1800 --calls 60 \
  --output-limit 16384 --budget-cents 235
python -m tools.lg3_h14_run report --root "$C" --roster "$C/frozen-mini-large-output.json"
```

## What remains

- Establish a complete six-draw comparison on a qualified real task. Report final behavior in both arms and full-chain behavior in the staged arm. If the task is too easy or too hard, adjust the workflow mechanism or calibration protocol in a new discovery experiment. Preserve the original attempts and avoid mixing different model or output-limit cohorts.
- Add a third reviewed workflow grounded in a distinct project for the matched pilot. Prepare more distinct families until there are ten tasks across five repositories. Seed changes within one family increase instances only. They do not establish structural or project diversity.
- Freeze the confirmation roster before its runs. Use six scorable independent attempts per task. Require at least eight mixed tasks and mean binary variance at least 0.20. A clean three-pass, three-fail task has variance 0.25. A no-op submission can be a reviewed zero. Provider interruptions, deadline without a submitted solution, collection errors and unmapped failures remain unscored.
- Keep the current code, proofs and replay paths. The single-task discovery report is only an experiment. The difficulty objective and the multi-project study are still open.

Read [spec](spec.md), [plan](plan.md), [workflow sources](workflow-sources.md), and [operator guide](quickstart.md).
