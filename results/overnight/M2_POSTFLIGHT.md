# M2 provisional postflight
research-engineering-copilot v0.1 • owner overnight authorization, provisional acceptance only. overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. Git commands denied, use allowlisted snapshots, SHA-256 manifests and unified diffs. No dependency change, deletion, network, inference or commit. Update docs/development/progress.md, docs/development/handoff.md and docs/architecture/file_map.md. Source paths relative to src/capability_bench. Stop on material deviation. Run .venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider --basetemp results/overnight/<run>-tmp and .venv/Scripts/ruff.exe check --no-cache src tests plus format --no-cache --check src tests. Use fresh paths, no installs or live calls. Stop on unresolved failures. Format new files with Ruff. Logs include argv and exit code.

AC-03/04 passed. M2d 49 passed in 1.41 s, Ruff lint and format clean. Development manifest 8a9a9905 has 27 seeded instances across 15 structures.

configs/screen.yaml → cli.py generate → generation.load/Plan → candidates → registry (families/constraints.cycles, commitments.generate, state_tracking.generate) → transforms.rename → probes.Probe → oracles/cache.cached → direct verify → generation.build SQLite. inspect/export stream rows. oracles/state_interpreter.execute underlies explicit control construction. tests/test_probes.py covers the generation contract.

## Review against plan
M2b caught missing answer alias in SQLite private export (46 passed, 1 failed). M2c passed after repair. Added hand trace and optional seeded same-size partition selection within cycle grammar. M2d-*.log exit 0. M2-generate and M2-repeat-generate independently agree. M2-inspect, M2-public and M2-private exit 0. See development.sqlite3, public.jsonl (15) and private.jsonl (27, ordered answer pairs). a.sqlite3 is preliminary. No rejected attempts in final example. Timing beyond suite wall time unmeasured.
## Design and complexity
* Probe.semantic normalizes display order except required commitment order. task_hash binds named content, prompt_hash exact public payload, lineage_id normalized structure. Cache binds labeled task, solver version and settings to preserve usable witness names. SQLite indexes avoid keeping all groups in memory. O(log N) index work plus serialized bytes, up to 50 rows per commit. Existing paths rejected. Incomplete catalogs lack manifest. JSONL is derivative. Count unique lineages only.
* Cycles with two choices force orientation around each component. With 12 projects and 24 edges, (3,3,3,3), (6,6), (12) have 8,2,1 solutions respectively given one anchor. Cannot separate solution count from connectivity here. Constructors O(n+E), generated incidence traversal linear, canonical sorting O(n log n), multi-anchor cyclic rotation worst O(n²) time and O(n) extra. Matching as M1. Equal partitions only. Seeded presentation, optional partitions, fixed successor anchors. Registry extension also requires typed union and rendering support.
* commitments.step copies history and stack, O(n) time and live space per bounded action. diagnose replays K actions with K matching calls. Critical R1 at distance 3 means R1,R3,R4 loses feasibility at action 1 and blocks at 3. Undo all three restores reachability. Invalid attempts count. Static JSON order checked independently, no recovery claims.
* Tracking uses seeded exact fractions (nearest ties down), distinct entity reads, 64 trials max, bounded integer updates. E.g. 15 read from A adds to C=30 giving 45 with either operand notation. explicit uses pre-state snapshots O(rt) time/space versus O(r+t) regular execution. State grouping by first use and unused values. INV bijections preserve attribute suffixes. paired retains parent config, realized treatment in payload, shared group. MFT and DIR are extra fixtures. Prompt bytes recorded, tokenization unknown.
* Checks include all 9 cells, 720 permutations per six-node variant, mapped witnesses, hand and independent state replay, forced rejection and replay of exported answers. Reference verification only at this stage. No quality clearance or model evidence. Separate static vs interactive, grouped splits required. Review question — why would treating the three C1 presentations as independent overstate precision?

## Actual diff inventory
+++ b/docs/architecture/file_map.md
+++ b/docs/development/handoff.md
+++ b/docs/development/progress.md
+++ b/src/capability_bench/cli.py
+++ b/src/capability_bench/families/constraints.py
+++ b/configs/screen.yaml
+++ b/src/capability_bench/probes.py
+++ b/src/capability_bench/families/commitments.py
+++ b/src/capability_bench/oracles/state_interpreter.py
+++ b/src/capability_bench/families/state_tracking.py
+++ b/src/capability_bench/families/transforms.py
+++ b/src/capability_bench/oracles/cache.py
+++ b/src/capability_bench/generation.py
+++ b/tests/test_probes.py

See M2.diff and checkpoints/M2/manifest.json. No staged diff available. No owner acceptance implied.