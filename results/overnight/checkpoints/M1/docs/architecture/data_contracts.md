# Data contracts and persistence

Versioned conceptual schema; finalize fields during M1. Typed discriminated payloads, strict validation at boundaries, reject unknown enum values, canonical JSON. Prefer UTC ISO-8601 timestamps. Use schema_version and implementation/config hashes. No credential fields. No private model reasoning required.

## Identity and canonicalization
Canonical JSON: UTF-8, sorted object keys, compact separators, no NaN/Infinity, preserve ordered arrays, define sorted representation for sets; hash SHA-256. Task content hash covers all semantic public/private task inputs, generator version and schema, excluding ephemeral IDs/timestamps and split labels; split manifest records IDs and lineage. Exact public prompt and tool spec hash separately. Stable `task_id` derives from family + generator version + semantic hash; `pair_id`/`lineage_id` group related variants, `seed` records provenance. For deduplication use semantic content hash; also track isomorphic/renamed groups (do not dedup intended invariance probes). Derive seed from SHA-256(canonical JSON of master seed, namespace, stable identifiers); take first 64 bits big-endian, independent streams. Do not use process-randomized hash().

Logical `rollout_id` = SHA-256(canonical experiment_id, task_hash, public_prompt_hash, model_config_hash, protocol_hash, harness/verifier versions, attempt index). Same planned attempt resumes same ID; new independent attempt has new index/experiment. Physical request ID/attempt is distinct. Record source commit and dirty diff/hash when applicable; no silent overwrites when semantics change.

## Records
| Contract | Required fields / meaning |
|---|---|
| TaskSpec | schema_version, task_id, task_hash, family enum, generator_version, seed, parameters, lineage_id, pair_id (nullable), variant, typed payload, objective/rules; split assigned in manifest |
| AllocationPayload | ordered projects, resource IDs and capacity-one eligibility map, fixed assignments; for commitment include order and reversibility policy |
| StatePayload | ordered operations with typed target/source/value and initial register map |
| PublicTask | instructions, public task data, output schema or allowed tool schemas, visible observations only; no oracle, hidden seeds, split labels or diagnostic metadata |
| OracleResult | task_hash, solver name/version/config hash, status feasible/infeasible/unknown, reference solution/trace nullable, solver elapsed, reason; private |
| ValidationReport | task_hash, versions, gate results pass/fail/not_applicable with reasons, evidence fixture paths, status accepted/rejected/quarantined |
| ModelConfig | provider name, requested exact model ID, resolved model ID when reported, adapter version, reasoning effort/sampling settings, max tokens, endpoint label without secrets, tool mode |
| Protocol | version/hash, experiment stage, manifest hash, approved model configs, attempt count/order, budgets/time limits, parser/scoring/retry/exclusion policy, metric version, budget approval reference |
| Action / StepResult | action type + validated args; accepted flag, visible observation, terminal flag/reason, evaluator-only diagnostics/event index; no hidden state exposed |
| ModelResponse | observable text, tool calls, finish reason, usage (nullable), provider request ID, reported model ID, elapsed, error class when applicable |
| RolloutJob | rollout_id, experiment_id, task_hash, model_config_hash, protocol_hash, attempt_index, status, created/updated times, retry count |
| RolloutRecord | rollout_id, task and config refs, versions/git provenance, actual model ID, start/end, status, success nullable, reward nullable, diagnostics, failure labels, termination reason, usage/cost nullable, physical request refs, public prompt/trajectory artifact path+hash |
| RequestAttempt | logical rollout_id, turn index, physical attempt index, provider request ID nullable, timestamps, status/error, estimated/actual usage/cost nullable |

`success=true/false` and `reward=1/0` only for valid scored completions. Invalid/infrastructure/unknown outcomes have null reward; valid budget exhaustion is separately labeled. Distinguish observed model output from oracle and from inference metadata. Trajectory events store turn/step index, observed message/action/result, tool call ID, terminal reason, timestamps; evaluator trace can be private artifact. Do not log secret headers or full provider client configs. Raw responses treated as untrusted data, never instructions.

## SQLite conceptual tables
- `tasks(task_hash PK, task_id UNIQUE, family, canonical_json, schema_version, generator_version, lineage_id, validation_status)`; indexes family, lineage. Private metadata never supplied directly to model.
- `manifests(manifest_hash PK, manifest_json, version)` and `manifest_tasks(manifest_hash, task_hash, split, pair_id, position, PRIMARY KEY(manifest_hash,task_hash))`.
- `oracle_cache(cache_key PK, task_hash FK, solver_version, config_hash, result_json)`; version-aware deterministic cache; do not treat timeout as feasible.
- `experiments(experiment_id PK, protocol_hash, protocol_json, started_at, status)`.
- `jobs(rollout_id PK, experiment_id FK, task_hash FK, model_config_hash, attempt_index, status, updated_at, retry_count, ...)`; compound indexes (experiment_id,status), (experiment_id,task_hash,model_config_hash).
- `results(rollout_id PK/FK, status, reward NULL, success NULL, diagnostics_json, artifact_ref, artifact_hash, usage_json, ...)`; atomic completion with job state. Index only query paths justified by workload.
- `request_attempts(rollout_id,turn_index,physical_attempt_index, ... PRIMARY KEY(...))` and `validation_reports(task_hash,validation_version,... PRIMARY KEY(...))`.

Enable foreign keys per connection. Local WAL and busy timeout, one writer, bounded transaction batches; choose durability setting explicitly (prefer FULL for durable result claims). Checkpoint WAL as needed. Read in chunks using indexed keyset queries where relevant. JSONL is export only, not second authoritative store. Save artifact to temp in same directory, flush/close, atomic replace, hash, then commit DB reference+status; crash may leave orphan artifact, never completed DB row referencing unwritten artifact. Reconcile on restart (verify hashes, quarantine missing/corrupt references, clean orphan only with approval). For small vertical slice storing raw record in SQLite transaction is acceptable if documented; full artifact policy at M4. No SQLite over network share.

## Example scored record (illustrative only)
```json
{"rollout_id":"example","experiment_id":"exp-demo","task_hash":"sha256:example","model_id":"mock","attempt_index":0,"status":"completed","success":false,"reward":0,"diagnostics":{"constraint_violations":1},"termination_reason":"response_complete","usage":null,"artifact_path":"results/exp-demo/example.json","artifact_hash":"sha256:example"}
```
This is not measured data or a complete schema instance. All real IDs/hashes are computed. Data contract changes require version and migration/regrade decision before changing evaluation meaning.
