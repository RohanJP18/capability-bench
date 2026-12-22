# V10 recovery training implementation plan

**Goal** Measure the effect of error-conditioned supervision under matched budgets. See `spec.md` and `protocol.md`.

**Architecture** Task generators and curriculum → verified Docker episodes → immutable paired targets → local Qwen adapters → matched policy trials → re-execution and evidence replay → report. Python 3.12, local PyTorch, Transformers, PEFT, SQLite and Docker. Follow the approved ADRs for separate public views, deterministic generation, bounded parallelism, quality controls and authoritative SQLite storage.

## Work and interfaces

1. `curriculum.py` selects training rows, inserts context-only actions, produces equal assistant labels. Test mask drift, train-only checks, no-op, syntax error and successful Docker handoff before fitting.
2. `parcel.py` and `quota.py` expose `build(index, seed=...)`. `quality.py` checks each against reference, alternatives, defective variants and verifier mutations. Test reset, adversarial wires and invariant transformations.
3. `fit.py` profiles resources and trains paired adapters from verified `inputs`. Check source and data identities, optimizer schedule and tensor reload. Check the study deadline before every expensive stage.
4. Evaluation uses fresh V10 application IDs from `quality.get` and six policy hashes. Check the standardized state, packing, remaining horizon, tool messages, submission and truncation against sealed inputs.
5. Grade again in Docker, reconstruct the policy events and matched estimates independently, and check the exported package from a fresh extraction. Include counters and examples for failures and missing outcomes. Document resource limits and decision criteria.

## Engineering review

Superpowers test-first work uses the approved V10 directories for isolation. Existing untracked V8/V9 dependencies require this working tree. No commits or separate worktrees. Track stages in `tasks.md`. Stop on unverifiable inputs, gate failures, stale model jobs or budget exhaustion.
