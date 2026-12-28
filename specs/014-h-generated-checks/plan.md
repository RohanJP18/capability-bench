# H10 implementation plan

[Requirements](spec.md) · [Tasks](tasks.md) · [Evidence](results.md)

Use Spec Kit at d8c2c7ba, Python 3.12, Git, GitHub read-only public metadata, the pinned offline V12 guest and the existing H9 SQLite and trial adapters. No dependency or production changes. Preserve ADR-017, 027, 029 and 030. The local branch contains uncommitted historical work. The private root is under results/full-application-rl/v13/local-generation-v3/h-v10.

```text
registered H9 scan -> Git + linked PR or issue snapshot -> public intent
                        |                                     |
                        |                     examples, types or operators
                        |                                     |
                  native baselines                 compiled private cases
                        |                                     |
                   starter + full fix + A only + B only + neither + shortcut
                                         |
                       independent build + review + selection
                                         |
                       30 isolated draws -> double grade -> replay
```

## Evidence and implementation

- Read only authenticated completed discovery and registration rows. Preserve the 200-entry bound, original exclusions and ordering. Keep the development rehearsal change and its whole lineage outside the live roster. Registered data includes no solver results used for ranking.
- Fetch only the public GitHub issue or PR numbers explicitly referenced by the pinned commit or its linked PR. Record unavailable results and content digests. Never execute remote text. Parse claims and examples from these snapshots, commit prose and documented APIs. Changes in identity require a fresh edition.
- Build a public intent packet, never a code diff. Generate private cases from public examples, including a composed observation. A bounded reference query may supply a literal result for new inputs inside Docker. Never expose these private values in the ticket. The local operator author can propose cases from explicit requests for standard collection behavior. The optional external author was dropped after the rejected retry described in the [results](results.md). Ambiguous natural-language requests remain unsupported. Code is data until validated. Reviewers must check implication because a passing reference alone cannot prove fairness.
- One example is an iterator library that supports two ways of finding repeated items. Generate separate private sequences and a chain. When both APIs are new, deleting one would merely crash. Use executable partial implementations that preserve both public names while omitting a behavior. Require a wrong observed value at the same assertion in both partials. Distinguish this diagnostic from deleting an existing operation. Reject if simple pass-through or constant policies satisfy the tests.
- Run complete native parent and child suites as independent controls. The common solver grade contains the original parent regression suite and generated tests, preserving every parent pass and skip. The native child suite may import the new feature during collection, so it is an independent reference check. Keep the public version unchanged. Only exact missing API failures at mapped sites may count on the starter. Never treat a baseline or collection failure as a solve result.
- Use H9 public solver, signed construction and zero-solve reviews, trial assignments, isolation, quotas, grade receipts and replay. The evidence hash includes generated checks, public packet, source, intervention bytes and receipts. Keep all trial and construction identities independent. No fallback to weaker models or paid API access.

## Complexity and limits

For N candidates, B source bytes and K bounded proposals per change, source parsing is linear in B per pass. Materialization reads both trees and the guest is the main cost. Pair search is quadratic in the number of changed operations before bounding proposals. At most eight scenario proposals per deterministic pass, 12 tests per proposal, two executions per control and 30 live draws. The inherited selection search stops at a million states. One SQLite writer and explicit attempt caps prevent duplicate dispatch. Cache only committed deterministic results. Store raw private evidence and small public summaries. A failed launch consumes its reservation.

Use the full development catalog for cheap screening first. The delivered author is local. Live builder and solver steps require the existing H9 authorization, resources and runtime. Default incremental paid spend is zero. Never authorize API charges, expose protected data, or manufacture reviewer signatures. Distinguish examples, diagnostic runs, proposals, verified construction and live results in [results](results.md).

## Interfaces and resource use

| Component | Inputs and outputs | Work and limits |
|---|---|---|
| `lg3_h10_sources` and `h10_requests` | Authenticated H9 rows, local revisions and public issue numbers to a frozen request archive | At most three direct links and five total per change. Each unique remote request has an 18 second timeout and at most 16,000 body characters. SQLite reuses the first committed response, including failures. |
| `h10_intent` | Source, docs and archived text to a public packet with evidence IDs | Parse changed files first. Read full snapshots only for proposed changes and rederive the same packet. Store each projection for drift checks. |
| `h10_examples`, `h10_contracts`, `lg3_h10_author` | Examples, declared types and standard collection operations to bounded expressions or cases | With E distinct examples, ordered pairs take O(E²) space and sorting takes O(E² log E) time, with E capped at 96. The type route pairs up to 32 operations per group, searches for a compatible observer for stateful pairs and tries up to 32 ranked candidates. At most eight reference probes enter a suite. |
| `h10_checks` | Proposal and public packet to an isolated Python suite, prompt, citations and assertion map | Check each bounded program for allowed syntax, inputs, private values and data flow. Require a shared value or state. Lock the first proposed case set before any partial grade. |
| `h10_proof` and `h10_validation` | Suite, production files and exact guest results to a construction decision | Keep the reference support code fixed. Restore or substitute one named operation at a time. Four control trees cost a constant number of passes over the code plus guest execution. Evidence grows with the total inventory and diagnostics of all executions. |
| `tools.lg3_h10` | A frozen edition to construction, review, roster, trial, decision and replay | The ledger binds the H9 producer and all ten H10 source files. Replay reconstructs from the mirrors and SQLite, compares receipts and performs no new grade or model launches. Only the explicitly excluded rehearsal can print a ticket. |

The two main scaling costs measured here are public record acquisition and repeated isolated execution. The larger obstacle is finding unrelated changes that express two compatible operations. Count distinct features after screening before scheduling any builder or trial. This keeps a large number of correlated commits from triggering expensive work.
