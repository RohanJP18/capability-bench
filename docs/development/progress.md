# Progress tracker

2026-12-13. M0 completed manually. Verified clean main at 6d465ccfe5cb05cd571b82eab098c74109fe0bdc before M1. Git 2.56.1.windows.2, CPython 3.12.16, SQLite 3.55.0, uv 0.13.15. Installed dependencies matched uv.lock.

| Milestone | Status | Evidence / next action |
|---|---|---|
| M0 | Complete | Owner setup verified, existing environment reused |
| M1 | Implemented, awaiting acceptance | Owner approved offline slice and safeguards. See handoff and file map for commands and paths. No live endpoint authorized. |
| M2 | Pending | Procedural generation |
| M3 | Pending | Quality gates |
| M4 | Pending | Scalable evaluation |
| M5 | Pending | Analysis + observability |
| M6 | Pending (stretch) | Mock scalability |
| M7 | Pending | Live discovery / confirmation |

## M1 evidence

Uncommitted working tree on the M0 baseline. Added 24 files and updated this tracker, handoff and file map. No installation or architecture change. Offline pytest passed 39 tests in 1.30 s, Ruff lint and formatting passed, all exit 0. Earlier runs hit Windows temporary directory permissions and a missing results parent. A fresh ignored test directory resolved both.

Experiment `m1-mock-v1` in `results/m1.sqlite3` produced one accepted allocation, two completed jobs, two request records and rewards 1 and 0. Replay skipped both IDs and preserved every table. Separate analysis returned 1/2 with zero exclusions. Mock engineering check only, $0. No empirical capability or scale claim. No live access, assessment use or commit. AC-01, AC-02 and allocation portion of AC-03 covered. AC-15 review awaits owner acceptance.

## Update per milestone
Date, status, approval, exact paths, Git commit/diff, tests/exit codes, metrics/artifacts, complexity and limitations, blockers, next action. Never mark planned work complete. Keep mock and real experiment results distinct. No secrets.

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
