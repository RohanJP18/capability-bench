# H11 | Run real coding tasks and inspect the results in GitHub Actions

**Feature 015 · 2026-12-27 · Development experiment**
[Implementation](plan.md) · [Sprint checklist](tasks.md) · [Runbook](quickstart.md) · [Evidence](results.md)

## Problem and decision

H10 made eight plans from 541 unexposed changes. Only one passed construction. It never measured a solver. Absence of a generated interaction is evidence about the generator and says little about the difficulty of the original change. Test whether an agent can solve previously omitted changes. A runnable candidate gets a diagnostic immediately, even with fewer than ten candidates. The H9 confirmation and protected release cohorts stay closed.

## User stories

1. **Operator, P1.** I can start a manual run for one public development task, see its exact request, see the reference succeed and see the unchanged starter fail for the expected reason. I can then see what the agent accomplished. A zero-cost controls run remains useful if inference is unavailable.
2. **Researcher, P1.** I can compare changes that passed and missed H10's proposal filter while holding the construction and grading method fixed. I can see exclusions and how many comparisons actually ran. Difficulty is an observed property of a task, agent and time limit.
3. **Owner, P1.** I can set a model, attempt count, active seconds and spending ceiling. No key, no budget, missing approval, transport failure or grading outage can silently produce a model failure or a different model.
4. **Reviewer, P1.** I can inspect the public results without seeing hidden tests, the upstream answer, credentials or raw provider traces. A private ledger supports local investigation. Source history, issue prose and agent text are untrusted.

## Sprint exits

| Sprint | Scope and required behavior | Definition of done |
|---|---|---|
| S1 | FR1. Separate public GitHub examples and the local H10 study. Bind prompts, pristine starter, test suite and reference to pinned source. Keep the original H10 filter label. | Reproduce the missing entry point. Reconstruct a real example, keep non-production paths out of the agent, verify deterministic generation and report losses. |
| S2 | FR2. Run two fresh isolated grades each on the upstream solution and the unchanged starter. Use native tests as independent checks for changes that failed composition. | Both reference runs agree and pass. Both no-op runs agree and expose a behavioral difference. Detect collection, setup, skip, inventory and isolation problems. Never admit a broken control. |
| S3 | FR3. Freeze eligible diagnostic inputs before model calls. Run the selected model without hidden tests, history, other workspaces or grading feedback. Persist reservations before calls. | A real agent edits production files only. Two independent grades on the exact same submission agree. Record elapsed time, token usage, cost and uncertainty. Stop safely on exhaustion, timeouts, invalid responses or missing credentials. |
| S4 | FR4. Add manual Actions controls and a results page without changing existing preview or scale behavior. | Real GitHub run shows stage results, downloadable safe results and individual verdicts. A failing solver can be a successful measurement. A failed setup must remain visible. No paid triggers on push, PR or automatic retry. |
| S5 | FR5. Compare source groups, run fresh balanced-outcome checks and report limitations. | Report each task separately with independent counts, labels, exact denominators, spending and repeated-run variation. Record incomplete goals. An incomplete sample cannot demonstrate maximum variance. |

## Acceptance and limits

- SC1. One single-task end-to-end proof comes first. The two controls and submission each receive two separate physical executions. Do not count repeated grades as additional agents.
- SC2. Count 1 for a complete correct submission and 0 for an attributable failing assertion. Record missing, bad or ambiguous observations as unscored. Keep setup failures separate. Duplicate submission bytes from fresh independent attempts are allowed.
- SC3. Screen up to 20 changes, one fresh attempt each. Use the order and budget in the plan. An intentionally separate repeat sample starts from the same starter on every draw. Keep every attempt, including the first screen. Never stop because the observed outcomes happen to be balanced.
- SC4. For each task compute p = solves / scored draws and empirical population variance p(1-p). The maximum 0.25 requires an even, complete sample split equally. Six draws with three passes and three failures meet the descriptive target. Three draws alone can reach only 2/9. Report sample size and distinguish this observation from a guarantee about future agents. Show effort and time separately. A quick coin flip is insufficient evidence of a difficult engineering task.
- SC5. This pilot's hard combined incremental API ceiling is USD 25. Every live path must be explicitly enabled. Keep experimental configurations and agents separate. Deny access to credentials from all guest runtimes. Do not upload the owner's local key. Do not infer a completed pilot from a mock or a controls-only job.
- SC6. The existing ten-task, five-family, four-category, 30-draw confirmation target remains separate. Its original 6 to 12 solves out of 30 cannot also give a batch pass rate of 50%. No H11 exploratory run, resampling or model change counts toward that claim. A task used in this public diagnostic is exposed and cannot be reused as fresh confirmation.
