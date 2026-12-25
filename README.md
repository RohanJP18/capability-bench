# Capability Bench

A research pipeline for building **executable program-repair tasks**, checking their graders and measuring whether a coding policy gets enough varied reward to learn.

[V12 engineering review](specs/007-repository-sft-v12/review.md) · [Seven phase specifications](specs/007-repository-sft-v12/) · [V12 implementation](experiments/full_application_rl/v12/) · [V12 tests](tests/full_application_rl/v12/)

## V12 repository repair data

Five Python repositories yielded 552 distinct repair tasks after verification and deduplication. A public-example search script solved 74 of 145 selected tasks. The training split contributed **48 verified scripted trajectories**. The [review](specs/007-repository-sft-v12/review.md) explains the task mix, regression checks, loss masks, evidence files and reproduction commands.

To audit the existing local run, execute `results/capability-training/v/Scripts/python.exe -B -m experiments.full_application_rl.v12.audit`. The batch experiment used Docker BuildKit. Interactive container startup remains unverified, and independent expert demonstrations have yet to be collected.

[V11 report](results/full-application-rl/v11/report.md) · [V11 environment](experiments/full_application_rl/v11/) · [V11 architecture](specs/006-critique-remediation/README.md#actual-architecture) · [V11 tests](tests/full_application_rl/v11/)

## The decision in V11

**Hold reinforcement learning on the current task pool.** The frozen Qwen3-1.7B adapter solved six of 192 open repair attempts. Five successes came from the same wallet-overflow bug. Only that task produced both a success and a failure in two independent four-draw windows. The protocol required that pattern on at least two different repair mechanisms.

| Question | Measured result | Evidence |
|---|---|---|
| Were correct repairs left unsubmitted? | None of 397 unsubmitted workspaces passed the original tests. | [Historical replay](specs/006-critique-remediation/history.md) |
| Could wrong programs pass the grader? | A parser defect survived both original panels on 14/36 programs. The revised grader accepted 108 valid controls and rejected 216 invalid ones. | [Grader controls](results/full-application-rl/v11/revision2/report.json) |
| Did the policy get a repeatable learning signal? | One mechanism qualified across 24 development tasks. No Qwen RL update ran in V11. | [Follow-up protocol](specs/006-critique-remediation/replication.md) · [Results](results/full-application-rl/v11/replication/report.json) |

These measurements concern small synthetic applications and a specific policy. Twelve additional tasks were reserved from policy sampling. V11 has no held-out transfer result.

## Try the environment

Use Python 3.12 from the repository root. The public task projection needs no model, API key or Docker.

```sh
python -B -c "from experiments.full_application_rl.v11 import gateway as g; tasks = g.public_release(); print(g.VERSION, len(tasks)); print(tasks[0]['ticket'])"
```

This prints `repair.v2.1`, the count of 24 development tasks and the first public ticket. The caller provides a policy with the public observation and tools. The trusted host keeps reference implementations and private tests separate.

For the live smoke test, start Docker with Linux containers. The runtime expects the pinned Python image in the local cache. Pull it once if needed.

```sh
docker pull python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b
python -E -B -S -m experiments.full_application_rl.v11.gateway
```

The command checks worker isolation, executes a scripted edit twice and grades both snapshots against 2,346 requests each. Expected rewards are `[1, 1]`. These are apparatus checks. The [reported Qwen results](results/full-application-rl/v11/report.md) come from separate sampled attempts.

## How it works

```mermaid
flowchart LR
    T["Generate a broken application"] --> Q["Test reference, alternatives and mutants"]
    Q --> A["Expose the ticket and starter files"]
    A --> P["Collect policy actions"]
    P --> D["Grade the closed workspace in Docker"]
    D --> L["Record rewards and failures in SQLite"]
    L --> S{"Repeated mixed rewards on two mechanisms?"}
    S -->|No| H["Hold training"]
    S -->|Yes| R["Consider a fresh training study"]
```

| Stage | Source and evidence |
|---|---|
| Generate tasks and compute expected behavior | [Applications](experiments/full_application_rl/v11/tasks.py) · [Contracts](experiments/full_application_rl/v11/contracts.py) · [Diversity audit](specs/006-critique-remediation/tasks.md) |
| Qualify graders and replay failures | [Qualification](experiments/full_application_rl/v11/qualify.py) · [Revised panel](experiments/full_application_rl/v11/revision.py) · [Historical audit](experiments/full_application_rl/v11/history.py) |
| Run and evaluate policies | [Environment API](experiments/full_application_rl/v11/gateway.py) · [Sampling](experiments/full_application_rl/v11/calibrate.py) · [Analysis](experiments/full_application_rl/v11/analysis.py) |
| Check training and recovery | [Trainer controls](specs/006-critique-remediation/trainer.md) · [Load tests and incident handling](specs/006-critique-remediation/reliability.md) |

## Earlier experiments

- [Localized repair](results/capability-training/report.md) compares supervised curricula when the faulty line is given.
- [Full applications](results/full-application-rl/report.md) adds fault discovery, an editor and isolated execution.
- [V9](results/full-application-rl/v9/report.md) measures interactive behavior and group-relative training eligibility.
- [V10](results/full-application-rl/v10/report.md) compares clean demonstrations with recovery from injected mistakes. [Saved adapters](results/full-application-rl/v10/adapters/) accompany the study.

This checkout includes the source, tests, selected run reports and adapters. The base model, private SQLite archives and protected assessment files stay outside the public release. Commands in archived study documents that require those files apply to the original private packages. The public examples above run directly from this checkout.

For contributors, see the [project roadmap](PROJECT_ROADMAP.md), [architecture decisions](docs/architecture/architecture_decisions.md), [file map](docs/architecture/file_map.md) and [project instructions](AGENTS.md).
