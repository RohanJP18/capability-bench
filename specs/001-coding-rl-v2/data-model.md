# Contract and data model

Each family module exposes `make(seed: int, level: int, variant: int) -> dict`. Level is 1, 2 or 3 injected defects. Variant is an integer from 0 through 7. Modules expose `audit(seed: int, level: int, variant: int) -> dict` and `mutation_report() -> dict[str,bool]`. No import-time work or file writes.

`make` outputs plain JSON with the following exact fields.

| Field | Type and invariant |
|---|---|
| title | Incident name, no version or seed |
| instruction | Markdown ticket including examples of actual stdin and stdout, domain rules and complexity expectations |
| starter, reference, alternative | Each maps flat *.py filenames to standalone Python 3.12 source. Entry worker.py reads one JSON value per line, emits one answer per line. Each implementation is complete by itself |
| judge | Private judge.py source using standard library only. Exposes cases(stress: bool=False) returning a list of request objects, and check(request, answer) which raises AssertionError on any bad answer and returns None on success. The two batches are disjoint in purpose |
| defects | List of stable fault identifiers |
| algorithm | Strategy name |
| rules | JSON description of domain policy |

`audit` returns a JSON dict with ok (bool), reasons (list of strings), compared (int), witnesses (dict keyed by each defect name with a separating case index as value), interaction (bool), and additional diagnostic data as appropriate. Audit is for trusted generated programs only. Include all partial repairs. A coupled failure requires evidence on shared inputs; record the attribution rule. `mutation_report` gives each injected grader defect and whether fixtures caught it.

Task version hashes bind all files. Proposal, admission, QC, calibration and release are distinct state transitions. Lineage is assigned before model scoring and covers alternate names and related repairs. Episodes begin with one isolated app and ticket. Harbor Codex controls terminal interaction. Episode termination invokes an independent behavior check. Reward is 1 or 0 for a graded submission and null on uncertain infrastructure. Store optional rollout groups separately from training weights.
