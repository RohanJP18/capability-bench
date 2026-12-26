# Implementation plan | Historical task complexity

**Branch** `feature/coding-rl-v1` | **Date** 2026-12-26 | [Specification](spec.md) | [Study results](results.md)

## Summary

The historical generator turns a real repair into a coding task by restoring the broken production code while keeping the project's acceptance tests. Give the solver a symptom report and source files. Keep the tests, correct implementation, and scoring evidence outside the solver directory. Use independent programs to discover whether the grader rewards correct solutions and catches incomplete ones.

The design separates three counts. A **reconstruction** reproduces an edit in Git. A **verified task** also has a clear request, a working grader and passing controls. A **calibrated task** has actual solver results under one frozen policy. A large first count cannot establish the other two.

## Technical context and constitution check

Python 3.12, the existing Git readers, SQLite, Docker V12, pytest, Ruff and the authenticated local Codex CLI. No new package dependencies. This development study uses public project histories. The earlier V2 constitution concerns a different milestone. The repository instructions and LG3 research-integrity gates apply. V4, B, D, the sealed roster, training, production authority, and Actions configuration stay untouched. No assessment content is imported.

## Project structure and data flow

```text
Pinned Git histories -> V4 ordered index -> V5 profiles in SQLite
                                         -> review queue for new contracts

Reviewed history + source pin -> exact restoration -> solver files and ticket
                               -> private controls -> R22 behavior proof
Two runs of all controls -> same editions -> frozen ten-family pilot
Pilot -> five independent workspaces per task -> replay failed submissions
      -> time and outcome report -> separate confirmation for screened tasks
```

Modules live in `experiments/full_application_rl/v13/local_generation_v3/`. CLI entry points live in `tools/`. Private artifacts go under the ignored `results/full-application-rl/v13/local-generation-v3/h-v5/` directory. The commands below use the repository root, a prepared Python environment and `PYTHONPATH=.`. All study output directories must be fresh except when resuming the same ledger.

### 1. Measure the change (FR-001, FR-002)

`h5_discovery` joins the fixed export to the signed-off project catalog by origin, changed paths and commit text. A repeated signature requires full restoration and a matching task ID. Extract old and new Python functions from the two Git blobs without importing project code. Compare syntax trees without source locations. Flag comparisons and slices, iteration, subscript and attribute writes, and possible calls to other changed functions. A name match can be wrong. Static signals have no admission authority. Keep the previous size tier for comparison.

### 2. Recover and publish the actual defect (FR-003, FR-004)

Rebuild the parent overlay with the existing history reader. Reapply the changed blobs, require the complete fix tree, and compare the inherited task ID, starter hash, source, changed paths and edit counts. Link consecutive fixes only if they share a documented issue and a direct parent edge. Do not combine them. A reviewed catalog entry describes one real defect. A solver receives only Python sources under the registered package roots. Exclude tests, history, commit messages, changelogs and check programs. State the allowed files, behavior, constraints and budget. Any prompt change creates a new edition.

### 3. Exercise real workload boundaries (FR-005 through FR-007)

Independent checks vary valid inputs, including key depth, Unicode lookalikes, version interval combinations, HTTP framing and sequences of cache operations. The independent author received the user-facing behavior without fixes. The private files and alternative implementations have frozen hashes. An unsupported contract stays in discovery.

For example, fill a two-entry LFU cache with A then B. Read B then A. Both have equal counts. Inserting C should evict B. Track each operation's return value and surviving contents. Vary capacity, read order, overwrites and deletion followed by reinsertion. Independently model frequency and recency. Compare a reference, a heap-based alternative, a correct scan and incorrect policies. At 4,096 keys the published CPU limit is 20 microseconds per pop-and-insert pair. The program clock excludes setup and output validation. Five measurements follow warmup. Dispersion or an ambiguous margin holds calibration. The control proof additionally requires clean separation on all samples. Retain failed calibration runs.

### 4. Require behavior evidence (FR-008, FR-009)

`h5_design`, `h5_headers` and `h5_lfu` define the changes to isolate. `h5_validation` runs real project tests plus the independent and stage checks in a networkless V12 container. An unchanged starter must fail a changed upstream test and a blind challenge during test execution. Require exact collection and the same skipped platform cases. Exclude skips from the proof. Preserve unaffected passing cases. Reject shortcuts only when the blind checks catch them.

For two necessary stages test neither, first only, second only and both. Each stage must have an example only its own repair fixes. Require one shared endpoint that fails for all incomplete combinations. For three independent repairs run all eight masks. `h5_evaluation` builds fixture values from the executed starter observations and input programs. `h5_proof` invokes the inherited R22 classifier. Example program names, path counts and runtime alone cannot earn an advanced label.

### 5. Freeze diversity (FR-010, FR-011)

Compare origin, starter, directional edit, token-normalized edit and actual violation independently. Form each demonstrated mechanism from the rule, operation and failure. Scope this vocabulary to reviewed contracts. Check shared Git ancestry across the ten development histories. Reject disputed family, starter, split and run identities. Select in inherited order with bounded dynamic programming over the occupied core and advanced seats, mechanism coverage, efficiency and interacting behavior. Preserve all shortages.

For future contract review only, `triage` removes exposed projects and their connected starter or shape variants, then identifies edits with four changed tests, joint state, iteration, boundary and inter-function signals. Review one per project per round. This is an exploratory prioritization heuristic. A candidate has no verified difficulty until its own control study.

### 6. Integrate and replay (FR-012, FR-013)

