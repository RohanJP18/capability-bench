# Implementation Plan — V12.7 Curate observable supervised examples

## Summary

Filter by terminal success, protocol, complete observable steps, unique content and per-mechanism quotas. Preserve role boundaries. Derive message-level assistant loss masks. Store canonical records in SQLite and emit JSONL and Parquet with digests.

## Technical Context

Python 3.12 on Windows, Linux Docker workers, SQLite records and local files. No model provider calls. The default command runs from the repository root.

```text
Verified observable trajectories, split labels, tool outputs, policy identity and reward
    -> curation.py
    -> local dataset review
```

## Constitution Check

Quarantine suspected secrets, missing observations, invalid sequences, failed repairs and held-out data. Keep scripted repair examples separate from independent expert evidence. Preserve source attribution and record discovery assumptions. Stop promotion if an acceptance condition fails.

## Project Structure

- `experiments/full_application_rl/v12/curation.py` owns this phase.
- `tests/full_application_rl/v12/` covers positive and negative paths.
- `results/full-application-rl/v12/` holds local evidence outside Git.

## Complexity Tracking

Hash deduplication uses linear expected work in serialized bytes. The local export fits memory. For a larger release stream row groups and shard by immutable task key.
