# V3 one-line repair corpus

Use Python 3.12. Run from the project root.

```powershell
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/capability_training/test_generation_v3.py
.venv/Scripts/ruff.exe check --no-cache experiments/capability_training/generation tests/capability_training/test_generation_v3.py
```

`tasks()` returns **private records**. Only expose `ticket`, `files`, `target` and `old`
in a learner observation. Supply the faulty location to isolate repair from localization.
Replace the unique matching stripped line in the target while retaining its indentation.
Run learner code in the isolated runner. The test helper executes only trusted source
embedded in this directory. Never load learner output into that helper.

```text
Repo specification in catalog.py
  healthy worker and policy -> inject one defect -> public Python files
  fixed examples + seeded draws -> independent oracle -> private expected outputs
  both branches + repair lines -> tasks() -> manifest() -> review and freeze
```

Each helper and worker pair implements a small Python application. The worker imports
the helper and recreates state on every solve(request). Independent, directly written
oracles use the request alone. For example, the stockroom oracle simulates individual
items while the application tracks counts. Deliver three units of A, reject a withdrawal
of four, then deliver two units of B. The final report for B is [2, 5].

| File | Split and cohort | Repositories | Tasks |
| --- | --- | --- | ---: |
| train.py | train | stockroom, leaderboard, inbox, checkout, dispatch | 40 |
| dev.py | dev | rover, lodging | 10 |
| confirmation.py | test / confirmation | notepad, telemetry, rides, pagecache | 20 |
| ood.py | test / OOD | moduleset, downtime, payroll, ballotbox | 20 |

OOD covers dependency closure, interval union, weekly aggregates and ranked elimination.
This design designation makes no empirical difficulty claim. Report the strata separately.
All variants from a repository share its fixtures and healthy program. Keep these clusters
intact in analysis. Sibling variants can expose one another's repair lines. Never include
siblings as in-context examples or give the learner the record set. Results measure
single-line repairs with known locations on these synthetic applications. Shared Python
idioms and domain-level analogies can persist even with distinct edit shapes.

## Reproduction and checks

Import `tasks` and `manifest` from `experiments.capability_training.generation`. The frozen
defaults are seed 10391 and 12 additional draws per repository. Random streams have
repository-specific seeds. Increasing draws through 1024 extends private fixture sets
only. A changed seed or draw count produces a different evaluation. Each task ID combines
the repository and defect. `manifest()` binds both public fields and the full private
record with SHA-256 over sorted compact JSON. The frozen manifest uses sorted, two-space
indented JSON with one trailing LF, encoded as UTF-8. It is pinned by the tests.
`repair_size` counts whether the reference repair needs one Python token change after
removing common prefix and suffix tokens. It does not measure model difficulty.

Local artifacts live in `results/capability-training/generation/`. `manifest.json`
identifies 90 tasks and 1,329 task-case pairs. `controls.json` records the first
zero-based failing input index and failure count per unchanged program. Trusted
Python controls found 906 wrong responses across the 90 injected faults. Every
starter fails a fixed case even with zero additional draws. Both repairs matched all
expected outputs. Cases within a repository recur across tasks.

Additional tests compare literal worked examples per domain and both repairs on a
second seed, reverse the execution order, poison executable source to check independence,
and reject leaked solution substrings. The old-to-reference token patterns are distinct
even after erasing identifiers, function names and literal values. Finite controls leave
room for underspecified behavior and coincidental passing patches.

## Cost

For each repository let B be source bytes, K the number of defects, C the number of
requests, S total serialized input and output size, and T the cost of one oracle run
over C requests. The builder takes O(T + K(B + S)) time per repository and retains
O(K(B + S)) data. Hashing is linear in record size for these fixed schemas. Pairing the
same workload and isolating mutable fixtures costs memory but avoids repeated oracle
work. The eager list is sized for this small fixed corpus.

At n events, ledger-style oracles typically scan prefixes in O(n²) time. The cache
oracle scans at most n previous events per lookup. The graph oracle costs O(v³)
time and O(v²) space on v vertices. Explicit interval expansion scales with covered
minutes, inventory simulation with delivered units and payroll with hours. Fixtures
bound those ranges. Text snapshots can occupy O(n²) output. For much larger workloads,
fixture copying and these deliberately simple oracles would need profiling first.

One local Windows AMD64 run with CPython 3.12.16 measured 62.5, 98.0 and 126.3 ms for
three batches of five warm builds each. One further build peaked at 1,276,813 Python
heap bytes under tracemalloc. These figures exclude model inference and sandbox startup.
