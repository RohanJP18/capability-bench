# M1 handoff — awaiting Rohan's acceptance

Owner approved M1 offline implementation and safeguards. No commit authorized. Clean M0 base 6d465ccfe5cb05cd571b82eab098c74109fe0bdc. Implementation remains dirty and untracked. See [actual file map](../architecture/file_map.md) and [progress](progress.md).

CLI loads strict YAML, generates the seeded [3,3] fixture with P1=B and validates an independent matching. Only the public projection goes to the scripted client. Direct verification accepts both solutions. SQLite stores private validation evidence and atomic terminal results. Analysis streams saved scores. No network or credential required. Git must be accessible for demo provenance.

## Reproduce from project root in PowerShell

Use the existing environment. Create results if absent. Use a fresh test directory for each run.

```powershell
$uv = "$HOME\.local\bin\uv.exe"
$tempPath = "results/pytest-" + [guid]::NewGuid().ToString("N")
& $uv run --offline --no-sync pytest -q --tb=short -p no:cacheprovider --basetemp $tempPath
& $uv run --offline --no-sync ruff check --no-cache .
& $uv run --offline --no-sync ruff format --no-cache --check .
$env:PYTHONPATH = (Resolve-Path .\src).Path
.\.venv\Scripts\python.exe -m capability_bench.cli demo --config configs/m1_mock.yaml --db results/m1.sqlite3
.\.venv\Scripts\python.exe -m capability_bench.cli analyze --db results/m1.sqlite3 --experiment m1-mock-v1
```

39 tests passed, lint and format passed. Demo twice and separate analysis exited 0. The second demo skipped both completed IDs. Database integrity returned ok and foreign key check returned no rows. Experiment m1-mock-v1, task 36bb31ebda6358223e6ca123a0b5d59538dfb2c0f6b17f24a40528c9c26322c2, derived seed 8727317201748682056. Verified 20 file hashes, fingerprint bb3120579dad036754d19974c85db09ade07e3749ce44913066d8a9bdbdb441b. Changed source or Git provenance can conflict with the saved experiment. Preserve the original database and use a distinct ignored database for a new provenance snapshot.

Rewards 1 and 0 from two scripted responses, no exclusions, $0. No capability result. Sparse construction uses O(n+E) work and space. Matching uses O(V+E sqrt(V)) time and O(V+E) space. Direct checks use expected linear work in graph and answer size. Durable per-job writes may limit throughput. No load profile, live access or automatic recovery. Interrupted jobs require review. No ADR changes. Await explicit acceptance and separate commit permission.

## Overnight M1 audit

overnight-m2-m7 @ 22c3576090059ee48df78f0c8f67bf693d709952. This supersedes the older uncommitted status above. Original source fingerprint confirmed. Baseline 38 passed, CLI replay blocked by Git access. Repaired suite 41 passed and Ruff clean. Use fresh databases. Original DB and sidecars unchanged. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M2

AC-03/04 passed. M2d 49 passed in 1.41 s, Ruff lint and format clean. Development manifest 8a9a9905 has 27 seeded instances across 15 structures. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M3

AC-05/06/07 offline gates passed. M3b 56 passed in 1.68 s, Ruff clean. quality.sqlite3 manifest 7167e0ed, quality.jsonl 27 accepted variants, 15 eligible. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M4

Offline AC-07–10 passed. M4c 74 passed in 2.84 s, lint and format exit 0. M4c.sqlite3 contains 30 mock results, replay skipped 30. No live transport enabled. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M5

Offline AC-11/12 passed. M5a 76 passed in 3.09 s, Ruff clean. M5a-report/report.md and summary.json, byte-identical summary on rerun. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M6

AC-13 passed. M6a 77 tests passed in 3.23 s, both Ruff checks and load matrix exit 0. 10k unique build and 20k mock rollouts across five ledgers. See results/overnight/START_HERE.md for evidence. Local provisional review only.

## Overnight M7

M7 offline preparation complete only. AC-14 live evidence unavailable. M7 suite 77 passed in 3.18 s, Ruff clean. M6 remains highest fully checked offline engineering milestone. See results/overnight/START_HERE.md for evidence. Local provisional review only.
