# V12.4 acceptance checklist

## Required observations

- [x] CHK401 Each qualified candidate has supporting evidence for the reference, alternate, no-op and negative controls. A submitted solution must also pass the native regression sample.
- [x] CHK402 Reject flaky results, vacuous regressions, failing positive controls or a surviving required negative. A worker crash never supplies a useful negative label.
- [x] CHK403 A no-op that passes every check indicates an invalid candidate. A patch that fixes one output and breaks an existing output still scores zero.

## Notes

This checklist distinguishes implementation from evidence. An open check is a limitation on promotion. See the V12 review for measured scope.

See [V12 review and evidence](../review.md).
