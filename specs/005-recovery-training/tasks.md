# V10 implementation record

- [x] Paired expert curriculum and label verification. Both arms passed all 96 expert runs with the same 6,532 target tokens.
- [x] Parcel and quota tasks, independent verifier tests and Docker admission. All 432 runtime control grades agreed on 48 fixture panels.
- [x] Resource profiling and supervised fitting. The six local Qwen3-1.7B adapters each passed reload and identity checks after 96 optimizer steps.
- [x] Standardized states, sealed matched evaluation and recovery metrics. All 288 attempts scored. Fresh pass@1 was zero in both arms.
- [x] Regrading, offline audit, release and project documentation. All 79 submitted grades reproduced. See `RESULTS.md`, the operator guide and the delivery receipt beside the archive for verification details.

**Interface review** Curriculum supplies the V8 token row schema. Both generators supply the V8 task schema to quality checks. Evaluation consumes public views only. The trusted grader and replay receive complete tasks. SQLite stores canonical results and immutable claims.

**Scope decision** Use the existing feature branch with isolated V10 directories because the approved dependencies are untracked. No repository history changes. Target tokens match exactly between arms. Extra public observations can change prefix length and compute, which must be reported.
