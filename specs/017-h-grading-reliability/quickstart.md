# Run a private H13 grading review

Use a frozen H11 or H12 edition in a trusted local environment. The source SQLite ledger stays read-only. Commands below assume the repository Python environment and the default H11 root. Pass `--root DIR` when using a different ledger. Task numbers start at one.

## 1. Audit an existing run without any dispatch

```sh
python -m tools.lg3_h13 audit --edition h12-flags --task 1
```

Use `--recover` only for a recorded recovery. The tool replays the original run first and verifies continuity. An audit issues no reward. It explains why evidence is missing or a request is unsuitable. The raw H11 report remains available to diagnose solver behavior.

## 2. Prepare the positive control

```sh
work=results/full-application-rl/v13/local-generation-v3/h-v13/new-review
python -m tools.lg3_h13 export --edition pilot --task 1 --workspace "$work"
```

Use a new directory. Give a separate solver only the copied `request.txt` and `starter/` in an isolated environment with no repository history, tests, earlier attempts, reference, network or reviewer feedback. Return one complete Python tree as `solution/`. Record solver provenance. Only run mined code in the project sandbox.

## 3. Review every scoring obligation privately

```sh
python -m tools.lg3_h13 inspect --edition pilot --task 1
```

The output contains private test identities. Keep it local and away from the solver. Inspect the source of each assertion and its inputs in the trusted suite. Verify that the quoted public text actually implies the expected result, including edge cases, default handling and exception types. A passing reference alone provides no evidence of disclosure. Stop if a solver would have to guess. Amend the generation rule and freeze a fresh task for any corrected request.

Create `review.json` in the private workspace. Replace the illustrative values with the exact returned task ID, the actual identities and the verified clause mappings. Copy each complete site record without truncation, including parametrized test IDs. Add further sites only when an intentional defect demonstrates the corresponding public obligation.

```json
{
  "task": "<frozen id>",
  "reviewer": "<reviewer identity>",
  "solver": "<separate solver session>",
  "blind": true,
  "clauses": [
    {
      "quote": "Each encoded byte requires two hexadecimal characters.",
      "explanation": "An odd number of hexadecimal digits cannot represent whole bytes.",
      "sites": [
        {
          "node": "tests/example.py::test_encoding[ABC]",
          "path": "tests/example.py",
          "line": 12,
          "type": "AssertionError",
          "api": ""
        }
      ]
    }
  ]
}
```

Each obligation needs its own complete `mutant-1/`, `mutant-2/`, etc. Start with a valid implementation and deliberately break only the named behavior. Review every affected case. Both the starter and intermediate historical fix must be covered. H12 requires distinct obligations for the resolved and remaining failures. Untargeted regressions are guards. A failure outside the reviewed map quarantines the whole task. Retain rejected controls as evidence.

## 4. Run the controls, approve a specific packet, then score

```sh
python -m tools.lg3_h13 check --edition pilot --task 1 --workspace "$work"
python -m tools.lg3_h13 score --edition pilot --task 1 --workspace "$work" --pin "$approved_pin"
```

Only `check` starts Docker. It uses the pinned H11 sandbox twice per independent solution and twice per mutant. No H13 command calls a model. The check stores a snapshot of the reviewed data, code and receipts under `evidence/`. A failed check leaves no usable certificate. A new attempt must use a new workspace and retain the previous disposition.

Verify the packet and retain the printed digest separately as `approved_pin` in a trusted review record. The digest binds the record to the exact edition, task position, task ID and control pairs. It verifies integrity relative to that trusted value. It does not establish who performed a review. Never blindly pipe a digest supplied by an untrusted producer into scoring. Keep the original ledger and evidence directory private. Do not upload them as Actions artifacts.

Run `score` after H11 grading. Use `--recover` on the score command if applicable. It replays both ledgers offline. The independent solution and mutants appear separately under `controls`, in that order. `rewards` has one value per original attempt. A 1 indicates a solve, a 0 a reproduced failure of the numbered public clauses in `requirements`, and null means no score. A single disputed assertion removes all rewards for that task. Infrastructure outages stay unscored. Read `draw_reasons` for the distinction. A complete group of at least two draws produces the exact population variance. Nothing in this output establishes the difficulty of other tasks.

## Operator boundaries

The GitHub H11 job runs offline policy tests and produces raw diagnostics. It does not upload a private review packet or issue certified rewards. New H11 and H12 JSON exports carry `assessment=diagnostic_only`. Historical field names such as `failed` under `overall` still count tests at the attempt level. Use H13 `rewards` for accepted scores. An audit, a missing pin, a failed certificate, or a nonzero process exit supplies no training data.
