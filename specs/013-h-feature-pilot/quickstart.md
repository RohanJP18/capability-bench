# H9 | Operator runbook

[Spec](spec.md) · [Tasks](tasks.md) · [Decision rules](contracts/protocol.md)

## Available now

The local H9 command, tests, descriptive screen and decision examples are available. See [observations](results.md) before interpreting any output. From the repository root, point `SPEC_KIT_ROOT` at the local Spec Kit checkout recorded in [the plan](plan.md). Run against the selected 013 feature directory.

```bash
bash "$SPEC_KIT_ROOT/scripts/bash/check-prerequisites.sh" --json --require-tasks --include-tasks
git diff --check
```

Use the existing Python environment for the read-only [supply screen](research.md) and the following independent arithmetic check. Each synthetic row has three draws. Positive integers represent successful active seconds, F represents a verified behavioral failure and U represents an unscorable slot. Assume all remaining checks and audits pass unless explicitly marked. Missing audit indices are one-based. These examples check the numerical rules and decision priority only. They are never eligible evidence.

```python
from pathlib import Path
from json import loads
from statistics import median

path = Path("specs/013-h-feature-pilot/contracts/decision-examples.json")
cases = loads(path.read_text(encoding="utf-8"))
assert len(cases) == len({case["id"] for case in cases}) == 14
for case in cases:
    rows = case["draws"]
    assert len(rows) == 10 and all(len(row) == 3 for row in rows)
    assert all(x in ("F", "U") or (type(x) is int and 0 < x <= 1800)
               for row in rows for x in row)
    times = [[x for x in row if type(x) is int] for row in rows]
    solved = [t for row in times for t in row]
    individual = all(len(row) <= 1 or (len(row) == 2 and min(row) >= 480)
                     for row in times)
    batch = 6 <= len(solved) <= 12 and 480 <= median(solved) <= 900
    if not case.get("integrity", True):
        outcome = "INVALID"
    elif any("U" in row for row in rows) or case.get("missingAudit"):
        outcome = "INCOMPLETE"
    elif individual and batch:
        outcome = "PASS"
    else:
        outcome = "MISS"
    assert outcome == case["expected"], case["id"]
print(f"{len(cases)} synthetic decisions agree")
```

## Implementation checks

Use the existing environment. Enable the explicit guest switch to run the offline Docker integration tests. Run from the repository root with the pinned environment, without installing or upgrading dependencies. Capture the failing test first. After fixing it, repeat the same test, the entire focused set and the wider V13 suite. Compare skips with the prior project baseline.

```bash
P=experiments/full_application_rl/v13/local_generation_v3
T=tests/full_application_rl/v13/local_generation_v3
H9_GUEST_TESTS=1 .venv/bin/python -m pytest -q "$T" -k h9
.venv/bin/ruff check "$P"/h9_*.py "$T"/test_h9_*.py tools/lg3_h9*.py
.venv/bin/ruff format --check "$P"/h9_*.py "$T"/test_h9_*.py tools/lg3_h9*.py
.venv/bin/python -m pytest -q tests/full_application_rl/v13
```

## Local CLI and operating sequence

Use `.venv/bin/python -m tools.lg3_h9 COMMAND --edition EDITION`. The edition is a unique local identifier of up to 63 lower-case letters, digits and hyphens, beginning with a letter. Use a fresh edition after changes to the implementation, pins or protocol. Preflight optionally takes `--policy PATH --origins PATH --exposures PATH`. Later stages resolve the exact private inputs through that registration. Default to no external calls. Require explicit live mode for a builder or solver. Never launch jobs from inspection, report or replay.

| Order | Command | Verify before proceeding |
|---|---|---|
| 1 | `preflight` | Record all inputs, approved budgets, guest images, runtime digests, capacity and exposure checks. Fail closed on unknowns. |
| 2 | `discover` | Reconcile every source and lead, both streams and capacity after grouping. |
| 3 | `construct` | Check parent, child, projection, private inventory and evidence. Exercise one excluded development example before the full pool. |
| 4 | `inspect` | Review the public projection and aggregate losses. Treat any manual worked example as exposed. Never edit a candidate. |
| 5 | `qualify --live` | Confirm builder authorization and remaining limits. Run cheap controls first. Produce proof, independent builds and reviewer records. Persist the selected ten. |
| 6 | `freeze` | Rebuild selection, check all receipts, freeze trial slots, reserve resources and verify the offline decision tests. Print the freeze digest. |
| 7 | `evaluate --live --freeze-id DIGEST` | Run exactly the authorized assignments. Verify the digest before every dispatch. Preserve unresolved slots. |
| 8 | `report` | Show a provisional matrix, losses, audit gaps and costs. No final pass before replay. |
| 9 | `replay` then `report` | Recompute independently with no solver or grader launch. Display replay status, discrepancies, final decision and all reasons. |

Use isolated temporary editions and a fake runner in tests. Production of simulated evidence must be visibly labeled, stored separately and rejected by live replay. Interrupt and resume before and after dispatch to prove that no duplicate real attempt is possible.

## Evidence to deliver

