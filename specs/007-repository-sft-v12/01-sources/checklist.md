# V12.1 acceptance checklist

## Required observations

- [x] CHK101 Five distinct repositories have passing repeatable suite samples. Both historical records have exact parent and fix pins. Retain license evidence for review.
- [x] CHK102 Reject traversal, duplicate members, oversized projections, digest drift and a changing test set. A source requiring a generated version file must record the overlay.
- [x] CHK103 Reordering files leaves the tree key unchanged. Editing a byte changes it. A path escaping the prefix fails before the archive can touch disk as a tree.

## Notes

This checklist distinguishes implementation from evidence. An open check is a limitation on promotion. See the V12 review for measured scope.

See [V12 review and evidence](../review.md).
