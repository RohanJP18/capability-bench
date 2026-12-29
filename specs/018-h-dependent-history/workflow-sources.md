# H14 real-source workflow extension

The direct history miner admitted zero of the original ten physical candidates. The new source mode uses a pinned upstream project and defines a coherent feature around public APIs already implemented by that project. Each stage adds one part of the feature and its tests. The original history candidates and their receipts remain unchanged.

## Source cases

- Cachetools uses its TTLCache for a deterministic clock, recency and expiry. The five stages cover normalization, timed replay, checkpoints, branch merging and policy search. Different development seeds change the trace data. The expanded case checks conflict handling, empty traces and invalid checkpoint continuations in addition to a complete dependency chain.
- Packaging uses its normalization, version comparison, specifiers, requirements and markers. The five stages cover catalog building, eligible releases, backtracking resolution, fixed pins and a compatible lock across environments.

These are new features built on the upstream projects. The stage implementations are generated from these authored workflow families. The method can create multiple candidate instances inside a family. Project and behavioral diversity require distinct families and are tracked separately.

## Evidence and variance

Reuse the H14 double-grading and H13 review requirements. An independent solver gets one stage at a time and retains its actual work. Each stage needs a valid reference and a negative control whose failure can be attributed to a public requirement. At every transition the immediate predecessor omission must break a later check and its own earlier requirement.

An approved single-task campaign is exploratory. It uses six draws per arm and the same time, call limits and output token limits for both arms. Results from different configurations remain distinct. The pilot and confirmation targets in the feature spec remain in place. Resuming a campaign dispatches only unstarted assignments, and a provider interruption remains an unknown in the originally assigned draw.
