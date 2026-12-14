# Research review checklist

- Construct and operational definition; hypothesis and falsification criterion; independent/dependent/control variables; competing explanations and scope of claim.
- Task family, parameters, seed and version; MFT, INV, DIR, matched pairs; verified transformations; distinguish structural complexity and empirical difficulty.
- Oracle is independent of verifier where feasible; oracle accepted, NOP rejected when applicable, alternate valid solutions accepted, incorrect mutations rejected; invalid tasks quarantined.
- Public prompt projection and private answers isolated. State reset per episode; no oracle metadata or secrets in prompts. Explicit output/tool schema and timeout policy.
- Same frozen instances and comparable protocol across models; exact model identity and inference budget; no substitution. Log attempted, valid, excluded and reasons. Provider failures are not zero rewards.
- Track discovery vs confirmation; freeze manifest and hypothesis before fresh evaluation; report target-filtered subset separately; preserve student test if training. Pair-aware metrics and uncertainty; small samples descriptive.
- Store raw observable responses/trajectories, scores, versions, seeds, costs and timestamps; report real artifacts and no invented results. Never claim hidden reasoning access.
- Scalability: bounded queues, rate/cost limits, retries, durable storage, cache only deterministic artifacts, measurement vs theoretical complexity. Mock performance is not live inference performance.
- Check OA rules before any reuse; keep independent project and assessment data/funds/credentials separate.
