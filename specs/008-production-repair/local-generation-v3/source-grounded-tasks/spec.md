# Source-grounded repository repair tasks

## Problem

The finite-template diagnostic created two invented tasks from one synthetic family. It did not use the eleven pinned repositories already present in the V13 source archive. That evidence does not show the generator can produce diverse repository repair tasks.

## User outcome

Generate coding tasks from the real checked-in source, tests, and historical repairs of the approved V13 projects. A task must retain enough source and test context for an agent to work as if it opened the repository, while its starter must contain the real historical defect. Do not author task behavior by filling prompt templates with parameter values.

## Functional requirements

1. Select only an approved source record with a pinned repository, revision, license, production roots, and test suite.
2. Derive candidate repairs from real single-parent Git commits that changed one to eight production Python files and at least one test file. Preserve the actual parent, fix commit, production diff, and test diff as provenance.
3. Construct the task starter from the fix commit tree, then restore the production files to their exact parent blobs. Keep the real tests introduced or changed by the fix. Prove that applying the recorded repair reconstructs the fix tree byte for byte.
4. Build the agent workspace and test command from the source project files. The task request must be grounded in the real upstream change and its tests. A generic wrapper may explain how to submit a repair, but it cannot supply the task's behavior or invent parameter variants.
5. Before an agent run, establish that the clean fix passes the selected project tests and the defective starter fails at least one relevant test. Preserve test files unchanged during the agent attempt and grade the submitted source with the source project's test suite plus independent hidden checks.
6. Bind source origin, source revision, parent and fix commits, changed paths, test paths, workspace hashes, task request, complexity evidence, time budget, and test results into replayable task identity.
7. Produce an evidence-based diversity report. Count real source families, project revisions, distinct starter trees, test-file sets, changed production paths, issue or change records, route types, behavioral checks, and complexity tiers. Report overlaps and per-task measurements; do not infer diversity from task IDs or prompt wording.
8. Build at least one task from each of ten approved family slots. If the archived evidence cannot support the required tasks or complexity mix, report the exact shortage and its cause. Never substitute an invented task or refill a failed source slot.
9. Keep the fixed ten-family final cohort separate from the H research pool. The pool may contain more pinned projects for scale measurement, but extra projects never create extra family seats or alter the approved ten-seat placement.
10. Measure scale from a deterministic, interleaved stream of real source-history candidates. Report requested candidate attempts, reconstructed task count, source coverage, failed reconstructions, distinct fixes and starters, path-set diversity, complexity mix, and per-source scan skips. A rejected candidate stays rejected and does not refill a final-cohort seat.
11. The manually triggered workflow must show the measured candidate scale and the ten-seat cohort separately, print the generated task preview, and attach the task workspaces and provenance as a downloadable artifact.
12. Measure only added and removed production lines, cancelling identical moved lines within a file. Count changed or new Python test definitions by comparing their syntax with the parent, ignoring locations. The advanced threshold remains three production files, two test files, ten changed test functions and 8,192 edited production bytes. Require all four conditions.
13. Give a diagnostic preview of all ten projects even when fewer than four independent projects pass the advanced rule. Show the shortage, forbid agent dispatch from preview mode and enforce the six-core, four-advanced mix on strict admission.
14. Require matching test collections and at least one failed test body in a changed file that passed on the reference. Discard evidence from collection errors or environment failures. Check submissions for lost test coverage.
15. Include a downloadable candidate index with each attempt's position, public prompt and measurements or rejection. Compare production changes by actual edits and again with identifiers and literal values normalized. Keep expected fixes, solutions, private receipts and agent transcripts out of artifacts.

## Success criteria

- At least ten selected task packages map to ten distinct approved source families.
- Every package reconstructs from its pinned source and actual historical fix with exact file and test provenance.
- Each package has a demonstrated clean-pass and defective-starter fail on its real project tests.
- The diversity report is reproducible from the retained task records and shows its task-level counts.
- Real local coding-agent runs use the generated source workspaces and fixed tier budgets. Results include the exact task root, elapsed time, changed files, test results, and hidden-check result.
- No selected task is produced by finite prompt-template expansion.
- The scale report distinguishes candidate attempts from reconstructed tasks and agent runs. Reaching 10,000 attempts does not imply 10,000 reconstructed, admitted, or agent-run tasks.

## Out of scope

This amendment does not change family placement, candidate ordering, source eligibility, sealed evaluation data, signer provisioning, the 7a/7b answer-reuse protocol, production authority, or release review rules. A local agent run is diagnostic evidence and does not qualify production readiness.
