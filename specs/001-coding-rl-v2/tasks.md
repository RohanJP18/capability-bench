# Tasks and dependencies

T01–T03 can proceed independently after the contract is fixed. Execute behavior tests before implementation. Run the family tests in tests/coding_rl_v2. The release report records actual status.

| ID | Story | Work and acceptance test |
|---|---|---|
| T01 | P1 FR1–3 | systems.make, audit and mutation_report. Compare resource transitions with independent replay and partial repairs. |
| T02 | P1 FR1–3 | data.make, audit and mutation_report. Check corrections against independent reconstruction and partial repairs. |
| T03 | P1 FR4 | Verify a genuine Harbor smoke task with oracle and NOP in fresh Docker environments. |
| T04 | P1 FR4 | Compile tasks from T01–02. Check unsafe paths, isolation, strict JSON, mutation, time and reward behavior. |
| T05 | P2 FR3,5 | Implement archive, streaming process pool, relational ledger and restart checks. Compare same manifests across CPU counts. |
| T06 | P2 FR3,5 | Derive separating cases and alternative-solution evidence. Inspect benchmark package and rejection funnel. |
| T07 | P3 FR6 | Add calibration and qualification guards. Reject model, effort, backend, identity, score or version drift. Verify held-out split boundaries. |
| T08 | P3 FR7 | Reproduce T04–07, check bundle hashes, package the taskset, documentation and presentation. |
| T09 | P3 FR6 | Require authorized Modal oracle and starter, frozen Codex trials and cost records before granting qualification. |

## Consistency audit

All seven requirements map to a test or external evidence gate. Local approval allows T01–08. T09 requires live access and a dedicated budget. Risk of prematurely counting ungraded candidates is mitigated by explicit statuses. The original 24-hour screen is outside scope. No external submission.
