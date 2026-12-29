# H13 implementation plan

1. Reproduce a bad split using a read-only H11 ledger. Freeze examples before changing score policy. Use separate prompt-only working folders for independent solvers.
2. Build the decision policy with red tests first. Use a privately reviewed per-task manifest. Restrict scoring to exact, witnessed obligations. A reviewer checks semantic entailment and the independence of the alternative. The program verifies byte identity, attribution and coverage.
3. Add an offline-first adapter over H11 controls and replay. Keep private evidence separate from published output. Bind the complete evidence packet to an operator pin. Reuse the existing isolated grader only for fresh alternatives and negative controls. Use no model API.
4. Exercise historical incidents, new controls and edits to evidence. Mark H11 and H12 reports as diagnostic. Document a reproducible path for future tasks, actual results and limitations.

Pair validation and attribution are linear in recorded failures and inventory. New execution cost is two grades per alternative plus two per deliberate defect. Replay consumes no solver calls. Reject invalid evidence before promotion. Preserve the original ledger and spend even for disqualified tasks.

## Implemented data flow

```text
H11 task + H12 optional first fix -> public disclosure screen -> raw diagnostic
           |                              |
           +-> prompt and starter -> independent solution
           +-> private review -> clause map and deliberate defects
                                      |
                         two sandbox receipts per tree
                                      |
                      immutable evidence + trusted digest
                                      |
H11 raw ledger -> replay -> exact failure attribution -> reward or unscored
```

The public report and bundle have no route to the private evidence. The CLI reuses H11 task hashing, physical pairs, terminal accounting and recovery checks to avoid a second source of truth. The pure policy uses a dictionary keyed by the full failure identity. Expected attribution work is linear in the number of observed failures, with sorting for deterministic ordering. Checks for exact quotes and control membership scan a bounded list of at most 32 clauses. Replaying a single task verifies the whole source edition. Storage and peak memory grow with the combined control trees, test inventories and receipts. Rechecking the same edition separately for every task repeats work. Batch promotion would benefit from sharing one verified read transaction. The expensive operation is sandbox dispatch, which grows as two times the number of clauses plus two per task.
