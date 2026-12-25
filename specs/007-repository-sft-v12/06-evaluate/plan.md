# Implementation Plan — V12.6 Measure public repair policies

## Summary

Pair the no-change baseline with a public-test repair search. Choose edits from visible source only. Record observations and commands. Freeze task order before running. Aggregate paired outcomes per mechanism and report unresolved failures for future sampling.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
Frozen discovery tasks, policy identity, tool budget, visible test and per-attempt event log
    -> evaluation.py
    -> Curate observable supervised examples
```

## Constitution Check

Label scripted policies explicitly. Discard no infrastructure errors silently. Require full pair coverage before making comparisons. Do not infer frontier-model difficulty. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/evaluation.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

Runtime depends on the tested edit budget and cost per clean grade. Use bounded concurrency, a single SQLite writer and explicit time limits.
