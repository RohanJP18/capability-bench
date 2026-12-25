# V12.6 acceptance checklist

## Required observations

- [x] CHK601 A matched report identifies eligibility, attempts, completions and verifier outcomes. Failed behaviors have a feedback record.
- [x] CHK602 Label scripted policies explicitly. Discard no infrastructure errors silently. Require full pair coverage before making comparisons. Do not infer frontier-model difficulty.
- [x] CHK603 If a worker times out, register an incomplete pair. A clean failed check on a submitted repair counts as a policy failure.

## Notes

This checklist distinguishes implementation from evidence. An open check is a limitation on promotion. See the V12 review for measured scope.

See [V12 review and evidence](../review.md).

## Additional paired development protocol

- [x] Frozen sample, 60 distinct receipts, unchanged public prompt per task, no retries and no paid calls during replay.
- [x] Per-model pass@1 through pass@3, localization, diagnosis, test actions, outcomes, costs and timings in `completion/calibration.json`.
- [x] The saturated profile triggered the three-file case. The original scripted scores remain separate.
- [ ] Empirically estimate recovery. There were no failed visible attempts to revise.
- [ ] Confirm difficulty on new repositories with an independently frozen study.
