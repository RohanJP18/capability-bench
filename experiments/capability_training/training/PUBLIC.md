# Django repair control

The public supervised fine-tuning pool contains 61 distinct Django fixes from 61 upstream commits. Every example uses the training split. The generator reads only public maintenance history and has no dependency on the student tasks, their tests or model responses. The trainer chooses examples and measures token budgets separately.

Copyright (c) Django Software Foundation and individual contributors. All rights reserved. Retain the complete [BSD three-clause license](https://raw.githubusercontent.com/django/django/3.2/LICENSE) with copies of the excerpts. The snapshot includes that file as `LICENSE`. Each row points to its source commit and contributors.

## Replay

Run from the repository root under Python 3.12. The first command needs network access to GitHub. The second checks a saved snapshot offline. The tests use inert local fixtures.

```powershell
.venv/Scripts/python.exe -B -m experiments.capability_training.training.public_data --build
.venv/Scripts/python.exe -B -m experiments.capability_training.training.public_data
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/capability_training/test_public_data.py
```

`--root` selects the snapshot directory, defaulting to `results/capability-training/public`. The build refuses to replace different bytes. GitHub can change its patch rendering. The manifest pin makes this a visible replay failure, even when the underlying commits are unchanged. Keep all four snapshot files together.

| Artifact | Contents |
| --- | --- |
| `control.jsonl` | Ticket, original source excerpt, edit label, training identifiers and source attribution |
| `evidence.jsonl` | Parallel rows with full commit ID, path, line, original indentation, title and post-fix file SHA-256 |
| `manifest.json` | Release comparison URLs, response sizes, hashes, counts and frozen file digests |
| `LICENSE` | Upstream terms, verified against all 11 starting release tags |

The SHA-256 of `control.jsonl` is `a2e8495ddf6815c5a70bd81b4b34cb23f0bea67ea85e57f2bc42266fd3d34a88`. The `validate()` function checks the pinned manifest, artifact hashes, unique issue and edit keys, and correspondence between evidence and training rows. It returns the records in file order.

## Selection

`Release patches → single-line changes → pinned source reconstruction → training excerpts`

1. Compare each minor release from 1.7 through 3.2 with its tenth patch release, except 1.10 which ends at 1.10.8. Read commit subjects naming a fixed issue. Exclude a truncated title, flagged sensitive subjects, vendor paths, and commits touching multiple files under `django/`. Documentation and tests outside that tree can accompany a fix.
2. Require one Python hunk replacing one line at the same indentation, with different parsed statements, at most 110 ASCII characters per stripped line. Remove titles that contain the literal answer. Keep the first eligible backport per issue in release and patch order. This produced 74 candidates covering 71 issues.
3. Fetch the fixed Python source by commit. Check the exact line, reverse the change and parse both full files without executing them. Require a statement boundary in each syntax tree. Center a window of at most 25 lines and 1,450 characters on the edit. Require the old line exactly once after stripping and exclude excerpts already containing the replacement line. Deduplicate edit pairs. The 61 retained excerpts span 452 to 1,448 characters with a median of 1,015.

For [issue 23638](https://github.com/django/django/commit/6398ebab93a6a19afd1aee9cef120f052a801717), the patch changes how the request handler decodes invalid cookie data. The generator verifies the post-fix line at `django/core/handlers/wsgi.py` line 262, restores the old decoder call in the excerpt and keeps the new line as the label. The model should see the ticket and file text. The trainer should keep the label and provenance outside the prompt.

These are historical maintenance edits selected for a one-line action space. Some titles hint at the intended implementation. Django-specific APIs, partial files, older Python idioms and possible pretraining exposure limit comparisons with generated tasks. No Django code or tests ran here. The corpus establishes upstream edits and syntax only. It cannot establish behavioral correctness, equal difficulty or unseen data for a base model.

## Cost and scale

The build uses four workers, 30-second socket timeouts and a 6 MB response limit. It uses release comparisons to avoid a full repository clone or a request per historical commit. A local replay made 94 public downloads totaling 20,886,585 response bytes in 3.58 seconds. Network conditions and caches affect that measurement.

For ordinary Python syntax with bounded nesting, patch scanning, parsing and hashing take approximately linear work in downloaded bytes. Issue and edit deduplication use expected constant time per entry. Memory grows with retained rows and candidate metadata plus up to four active patches or pairs of syntax trees. Download latency and full-file parsing dominate larger runs. Offline verification reads the complete snapshot in linear time and space. On Windows with Python 3.12.16 and an Intel Core Ultra 5 225F, the best of three 100-call runs took 1.29 ms per verification. A separate call peaked at 367,162 bytes of Python allocations measured with `tracemalloc`. This excludes interpreter and native memory.
