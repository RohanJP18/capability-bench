# Run an H14 pilot or confirmation cohort

Use the repository Python environment, the pinned development mirrors and the existing isolated H11 Docker runtime. The data store is under the ignored H14 results folder. The solver uses the shared H11 cost ledger.

## Generate and verify a candidate

```sh
python -m tools.lg3_h14 scan --limit 60
python -m tools.lg3_h14 prepare --origin pypa/packaging \
  --revision "$rev1" --revision "$rev2" --revision "$rev3" \
  --revision "$rev4" --revision "$rev5"
```

Use the five revisions of a materialized match from the scan. Preparation saves the private trees and the paired reference, preceding-checkpoint and predecessor-omission results. Physical runs execute code only in Docker. Failed preparations retain their receipts and cannot advance to review. The `replay` operation takes the same arguments, reconstructs the candidate from the pinned source, and checks the receipts without launching the sandbox.

## Review each stage

```sh
python -m tools.lg3_h14_run export --candidate "$candidate" --stage 1 --workspace "$work/1"
python -m tools.lg3_h14_run inspect --candidate "$candidate" --stage 1
```

Give the separate solver only the exported folder for the current stage. Store their completed implementation as `solution/` in that private workspace. To export stage 2, pass `--stage 2 --workspace "$work/2" --prior "$work/1/solution"`. Use the same procedure for stages 3 through 5. Intermediate blind workspaces contain the blind solver's own inherited code. Each export discloses the requirements up through that stage only.

Privately inspect the sites for every stage and follow the [H13 review procedure](../017-h-grading-reliability/quickstart.md). Put each numbered stage's `review.json` and its targeted `mutant-N/` trees beside its own `solution/`. Approve the semantic connection between each exact public clause and its failure behavior. Include all attributable failures from the prior checkpoint and predecessor omission. Test mixtures that break an older unrelated behavior are rejected. Keep this workspace and the receipt store private.

```sh
python -m tools.lg3_h14_run check --candidate "$candidate" --workspace "$work"
```

Check runs the independent implementations and targeted defects twice and prints the digest of the reviewed evidence. Retain each approved digest separately.

## Freeze and execute

Create a private JSON array of campaign settings with keys `candidate`, `pin`, `model`, `attempts`, `seconds`, `calls` and `budget_micros`. Use three reviewed candidates for a pilot. A 10-task confirmation roster needs at least five repositories and six attempts per arm. Use the same settings for each task. The two arms share the same total allowed active time and calls. A proposed full budget is 1,800 seconds and 60 tool-enabled model calls per rollout. Dollar exposure remains limited by the original shared ceiling.

```sh
python -m tools.lg3_h14_run freeze --roster "$roster"
python -m tools.lg3_h14_run solve --roster "$roster" --candidate "$candidate" \
  --pin "$pin" --model "$model" --attempts "$attempts" \
  --seconds "$seconds" --calls "$calls" --budget-cents "$budget_cents"
python -m tools.lg3_h14_run report --roster "$roster"
```

Use a budget in cents that equals the roster's microdollars divided by 10,000. A campaign starts once. Interrupted or unstarted slots stay visible and unscored on replay. Reports distinguish final correctness from getting every stage right. They include changed-file counts, time, regressions and first failure without exposing assertion identities. The confirmation report needs all ten six-draw variances to compute the mean. No reward or population claim follows from Docker controls or mocked solver interactions.
