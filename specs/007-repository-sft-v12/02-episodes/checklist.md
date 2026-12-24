# V12.2 acceptance checklist

## Required observations

- [x] CHK201 A write survives a later action, then disappears on reset. Private fixtures and host secrets stay outside the worker. The grader receives only scoped source.
- [x] CHK202 Reject symlinks, non-source submissions and exhausted budgets. Separate timeout and infrastructure errors from semantic mismatches. Dispose of the owned container even on failure.
- [x] CHK203 Attempt to alter a test in the episode. The next grade still uses the original. Reject an out-of-scope submission.

## Notes

This checklist distinguishes implementation from evidence. An open check is a limitation on promotion. See the V12 review for measured scope.

The [engineering review](../review.md) covers the verified BuildKit boundary. Reset, symlink rejection, scoped submission, a forged test, fresh grading and replay of the three-file task passed. The separately configured read-only interactive Docker container timed out at start. Its availability is still open.
