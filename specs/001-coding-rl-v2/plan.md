# Implementation plan for 001

**Goal.** Produce a reproducible, single-host toolchain that creates and grades complete software repair environments. Preserve V1. No migration, production billing or assessment access.

**Technical context.** Python 3.12 standard library for task generation, SQLite with a single writer, pytest 8.4.2, Ruff 0.17.7. Harbor 0.28.0 in its own tools environment. Linux Docker Desktop. Optional Modal verification is a separate run. Use the existing project research protocol, ADR-003, 005, 011, 013–020.

```text
Job split → seeded specification → clean implementation + guarded defects → tickets
           → cheap controls → full oracle / alternatives / counterfactuals
           → structural archive and selection → two immutable Harbor packages
           → isolated app → allowed application files → isolated tests → terminal reward
           → SQLite evidence + portable JSONL and failure analysis
```

**Interfaces.** See data-model.md. Separate public observations, grader fixtures and reward aggregation. Keep split metadata and private solutions out of the image. Registry identity is the family, algorithm, operational policy and defect composition, with a second canonical source hash. Store proposals and outcomes separately. Detect duplicate proposals before expensive evaluation. Profile fixed seeds across worker counts. At most twice the worker count in flight. Do not run model programs on the host.

**Constitution check.** Group siblings before rollout. Develop on variants 0–4, validation 5, confirmation 6 and test 7. These are held-out configurations, not guarantees of unseen algorithms. The two assessed candidates are development selections; holdout instances remain separate. Never optimize on confirmation responses. Revisions create new task hashes. Hard checks precede selection. Track cost separately from launch. No V1 paths changed.

**Review focus.** Counterexamples using non-unique answers. Partial repair that appears correct. Single failed assertion with a valid alternative. Corrupted or incomplete receipts. Deterministic restart under process parallelism. Each has an offline negative test or explicit release blocker.
