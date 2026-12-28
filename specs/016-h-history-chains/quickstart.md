# Run a developer follow-up diagnostic

Run commands from the repository root using the project Python 3.12 environment with the existing H11 source mirrors, Docker runtime and dependencies. H11's preview setup is in the Generate H source-grounded tasks workflow.

## Explore and verify for free

```sh
python -m tools.lg3_h12 --limit 20
python -m tools.lg3_h12 --origin pallets/click --limit 8
python -m tools.lg3_h12 --issue-limit 8 --limit 12
python -m tools.lg3_h11 prepare --source history-chain --chain-origin pallets/click --offset 1 --scan-limit 1 --edition click-control
python -m tools.lg3_h11 grade --edition click-control
python -m tools.lg3_h11 replay --edition click-control
python -m tools.lg3_h11 bundle --edition click-control
```

Each edition name is single use. Offsets start at zero and count proposals, including rejects. The same project and issue settings must be used for listing and preparation. A prepared roster is immutable. Optional local issue resolution uses gh-axi and up to 50 distinct issue or PR lookups, each with a bounded first page of timeline events. It is off by default. Incomplete evidence never establishes that an issue stayed closed. Each link records both source revisions. The historical partial fix is evaluated with unrelated intervening changes retained, against the final native suite.

The private SQLite ledger is in results/full-application-rl/v13/local-generation-v3/h-v11. Each edition subdirectory contains summary.md and report.json. Inspect the two requested behaviors and public error contract. Public bundles include the solver request, starter and license. Keep the ledger, reference and tests local.

## Run only within a separately authorized remaining budget

For a new edition, use prepare with the same source flags, plus --attempts 6 and --budget-cents set to the remaining authorized amount. Then run solve --live, grade, replay and optionally bundle for that edition. Solver access is limited to the production files and prompt. The same local ledger accounts for every local edition. Separate machines and hosted runners do not share a ledger. Reconcile external charges before dispatch. Active reservations can show the full cap during a solve. Read settled costs after completion.

If Docker fails partway through grading, wait for the original result and restore the runtime. Use grade --recover followed by replay --recover. This produces a separate recovery directory. H12 only fills missing sandbox-timeout receipts using the original frozen submission. It keeps every original receipt and every completed grade, including failures. Recovery cannot rerun a model.

## Actions

On a branch containing this change, choose Generate H source-grounded tasks, mode h11, source history-chain. Use attempts 0 and budget 0 for controls only. For a separately budgeted evaluation choose six attempts. The workflow uses the public preview pool. The job summary shows the three control results, task text, scores and per-task variance. A successful workflow means the requested observations were collected. Difficulty and fairness require inspection.
