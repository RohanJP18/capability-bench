# M3 provisional postflight
research-engineering-copilot v0.1 • owner overnight authorization, provisional acceptance only. overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. Git commands denied, use allowlisted snapshots, SHA-256 manifests and unified diffs. No dependency change, deletion, network, inference or commit. Update docs/development/progress.md, docs/development/handoff.md and docs/architecture/file_map.md. Source paths relative to src/capability_bench. Stop on material deviation. Run .venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider --basetemp results/overnight/<run>-tmp and .venv/Scripts/ruff.exe check --no-cache src tests plus format --no-cache --check src tests. Use fresh paths, no installs or live calls. Stop on unresolved failures. Format new files with Ruff. Logs include argv and exit code.

AC-05/06/07 offline gates passed. M3b 56 passed in 1.68 s, Ruff clean. quality.sqlite3 manifest 7167e0ed, quality.jsonl 27 accepted variants, 15 eligible.

generation.build → evaluation/validation.quality → validation table. cli validate and generation.inspect → check_catalog → eligible (unique accepted records in a reader transaction). tests/test_quality.py and test_probes.py cover independent checks and projections.

## Review
M3a/b suite and static checks exit 0. M3-generate, M3-validate and M3-export exit 0. Six witnesses had a checked alternative. Others either have unique solutions or are exact state outputs. Older development.sqlite3 belongs to the M2 checkpoint, excluded by current catalog version. M1 remains separate. No live inference. No load profile yet.
* independent searches one augmenting path by BFS per uncovered project. Track predecessor resource → project, then reverse ownership back to the root. Unlike batched layered matching this independently tests existence. Each attempt costs O(n(n+E)) and O(n+E) space. If witnesses coincide, forbid each flexible nonfixed chosen edge until another matching exists. Any alternative differs on some such edge. Worst O(n²(n+E)). 150 small random graphs checked against permutations.
* reference_state computes integer updates independently using operation suffix and operator.add. O(t+r) time and O(r) auxiliary memory. Reject stale and initial answers, bool, wrong types and duplicate keys. A source overwrite must affect later reads. Empty response never earns credit. 40 interleaved simulations tested reset, illegal undo, terminal lock and no state leak.
* quality compares allowed public fields and challenges verifier with valid and invalid responses. Exceptions record class only. Infeasible, missing, corrupt and permissive-grader cases fail closed. check_catalog regenerates candidates, verifies classification and saved content, repeats gates and compares reports before yielding from a consistent snapshot. O(N log N) indexed work plus generation and validation, O(one task) application memory. Reader must close its transaction. A mismatch prevents the entire catalog from running. A matching saved quarantine is excluded individually.
* Gate coverage is finite. Projection tests cover research payloads, provider boundary due in M4. Absent optional gates indicate no applicable alternate/order/anchor challenge. Rules cover this grammar only. Review question — why can forcing a different matched edge find a solution that simple witness equality would reject?

## Actual diff inventory
+++ b/docs/architecture/file_map.md
+++ b/docs/development/handoff.md
+++ b/docs/development/progress.md
+++ b/src/capability_bench/cli.py
+++ b/src/capability_bench/evaluation/validation.py
+++ b/src/capability_bench/generation.py
+++ b/tests/test_probes.py
+++ b/tests/test_quality.py

See M3.diff and checkpoints/M3/manifest.json. No staged diff available. No owner acceptance implied.