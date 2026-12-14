# M5 provisional postflight
research-engineering-copilot v0.1 • owner overnight authorization, provisional acceptance only. overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. Git commands denied, use allowlisted snapshots, SHA-256 manifests and unified diffs. No dependency change, deletion, network, inference or commit. Update docs/development/progress.md, docs/development/handoff.md and docs/architecture/file_map.md. Source paths relative to src/capability_bench. Stop on material deviation. Run .venv/Scripts/python.exe -B -m pytest -q --tb=short -p no:cacheprovider --basetemp results/overnight/<run>-tmp and .venv/Scripts/ruff.exe check --no-cache src tests plus format --no-cache --check src tests. Use fresh paths, no installs or live calls. Stop on unresolved failures. Format new files with Ruff. Logs include argv and exit code.

Offline AC-11/12 passed. M5a 76 passed in 3.09 s, Ruff clean. M5a-report/report.md and summary.json, byte-identical summary on rerun.

cli report → analysis/reporting.reader (read transaction) → report (hash validation and score groups) → analysis/metrics.aggregate and paired → publish (summary, Markdown curves and separate selected_failures). evaluation/scheduler.py records verifier seconds for new runs. tests/test_reporting.py covers arithmetic and corrupt evidence.

## Actual evidence
M5a-demo, M5a-report, M5-repeat and M5-legacy exit 0. M5a.sqlite3 30 scripted calls, 15 shared structures with mock-empty and mock-malformed. Both score 0/15, no exclusions, paired delta 0 and identical binary outcomes. No model inference. Sample p50/p95 verifier time 27.2/36.7 µs (n=30, mostly JSON rejection), catalog oracle 39.7/96 µs (n=27, no cache hits). M4c lacks verifier timing, reported as unavailable. Input/output tokens zero by mock contract. Timings platform-specific. Selected zeros are diagnostic only.
## Algorithms and limitations
* Filter invalid observations before grouping. Left join retains unfinished jobs, independent file hash mismatch excludes even completed rows. Diagnostics count predicates where available, labels come from protocol outcomes. attempted counts reserved jobs, including interrupted reservations, distinct from attempt rows. Unknown costs remain conservative ledger amounts. Histograms use nearest-rank quantiles with O(J log J) sorting and O(J) memory for J rows. Task aggregates keep numeric observations, no retained trajectory corpus. Artifact I/O proportional to total bytes. SQL joins by ID. More scalable alternatives include streaming histograms with quantile error.
* For valid task fractions 1,1,0 across families A,A,B micro=2/3 and family macro=1/2 regardless of repeats. Cells exclude zero-coverage tasks. Pair by shared task, separately task × attempt for binary agreement. Missing keys counted. probe_consistency compares supplied aligned keys, no empirical INV labels manufactured. Matched variant evaluations remain future protocol work.
* pass_at_k multiplies k ratios without factorials, O(k) time O(1) space. Four samples with two successes give 5/6 at k=2. Insufficient samples return null. aggregate defaults iid false. Wilson assumes fixed iid binary responses, unsuitable for clustered/adaptive trials. No pooled iid CI or post-selection test. No bootstrap implemented. The curve is descriptive by cell. Unknown reason cannot establish reasoning failure. Review question — why can pooled success differ from equal-task micro?

## Actual diff inventory
+++ b/docs/architecture/file_map.md
+++ b/docs/development/handoff.md
+++ b/docs/development/progress.md
+++ b/src/capability_bench/analysis/metrics.py
+++ b/src/capability_bench/cli.py
+++ b/src/capability_bench/evaluation/scheduler.py
+++ b/src/capability_bench/analysis/reporting.py
+++ b/tests/test_reporting.py

See M5.diff and checkpoints/M5/manifest.json. No staged diff available. No owner acceptance implied.