For each edition record input identities, source loss table, family and category counts, individual obligations, interaction evidence, original and alternate control outcomes, exclusions, verdicts and independent replay. The ten-row matrix needs an opaque task ID, project, challenge type, three outcome codes with durations, verified failure reason, extra audit if applicable and individual decision. Include the aggregate solve count and bounds, exact median, stage costs, completion state and first failed condition. Report the lowest-yield stage and its denominator. Never publish a protected solution or raw private trace.

If the pilot passes, propose a separate frozen test on new lineages. If supply falls short, report the largest feasible subset actually observed and the search limits. If valid tasks are too easy, identify the successful shortcut and change the next generator edition. Preserve the first edition unchanged.
## Reproduce development discovery

Run from the repository root. These commands require the original registered local mirrors, pinned V12 image and coverage and exposure ledgers. They never call an agent. Defaults use the healthy H8 coverage list. To repeat the wider screen, provide the complete development list explicitly. Compare recorded pin digests across runs. Never include the protected roster in the list.

```bash
export PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
D=results/full-application-rl/v13/local-generation-v3/h-v9
mkdir -p "$D"
.venv/bin/python -c 'from tools.lg3_h9 import history as h, encode
from pathlib import Path
p=Path("results/full-application-rl/v13/local-generation-v3/h-v9/all-development.json")
raw=encode(sorted(h.h8_sources.catalog()))
if not p.exists():
    p.write_bytes(raw)
assert raw == p.read_bytes()'
edition="development-$(date +%Y%m%d%H%M%S)"
.venv/bin/python -m tools.lg3_h9 preflight --edition "$edition" --origins "$D/all-development.json"
.venv/bin/python -m tools.lg3_h9 discover --edition "$edition"
.venv/bin/python -m tools.lg3_h9 construct --edition "$edition"
.venv/bin/python -m tools.lg3_h9 inspect --edition "$edition"
.venv/bin/python -m tools.lg3_h9 replay --edition "$edition"
```

The origins file is a JSON array of registered names. The optional additional exposures file is a JSON array of commit IDs. The optional policy file is a JSON object. Its defaults are 200 history entries per project, 1 GiB of ledger storage, 1,200 guest runs, 86,400 seconds, zero builder attempts, disabled live trials, no enrolled reviewers and zero incremental paid spend. The keys are `history`, `limit_bytes`, `guest_runs`, `seconds`, `builder_attempts`, `live_trials`, `reviewers` and `paid_micros`. Repeating a completed command reads committed evidence. Replay checks the active producer against the registered one. Keep the matching code and source mirrors available.

Read `starters` and `starter_capacity` after construction. When any exist, `inspect --index 1` returns the first starter's public ticket. Indexing starts at one. A starter has no measured difficulty. Use separate development editions for manual worked examples. Mark any inspected example as exposed before a scored edition. Never use example cases as a source of score evidence.

## Inspecting the recorded development run

Use the local commands below to inspect the [recorded outcome](results.md). The first reads the retained report. The second checks the matching runtime and recomputes discovery and each construction decision using the original sources and recorded execution evidence. No external call or agent dispatch is required.

```bash
.venv/bin/python -m tools.lg3_h9 report --edition all-01
.venv/bin/python -m tools.lg3_h9 replay --edition all-01
```

Expect 542 candidate changes, zero starters and an incomplete status through construction. No indexed public ticket exists in this edition. A match at this stage verifies the rejection record only. Keep `all-01/study.sqlite3`, the pinned Git mirrors, producer and previous exposure ledgers available. The private `all-01-funnel.csv` has the project breakdown. The other diagnostics are separate from the official decision.

## Review and trial boundary

Builder requests require an edition with a nonzero builder allocation and explicit live mode. Trial requests require `live_trials`, the exact freeze ID, the frozen profile, sufficient resources and an authorized runtime. This command has no paid fallback. The live switch is an execution guard and cannot itself authorize billing. Use the exact model, version, effort and restricted permissions specified in the protocol.

For an eligible task the CLI writes a private `review-request` record. The request ID binds the edition, task, role and evidence digest. Reviewers use the existing V13 OpenSSH verifier. Register the map of principal IDs to enrolled public-key fingerprints in the edition policy before generation. The private edition directory contains `reviews/allowed_signers`, `reviews/signatures/<digest>.sig` and the response `reviews/<request-id>.json`. The response is canonical project JSON with exactly `body` and `signature`. The detached signature covers the canonical bytes of `["h9/v1/review",body]` under the existing verifier's `lg2` namespace. Store the exact ASCII signature armor under its SHA-256 digest. No signing keys belong in the study folder.

Each body identifies `request` and `reviewer`. Construction additionally requires `verdict` and an explicit `clause_implication` decision. Both must be `accept` to proceed. The reviewer checks whether the public request actually entails the private behavior. A zero-solve public review supplies the public-only `report` digest. The same independent reviewer then signs the evidence-bound `zero-solve` decision with `verdict` and `reason`. This review remains separate from production LG3 release approvals.

An unavailable prerequisite returns an incomplete status. A missing trustworthy workspace at timeout is unscorable. Preserve failed reservations. Never delete a ledger to regain attempts.
