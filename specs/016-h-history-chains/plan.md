# H12 implementation plan

Use the existing local Git reader and pinned H11 preview repositories, with explicit local development pins for broader exploration. Build a bounded first-parent index. Use a common final workspace to isolate changes, preserving intervening edits by exact reverse hunks. Reject ambiguous projections. Scope late failures by changed test identities. Route controls, sealed attempts, replay and public reporting through H11. No host execution of mined code.

History -> ranked pairs -> three package projections -> paired controls -> frozen H11 roster -> six independent attempts -> paired grades -> public report.

Test each boundary before integration. Validate the real discovery funnel with free controls before paying for solves. Account for model spend through the existing database and earlier external spend. Preserve H11 single-commit replay and the workflow's zero-cost default.
## Cost and data flow

Let C be up to 2,500 first-parent commits per repository, E the number that change both code and tests, and M the number of candidate pairs. A bounded Git log is parsed once. Each eligible change considers at most 120 older eligible changes, at most 450 first-parent steps away. Proposal generation takes O(C + 120E) comparisons plus text and path processing. Sorting costs O(M log M) time and O(M) space. A repeated project gets one turn per round within a signal tier. Optional network calls are cached per origin and number within one scan.

For a proposed pair, load at most four bounded Git trees and keep the final parent as the historically partial state. Remove the first change using unique, ordered line contexts. Direct restoration is linear when the file has no intervening edit. For changed files, line matching can take quadratic time in file length and requires linear indexing space, capped at 12,000 lines. Reject ambiguity and file additions. Parse Python as data. Never import a candidate on the host. Public exception strings use placeholders. The public contract can identify a formerly eager field alias moved to a new getter.

The first-parent path through a merged PR counts as one change. This version reconstructs two linked changes at a time. It cannot infer a complete issue narrative from an arbitrary series of PRs. Shared words can be accidental and a later break can be a newly added requirement. The partial-fix check is stronger evidence than a title but does not prove how long a human struggled.

The expensive steps are six isolated grades per admitted task plus up to twelve submission grades. A miss can stop early. The grade cost scales with native suite runtime and the size of retained test inventories. The CLI bounds roster and scan length. SQLite retains raw grade records, exact code and per-call costs. No second solver or retry is used to turn missing evidence into failures. A frozen proposal may be replayed without consulting mutable issue metadata.
