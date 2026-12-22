# Execution plan and evidence gates

This is a retrospective index to the approved V2.1–V7 plan. The pre-outcome documents are `spec.md` and `protocol.md`, with the statistical contract in `experiments/capability_training/evaluation/STATISTICS.md`. This index adds no outcome rule.

| Gate | Evidence to inspect | Failure action |
|---|---|---|
| V2.1. Patch repair | Two task digests, six Harbor controls, an end-to-end model handoff, pilot ledger | Report malformed edits separately. Preserve unresolved requests. Never reuse a paid request as a new trial. |
| V3. Task factory | 90 public hashes, repo split, alternative repairs, fixed-case counterexamples, oracle fixtures, mutation challenges | Reject any unexplained control or mismatch. |
| V4. Training preparation | Development-only sampling, shape and VRAM smoke, public control provenance, token matching and snapshot files | Abort on unidentified weights, overly long labels, missing metadata or test overlap. |
| V5. SFT | Six saved adapters, 20 equal-budget steps per arm and seed, post-reload checks | A failed SFT check blocks GRPO. |
| V6. GRPO | Exact SFT parents, round logs, draw budgets, independent history reconstruction, valid reward and gradient records | Skip zero-signal rounds. An incomplete run blocks held-out inference. |
| V7. Confirmation | All 13 policies frozen, held-out grid, matched comparisons, provenance audit, supplementary verification, portable report and deck | Withhold conclusions beyond the data. Block export on missing or inconsistent records. |

## Execution chronology

- The initial development generation inherited the model's nucleus default. Those exploratory outputs were set aside. The development run used for this study disabled model generation defaults and explicitly set full categorical sampling. One width and memory smoke update was discarded.
- Static review before SFT prompted a revised CPU deadline classification, a distinction between fresh execution and same-batch reuse, a full executable fingerprint and per-task controls. Both versions of the Docker receipts and the draft freeze remain available. The revised run reran every control. The SFT freeze is `freeze-final.json`. Its file digest dictionary supersedes `freeze.json`. No held-out outcome was available for these changes.
- The first graded real handoff and initial task controls permitted local training. Additional diagnostic replications, comparator challenges and redundant Harbor controls ran alongside it. Two provider read timeouts consumed slots. Pending slots continued once each. No completed or timed-out request was repeated.
- The GRPO runner and SFT identities were bound in `freeze-grpo.json`. The evaluation runner, sampling schedule and all twelve trained identities were bound in `freeze-test.json`. `freeze-reload.json` records the fresh-load gate. The files are local integrity evidence, without independent timestamp attestation.
- Separately check every distinct passing held-out program on fixtures with seed 845903 and 96 generated inputs per repository plus the fixed examples. The same expanded workloads must accept both valid controls and reject each starter. Record discrepancies as verifier generalization evidence. This audit cannot alter the primary reward or authorize another training run.
- Keep the two historical full-app tasks unconnected to the supervised and RL corpus. Private assessment material, prior protected cohorts, public uploads, Git writes and commercial vendor rankings remain outside this experiment.