`h5_study` checks exact private inputs, records outcomes and derives editions from source, public view, controls, test inventory, grader, runtime image and tier. Replay rebuilds proofs from both sets of raw receipts. Compare semantic outcomes without reusing run IDs or requiring equal clock readings. Never accept a solver-supplied calibration. Solver workspaces, protected probes, diagnostic data and shareable counts are separate.

### 7. Calibrate (FR-014, FR-015)

`h5_calibration` freezes the ten editions, model, effort, tools and deadlines. The operator launches fresh ephemeral CLI processes in rounds. Commit a SQLite job before launching so a crashed draw cannot be repeated under that ID. Preserve separate raw process, submission and grade records. Recheck semantic and performance failures in fresh containers. Keep invalid draws, service faults and missing outcomes visible. Five draws measure one edition. A separate confirmation covers advanced tasks with one or two successes. Keep earlier studies after any contract correction. No early stopping on a favorable score.

The local CLI is a development route. It requests a fixed model and effort, enforces wall time and disables search and subagents. It cannot attest every internal model or token limit. Never present this as an externally signed LG3 supervisor run. Restrict trials to the authorized signed-in account.

### 8. Measure scale (FR-016)

Use `tools/lg3_h_profile.py` on a byte-identical index. Source workers load bare mirrors and the coordinator commits complete projects. A new process verifies policy and row digests before resuming. Reassemble by the original index before reporting prefixes. Compare ordered stream digests across fresh scans. Verify that a restart reuses only complete projects.

## Performance and bottlenecks

| Work | Time and space | Scaling constraint |
| --- | --- | --- |
| History and joins | Expected linear in inspected commits, changed paths and indexed rows, plus Git object I/O. Full repair hydration reads both trees. | Maximum 5,000 commits per project, eight production paths per candidate, bounded Git reads. Fetching histories can dominate. |
| Static analysis | Typically linear in parsed syntax plus sorting. Matching repeated lines can be quadratic in the changed span. Store profiles plus one project's working set per worker. | Large modules, repetitive diffs and temporary bare mirror storage. Parse failures remain unknown. |
| Variant grouping | Expected linear graph traversal in candidate rows and shared identity edges. Sorting review positions is O(n log n). | Normalized shape is a conservative approximation. |
| Control experiments | For u claimed units run 2^u masks plus controls. u is capped at three. The grader records every collected test. | Container startup, upstream suite duration and stable CPU timing dominate. |
| Cache workload | The independent scan uses linear work per victim in live entries. Heap operations are logarithmic amortized with periodic rebuilding. | Distinguish correct slow results from semantic errors. |
| Selection and trials | Traverse families and their candidate options against bounded seat states. The pilot has 50 immutable slots and up to 20 confirmation slots. | Concurrent CLI sessions, actual solve time and authenticated availability. |

## Reproduction

```sh
python -m tools.prepare_lg3_source_inputs --mode preview
python -m tools.lg3_h_v5 public-preview ./h-preview
python -m tools.lg3_h_profile "$INDEX" ./h-profiles --workers 3 --fetch-missing
```

`INDEX` is `h-candidates.jsonl` from [run 51910699222](https://github.com/RohanJP18/capability-bench/actions/runs/51910699222). To regenerate it with the pinned catalog, run `tools.prepare_lg3_source_inputs --mode scale` and `tools.lg3_h_scale_probe --workers 3 --index "$INDEX"` as Python modules. A different stream requires a new version.

Private verification requires the V12 pinned image and wheels, including property tests, and the protected inputs stored under `$H/private/<task_id>/`. The independent check file is `blind.py`. The alternate changed production files appear under `alternative/` except for LFU, whose alternative is built in. A fresh clone can reproduce public previews without the protected bundle.

```sh
python -m tools.lg3_h_v5 validate "$H/private" "$H/check-a" --workers 1
python -m tools.lg3_h_v5 validate "$H/private" "$H/check-b" --workers 1
python -m tools.lg3_h_v5 freeze "$H/private" "$H/plan.json" --first "$H/check-a" --second "$H/check-b"
python -m tools.lg3_h_v5 pilot "$H/private" "$H/pilot" --first "$H/check-a" --second "$H/check-b" --workers 5
python -m tools.lg3_h_v5 confirmation "$H/private" "$H/confirmation" --first "$H/check-a" --second "$H/check-b" --pilot "$H/pilot/summary.json"
```

Only run the last command when a complete pilot has screening targets. Use the original check directories, plan and output path for resumption. Never replace missing or failed draws.

### Evidence review and follow-up

With `$H` set as above, create a second profile directory with a different worker count and a fresh name. The first two commands below run the secondary screen and replay the study. The screen requires the project mirrors to remain available. Missing mirrors are reported separately. Omit `--confirmation` if no task was eligible. The optional `--audit` invokes Docker to compare high-level examples and direct compatibility calls, without changing any grades.

```sh
python -m tools.lg3_h_screen ./h-profiles "$H/screen"
python -m tools.lg3_h_report --private "$H/private" --first "$H/check-a" --second "$H/check-b" \
  --pool ./h-profiles --replay ./h-replay --pilot "$H/pilot" --confirmation "$H/confirmation" --audit
python -m tools.lg3_h_v5 review-preview ./h-review
```

The last command rebuilds three ungraded requests after the interface review. It first checks the measured public identity, changes the request, binds the new text to the same starter and emits new public IDs in `review.json`. These copies have no admission, edition or scoring authority. Any new study must validate its contracts independently and create fresh editions before dispatch. The measured prompts remain available through `public-preview`.
