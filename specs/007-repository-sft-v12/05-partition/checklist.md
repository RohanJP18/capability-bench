# V12.5 acceptance checklist

## Required observations

- [x] CHK501 There are no shared repository identifiers or exact normalized change fingerprints between training and evaluation. Report concentration by origin and repository.
- [x] CHK502 Reject duplicate handles and cross-split contamination. Never rank difficulty from a structural measure alone. Keep evaluation repairs out of training files.
- [x] CHK503 Two tasks with renamed IDs and the same edit stay in one split. An attempted duplicate in another partition is quarantined.

## Notes

This checklist distinguishes implementation from evidence. An open check is a limitation on promotion. See the V12 review for measured scope.

See [V12 review and evidence](../review.md).
