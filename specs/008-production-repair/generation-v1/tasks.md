# Work orders · generation v1

Work on the approved feature branch. Paths are relative to `experiments/full_application_rl/v13` and `tests/full_application_rl/v13`. Pair each named module with `test_<module>.py`. Use `test_pipeline.py` for integration. Run the failing assertion before implementing the behavior, then repeat it and rerun all completed tests. Never overwrite a prior study. Keep a log in review.md. No intermediate commit.

- [ ] G1 · records.py, graph.py, capabilities.py and package entry points. Lock immutable repositories and roles. Check fork, mutable revision and unknown trace rejection. Match static and runtime calls on a controlled example. Separate codebook hints from witnessed capabilities.
- [ ] G2 · history.py, features.py, mutation.py, coupling.py, stateful.py. Test parent/child reconstruction, independent feature restoration, reached versus dead sites, all masks and preservation, true multi-step failure and one-step rejection. Expose raw attempt counts, exclusions and a replayable public/private boundary.
- [ ] G3 · verification.py, partition.py, attacks.py. Reject false positives, unexpected exceptions, stale retries, hidden survivors, copied answers, path distractors and transitive cross-role clones. Test exact gate denominators and clean controls.
- [ ] G4 · calibration.py and selection.py. Check equal caps, no holdout feedback, per-task missingness, whole-file localization, zero recovery denominator, optimal 60-choose-50 tie and bounded exhaustion.
- [ ] G5 · replay.py, evidence.py, benchmark.py and CLI integration. Check scheduling on one worker, bounded concurrent work, insufficient memory, corrupted artifacts and deterministic replay. Report qualified yields separately from structural counts.

Commands from repository root in PowerShell follow.

```powershell
$python = ".venv/Scripts/python.exe"
& $python -B -m pytest tests/full_application_rl/v13 -p no:cacheprovider -q
& .venv/Scripts/ruff.exe check --no-cache experiments/full_application_rl/v13 tests/full_application_rl/v13
& $python -B -m experiments.full_application_rl.v13 --help
```

Use the CLI and versioned run directories below `results/full-application-rl/v13/generation-v1` for each checked workload. Keep the ordered five-document parent lock, hashes of this amendment excluding the append-only review ledger, code, tests, manifest, and measured outputs. Freeze exact input bytes before each three-review round. No release on missing evidence.

## Mandatory acceptance assertions

For each G stage run `.venv/Scripts/python.exe -B -m pytest tests/full_application_rl/v13/test_<module>.py -q -p no:cacheprovider`. Store immutable run inputs, observations, counters and outcomes in `results/full-application-rl/v13/generation-v1/<run>/evidence.sqlite3` and `report.json`. CLI `check` runs bounded discovery. `verify` rechecks an existing run by its frozen path. `execute` must refuse live work if any prerequisite is missing. Use `.venv/Scripts/python.exe -B -m experiments.full_application_rl.v13 <command> --run <run>`. The new local entry points supplement the parent's future production proof commands. Evidence per stage binds the exact input identities, code, tool configuration, failures, elapsed time and scope.

- G1 graph · test_trace_binding rejects a stale graph edge and preserves the unresolved static candidate. Capabilities tests deny credit from syntax alone.
- G2 stateful · test_history_shrink reduces a redundant legal history to the shortest irreducible failing prefix and rejects a one-step equivalent. Feature and coupling tests reject a mixed change and an incomplete mask with a passing witness.
- G3 verification · test_challenge_denominator distinguishes 142 and 143 of 150 and rejects missing evidence. Attack tests distinguish 1/20 from 2/20, even when several baselines solve the same case.
- G4 calibration · test_equal_budget rejects a missing family slot and ensures 10/10/10 per mechanism. Selection · test_equal_ties uses zero-padded IDs 00..59, distinct clusters, family i mod 5, mechanism i mod 10, teacher i mod 2, origin H/B/D by i mod 3, natural recovery on even i. Scores all equal. Require 00..49, stable when reversed, within two million visited states. A tie where the first incumbent is lexically worse must be repaired.
- G5 benchmark · test_admission distinguishes a one-worker budget from no memory and an unavailable native pair. Replay · test_tamper rejects changed input or event. Integration must refuse production on incomplete upstream evidence.

Additional negative cases include distinct calls on one line, a correctly ranked 29-stateful assignment that must yield to a feasible 30-stateful one, and the tie fixture with fewer than 15 recoveries in the first 50. Reject an insertion without an executable anchor and distinguish a missing grade from a policy error.
